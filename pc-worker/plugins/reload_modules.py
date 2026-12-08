"""업데이트로 바뀐 모듈을 앱을 끄지 않고 다시 읽습니다(원격 수리용).

- `업데이트하기` 로 파일만 바뀐 뒤, 앱을 다시 켜지 않고 새 코드를 쓰고 싶을 때 실행합니다.
- 브라우저 작업 모듈처럼 전역 상태가 없는 모듈만 다시 읽습니다(서버·스케줄러는 건드리지 않음).
"""
import importlib

PLUGIN = {
    "id": "reload_modules",
    "name": "🔄 코드 새로고침",
    "description": "업데이트로 바뀐 모듈(naver_blog·naver_place 등)을 앱을 끄지 않고 다시 읽습니다.",
    "fields": [
        {"key": "names", "label": "모듈 이름(쉼표 구분)", "type": "text",
         "placeholder": "naver_blog,naver_place"},
    ],
    "action_label": "새로고침",
}

# 다시 읽어도 안전한 모듈만 허용합니다(전역 상태·스레드 락을 들고 있는 모듈 제외).
SAFE = {"naver_blog", "naver_place"}


def run(fields):
    raw = (fields or {}).get("names") or "naver_blog,naver_place"
    names = [n.strip() for n in str(raw).replace(" ", ",").split(",") if n.strip()]
    results = []
    ok = True
    for name in names:
        if name not in SAFE:
            results.append(f"{name}: 허용되지 않은 모듈입니다")
            ok = False
            continue
        try:
            mod = importlib.import_module(f"modules.{name}")
            importlib.reload(mod)
            results.append(f"{name}: 다시 읽음")
        except Exception as e:
            results.append(f"{name}: 실패 — {e}")
            ok = False
    return {"ok": ok, "results": results}
