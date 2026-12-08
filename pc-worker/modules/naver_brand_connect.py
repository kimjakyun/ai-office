"""네이버 브랜드 커넥트(쇼핑 커넥트) 상품 검색 · 제휴 링크 발급.

왜 이 파일이 필요한가
  네이버는 원격(클라우드) 브라우저에서 로그인을 막습니다("이 환경에서는 로그인할 수 없어요").
  그래서 브랜드 커넥트는 **노트북 PC 작업실**에서, 이미 로그인해 둔 브라우저 프로필
  (modules/browser.py)로만 다룹니다. 이 파일은 그 세션을 그대로 씁니다.

실측한 화면 구조 (2026-12-08, 스페이스 1020977189976384 = 유자몽만물)
  - 브랜드 커넥트 홈(/) → 로그인돼 있으면 **/{스페이스}/affiliate/products** 로 넘어갑니다.
  - 상품 찾기      /{스페이스}/affiliate/products
      · 검색칸 placeholder: "상품명 또는 스토어명을 입력해 주세요."
      · 상품 카드      a[href='/{스페이스}/affiliate/products/{상품id}']
        카드 글자 예: "수수료 7% 판매가 3,499,000원 할인율 2% 할인가 3,419,000 원 삼성 비스포크 … 5 리뷰 8"
      · 스토어 카드    a[href='/{스페이스}/affiliate/products/store/{스토어id}'] (상품 아님)
  - 상품 상세      /{스페이스}/affiliate/products/{상품id}  → [링크 발급] 버튼
  - 발급 링크 관리 /{스페이스}/affiliate/products-link
  - 판매 실적      /{스페이스}/affiliate/sales-dashboard

  ※ 예전에 쓰던 /{스페이스} 주소는 이제 "삭제되었거나 존재하지 않는 페이지" 로 나옵니다.
    그래서 항상 홈(/)에서 들어가 로그인 여부를 보고, 아래 길로 바로 이동합니다.

설계 원칙
  1) 결과는 화면 글자보다 **응답 JSON**을 먼저 믿고, 없으면 화면 카드 글자를 읽습니다.
     못 읽으면 그 자리에서 멈추고 output/affiliate·logs/screenshots 에 근거를 남깁니다.
  2) 링크 발급은 '쓰기'입니다. dry_run=True 면 누르지 않고 무엇을 누를지만 알려 줍니다.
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

PRODUCTS_PATH = "/affiliate/products"
LINKS_PATH = "/affiliate/products-link"

NAME_KEYS = ("productName", "productTitle", "goodsName", "itemName", "name", "title")
PRICE_KEYS = ("discountedSalePrice", "discountedPrice", "finalPrice", "salePrice", "sellingPrice", "price")
RATE_KEYS = ("commissionRate", "commission_rate", "feeRate", "commissionPercent", "rate")
PROFIT_KEYS = ("expectedProfit", "expectedProfitAmount", "expectedSettlementAmount",
               "settlementAmount", "commissionAmount", "expectedCommission")
ID_KEYS = ("productId", "productNo", "goodsNo", "itemId", "id")
IMAGE_KEYS = ("imageUrl", "image", "thumbnail", "thumbnailUrl", "productImage")

LINK_RE = re.compile(
    r"https?://(?:naver\.me/[A-Za-z0-9_\-]+"
    r"|[A-Za-z0-9.\-]*naver\.com/[^\s\"'<>]*(?:NaPm=|%3D|affiliate)[^\s\"'<>]*)"
)
PRODUCT_ID_RE = re.compile(r"/affiliate/products/(\d{6,})")


# ---------------------------------------------------------------- 설정·저장
def space_id() -> str:
    cfg = config.load_config()
    return str((cfg.get("naver") or {}).get("brandconnect_space") or DEFAULT_SPACE).strip()


def space_base() -> str:
    return f"{BASE}/{space_id()}"


def products_url() -> str:
    return space_base() + PRODUCTS_PATH


def links_url() -> str:
    return space_base() + LINKS_PATH


def space_url() -> str:
    return f"{BASE}/"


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
    text = re.sub(r"[^\d.\-]", "", str(value).replace(",", ""))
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
    """응답 JSON 여러 개에서 '상품 목록'으로 보이는 것을 골라 정리합니다."""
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
                price = _num(_first(x, PRICE_KEYS))            # 실제 결제가(할인가 우선)
                list_price = _num(_first(x, ("salePrice", "originalPrice", "listPrice",
                                             "normalPrice", "consumerPrice")))   # 판매가
                rate = _num(_first(x, RATE_KEYS))
                extra = _num(_first(x, ("promotionCommissionRate", "additionalCommissionRate")))
                profit = _num(_first(x, PROFIT_KEYS))
                if profit is None and price and rate:
                    # 예상 수익 = 할인가 × (수수료율 + 추가 수수료율) / 100 (원 단위 버림)
                    profit = int(price * (rate + (extra or 0)) / 100)
                rows.append({
                    "id": str(_first(x, ID_KEYS) or ""),
                    "name": name,
                    "price": int(price) if price else None,
                    "list_price": int(list_price) if list_price else None,
                    "commission_rate": rate,
                    "extra_rate": extra,
                    "discount_rate": _num(_first(x, ("discountedRate", "discountRate", "discountPercent"))),
                    "expected_profit": int(profit) if profit else None,
                    "link": str(_first(x, ("shortenUrl", "shortUrl", "affiliateUrl")) or ""),
                    "issued_at": str(_first(x, ("urlCreatedAt", "issuedAt", "createdAt")) or ""),
                    "product_url": str(_first(x, ("productUrl", "landingUrl")) or ""),
                    "brand": _text_of(_first(x, ("brandName", "brand", "makerName"))),
                    "mall": _text_of(_first(x, ("mallName", "storeName", "sellerName"))),
                    "image": _text_of(_first(x, IMAGE_KEYS)),
                    # 어떤 가격 칸이 있는지 그대로 남겨 둡니다(표시·검산용).
                    "prices": {k: _num(x.get(k)) for k in
                               ("salePrice", "discountedPrice", "finalPrice", "price",
                                "originalPrice", "listPrice", "consumerPrice")
                               if isinstance(x, dict) and x.get(k) is not None},
                    "raw_keys": sorted(x.keys())[:40] if isinstance(x, dict) else [],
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


def parse_card_text(text: str) -> dict:
    """상품 카드 글자에서 가격·수수료·이름을 뽑습니다.

    예: "수수료 7% 판매가 3,499,000원 할인율 2% 할인가 3,419,000 원 삼성 비스포크 AI콤보 … 5 리뷰 8"
    이름은 '마지막으로 나온 금액(…원)' 뒤부터 읽고, 꼬리의 평점·리뷰 숫자를 뺍니다.
    (이름 안의 숫자 — 예: '센텔리안24' — 를 지우지 않으려고 이렇게 합니다.)
    """
    text = " ".join((text or "").split())
    out = {"name": "", "price": None, "list_price": None, "commission_rate": None,
           "expected_profit": None, "brand": "", "mall": "", "id": ""}

    m = re.search(r"수수료\s*\+?\s*(?:추가\s*)?([\d.]+)\s*%", text)
    if m:
        out["commission_rate"] = _num(m.group(1))

    price_end = None
    m_sale = re.search(r"판매가\s*([\d,]+)\s*원", text)
    if m_sale:
        out["list_price"] = int(m_sale.group(1).replace(",", ""))
    m_disc = re.search(r"할인가\s*([\d,]+)\s*원", text)
    if m_disc:
        out["price"] = int(m_disc.group(1).replace(",", ""))
        price_end = m_disc.end()
    elif m_sale:
        out["price"] = out["list_price"]
        price_end = m_sale.end()
    else:
        # 라벨 없이 금액만 있는 카드 (예: "수수료 8% 45,600 원 동국제약 …")
        m_any = re.search(r"([\d,]{3,})\s*원", text)
        if m_any:
            out["price"] = int(m_any.group(1).replace(",", ""))
            out["list_price"] = out["price"]
            price_end = m_any.end()

    name = text[price_end:] if price_end else ""
    if not name.strip():
        cleaned = re.sub(r"(수수료\+|추가|판매가|할인율|할인가|수수료|리뷰|슈퍼적립|추천)", " ", text)
        cleaned = re.sub(r"[\d,]+\s*%|원", " ", cleaned)
        name = " ".join(p.strip() for p in cleaned.split() if len(p.strip()) > 1)
    name = re.sub(r"\s+\d(?:\.\d+)?\s+리뷰\s*[\d,]+\s*$", "", name)
    name = re.sub(r"\s+리뷰\s*[\d,]+\s*$", "", name)
    name = re.sub(r"\s+\d(?:\.\d+)?\s*$", "", name)
    out["name"] = name.strip()
    return out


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
    marks = ("로그인이 필요", "로그인 후 이용", "로그인하고")
    return any(m in text for m in marks) and "로그아웃" not in text


def _quiz_wall(text: str) -> bool:
    marks = ("가상 영수증", "자동입력 방지", "로봇이 아닙니다", "보안문자", "이 환경에서는 로그인")
    return any(m in (text or "") for m in marks)


def _notfound(text: str) -> bool:
    return ("존재하지 않는 페이지" in (text or "")) or ("페이지가 존재하지 않습니다" in (text or ""))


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


# ---------------------------------------------------------------- 입구
def _goto_checked(page, url: str) -> dict:
    """접속하고 로그인 벽·퀴즈 벽·없는 페이지를 확인합니다."""
    note = ""
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=60000)
    except Exception as e:
        note = str(e).splitlines()[0][:160]
        logs.log(f"브랜드 커넥트 로딩이 늦습니다({note}) — 그려진 화면으로 계속합니다.", level="warn")
    page.wait_for_timeout(4000)
    text = _page_text(page, 6000)
    if _is_login_wall(page):
        return {"ok": False, "need": "login",
                "message": "네이버 로그인이 풀려 있습니다. PC 작업실 [네이버 로그인]을 한 번 눌러 주세요.",
                "url": page.url, "screenshot": browser.shot(page, "brandconnect_login")}
    if _quiz_wall(text):
        return {"ok": False, "need": "quiz",
                "message": "네이버가 봇 확인(퀴즈)을 띄웠습니다. 노트북 화면에서 사장님이 한 번 풀어 주시면 이어서 진행합니다.",
                "url": page.url, "screenshot": browser.shot(page, "brandconnect_quiz")}
    if _notfound(text):
        return {"ok": False, "need": "path",
                "message": "브랜드 커넥트 주소가 바뀐 것 같습니다('존재하지 않는 페이지'). 홈에서 다시 찾아야 합니다.",
                "url": page.url, "screenshot": browser.shot(page, "brandconnect_notfound")}
    return {"ok": True, "url": page.url, "text": text, "note": note}


def _enter_products(page) -> dict:
    """홈(/) → 쇼핑 커넥트 상품 찾기. 홈이 상품찾기로 넘겨 주지 않으면 메뉴로 이동합니다."""
    state = _goto_checked(page, space_url())
    if not state.get("ok"):
        return state
    if PRODUCTS_PATH in (page.url or ""):
        return {"ok": True, "url": page.url}
    clicked = _click_text(page, ["쇼핑 커넥트"], 2500)
    if not (PRODUCTS_PATH in (page.url or "")):
        _click_text(page, ["상품 찾기"], 2500)
    if PRODUCTS_PATH not in (page.url or ""):
        direct = _goto_checked(page, products_url())
        if not direct.get("ok"):
            return direct
    if PRODUCTS_PATH not in (page.url or ""):
        return {"ok": False, "need": "path",
                "message": "쇼핑 커넥트 '상품 찾기' 화면으로 가지 못했습니다.",
                "url": page.url, "screenshot": browser.shot(page, "brandconnect_no_products")}
    return {"ok": True, "url": page.url}


def _find_search_input(page):
    for sel in ("input[placeholder*='상품명']", "input[placeholder*='스토어명']",
                "input[placeholder*='검색']", "input[type='search']"):
        try:
            loc = page.locator(sel).first
            if loc.count() > 0 and loc.is_visible():
                return loc, sel
        except Exception:
            continue
    return None, ""


def _type_search(page, box, keyword: str) -> bool:
    """검색칸에 키워드를 넣고 Enter. (누르기가 막히면 focus 로 우회)"""
    try:
        box.click(timeout=3000)
    except Exception:
        try:
            box.focus()
        except Exception:
            pass
    try:
        box.fill("")
        box.fill(keyword)
    except Exception as e:
        logs.log(f"검색어 입력 실패: {str(e).splitlines()[0][:120]}", level="warn")
        return False
    try:
        box.press("Enter")
    except Exception:
        try:
            page.keyboard.press("Enter")
        except Exception:
            return False
    return True


def _products_from_dom(page, limit: int = 40) -> list[dict]:
    """상품 카드(a[href*='/affiliate/products/{id}'])에서 읽습니다. 스토어 카드는 뺍니다."""
    rows: list[dict] = []
    seen = set()
    try:
        anchors = page.locator("a[href*='/affiliate/products/']")
        n = min(anchors.count(), 200)
        for i in range(n):
            el = anchors.nth(i)
            try:
                href = el.get_attribute("href") or ""
                if "/store/" in href:
                    continue
                m = PRODUCT_ID_RE.search(href)
                if not m:
                    continue
                pid = m.group(1)
                if pid in seen:
                    continue
                seen.add(pid)
                text = (el.inner_text() or "").strip()
                if not text:
                    continue
                row = parse_card_text(text)
                row["id"] = pid
                row["url"] = BASE + href if href.startswith("/") else href
                img = el.locator("img").first
                try:
                    if img.count() > 0:
                        row["image"] = img.get_attribute("src") or ""
                except Exception:
                    pass
                rows.append(row)
                if len(rows) >= limit:
                    break
            except Exception:
                continue
    except Exception as e:
        logs.log(f"상품 카드 읽기 실패: {e}", level="warn")
    return rows


# ---------------------------------------------------------------- 살펴보기(dump)
def dump(url: str = "", clicks=None, wait_ms: int = 4000, headless: bool = False,
         save_html: bool = True) -> dict:
    """(점검) 주소 하나를 열어 (필요하면 글자로 누르며) 화면 구조를 그대로 돌려줍니다."""
    with browser.session("브랜드 커넥트 살펴보기", headless=headless, timeout=30) as ctx:
        page = browser.first_page(ctx)
        target = (url or "").strip() or space_url()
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
        if save_html:
            try:
                html = page.content()
                path = _save("dump.html", html)
                out["html_path"] = path
                out["html_size"] = len(html)
            except Exception as e:
                out["html_error"] = str(e)[:200]
        _save("dump", out)
        return out


# ---------------------------------------------------------------- 공개 함수
def status(headless: bool = False) -> dict:
    """브랜드 커넥트 로그인 상태. 홈(/)이 상품찾기로 넘어가면 로그인된 것입니다."""
    out = {"ok": False, "logged_in": None, "space": space_id(), "url": space_url(),
           "checked_at": datetime.now().isoformat(timespec="seconds")}
    try:
        with browser.session("브랜드 커넥트 확인", headless=headless, timeout=20) as ctx:
            page = browser.first_page(ctx)
            out["naver_cookie"] = browser.naver_cookies_logged_in(ctx)
            res = _goto_checked(page, space_url())
            out["url"] = page.url
            if res.get("ok") and PRODUCTS_PATH in (page.url or ""):
                out.update({"ok": True, "logged_in": True,
                            "products_url": page.url,
                            "message": "브랜드 커넥트에 로그인되어 있습니다(쇼핑 커넥트 상품찾기)."})
            elif res.get("ok"):
                out.update({"ok": False, "logged_in": None,
                            "message": "브랜드 커넥트는 열렸지만 쇼핑 커넥트 화면으로 넘어가지 않았습니다.",
                            "url": page.url})
            else:
                out.update({"ok": False, "logged_in": False, "need": res.get("need"),
                            "message": res.get("message"), "screenshot": res.get("screenshot")})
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


def search(keyword: str, limit: int = 10, headless: bool = False) -> dict:
    """키워드로 상품을 찾습니다. (검색만 — 아무것도 바꾸지 않음)"""
    keyword = (keyword or "").strip()
    if not keyword:
        raise ValueError("검색할 상품명·키워드를 넣어 주세요.")
    with browser.session("브랜드 커넥트 상품 검색", headless=headless, timeout=30) as ctx:
        page = browser.first_page(ctx)
        entered = _enter_products(page)
        if not entered.get("ok"):
            return entered
        box, sel = _find_search_input(page)
        if box is None:
            return {"ok": False, "need": "selector",
                    "message": "'상품명 검색' 입력칸을 찾지 못했습니다.",
                    "url": page.url, "screenshot": browser.shot(page, "brandconnect_no_search_box"),
                    "controls": _visible_controls(page, 60)}
        cap = _Capture(page)
        try:
            page.wait_for_timeout(1500)
            if not _type_search(page, box, keyword):
                return {"ok": False, "need": "selector",
                        "message": "검색칸에 키워드를 넣지 못했습니다.",
                        "screenshot": browser.shot(page, "brandconnect_search_type_fail")}
            page.wait_for_timeout(4500)
            payloads = cap.payloads()
            items, source = pick_products(payloads)
            if not items:
                items = _products_from_dom(page, limit=max(limit, 20))
                source = "화면 카드"
            sample = ""
            try:
                first = page.locator("a[href*='/affiliate/products/']").first
                if first.count() > 0:
                    sample = first.evaluate("e => e.outerHTML")[:1500]
            except Exception:
                pass
            html_path = ""
            try:
                html_path = _save("search.html", page.content())
            except Exception:
                pass
            raw_sample = {}
            for _u, payload in payloads:
                for items_ in _list_of_dicts(payload):
                    if any(it.get("productId") for it in items_ if isinstance(it, dict)):
                        raw_sample = items_[0]
                        break
                if raw_sample:
                    break
            _save("search", {"keyword": keyword, "items": items, "from": source, "url": page.url,
                             "input": sel, "responses": [u for u, _ in payloads],
                             "sample_html": sample, "html_path": html_path,
                             "raw_sample": raw_sample})
            logs.log(f"🔗 브랜드 커넥트 '{keyword}' 검색: {len(items)}개 ({source or '출처 불명'})")
            out = {"ok": bool(items), "keyword": keyword, "url": page.url,
                   "count": len(items), "items": items[:max(1, min(40, limit))],
                   "source": source, "sample": sample[:400], "html_path": html_path}
            if not items:
                out.update({"need": "selector",
                            "message": "검색 결과를 읽지 못했습니다. 화면이 바뀌었을 수 있습니다.",
                            "screenshot": browser.shot(page, "brandconnect_search_empty"),
                            "text": _page_text(page, 1500)})
            return out
        finally:
            cap.close()


def _product_detail(page, product_id: str) -> dict:
    state = _goto_checked(page, f"{products_url()}/{product_id}")
    if not state.get("ok"):
        return state
    return {"ok": True, "url": page.url, "text": _page_text(page, 8000)}


def issue_link(keyword: str = "", product_id: str = "", index: int = 0,
               headless: bool = False, dry_run: bool = False) -> dict:
    """상품 하나의 제휴 링크를 발급합니다. dry_run=True 면 누르지 않습니다."""
    with browser.session("브랜드 커넥트 링크 발급", headless=headless, timeout=30) as ctx:
        page = browser.first_page(ctx)
        product = {}
        if not product_id:
            # 링크로 바로 갈 수 없을 때만: 이 세션에서 검색해 그 카드의 id 를 씁니다.
            entered = _enter_products(page)
            if not entered.get("ok"):
                return entered
            box, _sel = _find_search_input(page)
            if box is None:
                return {"ok": False, "need": "selector",
                        "message": "'상품명 검색' 입력칸을 찾지 못했습니다.",
                        "screenshot": browser.shot(page, "brandconnect_no_search_box")}
            page.wait_for_timeout(1500)
            _type_search(page, box, (keyword or "").strip())
            page.wait_for_timeout(4500)
            items = _products_from_dom(page, limit=max(10, index + 1))
            if not items:
                return {"ok": False, "need": "selector",
                        "message": "검색 결과에서 상품을 찾지 못했습니다.",
                        "screenshot": browser.shot(page, "brandconnect_search_empty")}
            product = items[min(index, len(items) - 1)]
            product_id = product.get("id", "")

        if not product_id:
            return {"ok": False, "message": "상품 id 를 알 수 없습니다."}

        detail = _product_detail(page, product_id)
        if not detail.get("ok"):
            return detail
        text = detail.get("text") or ""
        if not product.get("name"):
            m = re.search(r"상품 정보\s*(.+?)\s*\d(?:\.\d+)?\s*리뷰", text, re.S)
            product["name"] = (m.group(1).strip() if m else "")[:120]

        btn = None
        for sel in ("button:has-text('링크 발급')", "button:has-text('링크발급')"):
            loc = page.locator(sel).first
            if loc.count() > 0 and loc.is_visible():
                btn = loc
                break
        if btn is None:
            return {"ok": False, "need": "selector",
                    "message": "상품 화면에서 [링크 발급] 버튼을 찾지 못했습니다.",
                    "screenshot": browser.shot(page, "brandconnect_no_issue_button"),
                    "url": page.url, "controls": _visible_controls(page, 60)}

        if dry_run:
            return {"ok": True, "dry_run": True, "would_click": "링크 발급",
                    "product": product, "url": page.url}

        cap = _Capture(page)
        try:
            btn.click()
            page.wait_for_timeout(3500)
            # 확인 팝업/동의 버튼이 있으면 한 번 더
            for label in ("발급하기", "동의하고 발급", "확인"):
                try:
                    extra = page.locator(f"button:has-text('{label}')").last
                    if extra.count() > 0 and extra.is_visible():
                        extra.click()
                        page.wait_for_timeout(2500)
                        break
                except Exception:
                    continue
            payloads = cap.payloads()
            links = extract_links([p for _, p in payloads])
            text_after = _page_text(page, 12000)
            links += extract_links(text_after)
            modal_text = ""
            try:
                modal = page.locator("[role='dialog']").first
                if modal.count() > 0 and modal.is_visible():
                    modal_text = (modal.inner_text() or "")[:2000]
                    links += extract_links(modal_text)
            except Exception:
                pass
            uniq = []
            for u in links:
                if u not in uniq:
                    uniq.append(u)
            shot = browser.shot(page, "brandconnect_issued")
            _save("issue", {"product": product, "links": uniq, "modal": modal_text,
                            "url": page.url, "responses": [u for u, _ in payloads],
                            "text": text_after[-3000:]})
            logs.log(f"🔗 링크 발급 시도: {product.get('name','')} → {uniq[:1]}")
            out = {"ok": bool(uniq), "product": product, "product_id": product_id,
                   "link": uniq[0] if uniq else "", "links": uniq[:5],
                   "screenshot": shot, "modal": modal_text[:600], "url": page.url}
            if not uniq:
                out.update({"need": "selector",
                            "message": "발급은 눌렀지만 링크 글자를 찾지 못했습니다. 발급 링크 관리에서 확인해 주세요.",
                            "text": text_after[-1200:]})
            return out
        finally:
            cap.close()


def links(limit: int = 20, headless: bool = False) -> dict:
    """발급 링크 관리 목록을 읽습니다."""
    with browser.session("브랜드 커넥트 발급 목록", headless=headless, timeout=30) as ctx:
        page = browser.first_page(ctx)
        cap = _Capture(page)
        try:
            state = _goto_checked(page, links_url())
            if not state.get("ok"):
                return state
            page.wait_for_timeout(2500)
            payloads = cap.payloads()
            rows: list[dict] = []
            for _url, payload in payloads:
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
            text = _page_text(page, 9000)
            for link in extract_links(text):
                if link not in seen:
                    seen.add(link)
                    uniq.append({"link": link, "name": "", "at": "", "rate": None})
            html_path = ""
            try:
                html_path = _save("links.html", page.content())
            except Exception:
                pass
            _save("links", {"rows": uniq, "url": page.url, "html_path": html_path,
                            "responses": [u for u, _ in payloads]})
            return {"ok": True, "count": len(uniq), "items": uniq[:max(1, min(50, limit))],
                    "url": page.url, "text": text[:1500]}
        finally:
            cap.close()


def inspect(headless: bool = False) -> dict:
    """(점검) 쇼핑 커넥트 화면 구조와 통신을 그대로 저장합니다. 아무것도 바꾸지 않습니다."""
    result = {"ok": False, "at": datetime.now().isoformat(timespec="seconds"), "steps": []}
    with browser.session("브랜드 커넥트 점검", headless=headless, timeout=30) as ctx:
        page = browser.first_page(ctx)
        cap = _Capture(page)
        try:
            entered = _enter_products(page)
            result["steps"].append({"step": "상품찾기", **{k: v for k, v in entered.items()}})
            if not entered.get("ok"):
                result.update(entered)
                return result
            result["product_page_url"] = page.url
            result["controls"] = _visible_controls(page, 80)
            result["links"] = _links(page)[:120]
            box, sel = _find_search_input(page)
            if box is not None:
                page.wait_for_timeout(1500)
                _type_search(page, box, "무선 가습기")
                page.wait_for_timeout(4500)
                result["search_tried"] = {"keyword": "무선 가습기", "input": sel, "url": page.url}
                payloads = cap.payloads()
                result["responses"] = [u for u, _ in payloads]
                items, source = pick_products(payloads)
                result["json_items"] = items[:10]
                result["json_from"] = source
                result["dom_items"] = _products_from_dom(page, 10)
                result["text"] = _page_text(page, 4000)
                result["screenshot"] = browser.shot(page, "brandconnect_search")
                _save("inspect", result)
            result["ok"] = True
            return result
        finally:
            cap.close()


def _list_of_dicts(payload) -> list[list[dict]]:
    lists: list = []
    _walk(payload, lists)
    return [[x for x in items if isinstance(x, dict)] for items in lists]
