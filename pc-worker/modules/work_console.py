"""하루 작업 대화(작업 콘솔) — 말로 시키면 분류 → 확인 → 실행 → 기록.

흐름
1) 지시 문장을 규칙(키워드)으로 분류합니다. (AI 없이도 동작 — 사용량을 쓰지 않습니다)
2) 바로 되돌리기 어려운 일(발행·게시·댓글·신청)은 '확인 대기'로 두고, 사장님이 [실행]을 눌러야 실행합니다.
3) 실행 결과와 증빙(스크린샷 경로·주소)을 같은 대화와 daily/{YYYY-MM-DD}.md 에 남깁니다.

- 실제 실행 함수는 server.py 가 넘겨 줍니다(runner). 이 모듈은 프로그램을 직접 부르지 않습니다.
- 저장 위치: data/console/{날짜}.json (대화 원본), data/console/plans.json (확인 대기), data/daily/{날짜}.md (사람이 읽는 기록)
"""
import json
import os
import re
import threading
import uuid
from datetime import datetime

from . import logs, paths

LOCK = threading.RLock()
MAX_MESSAGES = 400
MAX_PLANS = 60

# --------------------------------------------------------------- 작업 사전
# kind: routine(하루 루틴) · blog_publish(임시저장 글 발행) · soomgo · hotdeal · status · queue · selfupdate
ACTIONS = [
    {"id": "blog_publish", "label": "블로그 발행", "kind": "blog_publish", "confirm": True,
     "desc": "임시저장된 글을 열어 태그를 넣고 실제로 발행합니다.",
     "words": [r"블로그.{0,8}(발행|올려|올리|게시|업로드)", r"글.{0,4}(발행|올려)"]},
    {"id": "blog", "label": "블로그 초안(임시저장)", "kind": "routine", "item": "blog", "mode": "prepare",
     "confirm": False, "desc": "AI 초안 → 스마트에디터 임시저장까지.",
     "words": [r"블로그", r"포스팅", r"글\s*써", r"원고"]},
    {"id": "place", "label": "플레이스 새소식", "kind": "routine", "item": "place", "mode": "auto",
     "confirm": True, "desc": "스마트플레이스에 새소식 1건을 올립니다.",
     "words": [r"플레이스", r"새소식", r"스마트\s*플레이스"]},
    {"id": "daangn", "label": "당근 소식", "kind": "routine", "item": "daangn", "mode": "auto",
     "confirm": True, "desc": "당근 비즈프로필에 동네 소식을 올립니다.",
     "words": [r"당근"]},
    {"id": "tistory", "label": "티스토리 원고", "kind": "routine", "item": "tistory", "mode": "prepare",
     "confirm": True, "desc": "티스토리 '가전백과'에 원고를 넣고 발행 화면까지 갑니다.",
     "words": [r"티스토리"]},
    {"id": "clip", "label": "네이버 클립", "kind": "routine", "item": "clip", "mode": "auto",
     "confirm": True, "desc": "준비된 영상으로 클립을 올립니다.",
     "words": [r"클립"]},
    {"id": "tiktok", "label": "틱톡 초안", "kind": "routine", "item": "tiktok", "mode": "auto",
     "confirm": True, "desc": "준비된 영상을 틱톡 받은편지함 초안으로 보냅니다.",
     "words": [r"틱톡", r"틱톡"]},
    {"id": "publer", "label": "인스타·스레드(Publer)", "kind": "routine", "item": "publer", "mode": "auto",
     "confirm": True, "desc": "Publer에 인스타 릴스·스레드 게시를 준비합니다.",
     "words": [r"인스타", r"릴스", r"스레드", r"퍼블러", r"publer"]},
    {"id": "yt_upload", "label": "유튜브 업로드", "kind": "routine", "item": "yt_upload", "mode": "auto",
     "confirm": True, "desc": "YouTube API로 영상을 올립니다(제목·태그·재생목록).",
     "words": [r"유튜브.{0,10}(업로드|올려|예약)", r"유튜브.{0,6}영상.{0,4}(올|예약)", r"유튜브\s*업로드", r"업로드"]},
    {"id": "yt_comment", "label": "유튜브 댓글", "kind": "routine", "item": "yt_comment", "mode": "auto",
     "confirm": True, "desc": "유튜브에 댓글을 답니다(고정은 스튜디오에서 한 번).",
     "words": [r"고정댓글", r"유튜브.{0,8}댓글"]},
    {"id": "blog_social", "label": "블로그 이웃 소통", "kind": "routine", "item": "blog_social", "mode": "auto",
     "confirm": True, "desc": "내 글 대댓글·이웃 댓글·이웃 신청을 한 번에 합니다(내 이름으로 남습니다).",
     "words": [r"이웃", r"소통", r"대댓글", r"블로그.{0,6}댓글"]},
    {"id": "adpost", "label": "애드포스트 확인", "kind": "routine", "item": "adpost", "mode": "auto",
     "confirm": False, "desc": "애드포스트 수익·검수 상태를 읽어 옵니다(쓰기 없음).",
     "words": [r"애드포스트", r"애드포"]},
    {"id": "monitor", "label": "노출 점검", "kind": "routine", "item": "monitor", "mode": "auto",
     "confirm": False, "desc": "플레이스·블로그·유튜브·카카오맵이 살아 있는지 읽습니다.",
     "words": [r"모니터", r"노출\s*점검", r"전체\s*점검", r"점검해"]},
    {"id": "research", "label": "키워드 리서치", "kind": "routine", "item": "research", "mode": "auto",
     "confirm": False, "desc": "오늘의 키워드·레퍼런스를 찾습니다.",
     "words": [r"리서치", r"키워드"]},
    {"id": "benefit", "label": "무료 체험단 신청", "kind": "routine", "item": "benefit", "mode": "prepare",
     "confirm": True, "desc": "신청 폼을 채우고 제출 화면까지 갑니다.",
     "words": [r"체험단", r"신청"]},
    {"id": "thumbnail", "label": "썸네일 만들기", "kind": "routine", "item": "thumbnail", "mode": "auto",
     "confirm": False, "desc": "사진 위에 굵은 글씨로 1080×1080 썸네일을 만듭니다.",
     "words": [r"썸네일"]},
    {"id": "shorts", "label": "영상 조립", "kind": "routine", "item": "shorts", "mode": "auto",
     "confirm": False, "desc": "대본 → 음성 → 9:16 MP4로 조립합니다.",
     "words": [r"쇼츠", r"영상\s*조립", r"영상\s*만들"]},
    {"id": "soomgo", "label": "숨고 프로필 점검", "kind": "soomgo", "confirm": True,
     "desc": "숨고 고수 프로필을 읽어 옵니다.",
     "words": [r"숨고"]},
    {"id": "hotdeal", "label": "핫딜 찾기", "kind": "hotdeal", "confirm": False,
     "desc": "오늘의 핫딜 후보를 찾습니다(읽기만).",
     "words": [r"핫딜", r"특가"]},
]

SPECIAL = [
    {"id": "status", "label": "오늘 현황", "kind": "status", "confirm": False,
     "words": [r"현황", r"뭐\s*했", r"오늘\s*어때", r"상태\s*어때", r"보고해", r"요약"]},
    {"id": "queue", "label": "피클에게 남기기", "kind": "queue", "confirm": False,
     "words": [r"피클.{0,10}(물어|전달|메시지|말해|남겨|보내|대화)",
               r"(유나|완이|아버지|어머니|장인어른|장모님).{0,8}(물어|전달|물어봐|보내)"]},
    {"id": "selfupdate", "label": "프로그램 수정 제안", "kind": "selfupdate", "confirm": False,
     "words": [r"프로그램.{0,8}(고쳐|수정|바꿔|개선|추가)", r"코드.{0,6}(고쳐|수정)",
               r"기능.{0,6}(추가|넣어)"]},
]

LABEL_BY_ID = {a["id"]: a["label"] for a in ACTIONS + SPECIAL}

# 결과에서 '증빙'으로 남길 키
EVIDENCE_KEYS = ("url", "link", "post_url", "public_url", "video_url", "path", "file", "mp4",
                 "screenshot", "screenshots", "images", "post_id")


# --------------------------------------------------------------- 저장
def _console_dir() -> str:
    os.makedirs(paths.CONSOLE_DIR, exist_ok=True)
    return paths.CONSOLE_DIR


def _day_path(date: str) -> str:
    return os.path.join(_console_dir(), f"{date}.json")


def _today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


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


def _day(date: str = "") -> dict:
    date = date or _today()
    data = _load(_day_path(date), {"date": date, "messages": []})
    data.setdefault("date", date)
    data.setdefault("messages", [])
    return data


def messages(date: str = "", limit: int = 60) -> list[dict]:
    rows = _day(date).get("messages", [])
    return rows[-max(1, int(limit)):]


def add_message(role: str, text: str, **extra) -> dict:
    """role: user(사장님) · console(작업실) · result(실행 결과)"""
    date = _today()
    msg = {"id": uuid.uuid4().hex[:10], "at": _now(), "role": role,
           "text": str(text or ""), **{k: v for k, v in extra.items() if v not in (None, "", [], {})}}
    with LOCK:
        day = _day(date)
        day["messages"].append(msg)
        day["messages"] = day["messages"][-MAX_MESSAGES:]
        _save(_day_path(date), day)
    return msg


def _plans_path() -> str:
    return os.path.join(_console_dir(), "plans.json")


def _plans() -> dict:
    return _load(_plans_path(), {})


def _save_plans(plans: dict):
    keys = sorted(plans)[-MAX_PLANS:]
    _save(_plans_path(), {k: plans[k] for k in keys})


def plan_get(plan_id: str) -> dict | None:
    return _plans().get(plan_id)


def plan_set(plan: dict):
    with LOCK:
        plans = _plans()
        plans[plan["id"]] = plan
        _save_plans(plans)
    return plan


def pending_plans() -> list[dict]:
    rows = [p for p in _plans().values() if p.get("state") == "waiting"]
    rows.sort(key=lambda p: p.get("created_at", ""), reverse=True)
    return rows[:5]


# --------------------------------------------------------------- 분류
def _norm(text: str) -> str:
    return (text or "").strip().lower()


def _hits(action: dict, text: str) -> int:
    score = 0
    for word in action.get("words", []):
        if re.search(word, text):
            score += 1
    return score


def classify(text: str) -> dict:
    """지시 문장 → 할 일 목록. (실행은 하지 않습니다)"""
    t = _norm(text)
    if not t:
        return {"actions": [], "needs_confirm": False, "question": "무엇을 할지 한 줄로 적어 주세요."}

    scored = []
    for action in ACTIONS:
        hit = _hits(action, t)
        if hit:
            scored.append((hit, len(action["label"]), action))
    scored.sort(key=lambda x: (-x[0], -x[1]))

    picked = [a for _s, _l, a in scored]
    # 헷갈리는 짝은 더 구체적인 쪽만 남깁니다.
    ids = {a["id"] for a in picked}

    def _drop(aid):
        nonlocal picked
        picked = [a for a in picked if a["id"] != aid]

    if "blog_publish" in ids:
        _drop("blog")
    if "tistory" in ids:
        _drop("blog")
    if "soomgo" in ids:
        _drop("monitor")
    if "blog_social" in ids:
        _drop("blog")
    if "yt_upload" in ids and "유튜브" not in t and (ids & {"tiktok", "publer", "clip", "tistory", "blog"}):
        _drop("yt_upload")

    special = None
    for action in SPECIAL:
        if _hits(action, t):
            special = action
            break
    if not picked and special:
        picked = [special]
    elif picked and special and special["id"] == "status" and re.search(r"현황|보고해|요약", t):
        picked.insert(0, special)

    needs = [a for a in picked if a.get("confirm")]
    return {
        "actions": [dict(a) for a in picked],
        "needs_confirm": bool(needs),
        "question": "" if picked else "무슨 작업인지 못 알아봤습니다. 아래 예시처럼 적거나, [피클에게 남기기]로 보내 주세요.",
        "raw": text,
    }


SUGGESTIONS = ["오늘 블로그 올려", "플레이스 새소식 올려", "틱톡 초안 보내", "티스토리 원고 넣어",
               "오늘 뭐 했어?", "피클에게 물어봐: 이번 주 유튜브 업로드 일정"]


# --------------------------------------------------------------- 계획 만들기
def make_plan(text: str) -> dict:
    res = classify(text)
    plan = {
        "id": uuid.uuid4().hex[:10],
        "created_at": _now(),
        "text": text,
        "actions": res["actions"],
        "needs_confirm": res["needs_confirm"],
        "state": "waiting" if res["actions"] else "unknown",
        "question": res["question"],
        "result": None,
    }
    if plan["actions"]:
        plan_set(plan)
    return plan


def plan_text(plan: dict) -> str:
    """확인 카드에 보여 줄 한국어 요약."""
    if not plan.get("actions"):
        return plan.get("question") or "무슨 작업인지 못 알아봤습니다."
    lines = []
    for a in plan["actions"]:
        mark = "⚠️ 확인 후 실행" if a.get("confirm") else "▶ 바로 실행"
        desc = f" — {a['desc']}" if a.get("desc") else ""
        lines.append(f"{mark} · {a['label']}{desc}")
    if plan.get("needs_confirm"):
        lines.append("")
        lines.append("되돌리기 어려운 일이라 [실행]을 눌러야 실제로 합니다.")
    return "\n".join(lines)


# --------------------------------------------------------------- 실행
def collect_evidence(result, out: list | None = None, depth: int = 0) -> list:
    """결과 dict/list 에서 주소·경로·스크린샷 같은 증빙만 골라 냅니다."""
    out = out if out is not None else []
    if len(out) >= 10 or depth > 4:
        return out
    if isinstance(result, dict):
        for key, value in result.items():
            if str(key).lower() in EVIDENCE_KEYS and isinstance(value, (str, int, float)):
                text = str(value).strip()
                if text and text not in out and len(text) >= 4:
                    out.append(text[:300])
            elif isinstance(value, (dict, list)):
                collect_evidence(value, out, depth + 1)
    elif isinstance(result, list):
        for row in result[:8]:
            collect_evidence(row, out, depth + 1)
    return out


def _one_line(result) -> str:
    """결과를 한 줄로. 화면에 그대로 보여 줍니다."""
    if result is None:
        return "끝났습니다."
    if isinstance(result, str):
        return result.strip().splitlines()[0][:200] if result.strip() else "끝났습니다."
    if isinstance(result, dict):
        if result.get("ok") is False:
            return f"실패 — {result.get('error') or result.get('reason') or '사유 없음'}"[:200]
        for key in ("message", "note", "summary", "detail", "title", "text"):
            value = result.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip().splitlines()[0][:200]
        if isinstance(result.get("today"), dict):          # 현황
            count = result["today"]
            bits = [f"{k} {v}" for k, v in count.items() if isinstance(v, (int, float)) and v]
            queue = (result.get("queue") or {})
            tail = f" · 피클 전달 대기 {queue.get('outbox_pending', 0)}건" if queue else ""
            return (", ".join(bits[:6]) or "오늘 기록 없음") + tail
        if isinstance(result.get("deals"), list):
            return f"핫딜 후보 {len(result['deals'])}건"
        if isinstance(result.get("path"), str) and result["path"]:
            return f"만들었습니다: {os.path.basename(result['path'])}"
        bits = []
        for key in ("posted", "saved", "count", "total", "drafts", "files", "added"):
            if key in result and isinstance(result[key], (bool, int, float)):
                bits.append(f"{key}={result[key]}")
        if bits:
            return " · ".join(bits)
        return "끝났습니다."
    if isinstance(result, list):
        return f"{len(result)}건"
    return str(result)[:200]


def run_plan(plan: dict, runner) -> dict:
    """runner(action, mode) 를 차례로 부릅니다. 실패해도 다음 일은 계속합니다."""
    plan["state"] = "running"
    plan_set(plan)
    started = _now()
    rows = []
    for action in plan.get("actions", []):
        mode = action.get("mode", "auto")
        try:
            result = runner(action, mode)
            rows.append({"action": action["id"], "label": action["label"], "ok": True,
                         "result": result, "line": _one_line(result),
                         "evidence": collect_evidence(result)})
        except Exception as e:                     # noqa: BLE001 — 한 일이 실패해도 나머지는 진행
            text = str(e)
            rows.append({"action": action["id"], "label": action["label"], "ok": False,
                         "error": text, "line": f"실패 — {text}"[:200], "evidence": []})
            logs.log(f"❌ 작업 대화: {action['label']} 실패 — {text}", level="error")
    ok = all(r["ok"] for r in rows)
    plan["state"] = "done" if ok else "failed"
    plan["finished_at"] = _now()
    plan["result"] = rows
    plan_set(plan)

    text = "\n".join(("✅ " if r["ok"] else "❌ ") + f"{r['label']} — {r['line']}" for r in rows)
    add_message("result", text, plan_id=plan["id"], ok=ok, evidence=_flatten_evidence(rows))
    write_daily(plan, rows, started)
    return {"ok": ok, "results": rows, "text": text}


def _flatten_evidence(rows: list) -> list:
    out = []
    for row in rows:
        for path in row.get("evidence", []):
            if path not in out:
                out.append(path)
    return out[:12]


def cancel_plan(plan_id: str) -> dict:
    plan = plan_get(plan_id)
    if not plan:
        raise ValueError("그 계획을 찾지 못했습니다.")
    plan["state"] = "cancelled"
    plan_set(plan)
    return plan


# --------------------------------------------------------------- daily 기록
def write_daily(plan: dict, rows: list, started: str = ""):
    """사람이 읽는 기록 — data/daily/{오늘}.md 에 덧붙입니다."""
    try:
        os.makedirs(paths.DAILY_DIR, exist_ok=True)
        path = os.path.join(paths.DAILY_DIR, f"{_today()}.md")
        new_file = not os.path.exists(path)
        lines = []
        if new_file:
            lines.append(f"# {_today()} 하루 작업 기록 (PC 작업실)\n")
        lines.append(f"## {started or _now()} · \"{plan.get('text', '')}\"")
        for row in rows:
            lines.append(f"- {'✅' if row['ok'] else '❌'} **{row['label']}** — {row['line']}")
            for ev in row.get("evidence", [])[:5]:
                lines.append(f"  - 증빙: `{ev}`")
        lines.append("")
        with open(path, "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        return path
    except Exception as e:
        logs.log(f"작업 기록(daily)을 쓰지 못했습니다: {e}", level="warn")
        return ""


def daily_md(date: str = "") -> str:
    """오늘(또는 지정 날짜)의 기록 파일 내용. 없으면 빈 글."""
    try:
        path = os.path.join(paths.DAILY_DIR, f"{date or _today()}.md")
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    except Exception:
        return ""


def brief(limit: int = 20) -> dict:
    """화면·상태에 곁들일 요약."""
    return {
        "messages": messages(limit=limit),
        "pending_plans": pending_plans(),
        "suggestions": SUGGESTIONS,
        "labels": LABEL_BY_ID,
        "daily_path": os.path.join(paths.DAILY_DIR, f"{_today()}.md"),
    }
