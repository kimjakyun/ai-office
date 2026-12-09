"""피클 메시지 큐 — 파일로 주고받는 우체통.

왜 파일인가
- 피클(메인)의 사용량이 끝나면 피클들은 깨어나지 않습니다. 그래서 '완전 자동 대화'는 불가능합니다.
- 대신 이 큐에 메시지를 파일로 쌓아 두면, 피클(메인)이 깨어날 때 하나씩 읽어 실제로 전달합니다.

폴더 (data 아래 — 업데이트해도 지워지지 않습니다)
- data/pickle_queue/outbox/*.json : 사장님·프로그램이 다른 피클에게 남긴 메시지 (전달 대기)
- data/pickle_queue/inbox/*.json  : 피클이 남긴 답 (사장님이 읽는 곳)
- data/pickle_queue/done/*.json   : 전달·처리가 끝난 메시지 보관

지키는 선
- 이 모듈은 파일만 씁니다. 스스로 밖으로 나가 아무에게도 보내지 않습니다.
  (피클 대화는 피클이 깨어 있을 때만 실제로 나갑니다.)
"""
import json
import os
import re
import threading
import time
import uuid
from datetime import datetime

from . import paths

LOCK = threading.RLock()

PEOPLE = ["피클(메인)", "유나", "완", "아버지", "어머니", "장인어른", "장모님", "사장님"]

# outbox 상태: pending(전달 대기) → delivered(전달함) → replied(답 받음) / failed(실패)
# inbox  상태: pending(새 답) → read(읽음)
STATUS_LABEL = {
    "pending": "전달 대기",
    "delivered": "전달함",
    "replied": "답 받음",
    "failed": "실패",
    "read": "읽음",
    "cancelled": "취소",
}

LIMIT_PER_DIR = 400          # 폴더가 무한정 커지지 않게 (넘치면 오래된 것부터 done 으로)
_CACHE = {"at": 0.0, "value": None}   # counts() 결과 재사용(화면이 3초마다 부름)


def _dirs() -> dict:
    return {
        "outbox": paths.QUEUE_OUTBOX,
        "inbox": paths.QUEUE_INBOX,
        "done": paths.QUEUE_DONE,
    }


def _ensure():
    for d in _dirs().values():
        os.makedirs(d, exist_ok=True)


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _new_id() -> str:
    return f"{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}"


def _clean_name(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "", str(name or "")) or "msg"


def _path(box: str, mid: str) -> str:
    return os.path.join(_dirs()[box], f"{_clean_name(mid)}.json")


def _write(box: str, msg: dict) -> dict:
    _ensure()
    with open(_path(box, msg["id"]), "w", encoding="utf-8") as f:
        json.dump(msg, f, ensure_ascii=False, indent=2)
    return msg


def _read(path: str) -> dict | None:
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _trim(box: str):
    """오래된 메시지를 done 으로 옮겨 폴더가 무한정 커지지 않게 합니다."""
    try:
        folder = _dirs()[box]
        files = sorted(os.listdir(folder))
        if len(files) <= LIMIT_PER_DIR:
            return
        for name in files[: len(files) - LIMIT_PER_DIR]:
            src = os.path.join(folder, name)
            dst = os.path.join(_dirs()["done"], f"{datetime.now():%Y%m%d-%H%M%S}_{name}")
            try:
                os.replace(src, dst)
            except Exception:
                pass
    except Exception:
        pass


def put(direction: str = "outbox", to: str = "", subject: str = "", body: str = "",
        sender: str = "사장님", kind: str = "message", refs: list | None = None,
        priority: str = "보통") -> dict:
    """큐에 메시지 하나를 남깁니다. (direction: outbox = 피클에게 / inbox = 피클의 답)"""
    box = "inbox" if str(direction).lower().startswith("in") else "outbox"
    msg = {
        "id": _new_id(),
        "direction": box,
        "created_at": _now(),
        "from": sender or ("피클(메인)" if box == "inbox" else "사장님"),
        "to": to or ("사장님" if box == "inbox" else "피클(메인)"),
        "kind": kind or "message",
        "subject": str(subject or "").strip()[:200],
        "body": str(body or "").strip()[:4000],
        "priority": priority or "보통",
        "status": "pending",
        "delivered_at": "",
        "note": "",
        "refs": list(refs or [])[:20],
        "reply_to": "",
    }
    if not msg["subject"] and msg["body"]:
        msg["subject"] = msg["body"].splitlines()[0][:60]
    if not msg["subject"]:
        raise ValueError("제목이나 내용을 하나는 적어 주세요.")
    with LOCK:
        _write(box, msg)
        _trim(box)
        _CACHE["at"] = 0.0
    return msg


def items(direction: str = "outbox", status: str = "", limit: int = 50) -> list[dict]:
    """큐 목록 (최신 순)."""
    box = "inbox" if str(direction).lower().startswith("in") else "outbox"
    _ensure()
    rows = []
    for name in os.listdir(_dirs()[box]):
        if not name.endswith(".json"):
            continue
        data = _read(os.path.join(_dirs()[box], name))
        if not data:
            continue
        if status and data.get("status") != status:
            continue
        rows.append(data)
    rows.sort(key=lambda m: str(m.get("created_at", "")), reverse=True)
    return rows[: max(1, int(limit))]


def pending_out(limit: int = 50) -> list[dict]:
    """피클(메인)이 깨어났을 때 가져갈 '전달 대기' 메시지."""
    return items("outbox", status="pending", limit=limit)


def get(mid: str) -> dict | None:
    for box in ("outbox", "inbox", "done"):
        data = _read(_path(box, mid))
        if data:
            data["_box"] = box
            return data
    return None


def update(mid: str, status: str = "", note: str = "", **extra) -> dict:
    """상태 바꾸기. outbox 에서 찾고, 없으면 inbox 에서 찾습니다."""
    with LOCK:
        for box in ("outbox", "inbox"):
            data = _read(_path(box, mid))
            if not data:
                continue
            if status:
                data["status"] = status
            if note:
                data["note"] = str(note)[:1000]
            if status in ("delivered", "replied", "failed", "read", "cancelled") and not data.get("changed_at"):
                data["changed_at"] = _now()
            for key, value in extra.items():
                if value not in (None, ""):
                    data[key] = value
            _write(box, data)
            _CACHE["at"] = 0.0
            return data
    raise ValueError(f"큐에서 메시지를 찾지 못했습니다: {mid}")


def reply_to(mid: str, body: str, sender: str = "피클(메인)", subject: str = "") -> dict:
    """'전달 대기' 메시지에 답을 달고 inbox 로 넣습니다."""
    origin = get(mid)
    if not origin:
        raise ValueError(f"큐에서 메시지를 찾지 못했습니다: {mid}")
    msg = put("inbox", to=origin.get("from") or "사장님",
              subject=subject or f"답: {origin.get('subject', '')}",
              body=body, sender=sender, kind="reply", refs=[mid])
    msg["reply_to"] = mid
    with LOCK:
        _write("inbox", msg)
    update(mid, status="replied", note=f"답 남김 ({msg['id']})")
    return msg


def counts(ttl: float = 5.0) -> dict:
    """화면이 3초마다 부르므로 5초 동안은 결과를 재사용합니다(파일 읽기 줄이기)."""
    now = time.time()
    cached = _CACHE.get("value")
    if cached is not None and now - _CACHE.get("at", 0) < ttl:
        return cached
    out = {"outbox": 0, "outbox_pending": 0, "inbox": 0, "inbox_pending": 0}
    try:
        for row in items("outbox", limit=1000):
            out["outbox"] += 1
            if row.get("status") == "pending":
                out["outbox_pending"] += 1
        for row in items("inbox", limit=1000):
            out["inbox"] += 1
            if row.get("status") == "pending":
                out["inbox_pending"] += 1
    except Exception:
        pass
    _CACHE.update(at=now, value=out)
    return out


def brief(limit: int = 6) -> dict:
    """화면·상태에 곁들일 요약."""
    return {
        "counts": counts(),
        "pending": pending_out(limit=limit),
        "inbox": items("inbox", limit=limit),
        "people": PEOPLE,
        "note": "큐는 파일로만 쌓입니다. 피클(메인)이 깨어날 때 실제로 전달하며, 큐가 스스로 밖으로 보내지 않습니다.",
        "paths": {"outbox": paths.QUEUE_OUTBOX, "inbox": paths.QUEUE_INBOX},
    }
