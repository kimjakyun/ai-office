"""영상 분석 → 쇼츠 조립에 '바로 적용'한 규칙을 한 파일로 모읍니다 (v2.9).

`data/applied_rules.json` 하나만 봅니다.
- 영상 분석 결과에서 뽑은 후킹·자막·편집 템포 규칙을 저장합니다(최대 12개, 최근 것이 앞).
- `🎬 쇼츠 조립` 탭의 [✨ AI로 후킹·대본 자동 작성] 과 `ai_writer.generate_maker_script()` 가
  이 파일을 읽어 프롬프트에 넣습니다. 그래서 분석 → 적용 → 대본이 한 줄로 이어집니다.
- 파일이 깨져도 화면·조립은 그대로 돌아야 하므로 읽기는 조용히 빈 값으로 돌려줍니다.
"""
import json
import os
from datetime import datetime

from . import logs, paths

FILE_NAME = "applied_rules.json"
MAX_RULES = 12
MAX_AGE_DAYS_NOTICE = 30          # 이보다 오래된 규칙은 '오래됨'으로 표시만 하고 계속 씁니다


def rules_path() -> str:
    return os.path.join(paths.DATA_DIR, FILE_NAME)


def _blank() -> dict:
    return {"version": 1, "updated_at": "", "rules": [], "sources": []}


def load() -> dict:
    """저장된 규칙. 파일이 없거나 깨졌으면 빈 규칙을 돌려줍니다."""
    try:
        with open(rules_path(), "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return _blank()
        data.setdefault("version", 1)
        data.setdefault("updated_at", "")
        if not isinstance(data.get("rules"), list):
            data["rules"] = []
        if not isinstance(data.get("sources"), list):
            data["sources"] = []
        return data
    except Exception:
        return _blank()


def save(data: dict) -> dict:
    os.makedirs(paths.DATA_DIR, exist_ok=True)
    data = dict(data or {})
    data["version"] = 1
    data["updated_at"] = datetime.now().isoformat(timespec="seconds")
    tmp = rules_path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, rules_path())
    return data


def active_rules(limit: int = MAX_RULES) -> list[dict]:
    return [r for r in load().get("rules", []) if isinstance(r, dict)][:limit]


def prompt_block(limit: int = MAX_RULES) -> str:
    """AI 프롬프트에 넣을 '적용 중인 규칙' 글. 규칙이 없으면 빈 문자열."""
    rows = active_rules(limit)
    if not rows:
        return ""
    lines = ["[영상 분석에서 적용한 규칙 — 이번 대본에 반드시 반영]"]
    for i, r in enumerate(rows, 1):
        title = (r.get("source_title") or "").strip()
        label = f" ({r.get('platform') or ''}{' · ' + title[:30] if title else ''})" if (r.get("platform") or title) else ""
        lines.append(f"{i}. [{r.get('kind') or '규칙'}] {r.get('text') or ''}{label}")
    lines.append("규칙끼리 부딪히면 위(최근) 것을 따릅니다. 억지로 끼워 넣지 말고, 맞는 것만 씁니다.")
    return "\n".join(lines)


def _clean(text: str, limit: int = 160) -> str:
    text = " ".join(str(text or "").split())
    return text[:limit].strip(" .,·-")


def rules_from_analysis(result: dict) -> list[dict]:
    """영상 분석 결과(result.json)에서 쇼츠 조립에 바로 쓸 규칙만 뽑습니다.

    - 후킹: 첫 5초 문구·유형·왜 멈추게 되는지
    - 자막: 스타일·호흡·예시
    - 편집 템포: 편집·연출 특징(프레임 분석에서 나온 것)
    - 성공 요인 중 '그대로/응용' 가능한 것
    - 우리 채널 적용 포인트 중 쇼츠 채널(유자몽만물·1분컷·명품실속상회 등) 관련
    """
    video = result.get("video") or {}
    a = result.get("analysis") or {}
    platform = video.get("platform") or ""
    source_title = video.get("title") or ""
    out: list[dict] = []

    def add(kind: str, text: str, weight: int = 5):
        text = _clean(text)
        if text:
            out.append({"kind": kind, "text": text, "weight": weight,
                        "platform": platform, "source_title": source_title,
                        "source_url": video.get("url") or ""})

    hook = a.get("hook") or {}
    if hook.get("first_5s"):
        add("후킹", f"첫 2줄 후킹은 이런 방식으로: \"{_clean(hook.get('first_5s'), 60)}\""
            + (f" ({hook.get('type')})" if hook.get("type") else ""), 9)
    if hook.get("why"):
        add("후킹", f"멈추게 하는 이유: {hook.get('why')}", 7)
    if hook.get("strength") in ("강", "보통"):
        add("후킹", f"후킹 강도 {hook.get('strength')} — 문구를 짧고 숫자·손해가 보이게", 4)

    cap = a.get("captions") or {}
    if cap.get("style"):
        add("자막", f"자막 스타일: {cap.get('style')}", 8)
    if cap.get("pacing"):
        add("자막", f"말 속도·호흡: {cap.get('pacing')}", 6)
    for ex in (cap.get("examples") or [])[:2]:
        add("자막 예", f"이런 문구를 참고: \"{_clean(ex, 40)}\"", 5)

    edit = a.get("edit") or {}
    if edit.get("tempo"):
        add("편집", f"편집 템포: {edit.get('tempo')}", 7)
    if edit.get("cuts"):
        add("편집", f"컷 구성: {edit.get('cuts')}", 6)
    if edit.get("effects"):
        add("편집", f"효과·전환: {edit.get('effects')}", 4)

    for f in (a.get("success_factors") or [])[:3]:
        if str(f.get("copyable") or "") in ("그대로", "응용") and f.get("factor"):
            add("성공 요인", f"{f.get('factor')} — {f.get('evidence') or ''}", 5)

    for ap in (a.get("apply") or [])[:4]:
        channel = ap.get("channel") or ""
        if not ap.get("what"):
            continue
        add("적용", f"[{channel}] {ap.get('what')}" + (f" — {ap.get('how')}" if ap.get("how") else ""), 6)

    # 같은 글은 한 번만(최근 것이 위로)
    seen, rows = set(), []
    for r in out:
        key = r["text"]
        if key in seen:
            continue
        seen.add(key)
        rows.append(r)
    return rows[:MAX_RULES]


def apply_analysis(result: dict) -> dict:
    """분석 결과를 규칙 파일에 '적용'합니다. 기존 규칙은 뒤로 밀고 새 규칙을 앞에 둡니다."""
    video = result.get("video") or {}
    new_rules = rules_from_analysis(result)
    if not new_rules:
        return {"ok": False, "message": "적용할 규칙을 찾지 못했습니다. AI 분석이 끝난 영상인지 확인해 주세요.",
                "rules": active_rules()}
    data = load()
    keep = [r for r in data.get("rules", []) if isinstance(r, dict)
            and r.get("text") not in {x["text"] for x in new_rules}]
    data["rules"] = (new_rules + keep)[:MAX_RULES]
    source = {"at": datetime.now().isoformat(timespec="seconds"),
              "platform": video.get("platform") or "",
              "title": video.get("title") or "",
              "url": video.get("url") or "",
              "count": len(new_rules)}
    data["sources"] = ([source] + [s for s in data.get("sources", [])
                                   if isinstance(s, dict) and s.get("url") != source["url"]])[:20]
    save(data)
    logs.log(f"🔗 영상 분석 규칙 {len(new_rules)}개를 쇼츠 조립에 적용했습니다"
             f" ({video.get('platform') or '영상'} · {str(video.get('title') or '')[:30]})")
    return {"ok": True, "applied": len(new_rules), "rules": active_rules(),
            "updated_at": data.get("updated_at"), "source": source}


def summary() -> dict:
    """화면·`/api/state`에 내려보낼 요약."""
    data = load()
    rows = [r for r in data.get("rules", []) if isinstance(r, dict)]
    return {"count": len(rows), "updated_at": data.get("updated_at", ""),
            "rules": rows[:MAX_RULES], "sources": (data.get("sources") or [])[:5],
            "path": rules_path()}


def clear() -> dict:
    save(_blank())
    logs.log("🧹 쇼츠 조립 적용 규칙을 비웠습니다.")
    return summary()
