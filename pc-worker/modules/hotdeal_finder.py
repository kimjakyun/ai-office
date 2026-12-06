"""핫딜 발굴 · 제휴 수익.

1) 핫딜 모으기 — 로그인 없이 읽히는 공개 목록(RSS)만 씁니다.
   · 뽐뿌게시판  https://www.ppomppu.co.kr/rss.php?id=ppomppu   (국내, 원)
   · 해외뽐뿌    https://www.ppomppu.co.kr/rss.php?id=ppomppu4  (달러)
   제목에 적힌 '판매가'를 읽고, 설명글에 '정가'가 있을 때만 정가·차이를 채웁니다.
   정가가 비면 화면에서 직접 고칠 수 있습니다(지어내지 않습니다).

2) 제휴 링크 — 쿠팡 파트너스는 공식 Open API(HMAC-SHA256)로 단축 링크를 만듭니다.
   네이버 브랜드커넥트·알리·WDRB PICK 은 공개 API 가 없어 '그 화면에서 만들어 붙여넣기'입니다.
   (TODO(미검증): 쿠팡 키를 넣고 첫 변환은 실제로 확인해야 합니다)

3) 문안 3종 — 스레드(본문 링크 분리·가격 대비형 첫 줄), 유튜브 쇼츠/명품실속상회(설명란·고정댓글·대가성 문구),
   카톡 오픈채팅방 알림. 숫자는 표에 있는 값을 그대로 씁니다.
"""
import hashlib
import hmac
import json
import os
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

import requests

from . import config, logs, paths

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
TIMEOUT = 20

FEEDS = [
    {"name": "뽐뿌게시판", "url": "https://www.ppomppu.co.kr/rss.php?id=ppomppu", "currency": "KRW"},
    {"name": "해외뽐뿌", "url": "https://www.ppomppu.co.kr/rss.php?id=ppomppu4", "currency": "USD"},
]

COUPANG_HOST = "https://api-gateway.coupang.com"
COUPANG_PATH = "/v2/providers/affiliate_open_api/apis/openapi/v1/deeplink"

MANUAL_PATH = os.path.join(paths.DATA_DIR, "manual_hotdeals.json")
COPIES_DIR = os.path.join(paths.DATA_DIR, "hotdeal_copies")

WON_RE = re.compile(r"(\d{1,3}(?:,\d{3})+|\d{2,7})\s*원")
USD_RE = re.compile(r"\$\s?(\d+(?:\.\d{1,2})?)")
TITLE_PRICE_RE = re.compile(r"\(([^()]*?원[^()]*?)\)\s*$")


# ---------------------------------------------------------------- 파싱
def _won(text: str) -> int:
    m = WON_RE.search(text or "")
    return int(m.group(1).replace(",", "")) if m else 0


def _usd(text: str) -> float:
    m = USD_RE.search(text or "")
    return float(m.group(1)) if m else 0.0


def _clean_title(title: str) -> tuple[str, str]:
    """'[11번가] 상품명 (22,710원/무료)' → (몰, 상품명)"""
    title = re.sub(r"\s+", " ", (title or "").strip())
    mall = ""
    m = re.match(r"^\[([^\]]{1,20})\]\s*(.*)$", title)
    if m:
        mall, title = m.group(1), m.group(2)
    title = TITLE_PRICE_RE.sub("", title).strip()
    return mall, title[:150]


def _prices_from_desc(desc: str, sale: int) -> int:
    """설명글에서 '정가'를 찾습니다. 못 찾으면 0 (지어내지 않음)."""
    d = desc or ""
    m = re.search(r"정가\s*([\d,]+)\s*원", d)
    if m:
        value = int(m.group(1).replace(",", ""))
        return value if value > sale else 0
    m = re.search(r"([\d,]{4,})\s*원\s*(?:→|->|에서|이었|였는데|에서\s*)\s*([\d,]{4,})\s*원", d)
    if m:
        high, low = int(m.group(1).replace(",", "")), int(m.group(2).replace(",", ""))
        if high > low and (not sale or low == sale):
            return high
    return 0


def _deal_item(feed: dict, title: str, link: str, desc: str, posted: str = "") -> dict:
    mall, name = _clean_title(title)
    if feed["currency"] == "KRW":
        sale = _won(title)
        list_price = _prices_from_desc(desc, sale)
        price_text = f"{sale:,}원" if sale else ""
    else:
        sale = 0
        list_price = 0
        usd = _usd(title)
        price_text = f"${usd:,.2f}" if usd else ""
    diff = list_price - sale if list_price and sale else 0
    pct = round(diff / list_price * 100) if list_price and diff else 0
    return {
        "id": f"{feed['name']}:{os.path.basename(link)[:40]}",
        "source": feed["name"],
        "mall": mall,
        "title": title,
        "name": name,
        "price": sale,
        "list_price": list_price,
        "diff": diff,
        "pct": pct,
        "price_text": price_text,
        "currency": feed["currency"],
        "url": link,
        "desc": (desc or "")[:400],
        "posted": posted[:25],
        "manual": False,
    }


def _rss(url: str) -> list[dict]:
    r = requests.get(url, headers={"User-Agent": UA}, timeout=TIMEOUT)
    r.raise_for_status()
    root = ET.fromstring(r.content)
    rows = []
    for item in root.findall(".//item"):
        rows.append({
            "title": (item.findtext("title") or "").strip(),
            "link": (item.findtext("link") or "").strip(),
            "desc": (item.findtext("description") or "").strip(),
            "date": (item.findtext("pubDate") or "").strip(),
        })
    return rows


def fetch_deals(limit: int = 20) -> dict:
    """공개 핫딜 목록을 모아 판매가·정가·차이를 정리합니다."""
    deals, notes = [], []
    for feed in FEEDS:
        try:
            rows = _rss(feed["url"])
            for row in rows:
                if row["title"]:
                    deals.append(_deal_item(feed, row["title"], row["link"], row["desc"], row["date"]))
            logs.log(f"🔥 {feed['name']} 핫딜 {len(rows)}건 읽음")
        except Exception as e:
            notes.append(f"{feed['name']}을 읽지 못했습니다: {e}")
            logs.log(f"핫딜 목록 실패({feed['name']}): {e}", level="warn")

    if not deals:
        return {"ok": False, "deals": manual_deals(), "notes": notes or ["핫딜 목록을 하나도 읽지 못했습니다."],
                "message": "자동 수집이 막혔습니다. 아래 '직접 넣기'로 상품 URL·정가·할인가를 넣어 주세요."}

    deals.sort(key=lambda d: (d["currency"] != "KRW", -d["pct"]))
    return {
        "ok": True,
        "deals": deals[:limit],
        "notes": notes,
        "count": len(deals[:limit]),
        "at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "message": ("가격은 제목에 적힌 판매가입니다. 정가는 설명글에 있을 때만 채웠습니다 — 비어 있으면 직접 고쳐 주세요."
                    if any(d["currency"] == "KRW" for d in deals) else ""),
    }


# ---------------------------------------------------------------- 직접 넣기
def _load_manual() -> list[dict]:
    try:
        with open(MANUAL_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def manual_deals() -> list[dict]:
    return _load_manual()


def add_manual(payload: dict) -> dict:
    name = (payload.get("name") or payload.get("title") or "").strip()
    url = (payload.get("url") or "").strip()
    if not name:
        raise ValueError("상품명을 넣어 주세요.")
    if not url:
        raise ValueError("상품 원본 URL을 넣어 주세요.")
    if not re.match(r"^https?://", url, re.I):
        url = "https://" + url
    price = int(payload.get("price") or 0)
    list_price = int(payload.get("list_price") or 0)
    diff = list_price - price if list_price and price else 0
    rows = _load_manual()
    deal = {
        "id": f"manual:{int(datetime.now().timestamp())}",
        "source": "직접 입력",
        "mall": (payload.get("mall") or "").strip(),
        "title": name,
        "name": name[:150],
        "price": price,
        "list_price": list_price,
        "diff": diff,
        "pct": round(diff / list_price * 100) if list_price and diff else 0,
        "price_text": f"{price:,}원" if price else "",
        "currency": "KRW",
        "url": url,
        "desc": (payload.get("desc") or "")[:400],
        "posted": datetime.now().strftime("%m-%d %H:%M"),
        "manual": True,
    }
    rows = [r for r in rows if r.get("url") != url]
    rows.insert(0, deal)
    os.makedirs(paths.DATA_DIR, exist_ok=True)
    with open(MANUAL_PATH, "w", encoding="utf-8") as f:
        json.dump(rows[:300], f, ensure_ascii=False, indent=2)
    logs.log(f"🔥 핫딜 직접 넣기: {deal['name'][:40]}")
    return deal


# ---------------------------------------------------------------- 제휴 링크
def _aff_cfg() -> dict:
    return config.load_config().get("affiliate", {}) or {}


def affiliate_link(url: str) -> dict:
    """쿠팡 상품이면 공식 API 로 단축 링크를 만듭니다. 아니면 '직접 만들기' 안내."""
    url = (url or "").strip()
    if not url:
        raise ValueError("상품 URL이 없습니다.")
    if "coupang.com" not in url:
        return {
            "ok": False, "mode": "manual", "url": url,
            "message": "쿠팡 상품이 아닙니다. 네이버 브랜드커넥트·알리·WDRB PICK 은 공개 API 가 없어 "
                       "그 제휴사 화면에서 링크를 만들어 아래 칸에 붙여넣어 주세요. (반자동)",
            "partners": ["네이버 브랜드커넥트", "알리 어필리에이트", "WDRB PICK", "오늘의집", "토스쇼핑"],
        }

    cfg = _aff_cfg()
    access = (cfg.get("coupang_access_key") or "").strip()
    secret = (cfg.get("coupang_secret_key") or "").strip()
    if not access or not secret:
        return {
            "ok": False, "mode": "manual", "url": url,
            "message": "쿠팡 파트너스 Access Key·Secret Key 가 없습니다. [설정] 탭에서 넣으면 자동 변환됩니다. "
                       "지금은 파트너스 화면에서 만든 링크를 붙여넣어 주세요.",
        }

    dt = datetime.now(timezone.utc).strftime("%y%m%dT%H%M%SZ")
    message = dt + "POST" + COUPANG_PATH
    signature = hmac.new(secret.encode("utf-8"), message.encode("utf-8"), hashlib.sha256).hexdigest()
    auth = (f"CEA algorithm=HmacSHA256, access-key={access}, "
            f"signed-date={dt}, signature={signature}")
    try:
        resp = requests.post(COUPANG_HOST + COUPANG_PATH,
                             headers={"Authorization": auth, "Content-Type": "application/json;charset=UTF-8"},
                             json={"coupangUrls": [url]}, timeout=TIMEOUT)
    except Exception as e:
        logs.log(f"쿠팡 파트너스 연결 실패: {e}", level="warn")
        return {"ok": False, "mode": "error", "url": url, "message": f"쿠팡 API 에 연결하지 못했습니다: {e}"}

    if resp.status_code >= 400:
        logs.log(f"쿠팡 파트너스 오류 {resp.status_code}: {resp.text[:200]}", level="warn")
        return {"ok": False, "mode": "error", "url": url,
                "message": f"쿠팡 API 오류 {resp.status_code}. 키를 다시 확인해 주세요: {resp.text[:160]}"}

    try:
        data = resp.json()
        row = (data.get("data") or [{}])[0]
        short = row.get("shortenUrl") or row.get("landingUrl") or ""
    except Exception:
        short = ""
    if not short:
        return {"ok": False, "mode": "error", "url": url,
                "message": f"응답에 링크가 없습니다: {resp.text[:160]}"}
    logs.log("🔗 쿠팡 파트너스 링크 변환 완료")
    return {"ok": True, "mode": "coupang", "url": url, "affiliate_url": short,
            "note": "이 링크로 들어와 구매되면 수수료가 붙습니다. 첫 변환은 실제로 눌러 확인해 주세요."}


# ---------------------------------------------------------------- 문안 3종
def _money(value) -> str:
    try:
        value = int(value or 0)
    except Exception:
        value = 0
    return f"{value:,}" if value else ""


def price_line(deal: dict) -> str:
    price = _money(deal.get("price"))
    list_price = _money(deal.get("list_price"))
    diff = _money(deal.get("diff"))
    if list_price and price and diff:
        return f"정가 {list_price}원 → 할인가 {price}원 ({diff}원 차이)"
    if price:
        return f"{price}원" + (f" ({deal.get('source', '')})" if deal.get("source") else "")
    return (deal.get("title") or deal.get("name") or "").strip()


def _safe_name(text: str, fallback: str = "deal") -> str:
    name = re.sub(r"[^0-9A-Za-z가-힣]+", "-", text or "").strip("-")
    return name[:30] or fallback


def make_copies(deal: dict, link: str = "", kakao: str = "") -> dict:
    cfg = config.load_config()
    disclosure = (cfg.get("affiliate", {}).get("disclosure") or
                  "이 글은 제휴(파트너스) 활동으로 일정액의 수수료를 받을 수 있습니다.")
    kakao = (kakao or cfg.get("affiliate", {}).get("kakao_openchat") or "").strip()
    name = (deal.get("name") or deal.get("title") or "상품").strip()
    source = (deal.get("source") or "").strip()
    line = price_line(deal)
    link = (link or deal.get("url") or "").strip()
    price = _money(deal.get("price"))
    diff = _money(deal.get("diff"))

    hook = line if deal.get("list_price") and diff else f"{name} {price}원" if price else name

    # ① 스레드 — 본문에 링크 넣지 않음(첫 댓글/프로필)
    threads_body = "\n".join(filter(None, [
        hook,
        "",
        f"{name}" + (f"이 {price}원에 나왔습니다." if price else "이 올라왔습니다."),
        (f"{source} 기준이고, 제목에 적힌 판매가입니다. 필요했던 분만 보세요." if source else "필요했던 분만 보세요."),
        "",
        "자세한 링크는 첫 댓글에 남깁니다.",
        "#핫딜" + (f" #{_safe_name(source, '')}" if source else ""),
    ]))
    threads = {
        "hook": hook,
        "body": threads_body,
        "link_comment": link if link else "프로필 링크 참고",
        "tags": ["핫딜"] + ([source] if source else []),
        "note": "본문에 링크를 넣지 않았습니다. 게시 후 첫 댓글에 링크를 붙여 주세요.",
    }

    # ② 유튜브 쇼츠·명품실속상회 — 설명란 + 고정댓글(대가성 문구)
    title = f"[핫딜] {name}" + (f" {price}원" if price else "")
    description = "\n".join(filter(None, [
        f"{name}",
        line,
        "",
        f"원본: {deal.get('url', '')}" if deal.get("url") else "",
        f"구매 링크: {link}" if link else "",
        "",
        disclosure,
        "#핫딜 #가성비" + (f" #{source}" if source else ""),
    ]))
    youtube = {
        "title": title[:100],
        "description": description,
        "pinned_comment": "\n".join(filter(None, [line, f"구매 링크: {link}" if link else "", disclosure])),
        "disclosure": disclosure,
        "note": "고정(pin)은 API 에 기능이 없어 스튜디오에서 한 번 눌러야 합니다.",
    }

    # ③ 카톡 오픈채팅방 알림
    kakao_text = "\n".join(filter(None, [
        f"🔥 {name}",
        line,
        f"링크: {link}" if link else "",
        "(광고·제휴 링크 포함)",
        kakao if kakao else "",
    ]))
    kakao_block = {
        "text": kakao_text,
        "openchat": kakao,
        "note": "오픈채팅방에 그대로 붙여넣으세요. 방 링크는 [설정]에서 저장합니다." if kakao else
                "오픈채팅방 링크가 아직 없습니다. [설정] → 제휴·수익 에 넣으면 함께 붙습니다.",
    }

    os.makedirs(COPIES_DIR, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    folder = os.path.join(COPIES_DIR, f"{stamp}_{_safe_name(name)}")
    os.makedirs(folder, exist_ok=True)
    saved = {"folder": folder}
    for label, text in (("threads", threads["body"] + "\n\n[첫 댓글] " + threads["link_comment"]),
                        ("youtube", description),
                        ("kakao", kakao_text)):
        with open(os.path.join(folder, f"{label}.txt"), "w", encoding="utf-8") as f:
            f.write(text + "\n")
    with open(os.path.join(folder, "deal.json"), "w", encoding="utf-8") as f:
        json.dump({"deal": deal, "link": link, "kakao": kakao}, f, ensure_ascii=False, indent=2)

    logs.log(f"💰 핫딜 문안 3종 생성: {name[:40]} ({_safe_name(name)})")
    return {"ok": True, "deal": deal, "link": link, "threads": threads, "youtube": youtube,
            "kakao": kakao_block, "saved": saved}
