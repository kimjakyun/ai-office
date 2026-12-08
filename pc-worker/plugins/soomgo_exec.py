"""숨고 화면 작업 실행기 (JSON 한 칸, 모듈 새로고침 포함).

- 실행할 때마다 modules/soomgo.py 를 디스크에서 다시 읽습니다.
  → 프로그램을 재시작하지 않아도 방금 배포한 숨고 코드가 바로 반영됩니다.
- 점검·수정 동작을 JSON 으로 적어 그대로 실행합니다.

예)
  {"mode": "점검", "clicks": ["내 소개 편집"]}
  {"mode": "점검", "clicks": ["css:div[data-key='services'] .my-profile-info"]}
  {"mode": "수정", "actions": [{"click": "css:div[data-key='review'] .edit-button"},
                               {"fill": "css:.profile-review-event textarea", "value": "..."}],
   "verify_text": ["피톤치드 연무"]}
"""
import importlib
import json

from modules import soomgo as _soomgo

PLUGIN = {
    "id": "soomgo_exec",
    "name": "숨고 화면 작업(실행)",
    "description": "숨고 프로필 화면에서 누르기·입력·저장을 JSON 으로 적어 실행합니다. "
                   "점검이면 아무것도 바꾸지 않습니다.",
    "icon": "🧭",
    "fields": [
        {"key": "json", "label": "작업 JSON", "type": "textarea",
         "placeholder": "{\"mode\": \"점검\", \"clicks\": [\"내 소개 편집\"]}"},
    ],
    "action_label": "실행",
}


def run(fields):
    soomgo = importlib.reload(_soomgo)          # 방금 배포한 코드를 그대로 씁니다
    raw = (fields.get("json") or "").strip()
    if not raw:
        raise ValueError("작업 JSON 을 적어 주세요.")
    opts = json.loads(raw)
    mode = (opts.get("mode") or "점검").strip()
    if mode.startswith("점검"):
        return soomgo.inspect_and_remember(clicks=opts.get("clicks") or [],
                                           include_public=opts.get("include_public", True))
    return soomgo.update_and_remember({
        "actions": opts.get("actions") or [],
        "headline": opts.get("headline") or "",
        "description": opts.get("description") or "",
        "save": opts.get("save"),
        "verify_text": opts.get("verify_text") or [],
        "headless": bool(opts.get("headless", False)),
    })


def state():
    return _soomgo.status()
