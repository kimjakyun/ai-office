"""블로그 원고 — [검색 상위노출형] / [홈피드 감성·경험형] 두 가지 모드.

왜 만들었나
  기존 AI 원고는 '검색해서 들어온 사람'에게 맞춘 정보형 글입니다.
  그런데 12-12 '오리나 홈피드' 분석에서, 홈피드(추천 피드)는
  첫 3줄에서 상황을 공감시키고 스크롤을 이어 가게 만드는 경험담형 글이 유리하다고 나왔습니다.

쓰는 법
  - mode=홈피드 : 첫 3줄 훅 + 경험담 흐름(상황 → 원인 → 조치 → 결과) + 사진 위치 표시
  - mode=검색   : 기존 검색 상위노출형(정보·키워드 중심)
  - save=임시저장 을 고르면 네이버 블로그 스마트에디터에 임시저장까지 합니다(발행은 하지 않음).

결과는 제목·본문·태그·사진 설명으로 돌려주고, output/blog/ 에도 남깁니다.
"""
import json
import os
import re
from datetime import datetime

PLUGIN = {
    "id": "blog_homefeed",
    "name": "🪄 홈피드형 블로그 원고",
    "description": "검색 상위노출형과 홈피드 감성·경험형(첫 3줄 스크롤 유도) 중 골라 원고를 만들고 임시저장합니다.",
    "tab": None,
    "fields": [
        {"key": "topic", "label": "주제", "type": "text", "placeholder": "겨울철 에어컨 난방 첫 가동 점검"},
        {"key": "keywords", "label": "꼭 넣을 키워드", "type": "text", "placeholder": "대전 에어컨청소, 유성구"},
        {"key": "mode", "label": "모드(홈피드/검색)", "type": "text", "placeholder": "홈피드"},
        {"key": "tone", "label": "말투", "type": "text", "placeholder": "친근한 전문가"},
        {"key": "photos", "label": "사진 경로(임시저장용, 없어도 됨)", "type": "textarea", "placeholder": "C:\\...\\시공1.jpg"},
        {"key": "save", "label": "임시저장(미리보기/임시저장)", "type": "text", "placeholder": "미리보기"},
    ],
    "action_label": "원고 만들기",
}

HOME_FEED_RULES = (
    "홈피드(추천 피드) 글 규칙:\n"
    "- 첫 3줄이 승부처입니다. 1줄: 고객이 겪는 상황 한 문장(공감). 2줄: 그때 대부분이 하는 실수. 3줄: 이 글에서 알게 될 것.\n"
    "- 첫 3줄은 각각 25자 안쪽, 줄바꿈 그대로. '~에 대해 알아보겠습니다' 같은 도입 금지.\n"
    "- 본문은 실제 출장에서 본 사례처럼 씁니다. 고객 상황 → 원인 → 조치 → 결과(수치·시간·계절) 순서.\n"
    "- '저는 ~했습니다' 1인칭 경험담으로 쓰되, 확인되지 않은 숫자·효과는 지어내지 않습니다.\n"
    "- 문단은 2~3줄. 사진 자리는 [사진 1] 처럼 5~8곳.\n"
    "- 마지막 두 줄: 같은 상황이면 어떻게 상담하면 되는지 + 010-3430-6000.\n"
    "- 태그는 검색용 10개(# 없이)."
)


def _out_dir():
    from modules import paths
    folder = os.path.join(paths.OUTPUT_DIR, "blog")
    os.makedirs(folder, exist_ok=True)
    return folder


def _save(topic, data):
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    name = re.sub(r"[^0-9A-Za-z가-힣]+", "_", topic)[:20]
    path = os.path.join(_out_dir(), f"{stamp}_{name}.json")
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
    except Exception:
        return ""
    return path


def _homefeed(topic, keywords, tone):
    from modules import ai_writer
    prompt = f"""주제: {topic}
꼭 넣을 키워드: {keywords or "(없음)"}
말투: {tone or "친근한 전문가"}

{HOME_FEED_RULES}

아래 JSON 형식으로만 답하세요.
{{
  "title": "제목 30자 안팎 (상황+해결이 드러나게, 낚시 금지, 키워드 1개 포함)",
  "first3": "첫 3줄 (줄바꿈 \\n 으로 정확히 3줄)",
  "body": "본문 (공백 제외 1,600자 안팎, 첫 3줄로 시작, 사진 자리 [사진 1]~[사진 6], 마지막에 상담 안내 010-3430-6000)",
  "tags": ["태그1", "...", "태그10"],
  "photo_notes": ["사진1 설명", "사진2 설명", "사진3 설명", "사진4 설명", "사진5 설명"]
}}
규칙: 태그는 # 없이 10개. 가격은 2in1 17~20만·벽걸이 8만~·스탠드 13만~·4way 15만 범위에서만. 세탁기 청소는 주제가 아니면 언급하지 않음.

{ai_writer.HOOK_RULES}"""
    data = ai_writer._json_block(ai_writer.call_llm(prompt, temperature=0.75))
    body = str(data.get("body") or "").strip()
    first3 = str(data.get("first3") or "").strip()
    if first3 and not body.startswith(first3.split("\n")[0][:12]):
        body = first3 + "\n\n" + body
    return {
        "title": str(data.get("title") or topic).strip()[:80],
        "body": body,
        "tags": [str(t).lstrip("#") for t in (data.get("tags") or [])][:10],
        "photo_notes": [str(p) for p in (data.get("photo_notes") or [])][:10],
        "first3": first3,
    }


def _expand(topic, post, target=1600):
    """분량이 짧으면 같은 흐름을 유지한 채 1,600자 안팎으로 늘립니다(사장님 기준: 공백 제외 1,500자)."""
    from modules import ai_writer
    cur = str(post.get("body") or "")
    prompt = f"""아래 블로그 본문을 '공백 제외 {target}자 안팎'으로 늘려 주세요.
주제: {topic}
지켜야 할 것:
- 첫 3줄과 전체 흐름(상황 → 원인 → 조치 → 결과)은 그대로 유지합니다.
- 문단은 2~3줄씩. 사진 자리 표시([사진 1] 등)도 순서대로 유지합니다.
- 현장에서 본 구체적인 장면(부품 상태·오염 정도·소요 시간·계절 상황)을 보강합니다.
- 확인되지 않은 숫자·가격·효과는 지어내지 않습니다.
- 마지막 상담 안내(010-3430-6000)는 한 번만 남깁니다.

본문:
{cur}

JSON 하나만: {{"body": "늘린 본문"}}"""
    data = ai_writer._json_block(ai_writer.call_llm(prompt, temperature=0.65))
    body = str(data.get("body") or "").strip()
    return body if len(re.sub(r"\s", "", body)) > len(re.sub(r"\s", "", cur)) else cur


def run(fields):
    fields = fields or {}
    topic = str(fields.get("topic") or "").strip()
    if not topic:
        raise ValueError("주제를 넣어 주세요(예: 겨울철 에어컨 난방 첫 가동 점검).")
    mode_raw = str(fields.get("mode") or "홈피드").strip().lower()
    home = not any(k in mode_raw for k in ("검색", "search", "정보형"))
    keywords = str(fields.get("keywords") or "").strip()
    tone = str(fields.get("tone") or "").strip() or "친근한 전문가"
    save_raw = str(fields.get("save") or "").strip().lower()
    do_save = any(k in save_raw for k in ("임시저장", "저장", "draft", "save", "예", "y", "1"))

    if home:
        post = _homefeed(topic, keywords, tone)
        mode_name = "홈피드 감성·경험형"
    else:
        from modules import ai_writer
        post = ai_writer.generate_blog_post(topic, keywords, tone)
        post["first3"] = "\n".join([ln for ln in str(post.get("body", "")).split("\n") if ln.strip()][:3])
        mode_name = "검색 상위노출형"

    body = str(post.get("body") or "").strip()
    if not body:
        raise ValueError("AI가 본문을 만들지 못했습니다. 주제를 조금 더 구체적으로 넣고 다시 눌러 주세요.")
    char_count = len(re.sub(r"\s", "", body))
    if home and char_count < 1200:
        try:
            longer = _expand(topic, {"body": body})
            if longer and len(re.sub(r"\s", "", longer)) > char_count:
                body = longer
                char_count = len(re.sub(r"\s", "", body))
        except Exception:
            pass
    photo_raw = str(fields.get("photos") or "").replace("\n", ",")
    photos = [p.strip().strip('"') for p in photo_raw.split(",") if p.strip()]
    out = {
        "ok": True,
        "mode": mode_name,
        "topic": topic,
        "title": post.get("title", ""),
        "body": body,
        "tags": post.get("tags", []),
        "photo_notes": post.get("photo_notes", []),
        "first3": post.get("first3", ""),
        "char_count": char_count,
        "saved": False,
    }
    if do_save:
        try:
            from modules import naver_blog
            res = naver_blog.write_post(out["title"], body, out["tags"], photos, mode="draft")
            out["saved"] = bool((res or {}).get("ok"))
            out["save_note"] = (res or {}).get("message") or ("임시저장했습니다." if out["saved"]
                                                             else "임시저장에 실패했습니다.")
            out["save_url"] = (res or {}).get("url", "")
        except Exception as e:
            out["save_note"] = f"임시저장 실패: {str(e)[:160]}"
    out["path"] = _save(topic, out)
    out["message"] = (f"{mode_name} · {char_count}자 · 태그 {len(out['tags'])}개"
                      + (" · 임시저장 완료" if out["saved"] else ""))
    try:
        from modules import logs
        logs.log(f"✍️ {mode_name} 원고: {out['title'][:40]} ({char_count}자)")
    except Exception:
        pass
    return out


def state():
    try:
        rows = sorted(os.listdir(_out_dir()), reverse=True)[:5]
    except Exception:
        rows = []
    return {"안내": "홈피드형(경험담)과 검색형(정보) 중 골라 원고를 만듭니다.", "최근": rows[:3]}
