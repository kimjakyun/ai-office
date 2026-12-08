"""제휴 링크 작업 실행기 (브랜드 커넥트 · 인포크링크) — 내부 작업용.

왜 이 카드가 있나
  새로 배포한 modules/naver_brand_connect.py · modules/inpock.py 를 **프로그램을 다시 켜지 않고**
  바로 쓰기 위해서입니다. 실행할 때마다 그 파일을 디스크에서 새로 읽습니다.
  (파일이 새로 생긴 것이면 import, 이미 읽힌 것이면 reload)

쓰는 법 — 아래 JSON 한 칸에 할 일을 적고 [실행]:

  {"module": "naver",  "op": "status"}
  {"module": "naver",  "op": "inspect"}
  {"module": "naver",  "op": "dump", "url": "https://brandconnect.naver.com/", "clicks": ["쇼핑 커넥트", "상품 찾기"]}
  {"module": "naver",  "op": "search", "keyword": "루메나 벽걸이 온풍기", "limit": 10}
  {"module": "naver",  "op": "issue",  "keyword": "김서림방지 코팅제", "index": 0, "dry_run": true}
  {"module": "naver",  "op": "links"}
  {"module": "inpock", "op": "status"}
  {"module": "inpock", "op": "login",  "wait_min": 0}
  {"module": "inpock", "op": "blocks"}
  {"module": "inpock", "op": "add",    "title": "109 쿠팡 겨울 장갑", "url": "https://...", "image_path": "", "dry_run": true}
  {"module": "inpock", "op": "update", "number": "104", "url": "https://naver.me/...", "dry_run": true}
  {"module": "inpock", "op": "replace", "pairs": [{"number": "104", "url": "https://naver.me/..."}], "dry_run": true}

  dry_run 은 기본이 true 입니다. 실제로 저장·발급하려면 false 로 적어야 합니다.
"""
import importlib
import json
import sys

PLUGIN = {
    "id": "affiliate_exec",
    "name": "제휴 링크 작업(실행)",
    "description": "브랜드 커넥트(네이버) 상품 검색·링크 발급과 인포크링크 블록 추가·수정을 JSON 한 칸으로 실행합니다. "
                   "(내부 작업용 · 기본은 미리보기)",
    "icon": "🔗",
    "fields": [
        {"key": "json", "label": "작업 JSON", "type": "textarea",
         "placeholder": "{\"module\": \"naver\", \"op\": \"search\", \"keyword\": \"무선 가습기\"}"},
    ],
    "action_label": "실행",
}


def _fresh(name: str):
    """modules/<name>.py 를 디스크에서 새로 읽습니다(재시작 없이 방금 배포한 코드 사용)."""
    full = f"modules.{name}"
    if full in sys.modules:
        return importlib.reload(sys.modules[full])
    return importlib.import_module(full)


def run(fields):
    raw = (fields.get("json") or "").strip()
    if not raw:
        raise ValueError("작업 JSON 을 적어 주세요.")
    opts = json.loads(raw)
    module = (opts.get("module") or "naver").strip().lower()
    op = (opts.get("op") or "status").strip().lower()

    if module in ("naver", "bc", "brandconnect"):
        bc = _fresh("naver_brand_connect")
        if op == "status":
            return bc.status()
        if op == "dump":
            return bc.dump(url=opts.get("url") or "", clicks=opts.get("clicks") or [],
                           wait_ms=int(opts.get("wait_ms") or 4000))
        if op == "inspect":
            return bc.inspect(headless=bool(opts.get("headless", False)))
        if op == "search":
            return bc.search(opts.get("keyword") or "", limit=int(opts.get("limit") or 10))
        if op == "issue":
            return bc.issue_link(keyword=opts.get("keyword") or "", product_id=opts.get("product_id") or "",
                                 index=int(opts.get("index") or 0), dry_run=bool(opts.get("dry_run", True)))
        if op == "links":
            return bc.links(limit=int(opts.get("limit") or 20))
        raise ValueError(f"브랜드 커넥트 작업 이름을 모르겠습니다: {op}")

    if module in ("inpock", "ip"):
        ip = _fresh("inpock")
        if op == "status":
            return ip.status()
        if op == "login":
            return ip.login(wait_min=int(opts.get("wait_min") or 0))
        if op == "blocks":
            return ip.blocks(opts.get("handle") or "")
        if op == "find":
            return {"block": ip.find_block(number=str(opts.get("number") or ""),
                                           link_id=str(opts.get("link_id") or ""),
                                           title=opts.get("title") or "")}
        if op == "add":
            return ip.add(opts.get("title") or "", opts.get("url") or "",
                          image_path=opts.get("image_path") or "", style=opts.get("style") or "",
                          dry_run=bool(opts.get("dry_run", True)),
                          wait_min=int(opts.get("wait_min") or 0))
        if op == "update":
            return ip.update(number=str(opts.get("number") or ""), link_id=str(opts.get("link_id") or ""),
                             url=opts.get("url") or "", title=opts.get("title") or "",
                             image_path=opts.get("image_path") or "",
                             dry_run=bool(opts.get("dry_run", True)),
                             wait_min=int(opts.get("wait_min") or 0))
        if op == "replace":
            return ip.replace_links(opts.get("pairs") or [], dry_run=bool(opts.get("dry_run", True)))
        raise ValueError(f"인포크 작업 이름을 모르겠습니다: {op}")

    raise ValueError(f"모듈 이름을 모르겠습니다: {module}")


def state():
    return {"안내": "내부 작업용 카드입니다. 화면 탭 [🔗 제휴 링크] 를 쓰시면 됩니다."}
