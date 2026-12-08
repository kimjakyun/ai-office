"""숨고 고수 프로필 점검·수정 (플러그인 판).

대시보드 [확장] 탭에서 '숨고 프로필' 카드로 나타납니다.
- 점검 모드: 프로필 관리 화면·공개 화면을 읽고 캡처만 남깁니다(변경 없음).
- 수정 모드: 한 줄 소개·서비스 상세설명 또는 JSON 에 적은 동작을 실행하고 저장합니다.

실제 동작은 modules/soomgo.py 에 있습니다.
"""
import json

from modules import soomgo

PLUGIN = {
    "id": "soomgo_profile",
    "name": "숨고 프로필 점검·수정",
    "description": "숨고(soomgo.com) 고수 프로필을 읽어 오고, 한 줄 소개·링크·리뷰 이벤트 문구를 "
                   "고쳐 저장합니다. 점검은 아무것도 바꾸지 않습니다.",
    "icon": "🧰",
    "fields": [
        {"key": "mode", "label": "모드 (점검 / 수정)", "type": "text",
         "placeholder": "점검  또는  수정"},
        {"key": "headline", "label": "한 줄 소개 (수정할 때)", "type": "text",
         "placeholder": "예: 대전·세종 에어컨 분해세척 전문 · 자격증 2개 보유"},
        {"key": "description", "label": "서비스 상세설명 (수정할 때)", "type": "textarea",
         "placeholder": "비우면 그대로 둡니다."},
        {"key": "open_first", "label": "먼저 누를 버튼 (선택)", "type": "text",
         "placeholder": "예: 내 소개 편집 / css:div[data-key='review']"},
        {"key": "json", "label": "고급 JSON (선택)", "type": "textarea",
         "placeholder": "{\"clicks\": [\"내 소개 편집\"], \"actions\": [{\"fill\": \"css:input[name='nickName']\", \"value\": \"...\"}], \"verify_text\": [\"...\"]}"},
    ],
    "action_label": "실행",
}


def _opts(fields):
    raw = (fields.get("json") or "").strip()
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except Exception as e:
        raise ValueError(f"고급 JSON 을 읽지 못했습니다: {e}")


def run(fields):
    opts = _opts(fields)
    mode = (fields.get("mode") or opts.get("mode") or "점검").strip()
    open_first = (fields.get("open_first") or "").strip()
    headline = (fields.get("headline") or "").strip()
    description = (fields.get("description") or "").strip()

    if mode.startswith("점검"):
        clicks = list(opts.get("clicks") or [])
        if open_first:
            clicks.insert(0, open_first)
        return soomgo.inspect_and_remember(clicks=clicks, include_public=opts.get("include_public", True))

    payload = {
        "actions": opts.get("actions") or [],
        "headline": headline,
        "description": description,
        "save": opts.get("save"),
        "verify_text": opts.get("verify_text") or [],
    }
    if open_first:
        payload["actions"] = [{"click": open_first}] + payload["actions"]
    return soomgo.update_and_remember(payload)


def state():
    return soomgo.status()
