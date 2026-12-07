"""Cloudflare Quick Tunnel — 이 PC의 작업실을 잠깐 '밖'에서도 부를 수 있게 엽니다.

- cloudflared 실행 파일은 PATH(shutil.which) 또는 pc-worker/tools/cloudflared.exe 에서 찾습니다.
- 없으면 공식 GitHub 릴리스(윈도우 64비트)에서 tools 폴더로 내려받습니다. (zip 에는 넣지 않습니다)
- `cloudflared tunnel --url http://127.0.0.1:8787 --no-autoupdate` 를 띄우고
  출력에서 https://<무작위>.trycloudflare.com 주소를 최대 20초 기다려 잡습니다.
- 이 프로그램이 꺼지면(atexit·서버 shutdown) cloudflared 도 같이 끕니다.
- 주소는 공개되므로, 실제 요청은 server.py 의 토큰 검사(X-Worker-Token)를 통과해야 합니다.
"""
import atexit
import os
import re
import shutil
import stat
import subprocess
import sys
import threading
import time
import urllib.request
from datetime import datetime

from . import logs, paths

PORT = 8787
LOCAL_URL = f"http://127.0.0.1:{PORT}"
DOWNLOAD_URL = ("https://github.com/cloudflare/cloudflared/releases/latest/download/"
                "cloudflared-windows-amd64.exe")
URL_RE = re.compile(r"https://[a-z0-9][a-z0-9-]*\.trycloudflare\.com")
UA = "BanjjakPcWorker-Updater/1.0"

START_TIMEOUT = 20          # 주소를 기다리는 시간(초) — brief 기준
DOWNLOAD_TIMEOUT = 60       # 내려받기 연결 타임아웃(초)
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")

_LOCK = threading.RLock()
_PROC = None
_URL = ""
_ERROR = ""
_STARTED_AT = ""
_TAIL = []                  # cloudflared 마지막 출력 (실패 사유 확인용)
_STOPPING = False


# ------------------------------------------------------------------ 실행 파일
def _exe_name() -> str:
    return "cloudflared.exe" if os.name == "nt" else "cloudflared"


def tools_dir() -> str:
    return os.path.join(paths.APP_DIR, "tools")


def find_exe() -> str:
    """PATH 또는 tools 폴더의 cloudflared 실행 파일 경로. 없으면 빈 문자열."""
    hit = shutil.which("cloudflared")
    if hit:
        return hit
    for folder in (tools_dir(), os.path.join(paths.BASE_DIR, "tools")):
        path = os.path.join(folder, _exe_name())
        if os.path.isfile(path):
            return path
    return ""


def _download_target() -> str:
    folder = tools_dir()
    try:
        os.makedirs(folder, exist_ok=True)
        probe = os.path.join(folder, ".write_test")
        with open(probe, "w", encoding="utf-8") as f:
            f.write("ok")
        os.remove(probe)
    except Exception:
        folder = os.path.join(paths.BASE_DIR, "tools")
        os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, _exe_name())


def download(timeout: int = DOWNLOAD_TIMEOUT) -> str:
    """공식 cloudflared 를 tools 폴더에 내려받습니다. 실패하면 '' 을 돌려줍니다."""
    global _ERROR
    if os.name != "nt":
        msg = "cloudflared 가 없습니다. 윈도우가 아니면 cloudflared 를 PATH 에 설치해 주세요."
        with _LOCK:
            _ERROR = msg
        logs.log(msg, level="warn")
        return ""

    target = _download_target()
    part = target + ".part"
    logs.log(f"⬇️ cloudflared 내려받는 중… (약 50MB) → {target}")
    try:
        req = urllib.request.Request(DOWNLOAD_URL, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=timeout) as resp, open(part, "wb") as f:
            total = int(resp.headers.get("Content-Length") or 0)
            got = 0
            next_mark = 20
            while True:
                chunk = resp.read(1024 * 256)
                if not chunk:
                    break
                f.write(chunk)
                got += len(chunk)
                if total:
                    pct = int(got * 100 / total)
                    if pct >= next_mark:
                        logs.log(f"   … {pct}% ({got / 1024 / 1024:.1f}/{total / 1024 / 1024:.1f}MB)")
                        next_mark = (pct // 20 + 1) * 20
        if os.path.getsize(part) < 1024 * 1024:
            raise RuntimeError("내려받은 파일이 너무 작습니다.")
        os.replace(part, target)
        try:
            os.chmod(target, os.stat(target).st_mode | stat.S_IXUSR)
        except Exception:
            pass
        logs.log(f"✅ cloudflared 준비 완료: {target}")
        return target
    except Exception as e:
        with _LOCK:
            _ERROR = f"cloudflared 를 내려받지 못했습니다: {e}"
        logs.log(_ERROR, level="error")
        try:
            if os.path.exists(part):
                os.remove(part)
        except Exception:
            pass
        return target if os.path.isfile(target) else ""


# ------------------------------------------------------------------ 상태
def status() -> dict:
    global _PROC
    with _LOCK:
        alive = _PROC is not None and _PROC.poll() is None
        if not alive and _PROC is not None:
            _PROC = None
        running = bool(alive and _URL)
        return {
            "running": running,
            "url": _URL if running else "",
            "error": _ERROR,
            "started": _STARTED_AT if running else "",
            "pid": _PROC.pid if alive and _PROC is not None else 0,
            "local_url": LOCAL_URL,
            "installed": bool(find_exe()),
            "download": DOWNLOAD_URL,
        }


# ------------------------------------------------------------------ 켜기/끄기
def start_tunnel(timeout: int = START_TIMEOUT) -> dict:
    """cloudflared 를 띄우고 공개 주소를 잡습니다. 결과는 status() 와 같은 모양."""
    global _PROC, _URL, _ERROR, _STARTED_AT, _STOPPING, _TAIL

    with _LOCK:
        if _PROC is not None and _PROC.poll() is None:
            if _URL:
                logs.log(f"🌍 이미 원격 연결이 켜져 있습니다: {_URL}")
                return status()
            _ERROR = "원격 연결을 여는 중입니다. 잠시만 기다려 주세요."
            return status()

    exe = find_exe()
    if not exe:
        exe = download()
    if not exe or not os.path.isfile(exe):
        with _LOCK:
            _ERROR = _ERROR or "cloudflared 실행 파일을 찾지 못했습니다."
        return status()

    with _LOCK:
        _URL = ""
        _ERROR = ""
        _TAIL = []
        _STOPPING = False
        _STARTED_AT = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    cmd = [exe, "tunnel", "--url", LOCAL_URL, "--no-autoupdate",
           # 메트릭 서버는 임시 포트(0)로 — localhost 이름 해석이 막힌 PC에서도 시작되게.
           "--metrics", "127.0.0.1:0" ]
    logs.log("🌍 원격 연결을 여는 중… (cloudflared quick tunnel)")
    flags = 0
    if os.name == "nt":
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            creationflags=flags,
        )
    except Exception as e:
        with _LOCK:
            _ERROR = f"cloudflared 를 실행하지 못했습니다: {e}"
        logs.log(_ERROR, level="error")
        return status()

    with _LOCK:
        _PROC = proc
    threading.Thread(target=_reader, args=(proc,), daemon=True).start()

    deadline = time.time() + max(5, int(timeout))
    while time.time() < deadline:
        with _LOCK:
            if _URL:
                return status()
        if proc.poll() is not None:
            break
        time.sleep(0.2)

    # 실패 정리
    detail = ""
    with _LOCK:
        if _URL:
            return status()
        detail = " / ".join(_TAIL[-3:])
        _STOPPING = True
    _kill(proc)
    with _LOCK:
        if _PROC is proc:
            _PROC = None
        if not _ERROR:
            _ERROR = (f"{timeout}초 안에 공개 주소를 받지 못했습니다."
                      + (f" ({detail})" if detail else ""))
    logs.log(f"❌ 원격 연결 실패: {_ERROR}", level="error")
    return status()


def stop_tunnel() -> dict:
    """cloudflared 를 끄고 주소를 지웁니다. 몇 번 불려도 안전합니다."""
    global _PROC, _URL, _ERROR, _STOPPING, _STARTED_AT
    with _LOCK:
        proc = _PROC
        _PROC = None
        _STOPPING = True
        had_url = _URL
        _URL = ""
        _ERROR = ""
        _STARTED_AT = ""
    if proc is not None:
        _kill(proc)
        logs.log("⏹️ 원격 연결을 껐습니다." if had_url else "⏹️ 원격 연결 프로세스를 정리했습니다.")
    return status()


def _kill(proc) -> None:
    if proc is None or proc.poll() is not None:
        return
    try:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()
    except Exception:
        pass
    try:
        if proc.stdout:
            proc.stdout.close()
    except Exception:
        pass


def _reader(proc) -> None:
    """cloudflared 출력을 읽어 공개 주소와 마지막 줄을 남깁니다."""
    global _URL, _ERROR, _PROC
    saw_url = False
    try:
        for raw in proc.stdout:
            line = _ANSI_RE.sub("", raw).strip()
            if not line:
                continue
            with _LOCK:
                _TAIL.append(line[:400])
                del _TAIL[:-40]
                if not saw_url:
                    m = URL_RE.search(line)
                    if m:
                        _URL = m.group(0)
                        _ERROR = ""
                        saw_url = True
                        logs.log(f"🌍 원격 주소가 열렸습니다: {_URL}")
    except Exception:
        pass

    rc = proc.poll()
    with _LOCK:
        if _PROC is proc and not _STOPPING:
            detail = " / ".join(_TAIL[-3:])
            _ERROR = ("cloudflared 가 종료되었습니다"
                      + (f" (코드 {rc})" if rc is not None else "")
                      + (f" — {detail}" if detail else ""))
            _URL = ""
            if saw_url:
                # 주소가 열렸다가 끊긴 경우 — 사장님께 알립니다.
                logs.log(f"⚠️ 원격 연결이 끊어졌습니다: {_ERROR}", level="warn")
        if _PROC is proc:
            _PROC = None


atexit.register(stop_tunnel)
