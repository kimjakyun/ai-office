"""실행 로그: 화면용 메모리 버퍼 + logs/YYYY-MM-DD.log 파일.

사장님이 나중에 '왜 실패했는지'를 볼 수 있게 모든 작업은 여기를 거칩니다.
"""
import json
import os
import sys
import threading
from datetime import datetime

from . import paths

_LOCK = threading.Lock()
_BUFFER: list[dict] = []
_MAX = 500
_SEQ = 0

# 윈도우 콘솔(cp949)에서 이모지·한글로 죽지 않게 합니다.
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def log(msg: str, level: str = "info") -> dict:
    global _SEQ
    now = datetime.now()
    entry = {
        "seq": _SEQ,
        "time": now.strftime("%H:%M:%S"),
        "at": now.strftime("%Y-%m-%d %H:%M:%S"),
        "level": level,
        "msg": msg,
    }
    _SEQ += 1
    with _LOCK:
        _BUFFER.append(entry)
        if len(_BUFFER) > _MAX:
            del _BUFFER[: len(_BUFFER) - _MAX]
        try:
            os.makedirs(paths.LOG_DIR, exist_ok=True)
            with open(os.path.join(paths.LOG_DIR, f"{now:%Y-%m-%d}.log"), "a", encoding="utf-8") as f:
                f.write(f"[{entry['at']}] [{level}] {msg}\n")
        except Exception:
            pass
    try:
        print(f"[{entry['time']}] {msg}", flush=True)
    except Exception:
        pass
    return entry


def recent(limit: int = 80, after_seq: int = -1) -> list[dict]:
    with _LOCK:
        rows = [e for e in _BUFFER if e["seq"] > after_seq]
    return rows[-limit:]


def last_seq() -> int:
    with _LOCK:
        return _SEQ - 1


# ---------- 하루 실행 횟수(발행 상한) ----------

def _today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def _read_counts() -> dict:
    try:
        with open(paths.DAILY_COUNT_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def count_today(key: str) -> int:
    data = _read_counts()
    return int(data.get(_today(), {}).get(key, 0))


def bump(key: str) -> int:
    with _LOCK:
        data = _read_counts()
        day = data.setdefault(_today(), {})
        day[key] = int(day.get(key, 0)) + 1
        try:
            with open(paths.DAILY_COUNT_PATH, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception:
            pass
        return day[key]


def today_counts() -> dict:
    return _read_counts().get(_today(), {})
