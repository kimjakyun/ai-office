"""🎬 틱톡 웹 업로드(실행) — modules/tiktok_web.py 를 실행할 때마다 새로 읽어 실행합니다.

쓰는 법 — 아래 JSON 한 칸에 할 일을 적고 [실행]:
  {"action": "probe"}
  {"action": "fill",   "video_path": "C:\\...\\영상.mp4", "caption": "문구"}
  {"action": "upload", "video_path": "C:\\...\\영상.mp4", "caption": "문구"}
"""
import importlib
import json

PLUGIN = {
    "id": "tiktok_exec",
    "name": "🎬 틱톡 웹 업로드(실행)",
    "description": "노트북에 로그인된 틱톡 웹 세션으로 영상을 올리거나 화면 상태를 점검합니다.",
    "fields": [
        {"key": "json", "label": "작업 JSON", "type": "textarea",
         "placeholder": "{\"action\": \"probe\"}"},
    ],
    "action_label": "실행",
}


def run(fields):
    raw = ((fields or {}).get("json") or "").strip()
    req = json.loads(raw) if raw else {"action": "probe"}
    if not isinstance(req, dict):
        raise ValueError("JSON 은 { } 모양이어야 합니다.")
    mod = importlib.reload(importlib.import_module("modules.tiktok_web"))
    return mod.run_action(**req)


def state():
    try:
        mod = importlib.import_module("modules.tiktok_web")
        return {"안내": (mod.__doc__ or "").strip().split("\n")[0]}
    except Exception as e:
        return {"오류": str(e)}
