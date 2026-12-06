"""예제 플러그인 — 빠른 메모.

이 파일 하나가 '플러그인 만드는 법'의 예시입니다.
- 대시보드 [확장·업데이트] 탭에 '빠른 메모' 카드로 자동으로 나타납니다.
- 적은 메모는 data/memos.json 에 쌓입니다(업데이트해도 보존되는 폴더).
- 다른 기능을 만들고 싶으면 이 파일을 복사해 이름만 바꿔 plugins/ 에 넣으면 됩니다.
"""
import json
import os
from datetime import datetime

from modules import paths  # 플러그인에서도 프로그램 모듈을 그대로 쓸 수 있습니다

MEMO_PATH = os.path.join(paths.DATA_DIR, "memos.json")

PLUGIN = {
    "id": "sample_memo",
    "name": "빠른 메모",
    "description": "회의·작업 중 떠오른 아이디어를 적어 두면 data/memos.json 에 쌓입니다. 플러그인 예제이기도 합니다.",
    "fields": [
        {"key": "text", "label": "메모", "type": "textarea",
         "placeholder": "예: 마음뭉클 12화 오프닝에 이 문장 써보기"},
        {"key": "tag", "label": "분류 (선택)", "type": "text", "placeholder": "아이디어 / 할 일 / 링크"},
    ],
    "action_label": "메모 저장",
}


def _load() -> list[dict]:
    try:
        with open(MEMO_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def run(fields):
    text = (fields.get("text") or "").strip()
    if not text:
        raise ValueError("메모 내용이 비었습니다.")
    tag = (fields.get("tag") or "").strip()
    rows = _load()
    rows.append({"at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "tag": tag, "text": text[:2000]})
    os.makedirs(os.path.dirname(MEMO_PATH), exist_ok=True)
    with open(MEMO_PATH, "w", encoding="utf-8") as f:
        json.dump(rows[-500:], f, ensure_ascii=False, indent=2)
    return {"ok": True, "저장됨": True, "전체 메모": len(rows), "최근": rows[-3:][::-1]}


def state():
    rows = _load()
    return {"count": len(rows), "recent": rows[-5:][::-1]}
