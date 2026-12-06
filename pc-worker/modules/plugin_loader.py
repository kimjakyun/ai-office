"""plugins/ 폴더의 .py 파일을 자동으로 인식해 대시보드 '확장 기능'에 붙입니다.

플러그인 규칙 (이 세 개만 알면 됩니다)
--------------------------------------------------
1) 파일 맨 위에 PLUGIN 이라는 딕셔너리를 둡니다.

    PLUGIN = {
        "id": "my_tool",              # 영문·숫자·밑줄 (비우면 파일 이름)
        "name": "내 도구",            # 화면에 보일 이름
        "description": "무엇을 하는지 한 줄",
        "tab": None,                   # 문자열이면 그 이름으로 탭도 하나 생깁니다 (선택)
        "fields": [                    # 입력칸 (없어도 됨)
            {"key": "text", "label": "내용", "type": "textarea", "placeholder": "..."},
        ],
        "action_label": "실행",        # 버튼 글자 (선택)
    }

2) run(fields) 함수를 만듭니다. fields 는 {입력칸 key: 값} 이고, 돌려준 dict 가 화면에 보입니다.
   오래 걸리는 일이면 그냥 오래 걸려도 됩니다(서버가 작업으로 돌립니다).

3) (선택) state() 함수가 있으면 화면 아래에 지금 상태가 함께 보입니다.

주의: 플러그인은 서버 라우트를 새로 만들지 않습니다. 모든 실행은 /api/plugins/{id}/run 하나로 갑니다.
      그래서 파일을 고치고 [플러그인 다시 읽기]만 눌러도 바로 반영됩니다.
      잘못 만든 파일이 있어도 프로그램은 꺼지지 않고, 그 파일만 '불러오기 실패'로 표시합니다.
"""
import importlib.util
import os
import re
import sys
from datetime import datetime

from . import logs, paths

PLUGINS: dict[str, dict] = {}
ERRORS: list[dict] = []
_LOADED = False


def _plugin_files() -> list[str]:
    if not os.path.isdir(paths.PLUGIN_DIR):
        try:
            os.makedirs(paths.PLUGIN_DIR, exist_ok=True)
        except Exception:
            return []
    out = []
    for name in sorted(os.listdir(paths.PLUGIN_DIR)):
        if name.endswith(".py") and not name.startswith("_"):
            out.append(os.path.join(paths.PLUGIN_DIR, name))
    return out


def _meta_of(mod, stem: str) -> dict:
    raw = getattr(mod, "PLUGIN", None)
    if not isinstance(raw, dict):
        raise ValueError("PLUGIN 딕셔너리가 없습니다.")
    pid = re.sub(r"[^0-9A-Za-z_\-]", "_", str(raw.get("id") or stem))
    if not pid:
        raise ValueError("id 가 비었습니다.")
    if not callable(getattr(mod, "run", None)):
        raise ValueError("run(fields) 함수가 없습니다.")
    fields = []
    for f in raw.get("fields") or []:
        if not isinstance(f, dict) or not f.get("key"):
            continue
        fields.append({
            "key": str(f["key"]),
            "label": str(f.get("label") or f["key"]),
            "type": "textarea" if f.get("type") == "textarea" else "text",
            "placeholder": str(f.get("placeholder") or ""),
        })
    tab = raw.get("tab")
    return {
        "id": pid,
        "name": str(raw.get("name") or pid),
        "description": str(raw.get("description") or ""),
        "version": str(raw.get("version") or "1.0"),
        "icon": str(raw.get("icon") or "🧩"),
        "tab": str(tab) if tab else "",
        "fields": fields,
        "action_label": str(raw.get("action_label") or "실행"),
        "file": os.path.basename(getattr(mod, "__file__", "")),
        "loaded_at": datetime.now().strftime("%m-%d %H:%M"),
    }


def load() -> dict:
    """plugins/*.py 를 (다시) 읽습니다. 잘못된 파일은 ERRORS 에만 남깁니다."""
    global _LOADED
    PLUGINS.clear()
    ERRORS.clear()
    for path in _plugin_files():
        stem = os.path.splitext(os.path.basename(path))[0]
        module_name = f"pcworker_plugin_{stem}"
        try:
            spec = importlib.util.spec_from_file_location(module_name, path)
            if spec is None or spec.loader is None:
                raise ValueError("파일을 읽을 수 없습니다.")
            mod = importlib.util.module_from_spec(spec)
            sys.modules[module_name] = mod
            spec.loader.exec_module(mod)
            meta = _meta_of(mod, stem)
            if meta["id"] in PLUGINS:
                raise ValueError(f"id 가 겹칩니다: {meta['id']}")
            PLUGINS[meta["id"]] = {"meta": meta, "module": mod}
        except Exception as e:
            ERRORS.append({"file": os.path.basename(path), "error": str(e)})
            logs.log(f"플러그인 불러오기 실패({os.path.basename(path)}): {e}", level="warn")
    _LOADED = True
    if PLUGINS:
        logs.log("🧩 플러그인 " + str(len(PLUGINS)) + "개 인식: " + ", ".join(p["meta"]["name"] for p in PLUGINS.values()))
    return {"plugins": public_list(), "errors": errors()}


def public_list() -> list[dict]:
    return [dict(p["meta"]) for p in PLUGINS.values()]


def errors() -> list[dict]:
    return list(ERRORS)


def get(plugin_id: str) -> dict:
    item = PLUGINS.get(plugin_id)
    if not item:
        raise ValueError(f"플러그인을 찾지 못했습니다: {plugin_id}")
    return item


def run(plugin_id: str, fields: dict | None = None) -> dict:
    item = get(plugin_id)
    meta = item["meta"]
    logs.log(f"🧩 플러그인 실행: {meta['name']}")
    result = item["module"].run(fields or {})
    if not isinstance(result, dict):
        result = {"ok": True, "result": result}
    return result


def state(plugin_id: str) -> dict:
    item = get(plugin_id)
    fn = getattr(item["module"], "state", None)
    if not callable(fn):
        return {}
    try:
        out = fn()
        return out if isinstance(out, dict) else {"state": out}
    except Exception as e:
        return {"error": str(e)}


# ---------------------------------------------------------------- 기능 추가 요청
SKELETON = '''"""{title}

사장님 요청: {request}

이 파일은 '기능 추가 요청'에서 자동으로 만든 뼈대입니다.
- 위 PLUGIN 의 이름·설명·입력칸을 고치고,
- run(fields) 안에서 실제로 할 일을 적으면
- 대시보드 [확장·업데이트] 탭에 자동으로 나타납니다.
"""
from datetime import datetime

PLUGIN = {{
    "id": "{pid}",
    "name": "{name}",
    "description": {description!r},
    "tab": None,
    "fields": [
        {{"key": "input", "label": "입력", "type": "textarea", "placeholder": "여기에 적어 주세요"}},
    ],
    "action_label": "실행",
}}


def run(fields):
    text = (fields.get("input") or "").strip()
    if not text:
        raise ValueError("입력이 비었습니다.")
    # TODO: 여기서 실제 일을 합니다. (다른 모듈을 가져다 써도 됩니다)
    return {{
        "ok": True,
        "받은_입력": text,
        "안내": "뼈대만 만들었습니다. plugins/{pid}.py 의 run() 을 채워 주세요.",
        "시각": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }}


# (선택) 화면 아래에 늘 보여 줄 상태
def state():
    return {{"안내": "이 플러그인은 아직 뼈대입니다."}}
'''


def _slug(text: str) -> str:
    slug = re.sub(r"[^0-9A-Za-z]+", "_", text or "").strip("_").lower()
    return slug[:32]


def make_skeleton(request: str, plugin_id: str = "", dry_run: bool = False) -> dict:
    request = (request or "").strip()
    if not request:
        raise ValueError("원하는 기능을 먼저 적어 주세요.")
    pid = _slug(plugin_id) or ("req_" + datetime.now().strftime("%Y%m%d_%H%M%S"))
    name = request.split("\n")[0][:30]
    path = os.path.join(paths.PLUGIN_DIR, f"{pid}.py")

    code = SKELETON.format(title=f"자동 생성 플러그인 · {name}", request=request, pid=pid,
                           name=name, description=request[:120])
    try:
        compile(code, path, "exec")   # 문법 검사 먼저 (깨진 파일을 넣지 않음)
    except SyntaxError as e:
        raise ValueError(f"뼈대 코드 문법 오류: {e}")

    if dry_run:
        # 파일은 만들지 않고 '피클에게 보낼 요청 문구'만 돌려줍니다.
        return {"ok": True, "id": pid, "dry_run": True, "code": code,
                "pickle_prompt": _pickle_prompt(request, pid),
                "plugins": public_list(), "errors": errors()}

    if os.path.exists(path):
        raise ValueError(f"같은 이름의 플러그인이 이미 있습니다: {pid}.py (다른 이름으로 해주세요)")

    os.makedirs(paths.PLUGIN_DIR, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(code)

    loaded = load()
    logs.log(f"🧩 기능 요청으로 플러그인 뼈대 생성: plugins/{pid}.py")
    return {
        "ok": True,
        "id": pid,
        "file": path,
        "code": code,
        "plugins": loaded["plugins"],
        "errors": loaded["errors"],
        "pickle_prompt": _pickle_prompt(request, pid),
    }


def _pickle_prompt(request: str, pid: str) -> str:
    return f"""pc-worker(우리 노트북 대시보드)에 새 기능을 하나 붙여 줘.

[요청]
{request}

[정해 둔 것]
- 파일: pc-worker/plugins/{pid}.py (없으면 이 이름으로 만들어 줘)
- 형식: PLUGIN 딕셔너리(id·name·description·fields·action_label) + run(fields) 함수 + (선택) state()
- 새 API 라우트는 만들지 말고 run(fields) 안에서 처리. 오래 걸리면 서버가 작업으로 돌려 줌.
- 설정·키가 필요하면 modules/config.py 의 load_config() 를 쓰고, 키는 화면에 그대로 보여 주지 말 것.
- 파이썬 3.10 이상, pip 패키지는 requirements.txt 에 있는 것(requests·fastapi·playwright·pillow 등)만 기본 사용.

[끝나면]
- py_compile 통과 확인
- pc-worker.zip 다시 압축, preview.html 갱신
- kimjakyun/ai-office main 에 커밋·푸시
- 업데이트는 대시보드 [확장·업데이트] → [지금 업데이트] 로 받는다
"""
