"""수익 상품 찾기 — 브랜드 커넥트에서 '진짜 수수료가 붙는' 상품만 골라 표로 만들고 링크까지 발급합니다.

왜 만들었나
  12-11(113번)·12-12(114번)에 "영상은 다 만들었는데 브랜드 커넥트 수수료가 0원"이 연속으로 났습니다.
  원인은 상품을 고를 때 수수료율·리뷰·가격을 보지 않고 이름만 보고 골랐기 때문입니다.
  이 도구는 검색 결과 원본(응답 JSON)에서 수수료율·리뷰 수·할인가를 읽어
  조건에 맞는 상품만 남기고, 남은 상품의 예상 수익(할인가×수수료율)까지 계산해 표로 보여 줍니다.

쓰는 법
  - 폰·PC 어디서든 이 플러그인을 실행하면 됩니다(노트북에 로그인해 둔 브라우저 프로필 사용).
  - [링크 발급]을 고르면 통과한 상품 상위 N개의 제휴 링크를 실제로 발급합니다(쓰기).
    기본값은 '미리보기'라서 아무것도 누르지 않습니다.

결과는 output/connect/ 에 JSON·CSV 로 남습니다(폰에서 내려받을 수 있음).
"""
import csv
import json
import os
import re
from datetime import datetime

PLUGIN = {
    "id": "connect_profit",
    "name": "💰 수익 상품 찾기(커넥트)",
    "description": "브랜드 커넥트에서 수수료율·리뷰·가격 조건에 맞는 상품만 추리고, 예상 수익 표와 제휴 링크를 만듭니다.",
    "tab": None,
    "fields": [
        {"key": "keyword", "label": "상품 검색어", "type": "text", "placeholder": "무선 가습기"},
        {"key": "max_price", "label": "최대 가격(원)", "type": "text", "placeholder": "10000"},
        {"key": "min_rate", "label": "최소 수수료율(%)", "type": "text", "placeholder": "5"},
        {"key": "min_reviews", "label": "최소 리뷰 수", "type": "text", "placeholder": "100"},
        {"key": "limit", "label": "표에 보일 개수", "type": "text", "placeholder": "20"},
        {"key": "issue", "label": "링크 발급(미리보기/발급)", "type": "text", "placeholder": "미리보기"},
        {"key": "issue_count", "label": "발급할 상품 수", "type": "text", "placeholder": "3"},
    ],
    "action_label": "조건에 맞는 상품 찾기",
}

OUT_DIR = None


def _num(text, default=None):
    """'1만', '9,900원', '10,000' 같은 글자를 숫자로."""
    raw = str(text if text is not None else "").strip().replace(",", "").replace(" ", "")
    if not raw:
        return default
    m = re.search(r"(\d+(?:\.\d+)?)\s*만", raw)
    if m:
        return float(m.group(1)) * 10000
    m = re.search(r"(\d+(?:\.\d+)?)", raw)
    if not m:
        return default
    value = float(m.group(1))
    return int(value) if value == int(value) else value


def _out_dir():
    global OUT_DIR
    if OUT_DIR:
        return OUT_DIR
    from modules import paths
    OUT_DIR = os.path.join(paths.OUTPUT_DIR, "connect")
    os.makedirs(OUT_DIR, exist_ok=True)
    return OUT_DIR


def _stamp():
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def _walk_products(payloads):
    """응답 JSON 여러 개에서 상품 원본(dict)을 모읍니다. 커넥트는 상품 id 칸 이름이 'id' 입니다."""
    rows, seen = [], set()

    def walk(node, depth=0):
        if depth > 12:
            return
        if isinstance(node, list):
            for v in node:
                walk(v, depth + 1)
        elif isinstance(node, dict):
            pid = str(node.get("productId") or node.get("id") or "")
            name = str(node.get("productName") or node.get("productTitle") or "")
            if pid and name and ("commissionRate" in node or "salePrice" in node):
                if pid not in seen:
                    seen.add(pid)
                    rows.append(node)
                return
            for v in node.values():
                walk(v, depth + 1)

    for _url, payload in payloads:
        walk(payload)
    return rows


def _row_of(raw):
    """원본 한 건 → 표 한 줄(가격·수수료·리뷰·예상 수익)."""
    price = _num(raw.get("discountedSalePrice"), None)
    list_price = _num(raw.get("salePrice"), None)
    if price in (None, 0):
        price = list_price
    rate = _num(raw.get("commissionRate"), 0) or 0
    extra = _num(raw.get("promotionCommissionRate"), 0) or 0
    info = raw.get("reviewInfo") if isinstance(raw.get("reviewInfo"), dict) else {}
    reviews = _num(info.get("totalReviewCount"), None)
    rating = _num(info.get("averageReviewScore"), None)
    profit = int((price or 0) * (rate + extra) / 100) if price else None
    return {
        "id": str(raw.get("id") or raw.get("productId") or ""),
        "name": str(raw.get("productName") or "").strip()[:110],
        "store": str(raw.get("storeName") or "").strip()[:40],
        "price": int(price) if price else None,
        "list_price": int(list_price) if list_price else None,
        "discount_rate": _num(raw.get("discountedRate"), None),
        "commission_rate": rate,
        "extra_rate": extra,
        "reviews": int(reviews) if reviews is not None else None,
        "rating": rating,
        "profit": profit,
        "link": str(raw.get("shortenUrl") or "").strip(),
        "product_url": str(raw.get("productUrl") or "").strip(),
        "image": str(raw.get("representativeProductImageUrl") or "").strip(),
        "status": str(raw.get("productStatus") or ""),
        "enabled": bool(raw.get("enabled", True)),
    }


def _search_rows(keyword, want=60):
    """브랜드 커넥트에서 검색해 원본 상품 목록을 받습니다(읽기만)."""
    from modules import browser, naver_brand_connect as bc
    out = {"rows": [], "source": "", "message": "", "screenshot": "", "responses": []}
    with browser.session("수익 상품 찾기", headless=False, timeout=120) as ctx:
        page = browser.first_page(ctx)
        entered = bc._enter_products(page)
        if not entered.get("ok"):
            out["message"] = entered.get("message") or "브랜드 커넥트 화면으로 들어가지 못했습니다."
            out["screenshot"] = entered.get("screenshot", "")
            return out
        box, _sel = bc._find_search_input(page)
        if box is None:
            out["message"] = "'상품명 검색' 입력칸을 찾지 못했습니다(화면이 바뀌었을 수 있습니다)."
            out["screenshot"] = browser.shot(page, "connect_profit_no_box")
            return out
        cap = bc._Capture(page)
        try:
            page.wait_for_timeout(1500)
            if not bc._type_search(page, box, keyword):
                out["message"] = "검색칸에 검색어를 넣지 못했습니다."
                return out
            page.wait_for_timeout(5000)
            payloads = cap.payloads()
            out["responses"] = [u for u, _ in payloads][:12]
            raws = _walk_products(payloads)
            out["source"] = "응답 JSON"
            if not raws:
                # 응답을 못 잡으면 화면 카드 글자로 대신합니다(리뷰·이미지는 비게 됨).
                items = bc._products_from_dom(page, limit=max(20, want))
                out["rows"] = [dict(x, store="", reviews=None, rating=None, discount_rate=x.get("discount_rate"))
                               for x in items]
                out["source"] = "화면 카드"
                return out
            out["rows"] = [_row_of(x) for x in raws]
            return out
        finally:
            cap.close()


def _filter(rows, max_price, min_price, min_rate, min_reviews, sort):
    picked = []
    for r in rows:
        if not r.get("enabled", True):
            continue
        if r.get("status") and r["status"] != "SALE":
            continue
        price = r.get("price")
        rate = (r.get("commission_rate") or 0) + (r.get("extra_rate") or 0)
        reviews = r.get("reviews")
        if max_price is not None and (price is None or price > max_price):
            continue
        if min_price is not None and (price is None or price < min_price):
            continue
        if min_rate is not None and rate < min_rate:
            continue
        if min_reviews and (reviews is None or reviews < min_reviews):
            continue
        if not price or rate <= 0:
            continue          # 수수료 0원 상품은 아예 남기지 않습니다(113·114번 원인)
        picked.append(r)
    if sort == "rate":
        picked.sort(key=lambda r: (r.get("commission_rate") or 0), reverse=True)
    elif sort == "price":
        picked.sort(key=lambda r: (r.get("price") or 0))
    else:
        picked.sort(key=lambda r: (r.get("profit") or 0), reverse=True)
    for i, r in enumerate(picked, 1):
        r["rank"] = i
    return picked


def _save_report(keyword, picked, scanned, filters):
    stamp = _stamp()
    base = os.path.join(_out_dir(), f"{stamp}_{re.sub(r'[^0-9A-Za-z가-힣]+', '_', keyword)[:20]}")
    data = {"keyword": keyword, "at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "scanned": scanned, "count": len(picked), "filters": filters, "rows": picked}
    with open(base + ".json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    try:
        with open(base + ".csv", "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["순위", "상품명", "스토어", "할인가", "정가", "수수료%", "리뷰", "평점", "예상수익"])
            for r in picked:
                w.writerow([r.get("rank"), r.get("name"), r.get("store"), r.get("price"),
                            r.get("list_price"), r.get("commission_rate"), r.get("reviews"),
                            r.get("rating"), r.get("profit")])
    except Exception:
        pass
    return base + ".json", base + ".csv"


def _issue(urls_rows, count):
    """통과한 상품 상위 N개의 제휴 링크를 실제로 발급합니다(상품마다 브라우저를 새로 엽니다)."""
    from modules import naver_brand_connect as bc
    done = []
    for row in urls_rows[:max(1, count)]:
        if row.get("link"):
            done.append({"id": row["id"], "name": row["name"], "link": row["link"], "already": True})
            continue
        try:
            res = bc.issue_link(product_id=row["id"], dry_run=False, headless=False)
        except Exception as e:
            done.append({"id": row["id"], "name": row["name"], "link": "",
                         "error": str(e)[:160]})
            continue
        link = (res or {}).get("link") or ""
        if not link and (res or {}).get("links"):
            link = res["links"][0]
        done.append({"id": row["id"], "name": row["name"], "link": link,
                     "ok": bool(link), "message": "" if link else (res or {}).get("message", "")[:160]})
        row["link"] = link or row.get("link", "")
    return done


def run(fields):
    fields = fields or {}
    keyword = str(fields.get("keyword") or "").strip()
    if not keyword:
        raise ValueError("검색어를 넣어 주세요(예: 무선 가습기).")
    max_price = _num(fields.get("max_price"), None)
    min_price = _num(fields.get("min_price"), None)
    min_rate = _num(fields.get("min_rate"), None)
    min_reviews = _num(fields.get("min_reviews"), 0) or 0
    limit = int(_num(fields.get("limit"), 20) or 20)
    sort = str(fields.get("sort") or "profit").strip().lower()
    issue_raw = str(fields.get("issue") or "").strip().lower()
    do_issue = issue_raw in ("발급", "발급하기", "issue", "yes", "y", "1", "true")
    issue_count = int(_num(fields.get("issue_count"), 3) or 3)

    found = _search_rows(keyword)
    rows = found.get("rows") or []
    if not rows:
        return {"ok": False, "keyword": keyword, "count": 0,
                "message": found.get("message") or "검색 결과를 읽지 못했습니다.",
                "screenshot": found.get("screenshot", ""), "scanned": 0, "rows": []}

    filters = {"max_price": max_price, "min_price": min_price, "min_rate": min_rate,
               "min_reviews": min_reviews, "sort": sort}
    picked = _filter(rows, max_price, min_price, min_rate, min_reviews, sort)
    scanned = len(rows)
    shown = picked[:max(1, min(40, limit))]
    issued = _issue(shown, issue_count) if do_issue and shown else []
    json_path, csv_path = _save_report(keyword, picked, scanned, filters)

    top = shown[0] if shown else {}
    summary = (f"{scanned}개 중 {len(picked)}개 통과" if picked
               else f"{scanned}개 중 조건에 맞는 상품이 없습니다(가격·수수료 조건을 풀어 보세요)")
    if top:
        summary += f" · 1위 {top.get('name', '')[:30]} / 수수료 {top.get('commission_rate')}% / 예상 {top.get('profit'):,}원"
    missing_reviews = sum(1 for r in rows if r.get("reviews") is None)
    note = ""
    if missing_reviews:
        note = f"리뷰 수를 읽지 못한 상품 {missing_reviews}개는 리뷰 조건에서 뺐습니다."
    return {
        "ok": True,
        "keyword": keyword,
        "scanned": scanned,
        "count": len(picked),
        "shown": len(shown),
        "filters": filters,
        "source": found.get("source", ""),
        "rows": shown,
        "summary": summary,
        "message": summary if not note else summary + " · " + note,
        "note": note,
        "issued": issued,
        "json_path": json_path,
        "csv_path": csv_path,
        "issued_note": ("링크 발급은 상품마다 창을 열어 확인합니다(1개당 10~20초)."
                        if do_issue else "미리보기로만 계산했습니다(아무것도 누르지 않음)."),
    }


def state():
    try:
        files = sorted(os.listdir(_out_dir()), reverse=True)[:5]
    except Exception:
        files = []
    return {"안내": "조건에 맞는 상품만 남기고 예상 수익을 계산합니다.",
            "최근_결과": files[:3]}
