"""네이버 브랜드 커넥트(쇼핑 커넥트) 상품 검색 · 제휴 링크 발급.

왜 이 파일이 필요한가
  네이버는 원격(클라우드) 브라우저에서 로그인을 막습니다("이 환경에서는 로그인할 수 없어요").
  그래서 브랜드 커넥트는 **노트북 PC 작업실**에서, 이미 로그인해 둔 브라우저 프로필
  (modules/browser.py)로만 다룹니다. 이 파일은 그 세션을 그대로 씁니다.

무엇을 하나
  - status()   : 브랜드 커넥트에 로그인돼 있는지 (쿠키 + 화면)
  - inspect()  : (점검용) 화면 구조·API 응답을 그대로 저장합니다. 아무것도 바꾸지 않습니다.
  - search()   : 키워드로 상품을 찾아 이름·가격·수수료율·예상 수익을 돌려줍니다.
  - issue_link(): 상품 하나의 제휴 링크를 발급하고, 발급 목록에서 실제로 생겼는지 확인합니다.
  - links()    : 발급 링크 관리 목록(최근 것).

설계 원칙 (다른 모듈과 같음)
  1) 화면 셀렉터는 '후보'입니다. 네이버가 화면을 바꾸면 맞는 것이 없을 수 있으므로,
     실패하면 그 자리에서 멈추고 screenshots/ + output/affiliate/ 에 근거를 남깁니다.
     (되는 것처럼 넘어가지 않습니다.)
  2) 결과는 화면 글자보다 **응답 JSON**을 먼저 믿습니다. 쇼핑 커넥트 화면은 검색 결과를
     JSON으로 받아 그리기 때문에, 응답에서 상품 목록을 찾아 쓰는 편이 훨씬 안전합니다.
     응답에서 못 찾으면 화면 글자로 한 번 더 시도합니다.
  3) 링크 발급은 '쓰기'입니다. dry_run=True 면 누르지 않고 무엇을 누를지만 알려 줍니다.
"""
import json
import os
import re
import time
from datetime import datetime

from . import browser, config, logs, paths

BASE = "https://brandconnect.naver.com"
DEFAULT_SPACE = "1020977189976384"
OUT_DIR = os.path.join(paths.OUTPUT_DIR, "affiliate")

# 상품 목록으로 볼 만한 응답의 키 이름들(네이버가 이름을 바꿔도 몇 개는 걸리게)
NAME_KEYS = ("productName", "productTitle", "goodsName", "itemName", "name", "title")
PRICE_KEYS = ("salePrice", "discountedPrice", "finalPrice", "sellingPrice", "price")
RATE_KEYS = ("commissionRate", "commission_rate", "feeRate", "commissionPercent", "rate")
PROFIT_KEYS = ("expectedProfit", "expectedProfitAmount", "expectedSettlementAmount",
               "settlementAmount", "commissionAmount", "expectedCommission")
ID_KEYS = ("productId", "productNo", "goodsNo", "itemId", "id")
IMAGE_KEYS = ("imageUrl", "image", "thumbnail", "thumbnailUrl", "productImage")

LINK_RE = re.compile(
    r"https?://(?:naver\.me/[A-Za-z0-9_\-]+"
    r"|[A-Za-z0-9.\-]*naver\.com/[^\s\"'<>]*(?:NaPm=|nid=|affiliate)[^\s\"'<>]*"
    r"|[A-Za-z0-9.\-]*naver\.com/[^\s\"'<>]*NaPm%3D[^\s\"'<>]*)"
)


# ---------------------------------------------------------------- 설정·저장
def space_id() -> str:
    cfg = config.load_config()
    return str((cfg.get("naver") or {}).get("brandconnect_space") or DEFAULT_SPACE).strip()


def space_url() -> str:
    cfg = config.load_config()
    custom = str((cfg.get("naver") or {}).get("brandconnect_url") or "").strip()
    return custom or f"{BASE}/{space_id()}"


def _stamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def _save(name: str, data) -> str:
    """근거 자료를 output/affiliate/ 에 남깁니다(화면에서 /api/file 로 내려받을 수 있음)."""
    try:
        os.makedirs(OUT_DIR, exist_ok=True)
        path = os.path.join(OUT_DIR, f"{_stamp()}_{name}")
        if isinstance(data, (dict, list)):
            with open(path + ".json", "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            return path + ".json"
        with open(path, "w", encoding="utf-8") as f:
            f.write(str(data))
        return path
    except Exception as e:  # 저장 실패가 작업을 막지는 않습니다
        logs.log(f"브랜드 커넥트 근거 저장 실패: {e}", level="warn")
        return ""


# ---------------------------------------------------------------- 값 정리
def _num(value):
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value)
    text = re.sub(r"[^\d.\-]", "", text.replace(",", ""))
    try:
        return float(text) if text not in ("", "-", ".") else None
    except ValueError:
        return None


def _first(d: dict, keys) -> object:
    for k in keys:
        if k in d and d[k] not in (None, "", []):
            return d[k]
    return None


def _text_of(value) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return str(_first(value, ("text", "name", "value", "label")) or "")
    return str(value)


def _walk(obj, out: list, depth: int = 0):
    """JSON 안의 모든 리스트를 모읍니다."""
    if depth > 12:
        return
    if isinstance(obj, list):
        out.append(obj)
        for it in obj[:40]:
            _walk(it, out, depth + 1)
    elif isinstance(obj, dict):
        for v in obj.values():
            _walk(v, out, depth + 1)


def pick_products(payloads) -> tuple[list[dict], str]:
    """응답 JSON 여러 개에서 '상품 목록'으로 보이는 것을 골라 정리합니다.

    돌려주는 값: (상품 목록, 출처 설명)
    """
    best: list[dict] = []
    best_score = 0
    best_from = ""
    for src, payload in payloads:
        lists: list = []
        _walk(payload, lists)
        for items in lists:
            dicts = [x for x in items if isinstance(x, dict)]
            if not dicts:
                continue
            named = [x for x in dicts if _text_of(_first(x, NAME_KEYS))]
            priced = [x for x in dicts if _num(_first(x, PRICE_KEYS)) is not None]
            rated = [x for x in dicts if _num(_first(x, RATE_KEYS)) is not None]
            if not named or not (priced or rated):
                continue
            score = len(named) + len(priced) * 2 + len(rated) * 2
            if score <= best_score:
                continue
            rows = []
            for x in named[:60]:
                name = _text_of(_first(x, NAME_KEYS)).strip()
                if not name:
                    continue
                price = _num(_first(x, PRICE_KEYS))
                list_price = _num(_first(x, ("originalPrice", "listPrice", "normalPrice", "consumerPrice")))
                rate = _num(_first(x, RATE_KEYS))
                profit = _num(_first(x, PROFIT_KEYS))
                rows.append({
                    "id": str(_first(x, ID_KEYS) or ""),
                    "name": name,
                    "price": int(price) if price else None,
                    "list_price": int(list_price) if list_price else None,
                    "commission_rate": rate,
                    "expected_profit": int(profit) if profit else None,
                    "brand": _text_of(_first(x, ("brandName", "brand", "makerName"))),
                    "mall": _text_of(_first(x, ("mallName", "storeName", "sellerName"))),
                    "image": _text_of(_first(x, IMAGE_KEYS)),
                })
            if rows:
                best, best_score, best_from = rows, score, src
    return best, best_from


def extract_links(obj) -> list[str]:
    """JSON·글자 어디에 있든 제휴 링크(naver.me / NaPm)를 뽑습니다."""
    found: list[str] = []
    seen = set()

    def add(url: str):
        url = url.strip().rstrip(".,)\\]'\"")
        if url and url not in seen:
            seen.add(url)
            found.append(url)

    def walk(node, depth=0):
        if depth > 12:
            return
        if isinstance(node, str):
            for m in LINK_RE.findall(node):
                add(m)
        elif isinstance(node, dict):
            for v in node.values():
                walk(v, depth + 1)
        elif isinstance(node, list):
            for v in node[:80]:
                walk(v, depth + 1)

    walk(obj)
    return found


COPIED_ONLY_RE = re.compile(r"(복사|copied|copy|클립보드|clipboard)", re.I)


# ---------------------------------------------------------------- 화면 도우미
def _page_text(page, limit: int = 20000) -> str:
    try:
        return (page.inner_text("body") or "")[:limit]
    except Exception:
        return ""


def _is_login_wall(page) -> bool:
    url = (page.url or "").lower()
    text = _page_text(page, 4000)
    if "nidlogin" in url or "nid.naver.com" in url:
        return True
    marks = ("로그인이 필요", "로그인 후 이용", "로그인하고", "네이버 로그인")
    return any(m in text for m in marks) and "로그아웃" not in text


def _quiz_wall(text: str) -> bool:
    marks = ("가상 영수증", "자동입력 방지", "로봇이 아닙니다", "보안문자", "이 환경에서는 로그인")
    return any(m in (text or "") for m in marks)


def _links(page) -> list[dict]:
    out = []
    try:
        els = page.locator("a[href]")
        n = min(els.count(), 400)
        for i in range(n):
            el = els.nth(i)
            try:
                if not el.is_visible():
                    continue
                text = (el.inner_text() or "").strip().replace("\n", " ")[:50]
                href = el.get_attribute("href") or ""
                if text or href:
                    out.append({"text": text, "href": href})
            except Exception:
                continue
    except Exception:
        pass
    return out


def _click_text(page, texts, wait_ms: int = 2500) -> str:
    """보이는 링크·버튼을 글자로 찾아 누릅니다. 누른 글자를 돌려줍니다."""
    for text in texts:
        sels = [
            f"a:has-text('{text}')",
            f"button:has-text('{text}')",
            f"[role='tab']:has-text('{text}')",
            f"[role='button']:has-text('{text}')",
        ]
        for sel in sels:
            try:
                loc = page.locator(sel).first
                if loc.count() > 0 and loc.is_visible():
                    loc.click()
                    page.wait_for_timeout(wait_ms)
                    return text
            except Exception:
                continue
    return ""


def _open_by_href(page, page_links: list[dict], keys) -> str:
    """수집한 링크 중 href 에 keys 가 들어간 첫 것을 엽니다."""
    for item in page_links:
        href = item.get("href") or ""
        if any(k in href for k in keys):
            try:
                page.goto(BASE + href if href.startswith("/") else href,
                          wait_until="domcontentloaded", timeout=60000)
                page.wait_for_timeout(3000)
                return page.url
            except Exception as e:
                logs.log(f"브랜드 커넥트 주소 이동 지연: {str(e).splitlines()[0][:120]}", level="warn")
                try:
                    return page.url
                except Exception:
                    return ""
    return ""


class _Capture:
    """화면 작업 중 오가는 JSON 응답을 모읍니다(읽기만)."""

    def __init__(self, page):
        self.page = page
        self.responses = []
        self._handler = self._on_response
        try:
            page.on("response", self._handler)
        except Exception:
            pass

    def _on_response(self, response):
        try:
            url = response.url
            if not re.search(r"(api|graphql|json|search|product|affiliate|link)", url, re.I):
                return
            ctype = (response.headers or {}).get("content-type", "")
            if "json" not in ctype and not url.endswith(".json"):
                return
            if int((response.headers or {}).get("content-length") or 0) > 3_000_000:
                return
            self.responses.append((url, response))
        except Exception:
            pass

    def payloads(self) -> list[tuple[str, object]]:
        out = []
        for url, response in self.responses:
            try:
                out.append((url, response.json()))
            except Exception:
                continue
        return out

    def close(self):
        try:
            self.page.remove_listener("response", self._handler)
        except Exception:
            pass


def _goto_checked(page, url: str) -> dict:
    """접속하고 로그인 벽·퀴즈 벽을 확인합니다. 문제가 있으면 dict 로 알려 줍니다.

    브랜드 커넥트는 화면이 무거워 첫 로딩이 30초를 넘기는 일이 있습니다.
    그래서 60초까지 기다리고, 그래도 끝나지 않으면 **그려진 화면으로 계속** 판단합니다.
    """
    note = ""
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=60000)
    except Exception as e:
        note = str(e).splitlines()[0][:160]
        logs.log(f"브랜드 커넥트 첫 로딩이 늦습니다({note}) — 그려진 화면으로 계속합니다.", level="warn")
    page.wait_for_timeout(4000)
    text = _page_text(page, 6000)
    if _is_login_wall(page):
        shot = browser.shot(page, "brandconnect_login")
        return {"ok": False, "need": "login",
                "message": "네이버 로그인이 풀려 있습니다. PC 작업실 [네이버 로그인]을 한 번 눌러 주세요.",
                "url": page.url, "screenshot": shot}
    if ("페이지가 존재하지 않습니다" in text or "존재하지 않는 페이지" in text) and "brandconnect" in (page.url or ""):
        shot = browser.shot(page, "brandconnect_notfound")
        return {"ok": False, "need": "login",
                "message": ("브랜드 커넥트가 로그아웃 상태로 보입니다(스페이스 페이지가 '존재하지 않습니다'로 나옵니다). "
                            "[네이버 로그인]을 한 번 확인해 주세요."),
                "url": page.url, "screenshot": shot}
    if _quiz_wall(text):
        shot = browser.shot(page, "brandconnect_quiz")
        return {"ok": False, "need": "quiz",
                "message": "네이버가 봇 확인(퀴즈)을 띄웠습니다. 노트북 화면에서 사장님이 한 번 풀어 주시면 이어서 진행합니다.",
                "url": page.url, "screenshot": shot}
    return {"ok": True, "url": page.url, "text": text, "note": note}


def _open_shopping(page) -> dict:
    """브랜드 커넥트 → 쇼핑 커넥트 화면으로 갑니다."""
    state = _goto_checked(page, space_url())
    if not state.get("ok"):
        return state
    clicked = _click_text(page, ["쇼핑 커넥트", "쇼핑커넥트", "쇼핑 커넥트 홈"], 3000)
    if clicked:
        logs.log(f"🔗 브랜드 커넥트 메뉴 '{clicked}' 열기")
    links = _links(page)
    if not clicked:
        href_page = _open_by_href(page, links, ("shopping", "affiliate", "connect"))
        if href_page:
            logs.log(f"🔗 쇼핑 커넥트 주소로 이동: {href_page}")
        links = _links(page)
    if _is_login_wall(page):
        return {"ok": False, "need": "login",
                "message": "쇼핑 커넥트로 가는 도중 로그인 화면이 나왔습니다. [네이버 로그인]을 확인해 주세요.",
                "url": page.url, "screenshot": browser.shot(page, "brandconnect_shopping")}
    return {"ok": True, "url": page.url, "links": links}


def _open_search_page(page) -> dict:
    """쇼핑 커넥트 안에서 '상품 찾기' 화면을 엽니다."""
    clicked = _click_text(page, ["상품 찾기", "상품찾기", "상품 검색"], 3000)
    if not clicked:
        links = _links(page)
        opened = _open_by_href(page, links, ("product", "goods", "search", "item"))
        if not opened:
            return {"ok": False, "need": "selector",
                    "message": "'상품 찾기' 메뉴를 찾지 못했습니다. 화면 캡처를 확인해 주세요.",
                    "url": page.url, "screenshot": browser.shot(page, "brandconnect_products"),
                    "links": links[:80]}
        clicked = opened
    return {"ok": True, "url": page.url, "clicked": clicked}


def _find_search_input(page):
    candidates = [
        "input[placeholder*='상품']",
        "input[placeholder*='검색']",
        "input[type='search']",
        "input[name='query']",
        "input[name='keyword']",
        "input[type='text']",
    ]
    for sel in candidates:
        try:
            loc = page.locator(sel).first
            if loc.count() > 0 and loc.is_visible():
                return loc, sel
        except Exception:
            continue
    return None, ""


def _visible_controls(page, limit: int = 60) -> list[dict]:
    out = []
    try:
        els = page.locator("button, a, input, textarea, [role='button'], [role='tab']")
        n = min(els.count(), 200)
        for i in range(n):
            el = els.nth(i)
            try:
                if not el.is_visible():
                    continue
                tag = el.evaluate("e => e.tagName.toLowerCase()")
                out.append({
                    "tag": tag,
                    "text": (el.inner_text() or "").strip().replace("\n", " ")[:40],
                    "aria": (el.get_attribute("aria-label") or "")[:40],
                    "placeholder": (el.get_attribute("placeholder") or "")[:40],
                    "href": (el.get_attribute("href") or "")[:120],
                })
                if len(out) >= limit:
                    break
            except Exception:
                continue
    except Exception:
        pass
    return out


# ---------------------------------------------------------------- 살펴보기(dump)
def dump(url: str = "", clicks=None, wait_ms: int = 4000, headless: bool = False) -> dict:
    """(점검) 주소 하나를 열어 (필요하면 글자로 누르며) 화면 구조를 그대로 돌려줍니다.

    아무것도 바꾸지 않습니다. 화면이 바뀌었을 때 새 셀렉터를 찾는 데 씁니다.
    """
    with browser.session("브랜드 커넥트 살펴보기", headless=headless, timeout=30) as ctx:
        page = browser.first_page(ctx)
        target = (url or "").strip() or (BASE + "/")
        note = ""
        try:
            page.goto(target, wait_until="domcontentloaded", timeout=60000)
        except Exception as e:
            note = str(e).splitlines()[0][:160]
        page.wait_for_timeout(max(1000, int(wait_ms)))
        out = {"ok": True, "start": target, "url": page.url, "note": note, "steps": []}
        try:
            out["title"] = page.title()
        except Exception:
            pass
        for c in (clicks or []):
            clicked = _click_text(page, [c], 3000)
            out["steps"].append({"click": c, "done": bool(clicked), "url": page.url})
            if not clicked:
                break
        out["text"] = _page_text(page, 8000)
        out["links"] = _links(page)[:200]
        out["controls"] = _visible_controls(page, 120)
        out["screenshot"] = browser.shot(page, "bc_dump")
        _save("dump", out)
        return out


# ---------------------------------------------------------------- 공개 함수
def status(headless: bool = False) -> dict:
    """브랜드 커넥트 로그인 상태. (브라우저가 사용 중이면 다른 작업은 잠시 뒤에)"""
    out = {"ok": False, "logged_in": None, "space": space_id(), "url": space_url(),
           "checked_at": datetime.now().isoformat(timespec="seconds")}
    try:
        with browser.session("브랜드 커넥트 확인", headless=headless, timeout=20) as ctx:
            page = browser.first_page(ctx)
            out["naver_cookie"] = browser.naver_cookies_logged_in(ctx)
            res = _goto_checked(page, space_url())
            out["url"] = page.url
            if res.get("ok"):
                out.update({"ok": True, "logged_in": True,
                            "message": "브랜드 커넥트에 로그인되어 있습니다."})
            else:
                out.update({"ok": False, "logged_in": False,
                            "need": res.get("need"), "message": res.get("message"),
                            "screenshot": res.get("screenshot")})
            logs.log(("✅ 브랜드 커넥트 로그인됨" if out.get("logged_in") else
                      f"⚠️ 브랜드 커넥트 확인 필요: {out.get('message','')}"))
            return out
    except browser.BrowserBusy as e:
        return {**out, "error": str(e), "message": str(e)}
    except Exception as e:
        msg = str(e)
        if len(msg) > 220:
            msg = msg[:220] + "…"
        return {**out, "error": msg}


def inspect(headless: bool = False) -> dict:
    """(점검) 쇼핑 커넥트 화면 구조와 통신을 그대로 저장합니다. 아무것도 바꾸지 않습니다."""
    result = {"ok": False, "at": datetime.now().isoformat(timespec="seconds"), "steps": []}
    with browser.session("브랜드 커넥트 점검", headless=headless, timeout=30) as ctx:
        page = browser.first_page(ctx)
        cap = _Capture(page)
        try:
            shop = _open_shopping(page)
            result["steps"].append({"step": "쇼핑 커넥트 열기", **{k: v for k, v in shop.items() if k != "links"}})
            if not shop.get("ok"):
                result.update(shop)
                return result
            result["shopping_links"] = shop.get("links", [])[:120]

            search_page = _open_search_page(page)
            result["steps"].append({"step": "상품 찾기 열기", **{k: v for k, v in search_page.items() if k != "links"}})
            if not search_page.get("ok"):
                result.update(search_page)
                return result

            result["product_page_url"] = page.url
            result["controls"] = _visible_controls(page, 80)
            result["links"] = _links(page)[:120]
            result["text"] = _page_text(page, 6000)
            shot = browser.shot(page, "brandconnect_products_page")

            # 검색 한 번 (읽기만)
            box, sel = _find_search_input(page)
            if box is not None:
                keyword = "무선 가습기"
                box.click()
                box.fill(keyword)
                box.press("Enter")
                page.wait_for_timeout(4000)
                result["search_tried"] = {"keyword": keyword, "input": sel, "url": page.url}
                result["search_controls"] = _visible_controls(page, 80)
                result["search_links"] = _links(page)[:120]
                result["search_text"] = _page_text(page, 8000)
                result["screenshot_search"] = browser.shot(page, "brandconnect_search")
                payloads = cap.payloads()
                result["responses"] = [u for u, _ in payloads]
                products, source = pick_products(payloads)
                result["products"] = products[:10]
                result["products_from"] = source
                result["links_in_responses"] = extract_links([p for _, p in payloads])[:10]
                _save("inspect", {**result, "payload_sizes": [(u, len(json.dumps(p, ensure_ascii=False)))
                                                             for u, p in payloads]})
                _save("inspect_products", {"products": products, "from": source})
            else:
                result["search_tried"] = {"error": "검색 입력칸을 찾지 못했습니다."}
            result["ok"] = True
            result["screenshot"] = shot
            return result
        finally:
            cap.close()


def _do_search(page, keyword: str, limit: int) -> dict:
    """이미 상품 찾기 화면에 있거나, 없으면 열어서 검색합니다."""
    opened = _open_search_page(page)
    if not opened.get("ok"):
        return opened
    box, sel = _find_search_input(page)
    if box is None:
        shot = browser.shot(page, "brandconnect_no_search_box")
        return {"ok": False, "need": "selector",
                "message": "'상품 검색' 입력칸을 찾지 못했습니다. 화면 캡처를 확인해 주세요.",
                "url": page.url, "screenshot": shot, "controls": _visible_controls(page, 60)}
    cap = _Capture(page)
    try:
        box.click()
        box.fill("")
        box.fill(keyword)
        box.press("Enter")
        page.wait_for_timeout(3500)
        payloads = cap.payloads()
        products, source = pick_products(payloads)
        text = _page_text(page, 8000)
        if not products:
            products = _products_from_text(text)
            source = "화면 글자"
        shot = ""
        if not products:
            shot = browser.shot(page, "brandconnect_search_empty")
        _save("search", {"keyword": keyword, "products": products, "from": source,
                         "url": page.url, "responses": [u for u, _ in payloads]})
        logs.log(f"🔗 브랜드 커넥트 '{keyword}' 검색: {len(products)}개 ({source or '출처 불명'})")
        out = {"ok": bool(products), "keyword": keyword, "url": page.url,
               "count": len(products), "items": products[:max(1, min(40, limit))],
               "source": source}
        if not products:
            out.update({"need": "selector",
                        "message": "검색 결과를 읽지 못했습니다. 화면이 바뀌었을 수 있습니다.",
                        "screenshot": shot, "text": text[:2000]})
        return out
    finally:
        cap.close()


def _products_from_text(text: str) -> list[dict]:
    """마지막 수단: 화면 글자에서 '상품명 / 12,900원 / 수수료 7%' 꼴을 훑습니다."""
    rows = []
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    for i, line in enumerate(lines):
        m = re.search(r"수수료\s*([\d.]+)\s*%", line)
        price_line = lines[i + 1] if i + 1 < len(lines) else ""
        pm = re.search(r"([\d,]+)\s*원", price_line) or re.search(r"([\d,]+)\s*원", line)
        if m and pm:
            name = lines[i - 1] if i > 0 else ""
            rows.append({"id": "", "name": name[:80], "price": int(pm.group(1).replace(",", "")),
                         "commission_rate": float(m.group(1)), "expected_profit": None,
                         "brand": "", "mall": "", "image": ""})
    return rows[:40]


def search(keyword: str, limit: int = 10, headless: bool = False) -> dict:
    """키워드로 상품을 찾습니다. (검색만 — 아무것도 바꾸지 않음)"""
    keyword = (keyword or "").strip()
    if not keyword:
        raise ValueError("검색할 상품명·키워드를 넣어 주세요.")
    with browser.session("브랜드 커넥트 상품 검색", headless=headless, timeout=30) as ctx:
        page = browser.first_page(ctx)
        shop = _open_shopping(page)
        if not shop.get("ok"):
            return shop
        return _do_search(page, keyword, limit)


def _find_product_card(page, product: dict, index: int):
    """검색 결과에서 상품 하나의 카드 요소를 찾습니다."""
    pid = str(product.get("id") or "")
    name = (product.get("name") or "")[:24]
    candidates = []
    if pid:
        candidates += [f"[data-product-id='{pid}']", f"a[href*='{pid}']", f"li:has-text('{name}')"]
    if name:
        candidates += [f"li:has-text('{name}')", f"div:has-text('{name}')"]
    for sel in candidates:
        try:
            loc = page.locator(sel).first
            if loc.count() > 0 and loc.is_visible():
                return loc, sel
        except Exception:
            continue
    # 마지막: '링크 발급' 버튼 중 index 번째
    try:
        btns = page.locator("button:has-text('링크 발급')")
        if btns.count() > index:
            return btns.nth(index), "button:has-text('링크 발급')"
    except Exception:
        pass
    return None, ""


def issue_link(keyword: str = "", product_id: str = "", index: int = 0,
               headless: bool = False, dry_run: bool = False) -> dict:
    """상품 하나의 제휴 링크를 발급합니다. dry_run=True 면 누르지 않습니다."""
    with browser.session("브랜드 커넥트 링크 발급", headless=headless, timeout=30) as ctx:
        page = browser.first_page(ctx)
        shop = _open_shopping(page)
        if not shop.get("ok"):
            return shop
        keyword = (keyword or "").strip()
        product = {}
        if keyword:
            found = _do_search(page, keyword, 20)
            if not found.get("ok"):
                return found
            items = found.get("items") or []
            if not items:
                return {"ok": False, "message": "검색 결과가 없습니다."}
            product = items[min(index, len(items) - 1)]
        else:
            opened = _open_search_page(page)
            if not opened.get("ok"):
                return opened

        card, sel = _find_product_card(page, {"id": product_id, "name": product.get("name", "")}, index)
        cap = _Capture(page)
        try:
            if card is None:
                shot = browser.shot(page, "brandconnect_no_card")
                return {"ok": False, "need": "selector",
                        "message": "상품 카드에서 [링크 발급]을 찾지 못했습니다.",
                        "screenshot": shot, "controls": _visible_controls(page, 60)}
            btn = None
            for bsel in ("button:has-text('링크 발급')", "button:has-text('발급')",
                         "button:has-text('제휴 링크')"):
                try:
                    loc = card.locator(bsel).first
                    if loc.count() > 0 and loc.is_visible():
                        btn = loc
                        break
                except Exception:
                    continue
            if btn is None:
                try:
                    page_btn = page.locator("button:has-text('링크 발급')").nth(index)
                    if page_btn.count() > 0 and page_btn.is_visible():
                        btn = page_btn
                except Exception:
                    pass
            if btn is None:
                shot = browser.shot(page, "brandconnect_no_issue_button")
                return {"ok": False, "need": "selector",
                        "message": "'링크 발급' 버튼을 찾지 못했습니다.", "screenshot": shot}

            if dry_run:
                return {"ok": True, "dry_run": True, "would_click": "링크 발급",
                        "product": product, "url": page.url}

            btn.click()
            page.wait_for_timeout(3500)
            # 확인 팝업이 있으면 한 번 더 누릅니다.
            for label in ("발급하기", "발급", "확인", "링크 발급"):
                try:
                    extra = page.locator(f"button:has-text('{label}')").last
                    if extra.count() > 0 and extra.is_visible() and label != "링크 발급":
                        extra.click()
                        page.wait_for_timeout(2500)
                        break
                except Exception:
                    continue
            payloads = cap.payloads()
            links = extract_links([p for _, p in payloads])
            text = _page_text(page, 12000)
            links += extract_links(text)
            modal_text = ""
            try:
                modal = page.locator("[role='dialog'], .modal, [class*='modal']").first
                if modal.count() > 0 and modal.is_visible():
                    modal_text = (modal.inner_text() or "")[:2000]
                    links += extract_links(modal_text)
            except Exception:
                pass
            shot = browser.shot(page, "brandconnect_issued")
            uniq = []
            for u in links:
                if u not in uniq:
                    uniq.append(u)
            _save("issue", {"keyword": keyword, "product": product, "links": uniq,
                            "modal": modal_text, "url": page.url,
                            "responses": [u for u, _ in payloads]})
            logs.log(f"🔗 링크 발급 시도: {product.get('name','')} → {uniq[:1]}")
            out = {"ok": bool(uniq), "product": product, "link": uniq[0] if uniq else "",
                   "links": uniq[:5], "screenshot": shot, "modal": modal_text[:600],
                   "url": page.url}
            if not uniq:
                out.update({"need": "selector",
                            "message": "발급은 눌렀지만 링크 글자를 찾지 못했습니다. 발급 링크 관리 화면에서 확인해 주세요.",
                            "hint": "links() 로 발급 목록을 확인할 수 있습니다."})
            return out
        finally:
            cap.close()


def links(limit: int = 20, headless: bool = False) -> dict:
    """발급 링크 관리 목록을 읽습니다."""
    with browser.session("브랜드 커넥트 발급 목록", headless=headless, timeout=30) as ctx:
        page = browser.first_page(ctx)
        shop = _open_shopping(page)
        if not shop.get("ok"):
            return shop
        cap = _Capture(page)
        try:
            clicked = _click_text(page, ["발급 링크 관리", "발급 링크", "링크 관리"], 3000)
            if not clicked:
                _open_by_href(page, _links(page), ("link", "issued", "manage"))
            page.wait_for_timeout(2000)
            payloads = cap.payloads()
            rows: list[dict] = []
            for url, payload in payloads:
                for items in _list_of_dicts(payload):
                    for x in items:
                        link = extract_links(x)
                        if link:
                            rows.append({
                                "link": link[0],
                                "name": _text_of(_first(x, NAME_KEYS))[:80],
                                "at": _text_of(_first(x, ("issuedAt", "createdAt", "createdDate", "regDate"))),
                                "rate": _num(_first(x, RATE_KEYS)),
                            })
            seen = set()
            uniq = []
            for r in rows:
                if r["link"] in seen:
                    continue
                seen.add(r["link"])
                uniq.append(r)
            text = _page_text(page, 8000)
            for link in extract_links(text):
                if link not in seen:
                    seen.add(link)
                    uniq.append({"link": link, "name": "", "at": "", "rate": None})
            _save("links", {"rows": uniq, "url": page.url, "responses": [u for u, _ in payloads]})
            return {"ok": True, "count": len(uniq), "items": uniq[:max(1, min(50, limit))],
                    "url": page.url}
        finally:
            cap.close()


def _list_of_dicts(payload) -> list[list[dict]]:
    lists: list = []
    _walk(payload, lists)
    return [[x for x in items if isinstance(x, dict)] for items in lists]
