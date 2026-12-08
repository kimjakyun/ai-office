"""브랜드 커넥트 화면 살펴보기 — 내부 작업용 (셀렉터를 다시 맞출 때).

주소 하나를 열고, 적어 준 글자의 버튼을 차례로 누르면서
화면 글자·링크·누를 수 있는 요소·캡처를 그대로 돌려줍니다. **아무것도 바꾸지 않습니다.**

  주소: 비우면 https://brandconnect.naver.com/
  누를 글자: 쉼표로 구분 (예: 쇼핑 커넥트, 상품 찾기)
  기다릴 시간: 밀리초 (기본 4000)

왜 따로 있나: 배포할 때 이미 있는 플러그인 파일은 덮어쓰지 않기 때문에(사장님이 고친 것 보호),
새 점검 기능은 새 파일로 넣습니다. 실행할 때마다 modules/naver_brand_connect.py 를 새로 읽습니다.
"""
import importlib
import sys

PLUGIN = {
    "id": "affiliate_probe",
    "name": "브랜드 커넥트 화면 살펴보기",
    "description": "브랜드 커넥트 화면의 구조(글자·링크·버튼)를 읽어 옵니다. 아무것도 바꾸지 않습니다. (내부 작업용)",
    "icon": "🔬",
    "fields": [
        {"key": "url", "label": "주소 (비우면 브랜드 커넥트 홈)", "type": "text",
         "placeholder": "https://brandconnect.naver.com/"},
        {"key": "clicks", "label": "누를 글자 (쉼표로 구분)", "type": "text",
         "placeholder": "쇼핑 커넥트, 상품 찾기"},
    ],
    "action_label": "살펴보기",
}


def _fresh(name: str):
    full = f"modules.{name}"
    if full in sys.modules:
        return importlib.reload(sys.modules[full])
    return importlib.import_module(full)


def run(fields):
    bc = _fresh("naver_brand_connect")
    clicks = [c.strip() for c in (fields.get("clicks") or "").replace("|", ",").split(",") if c.strip()]
    return bc.dump(url=(fields.get("url") or "").strip(), clicks=clicks)
