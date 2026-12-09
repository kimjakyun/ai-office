"""프로그램 코드만 안전하게 덮어쓰는 '원클릭 업데이트'.

- 최신 판 확인: https://대전에어컨청소.kr/ai-office/pc-worker/version.json
- 내려받기:     https://대전에어컨청소.kr/ai-office/pc-worker.zip
- 지우지 않는 것: 설정(config.json)·data/·로그·결과물·브라우저 로그인 프로필·토큰·.venv
  (플러그인은 '이미 있는 파일'을 건드리지 않습니다 — 사장님이 고친 플러그인이 사라지지 않게)
- 표준 라이브러리만 씁니다. (업데이트가 프로그램을 고치기 전에 돌아야 하므로)
"""
import json
import os
import re
import shutil
import tempfile
import time
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime

from . import logs, paths
from .version import VERSION

BASE_URL = os.environ.get("PCW_UPDATE_BASE", "https://대전에어컨청소.kr/ai-office").rstrip("/")
VERSION_URL = f"{BASE_URL}/pc-worker/version.json"
ZIP_URL = f"{BASE_URL}/pc-worker.zip"

UA = "BanjjakPcWorker-Updater/1.0"

# 이 이름들은 절대 덮어쓰지 않습니다(사장님 것).
PRESERVE_TOP = {
    ".venv", "venv", "__pycache__",
    "logs", "output", "uploads", "data",
    "browser_profile", "profile", "tokens",
    "config.json", "ui_state.json", "daily_counts.json", "channel_ids.json",
    ".env",
}
# 플러그인: 새로 배포된 파일만 추가하고, 이미 있는 파일(사장님 것)은 그대로 둡니다.
PRESERVE_EXISTING_PREFIX = ("plugins/",)


def _idna(url: str) -> str:
    """한글 도메인을 punycode 로 바꿔 표준 라이브러리로도 열리게 합니다."""
    parts = urllib.parse.urlsplit(url)
    try:
        host = (parts.hostname or "").encode("idna").decode("ascii")
    except Exception:
        host = parts.hostname or ""
    netloc = host + (f":{parts.port}" if parts.port else "")
    return urllib.parse.urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))


def _fetch(url: str, timeout: int = 30) -> bytes:
    req = urllib.request.Request(_idna(url), headers={"User-Agent": UA, "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _version_tuple(text: str) -> tuple:
    nums = []
    for part in str(text or "").replace("-", ".").split("."):
        digits = "".join(ch for ch in part if ch.isdigit())
        nums.append(int(digits) if digits else 0)
    return tuple(nums)


def check() -> dict:
    """최신 판을 확인합니다. 네트워크가 막혀도 예외 대신 ok=False 로 돌려줍니다."""
    out = {"ok": False, "current": VERSION, "latest": "", "has_update": False,
           "notes": [], "zip_url": ZIP_URL, "version_url": VERSION_URL,
           "checked_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "error": ""}
    try:
        raw = _fetch(VERSION_URL + f"?t={int(time.time())}")
        data = json.loads(raw.decode("utf-8"))
        out["latest"] = str(data.get("version") or "").strip()
        out["notes"] = list(data.get("notes") or [])
        out["released"] = data.get("released", "")
        out["zip_url"] = data.get("zip") or ZIP_URL
        out["has_update"] = bool(out["latest"]) and _version_tuple(out["latest"]) > _version_tuple(VERSION)
        out["ok"] = bool(out["latest"])
        if not out["latest"]:
            out["error"] = "version.json 에 판 번호가 없습니다."
    except Exception as e:
        out["error"] = f"최신 판을 확인하지 못했습니다: {e}"
        logs.log(out["error"], level="warn")
    return out


def _copy_tree(src: str, dst: str, stats: dict):
    for dirpath, dirnames, filenames in os.walk(src):
        dirnames[:] = [d for d in dirnames if d not in ("__pycache__", ".git")]
        for name in filenames:
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, src).replace("\\", "/")
            top = rel.split("/")[0]
            if rel in PRESERVE_TOP or top in PRESERVE_TOP:
                stats["preserved"].append(rel)
                continue
            if rel.endswith(".zip.tmp"):
                continue
            target = os.path.join(dst, *rel.split("/"))
            if any(rel.startswith(p) for p in PRESERVE_EXISTING_PREFIX) and os.path.exists(target):
                stats["kept"].append(rel)
                continue
            os.makedirs(os.path.dirname(target), exist_ok=True)
            try:
                shutil.copy2(full, target)
                stats["updated"].append(rel)
            except Exception as e:
                stats["failed"].append(f"{rel} ({e})")


def apply(progress=None) -> dict:
    """최신 zip 을 받아 프로그램 폴더에 덮어씁니다(보존 목록 제외)."""
    def say(msg: str):
        logs.log(msg)
        if progress:
            try:
                progress(msg)
            except Exception:
                pass

    info = check()
    if not info.get("ok"):
        return {"ok": False, "error": info.get("error") or "최신 판을 확인하지 못했습니다.", "check": info}
    if not info.get("has_update"):
        say(f"✅ 이미 최신 판입니다 (v{VERSION}).")
        return {"ok": True, "updated": False, "current": VERSION, "latest": info.get("latest"), "check": info}

    say(f"⬇️ 최신 판 v{info['latest']} 내려받는 중…")
    tmp_dir = tempfile.mkdtemp(prefix="pcw_update_", dir=paths.BASE_DIR)
    try:
        zip_path = os.path.join(tmp_dir, "pc-worker.zip")
        with open(zip_path, "wb") as f:
            f.write(_fetch(info["zip_url"], timeout=120))
        say(f"📦 압축을 푸는 중… ({os.path.getsize(zip_path) / 1024:.0f}KB)")
        unpack = os.path.join(tmp_dir, "unpack")
        with zipfile.ZipFile(zip_path) as zf:
            zf.extractall(unpack)

        src = _find_root(unpack)
        stats = {"updated": [], "preserved": [], "kept": [], "failed": []}
        _copy_tree(src, paths.APP_DIR, stats)
        _sync_version(info["latest"])
        say(f"✅ 코드 {len(stats['updated'])}개 파일 교체 · 보존 {len(stats['preserved'])}개 · "
            f"플러그인 유지 {len(stats['kept'])}개")
        if stats["failed"]:
            say(f"⚠️ 잠겨 있어 못 바꾼 파일 {len(stats['failed'])}개: {', '.join(stats['failed'][:5])}")
        return {"ok": True, "updated": True, "from": VERSION, "to": info["latest"],
                "files": len(stats["updated"]), "failed": stats["failed"],
                "preserved_count": len(stats["preserved"]), "kept_plugins": stats["kept"],
                "restart_required": True, "check": info,
                "note": "이제 [시작하기.bat] 창을 닫고 다시 켜면 새 판이 뜹니다. "
                        "새 패키지가 필요하면 [설치하기.bat]을 한 번 실행해 주세요."}
    except Exception as e:
        logs.log(f"업데이트 실패: {e}", level="error")
        return {"ok": False, "error": f"업데이트하지 못했습니다: {e}", "check": info}
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _sync_version(latest: str) -> None:
    """압축 안 version.py 가 version.json 과 다르면 맞춰 둡니다.

    (2026-12-10 발견) version.json 은 2.6.26 인데 zip 안 version.py 는 2.6.23 이라,
    업데이트를 해도 '새 판이 있다'는 표시가 계속 남았습니다. 그 재발을 막습니다.
    """
    try:
        path = os.path.join(paths.APP_DIR, "modules", "version.py")
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
        m = re.search(r'VERSION\s*=\s*"([^"]+)"', text)
        if not m or _version_tuple(m.group(1)) == _version_tuple(latest):
            return
        text = text[:m.start()] + f'VERSION = "{latest}"' + text[m.end():]
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        logs.log(f"🔧 판 번호를 맞췄습니다: {m.group(1)} → {latest}")
    except Exception as e:
        logs.log(f"판 번호를 맞추지 못했습니다: {e}", level="warn")


def _find_root(unpack: str) -> str:
    """압축 안에서 server.py 가 있는 폴더를 찾습니다 (pc-worker/ 또는 그 안)."""
    for candidate in (unpack, os.path.join(unpack, "pc-worker")):
        if os.path.exists(os.path.join(candidate, "server.py")):
            return candidate
    for dirpath, _dirnames, filenames in os.walk(unpack):
        if "server.py" in filenames:
            return dirpath
    raise RuntimeError("압축 파일 안에서 server.py 를 찾지 못했습니다.")
