"""자가 수정(셀프 업데이트) — 백업 → 고치기 → 문법 검사 → 실패하면 자동 되돌리기 → 판 올리기.

지키는 순서
1) 미리보기: 무엇이 어떻게 바뀌는지(diff 요약)를 먼저 만듭니다. 여기서는 파일을 건드리지 않습니다.
2) 적용:  data/backup/v{판}-{시각}/ 에 바꿀 파일을 그대로 복사해 둡니다.
3) 검사:  바뀐 .py 는 문법 검사(compile) + 모듈이면 import 시험까지 합니다.
4) 실패:  하나라도 걸리면 백업에서 그대로 되돌립니다(자동 롤백).
5) 성공:  modules/version.py 와 version.json 의 판을 한 칸 올려 기록합니다.
          server.py·ui 처럼 다시 켜야 반영되는 파일이면 restart_required 로 표시합니다.

위험한 변경
- 계정·비밀번호·결제·외부 전송에 닿는 변경은 risk="high" 로 잡혀 자동 적용되지 않고 '승인 대기'가 됩니다.
- 설정·토큰·data/·.venv·브라우저 프로필은 아예 건드릴 수 없습니다(거부).
"""
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime

from . import logs, paths
from .version import VERSION

LOCK = threading.RLock()
MAX_EDITS = 6
MAX_TEXT = 20000
MAX_CONTEXT = 24000        # AI 에게 보여 줄 파일 내용 길이(글자)

# 절대 건드리지 않는 것 (사장님 것·비밀·실행 환경)
DENY_PARTS = {"data", "logs", "output", "uploads", "browser_profile", "profile", "tokens",
              ".venv", "venv", "__pycache__", ".git", "backup", "daily", "pickle_queue"}
DENY_FILES = {"config.json", "ui_state.json", "daily_counts.json", "channel_ids.json", ".env",
              "modules/version.py"}

# 위험 신호 — 계정·결제·외부 전송
RISK_PATTERNS = [
    r"requests\.(post|put|patch|delete)", r"urllib\.request", r"smtplib", r"send_message",
    r"결제", r"카드번호", r"계좌", r"비밀번호", r"password", r"api_key", r"token",
    r"로그인\s*정보", r"외부로\s*보내", r"텔레그램", r"메일\s*보내",
]

# 다시 켜야 반영되는 파일
RESTART_PREFIX = ("server.py", "scheduler.py", "ui/", "preview.html", "plugins/", "tools/")


# ------------------------------------------------------------------ 저장
def _su_dir() -> str:
    os.makedirs(paths.SELF_UPDATE_DIR, exist_ok=True)
    return paths.SELF_UPDATE_DIR


def _props_path() -> str:
    return os.path.join(_su_dir(), "proposals.json")


def _history_path() -> str:
    return os.path.join(_su_dir(), "history.json")


def _load(path: str, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, type(default)) else default
    except Exception:
        return default


def _save(path: str, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def _current_version() -> str:
    """지금 파일에 적힌 판 번호(자가 수정으로 올라간 값 포함)."""
    try:
        with open(os.path.join(paths.APP_DIR, "modules", "version.py"), "r", encoding="utf-8") as f:
            m = re.search(r'VERSION\s*=\s*"([^"]+)"', f.read())
        return m.group(1) if m else VERSION
    except Exception:
        return VERSION


def history(limit: int = 12) -> list[dict]:
    rows = _load(_history_path(), [])
    return rows[-max(1, int(limit)):][::-1]


def _add_history(row: dict):
    rows = _load(_history_path(), [])
    rows.append(row)
    _save(_history_path(), rows[-200:])


def proposals() -> dict:
    return _load(_props_path(), {})


def get(pid: str) -> dict | None:
    return proposals().get(pid)


def _save_proposal(prop: dict):
    with LOCK:
        allp = proposals()
        allp[prop["id"]] = prop
        keys = sorted(allp, key=lambda k: allp[k].get("created_at", ""))[-40:]
        _save(_props_path(), {k: allp[k] for k in keys})
    return prop


def state() -> dict:
    rows = list(proposals().values())
    rows.sort(key=lambda p: p.get("created_at", ""), reverse=True)
    return {
        "version": _current_version(),
        "pending": [{"id": p["id"], "summary": p.get("summary", ""), "risk": p.get("risk", ""),
                     "state": p.get("state", ""), "created_at": p.get("created_at", "")}
                    for p in rows if p.get("state") in ("preview", "approval")][:5],
        "history": history(8),
        "last": ({k: rows[0].get(k) for k in ("id", "summary", "risk", "state", "created_at", "files")}
                 if rows else None),
        "paths": {"backup": paths.BACKUP_DIR, "dir": paths.SELF_UPDATE_DIR},
        "rules": "위험한 변경(계정·결제·외부 전송)은 자동 적용하지 않고 승인 대기로 둡니다.",
    }


# ------------------------------------------------------------------ 경로 검사
def _abs_path(rel: str) -> str:
    rel = str(rel or "").replace("\\", "/").strip().lstrip("/")
    if not rel or ".." in rel.split("/"):
        raise ValueError(f"파일 경로가 올바르지 않습니다: {rel!r}")
    parts = rel.split("/")
    if any(p in DENY_PARTS for p in parts[:-1]):
        raise ValueError(f"건드릴 수 없는 폴더입니다: {rel}")
    if rel in DENY_FILES or parts[-1] in DENY_FILES:
        raise ValueError(f"건드릴 수 없는 파일입니다: {rel}")
    if not rel.endswith((".py", ".html", ".json", ".md", ".txt", ".css", ".js")):
        raise ValueError(f"코드·화면 파일만 고칠 수 있습니다: {rel}")
    root = os.path.realpath(paths.APP_DIR)
    full = os.path.realpath(os.path.join(root, *parts))
    if not (full == root or full.startswith(root + os.sep)):
        raise ValueError(f"프로그램 폴더 밖입니다: {rel}")
    return full


def file_index(limit: int = 40) -> list[dict]:
    """고칠 수 있는 파일 목록(요약). AI 에게 '어느 파일인지' 물을 때 씁니다."""
    rows = []
    for base, dirs, files in os.walk(paths.APP_DIR):
        dirs[:] = [d for d in dirs if d not in DENY_PARTS]
        for name in files:
            if not name.endswith((".py", ".html")):
                continue
            full = os.path.join(base, name)
            rel = os.path.relpath(full, paths.APP_DIR).replace("\\", "/")
            if rel.startswith(("modules/version.py",)):
                continue
            try:
                with open(full, "r", encoding="utf-8") as f:
                    head = f.read(400)
                lines = head.count("\n")
                doc = ""
                m = re.search(r'"""(.*?)"""', head, re.S)
                if m:
                    doc = " ".join(m.group(1).split())[:90]
                rows.append({"path": rel, "doc": doc, "lines_head": lines,
                             "bytes": os.path.getsize(full)})
            except Exception:
                continue
    rows.sort(key=lambda r: r["path"])
    return rows[: max(1, int(limit))]


def read_file(rel: str, max_chars: int = 20000) -> str:
    full = _abs_path(rel)
    with open(full, "r", encoding="utf-8") as f:
        return f.read()[:max_chars]


# ------------------------------------------------------------------ 제안
def _risk_of(edits: list, summary: str) -> tuple[str, str]:
    text = (summary or "") + "\n" + "\n".join(str(e.get("replace", "")) for e in edits)
    for pat in RISK_PATTERNS:
        if re.search(pat, text, re.I):
            return "high", f"계정·결제·외부 전송에 닿을 수 있는 표현이 있습니다: `{pat}`"
    for edit in edits:
        path = str(edit.get("path", ""))
        if path in ("modules/paths.py", "modules/config.py"):
            return "high", f"설정·경로 파일({path})을 바꾸는 변경입니다."
    return "low", ""


def validate(prop: dict) -> list[str]:
    """문제 목록을 돌려줍니다(비어 있으면 적용 가능)."""
    errors = []
    edits = prop.get("edits") or []
    if not edits:
        errors.append("바꿀 내용(edits)이 비어 있습니다.")
    if len(edits) > MAX_EDITS:
        errors.append(f"한 번에 {MAX_EDITS}군데까지만 바꿀 수 있습니다(지금 {len(edits)}군데).")
    for i, edit in enumerate(edits, start=1):
        rel = str(edit.get("path", ""))
        try:
            full = _abs_path(rel)
        except Exception as e:
            errors.append(f"{i}번: {e}")
            continue
        find = str(edit.get("find", ""))
        repl = str(edit.get("replace", ""))
        if len(repl) > MAX_TEXT:
            errors.append(f"{i}번: 바꿀 내용이 너무 깁니다({len(repl)}자, 최대 {MAX_TEXT}자).")
        if not os.path.exists(full):
            if edit.get("create") and rel.startswith(("modules/", "plugins/")):
                continue
            errors.append(f"{i}번: 파일이 없습니다 — {rel}")
            continue
        try:
            with open(full, "r", encoding="utf-8") as f:
                text = f.read()
        except Exception as e:
            errors.append(f"{i}번: 파일을 읽지 못했습니다 — {rel} ({e})")
            continue
        if not find:
            errors.append(f"{i}번: 바꿀 원문(find)이 비어 있습니다 — {rel}")
            continue
        count = text.count(find)
        if count != 1:
            errors.append(f"{i}번: 원문이 {count}군데 있습니다(1군데여야 합니다) — {rel}")
    return errors


def _diff(edits: list) -> str:
    """고칠 파일의 지금 내용과 바뀐 내용을 나란히 비교한 diff(사람이 읽는 미리보기)."""
    by_file: dict[str, list] = {}
    for edit in edits:
        by_file.setdefault(str(edit.get("path", "")), []).append(edit)
    chunks = []
    for rel, rows in by_file.items():
        try:
            with open(_abs_path(rel), "r", encoding="utf-8") as f:
                cur = f.read()[:200000]
        except Exception:
            cur = ""
        new = cur
        for edit in rows:
            find = str(edit.get("find", ""))
            repl = str(edit.get("replace", ""))
            if find and new.count(find) == 1:
                new = new.replace(find, repl, 1)
            elif not find:
                new = new + repl
        diff = difflib.unified_diff(cur.splitlines(keepends=True), new.splitlines(keepends=True),
                                    fromfile=f"a/{rel}", tofile=f"b/{rel}", n=3)
        chunks.append("".join(diff) or f"(변경 없음) {rel}")
    return "\n".join(chunks)[:8000]


def submit(summary: str, edits: list, source: str = "pickle", request: str = "",
           risk: str = "") -> dict:
    """수정안을 등록합니다. (실행은 apply 에서)"""
    edits = [{"path": str(e.get("path", "")), "find": str(e.get("find", "")),
              "replace": str(e.get("replace", "")), **({"create": True} if e.get("create") else {})}
             for e in (edits or [])]
    auto_risk, why = _risk_of(edits, summary)
    if risk in ("high", "low") and risk == "high":
        auto_risk, why = "high", why or "직접 지정한 위험 변경"
    prop = {
        "id": uuid.uuid4().hex[:10],
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "summary": str(summary or "").strip()[:500],
        "request": str(request or "")[:2000],
        "edits": edits,
        "source": source,
        "risk": auto_risk,
        "risk_why": why,
        "state": "approval" if auto_risk == "high" else "preview",
        "files": sorted({e["path"] for e in edits}),
        "diff": _diff(edits),
        "version": VERSION,
    }
    errors = validate(prop)
    prop["errors"] = errors
    if errors:
        prop["state"] = "invalid"
    _save_proposal(prop)
    logs.log(f"🛠 수정안 {'만듦' if not errors else '보류'}: {prop['summary'] or prop['id']}"
             + ("" if not errors else f" — 문제 {len(errors)}개"))
    return _public(prop)


def _public(prop: dict) -> dict:
    out = dict(prop)
    out["restart_required"] = any(str(p).startswith(RESTART_PREFIX) for p in prop.get("files", []))
    return out


def _ask(prompt: str, system: str = "") -> dict:
    """AI 에게 물어 JSON 만 받아냅니다(앞뒤 설명·코드블록은 걷어냅니다)."""
    from . import ai_writer
    raw = ai_writer.call_llm(prompt, system=system or "너는 정확한 코드 수정안만 내는 도구다. 설명 없이 JSON 만 낸다.",
                             temperature=0.2)
    return ai_writer._json_block(raw)


def propose(request: str) -> dict:
    """AI 에게 수정안을 물어봅니다(AI 키가 있어야 합니다).

    1단계: 어느 파일을 고칠지 고릅니다(파일 목록만 보여 줌).
    2단계: 고른 파일의 내용을 보여 주고 '정확히 한 번 나오는 원문(find)' 과 바뀔 내용(replace)을 받습니다.
    ※ 파일 내용 없이 find 를 만들면 실제 파일과 맞지 않아 적용이 안 됩니다. 그래서 두 단계로 나눔니다.
    """
    request = str(request or "").strip()
    if not request:
        raise ValueError("무엇을 바꿀지 적어 주세요.")

    index = file_index(40)
    listing = "\n".join(f"- {r['path']} : {r['doc']}" for r in index)
    step1 = (
        "아래는 파이썬 프로그램 'PC 작업실'의 파일 목록이다. 사장님 요청을 이루려면 어느 파일을 고쳐야 하는지 1~2개만 고른다.\n"
        '규칙:\n1) JSON 하나만. {"files":["modules/x.py"],"summary":"한 줄 요약","why":"고른 이유"}\n'
        "2) 고칠 파일이 없으면 files 를 빈 배열로.\n3) 계정·비밀번호·결제·외부 전송 코드는 고르지 않는다.\n\n"
        f"[요청]\n{request}\n\n[파일 목록]\n{listing}\n"
    )
    try:
        first = _ask(step1)
    except Exception as e:
        return {"ok": False, "need_manual": True, "summary": "",
                "message": f"AI 답을 읽지 못했습니다({e}). [피클이 준 수정안(JSON) 붙여넣기]로 넣어 주세요."}

    files = [str(f) for f in (first.get("files") or []) if str(f).strip()][:2]
    summary = str(first.get("summary") or request)[:300]
    if not files:
        return {"ok": False, "need_manual": True, "summary": summary,
                "message": "AI 가 고칠 파일을 특정하지 못했습니다. [피클이 준 수정안(JSON) 붙여넣기]로 넣어 주세요."}

    edits = []
    skipped = []
    for rel in files:
        try:
            content = read_file(rel, MAX_CONTEXT)
        except Exception as e:
            skipped.append(f"{rel}: 읽지 못함({e})")
            continue
        example = '{"edits":[{"path":"' + rel + '","find":"원문","replace":"바뀔 내용"}],"summary":"한 줄"}'
        step2 = (
            f"아래는 파일 `{rel}` 의 내용이다. 사장님 요청을 이루는 최소 변경만 JSON 으로 낸다.\n"
            "규칙:\n1) JSON 하나만: " + example + "\n"
            "2) find 는 아래 내용에 정확히 한 번 나오는 문자열을 공백·들여쓰기까지 그대로 복사한다.\n"
            "3) 3군데 이하. 기존 동작을 깨지 말고, 계정·비밀번호·결제·외부 전송 코드는 넣지 않는다.\n"
            "4) 이 파일에서 바꿀 곳이 없으면 edits 를 빈 배열로.\n\n"
            f"[요청]\n{request}\n\n[파일 내용]\n{content}\n"
        )
        try:
            second = _ask(step2)
        except Exception as e:
            skipped.append(f"{rel}: AI 답을 읽지 못함({e})")
            continue
        for edit in (second.get("edits") or []):
            edit = dict(edit)
            edit["path"] = rel          # AI 가 경로를 틀리게 쓰는 경우를 방지
            edits.append(edit)
        if second.get("summary"):
            summary = str(second["summary"])[:300]

    if not edits:
        return {"ok": False, "need_manual": True, "summary": summary,
                "message": "AI 가 바꿀 위치를 특정하지 못했습니다(또는 고칠 곳이 없다고 했습니다). "
                           "[피클이 준 수정안(JSON) 붙여넣기]로 넣어 주세요.",
                "skipped": skipped}

    prop = submit(summary, edits, source="ai", request=request)
    out = {"ok": True, "proposal": prop, "skipped": skipped,
           "message": "미리보기를 만들었습니다. 바뀔 내용을 확인하고 [적용]을 눌러 주세요."}
    if prop.get("errors"):
        out["ok"] = False
        out["message"] = ("AI 가 쓴 원문이 실제 파일과 맞지 않아 적용할 수 없습니다. "
                          "[피클이 준 수정안(JSON) 붙여넣기]로 넣어 주세요.")
    return out


# ------------------------------------------------------------------ 적용
def _backup(files: list[str]) -> str:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    ver = _current_version()
    folder = os.path.join(paths.BACKUP_DIR, f"v{ver}-{stamp}")
    os.makedirs(folder, exist_ok=True)
    manifest = {"version": ver, "at": stamp, "files": []}
    for rel in files:
        src = _abs_path(rel)
        if not os.path.exists(src):
            manifest["files"].append({"path": rel, "existed": False})
            continue
        dst = os.path.join(folder, *rel.split("/"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
        manifest["files"].append({"path": rel, "existed": True})
    with open(os.path.join(folder, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)
    return folder


def _restore(folder: str) -> list[str]:
    done = []
    try:
        with open(os.path.join(folder, "manifest.json"), "r", encoding="utf-8") as f:
            manifest = json.load(f)
    except Exception:
        return done
    for row in manifest.get("files", []):
        rel = row.get("path", "")
        try:
            dst = _abs_path(rel)
            if not row.get("existed"):
                if os.path.exists(dst):
                    os.remove(dst)
                done.append(rel)
                continue
            src = os.path.join(folder, *rel.split("/"))
            shutil.copy2(src, dst)
            done.append(rel)
        except Exception as e:
            logs.log(f"되돌리기 실패: {rel} ({e})", level="error")
    return done


def _syntax_check(files: list[str]) -> list[str]:
    errors = []
    for rel in files:
        if not rel.endswith(".py"):
            continue
        try:
            full = _abs_path(rel)
            with open(full, "r", encoding="utf-8") as f:
                source = f.read()
            compile(source, full, "exec")
        except SyntaxError as e:
            errors.append(f"{rel}: 문법 오류 {e.lineno}행 — {e.msg}")
        except Exception as e:
            errors.append(f"{rel}: 검사 실패 — {e}")
    return errors


def _import_check(files: list[str]) -> list[str]:
    errors = []
    for rel in files:
        if not (rel.startswith("modules/") and rel.endswith(".py")):
            continue
        name = rel[:-3].replace("/", ".")
        try:
            proc = subprocess.run([sys.executable, "-c", f"import {name}"],
                                  cwd=paths.APP_DIR, capture_output=True, text=True, timeout=90)
            if proc.returncode != 0:
                tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-1:]
                errors.append(f"{rel}: 불러오기 실패 — {' '.join(tail)[:200]}")
        except Exception as e:
            errors.append(f"{rel}: 불러오기 시험 실패 — {e}")
    return errors


def _bump_version() -> str:
    path = os.path.join(paths.APP_DIR, "modules", "version.py")
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    m = re.search(r'VERSION\s*=\s*"([0-9]+)\.([0-9]+)\.([0-9]+)"', text)
    if not m:
        return VERSION
    new = f"{m.group(1)}.{m.group(2)}.{int(m.group(3)) + 1}"
    text = text[:m.start()] + f'VERSION = "{new}"' + text[m.end():]
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    try:
        vpath = os.path.join(paths.APP_DIR, "version.json")
        with open(vpath, "r", encoding="utf-8") as f:
            data = json.load(f)
        data["version"] = new
        with open(vpath, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass
    return new


def apply(pid: str, confirm: bool = False) -> dict:
    """수정안을 실제로 적용합니다. 실패하면 자동으로 되돌립니다."""
    prop = get(pid)
    if not prop:
        raise ValueError("그 수정안을 찾지 못했습니다.")
    if prop.get("state") in ("applied", "rolled_back"):
        return {"ok": False, "error": f"이미 처리된 수정안입니다({prop['state']}).",
                "proposal": _public(prop)}
    errors = validate(prop)
    if errors:
        prop["errors"] = errors
        prop["state"] = "invalid"
        _save_proposal(prop)
        return {"ok": False, "error": "수정안에 문제가 있습니다.", "errors": errors,
                "proposal": _public(prop)}
    if prop.get("risk") == "high" and not confirm:
        prop["state"] = "approval"
        _save_proposal(prop)
        return {"ok": False, "pending_approval": True,
                "error": "위험한 변경이라 자동 적용하지 않았습니다. 내용을 확인하고 [승인 적용]을 눌러 주세요.",
                "proposal": _public(prop)}

    files = sorted({e["path"] for e in prop["edits"]})
    backup = _backup(files)
    logs.log(f"🛠 수정 적용 시작 — {prop.get('summary') or pid} (백업 {backup})")
    try:
        for edit in prop["edits"]:
            full = _abs_path(edit["path"])
            find, repl = edit["find"], edit["replace"]
            if not os.path.exists(full):
                os.makedirs(os.path.dirname(full), exist_ok=True)
                with open(full, "w", encoding="utf-8") as f:
                    f.write(repl)
                continue
            with open(full, "r", encoding="utf-8") as f:
                text = f.read()
            if text.count(find) != 1:
                raise RuntimeError(f"{edit['path']}: 원문이 1군데가 아닙니다({text.count(find)}군데)")
            with open(full, "w", encoding="utf-8") as f:
                f.write(text.replace(find, repl, 1))
        problems = _syntax_check(files) + _import_check(files)
        if problems:
            restored = _restore(backup)
            prop["state"] = "rolled_back"
            prop["errors"] = problems
            prop["backup"] = backup
            _save_proposal(prop)
            _add_history({"at": datetime.now().strftime("%Y-%m-%d %H:%M"), "ok": False,
                          "summary": prop.get("summary", ""), "files": files,
                          "rolled_back": restored, "errors": problems})
            logs.log(f"↩️ 수정 검사 실패 — 되돌렸습니다: {problems[0]}", level="error")
            return {"ok": False, "rolled_back": True, "restored": restored, "errors": problems,
                    "backup": backup, "error": "검사에서 걸려 자동으로 되돌렸습니다."}

        before = _current_version()
        new_version = _bump_version()
        restart_required = any(str(p).startswith(RESTART_PREFIX) for p in files)
        prop["state"] = "applied"
        prop["applied_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        prop["backup"] = backup
        prop["version_after"] = new_version
        prop["restart_required"] = restart_required
        _save_proposal(prop)
        _add_history({"at": datetime.now().strftime("%Y-%m-%d %H:%M"), "ok": True,
                      "summary": prop.get("summary", ""), "files": files,
                      "backup": backup, "version": f"{before} → {new_version}",
                      "restart_required": restart_required})
        logs.log(f"✅ 수정 적용 완료 (v{before} → v{new_version})"
                 + (" — 프로그램을 다시 켜면 반영됩니다." if restart_required else ""))
        return {"ok": True, "version": new_version, "restart_required": restart_required,
                "backup": backup, "files": files, "proposal": _public(prop),
                "note": ("프로그램을 다시 켜야 반영됩니다([프로그램 재시작])." if restart_required
                         else "새 코드는 다음 요청부터 바로 반영됩니다.")}
    except Exception as e:
        restored = _restore(backup)
        prop["state"] = "rolled_back"
        prop["errors"] = [str(e)]
        prop["backup"] = backup
        _save_proposal(prop)
        _add_history({"at": datetime.now().strftime("%Y-%m-%d %H:%M"), "ok": False,
                      "summary": prop.get("summary", ""), "files": files,
                      "rolled_back": restored, "errors": [str(e)]})
        logs.log(f"↩️ 수정 적용 실패 — 되돌렸습니다: {e}", level="error")
        return {"ok": False, "rolled_back": True, "restored": restored, "error": str(e),
                "backup": backup}


def rollback(pid: str) -> dict:
    """적용한 수정안을 백업에서 되돌립니다."""
    prop = get(pid)
    if not prop or not prop.get("backup"):
        raise ValueError("되돌릴 백업이 없습니다.")
    restored = _restore(prop["backup"])
    prop["state"] = "rolled_back"
    _save_proposal(prop)
    logs.log(f"↩️ 수정안 {pid} 을 백업에서 되돌렸습니다: {', '.join(restored)}")
    return {"ok": True, "restored": restored, "backup": prop["backup"]}


# ------------------------------------------------------------------ 재시작
def restart(delay: int = 3) -> dict:
    """프로그램을 새 창에서 다시 켭니다. (원격 주소는 새로 바뀝니다)"""
    script = os.path.join(paths.APP_DIR, "server.py")
    exe = sys.executable
    if os.name == "nt":
        cmd = f'timeout /t {max(1, int(delay))} /nobreak >nul & "{exe}" "{script}"'
        flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
        subprocess.Popen(cmd, cwd=paths.APP_DIR, shell=True, creationflags=flags)
    else:
        cmd = f'sleep {max(1, int(delay))}; "{exe}" "{script}"'
        subprocess.Popen(["/bin/sh", "-c", cmd], cwd=paths.APP_DIR, start_new_session=True)
    logs.log(f"🔁 프로그램을 다시 켭니다 (새 창). 원격 주소가 바뀌니 화면의 새 주소를 확인해 주세요.")

    def _bye():
        time.sleep(1.0)
        os._exit(0)

    threading.Thread(target=_bye, daemon=True).start()
    return {"ok": True, "restarting": True, "delay": delay}
