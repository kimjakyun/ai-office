"""숨고 고수 프로필 점검·수정 (플러그인 판).

대시보드 [확장] 탭에서 '숨고 프로필' 카드로 나타납니다.
- 점검 모드: 프로필 관리 화면·공개 화면을 읽고 캡처만 남깁니다(변경 없음).
- 수정 모드: 한줄소개·서비스 상세설명을 바꾸고 저장한 뒤 공개 화면에서 확인합니다.

실제 동작은 modules/soomgo.py 에 있습니다.
"""
from modules import soomgo

PLUGIN = {
    "id": "soomgo_profile",
    "name": "숨고 프로필 점검·수정",
    "description": "숨고(soomgo.com) 고수 프로필을 읽어 오고, 한줄소개·상세설명을 고쳐 저장합니다. "
                   "점검은 아무것도 바꾸지 않습니다.",
    "icon": "🧰",
    "fields": [
        {"key": "mode", "label": "모드 (점검 / 수정)", "type": "text",
         "placeholder": "점검  또는  수정"},
        {"key": "headline", "label": "한줄소개 (수정할 때)", "type": "text",
         "placeholder": "예: 에어컨 분해세척 전문 · 자격증 2개 보유"},
        {"key": "description", "label": "서비스 상세설명 (수정할 때)", "type": "textarea",
         "placeholder": "비우면 그대로 둡니다."},
        {"key": "open_first", "label": "먼저 누를 버튼 (선택)", "type": "text",
         "placeholder": "예: 한줄소개 수정 — 편집칸이 따로 열리는 화면일 때"},
    ],
    "action_label": "실행",
}


def run(fields):
    mode = (fields.get("mode") or "점검").strip()
    headline = (fields.get("headline") or "").strip()
    description = (fields.get("description") or "").strip()
    open_first = (fields.get("open_first") or "").strip()

    if mode.startswith("점검") or (not headline and not description):
        return soomgo.inspect_and_remember(click_text=open_first)

    return soomgo.update_and_remember({
        "headline": headline,
        "description": description,
        "open_first": open_first,
    })


def state():
    return soomgo.status()
