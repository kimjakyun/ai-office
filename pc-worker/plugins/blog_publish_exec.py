"""📤 블로그 발행(실행) — modules/blog_publish.py 를 실행할 때마다 새로 읽어 실행합니다.

프로그램을 다시 켜지 않아도, modules/blog_publish.py 만 새로 배포하면 고친 코드가 바로 쓰입니다.
(플러그인 파일 자체는 업데이트 때 덮어쓰지 않으므로, 실제 동작은 modules 쪽에 둡니다.)

쓰는 법 — 아래 JSON 한 칸에 할 일을 적고 [실행]:
  {"action": "probe",       "title": "제목"}
  {"action": "list",        "title": "제목"}
  {"action": "open_draft",  "title": "제목"}
  {"action": "publish_dry", "title": "제목", "tags": ["태그1", "태그2"]}
  {"action": "publish",     "title": "제목", "tags": ["태그1", "태그2"]}
"""
import importlib
import json

PLUGIN = {
    "id": "blog_publish_exec",
    "name": "📤 블로그 발행(실행)",
    "description": "임시저장 글을 열어 발행 설정 창에서 태그를 넣고 실제로 발행합니다.",
    "fields": [
        {"key": "json", "label": "작업 JSON", "type": "textarea",
         "placeholder": "{\"action\": \"probe\", \"title\": \"제목\", \"tags\": [\"태그1\"]}"},
    ],
    "action_label": "실행",
}


def _module():
    mod = importlib.import_module("modules.blog_publish")
    return importlib.reload(mod)


def run(fields):
    raw = ((fields or {}).get("json") or "").strip()
    req = json.loads(raw) if raw else {"action": "probe"}
    if not isinstance(req, dict):
        raise ValueError("JSON 은 { } 모양이어야 합니다.")
    mod = _module()
    return mod.run_action(**req)


def state():
    try:
        mod = importlib.import_module("modules.blog_publish")
        return {"안내": (mod.__doc__ or "").strip().split("\n")[0]}
    except Exception as e:
        return {"오류": str(e)}
