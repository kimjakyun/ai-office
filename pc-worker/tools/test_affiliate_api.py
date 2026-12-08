"""제휴 링크 API 라우트·설정 가림 테스트 (브라우저·네트워크 없이).

실행: python tools/test_affiliate_api.py
"""
import os
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)

import server
from modules import config, inpock

ok = 0


def check(name, cond, detail=""):
    global ok
    if not cond:
        raise AssertionError(f"{name} 실패 {detail}")
    ok += 1
    print("✔", name)


paths = {getattr(r, "path", "") for r in server.app.routes}
for route in ("/api/affiliate/naver/status", "/api/affiliate/naver/search", "/api/affiliate/naver/link",
              "/api/affiliate/naver/links", "/api/inpock/blocks", "/api/inpock/status",
              "/api/inpock/login", "/api/inpock/add", "/api/inpock/update"):
    check(f"라우트 등록 {route}", route in paths)

# 상태 응답에 제휴 항목이 들어가는지 (job 없이 구조만)
from fastapi.testclient import TestClient
client = TestClient(server.app, base_url="http://127.0.0.1:8787")

# 공개 목록: 네트워크 대신 고정 응답
inpock.requests.get = lambda *a, **k: type("R", (), {
    "raise_for_status": lambda self: None,
    "json": lambda self: {"user": {"username": "free816623", "design": {"title": "유자몽만물"}},
                          "blocks": [{"id": 1, "block_type": "link", "title": "104 쿠팡 루메나",
                                      "url": "https://link.coupang.com/a/x", "image": "images/a.webp"}]},
})()
res = client.get("/api/inpock/blocks")
check("블록 API 200", res.status_code == 200, res.status_code)
data = res.json()
check("블록 API 내용", data["ok"] and data["count"] == 1 and data["blocks"][0]["number"] == "104", data)

res = client.post("/api/inpock/add", json={"title": "109 테스트", "url": "javascript:bad"})
check("잘못된 주소 400", res.status_code == 400, res.status_code)

res = client.post("/api/affiliate/naver/search", json={"keyword": "  "})
check("빈 키워드 400", res.status_code == 400, res.status_code)

# 설정: 인포크 비밀번호는 화면으로 그대로 나가지 않습니다
view = config.public_view({"inpock": {"handle": "free816623", "username": "free816623",
                                      "password": "super-secret-pw"}, "llm": {"api_key": ""}})
check("비밀번호 가림", "super-secret-pw" not in str(view), view.get("inpock"))
check("비밀번호 있음 표시", view["inpock"]["has_password"] is True)
check("가린 값", "•" in view["inpock"]["password"])
check("기본 인포크 핸들", config.DEFAULTS["inpock"]["handle"] == "free816623")
check("브랜드 커넥트 스페이스 기본값",
      config.DEFAULTS["naver"]["brandconnect_space"] == "1020977189976384")

print(f"\n{ok}개 통과")
