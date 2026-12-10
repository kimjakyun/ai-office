"""AI 글 생성 (OpenAI 호환 API: APInex·OpenAI 등).

우리 블로그 기준을 프롬프트 기본값으로 넣었습니다.
- 제목 25자 안팎, 공백 제외 1,500자 안팎
- 모바일에서 읽기 좋게 문단 2~3줄
- 사진 위치는 [사진 1] [사진 2] 처럼 짧게
- 태그 10개(# 없이 저장, 화면에서 # 붙여 표시)
"""
import json
import re

import requests

from . import config, logs

SYSTEM = (
    "당신은 대전·세종 에어컨·냉난방기 분해세척 전문 업체 '반짝반짝홈케어'의 블로그 작가입니다. "
    "과장 없이 실제 시공 경험을 아는 사람처럼, 검색해서 들어온 고객이 바로 도움이 되는 정보를 씁니다. "
    "AI가 쓴 티가 나는 상투적 도입부('~에 대해 알아보겠습니다')를 쓰지 않습니다."
)

# 첫 줄 훅 — 가격을 다루는 글은 숫자를 그대로 보여 줍니다(사장님 확정 2026-12-06).
HOOK_RULES = (
    "첫 줄 훅 규칙:\n"
    "- 가격을 다루는 글(명품·가전·할인·체험단·구매 후기)은 첫 줄에 '정가 129,000원 → 할인가 89,000원 (40,000원 차이)' 처럼 "
    "정가·할인가·차이를 한 줄로 보여 줍니다. 숫자는 확인된 값만 쓰고, 모르면 금액을 지어내지 말고 '가격 확인 필요'라고 씁니다.\n"
    "- 가격이 없는 주제에는 억지로 가격을 붙이지 않습니다.\n"
    "- 첫 줄은 20자 안팎, 숫자와 손해/이득이 한눈에 보이게. '~에 대해 알아보겠습니다' 금지."
)

# 스레드(Threads) — 본문에 외부 링크를 넣지 않고 댓글·프로필로 돌립니다(사장님 확정 2026-12-06).
THREAD_RULES = (
    "스레드 글 규칙:\n"
    "- 본문에 외부 링크(http…)를 넣지 않습니다. 링크는 첫 댓글이나 프로필 링크로만 안내합니다.\n"
    "- 본문은 3~5문장. 첫 문장이 훅이고, 마지막 문장은 '자세한 링크는 댓글에' 같은 짧은 안내.\n"
    "- 해시태그는 2개 이하."
)


def _cfg():
    return config.load_config()


def call_llm(prompt: str, system: str = SYSTEM, temperature: float = 0.7) -> str:
    cfg = _cfg()
    llm = cfg.get("llm", {})
    base_url = (llm.get("base_url") or "").rstrip("/")
    api_key = (llm.get("api_key") or "").strip()
    model = (llm.get("model") or "gpt-4o-mini").strip()
    if not api_key:
        raise ValueError("AI API 키가 없습니다. [설정] 탭에서 키를 저장해 주세요.")
    if not base_url:
        raise ValueError("AI API 주소가 비어 있습니다. [설정] 탭에서 확인해 주세요.")

    resp = requests.post(
        f"{base_url}/chat/completions",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={
            "model": model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            "temperature": temperature,
        },
        timeout=120,
    )
    if resp.status_code >= 400:
        raise RuntimeError(f"AI 서버 오류 {resp.status_code}: {resp.text[:200]}")
    data = resp.json()
    return data["choices"][0]["message"]["content"].strip()


def _json_block(raw: str) -> dict:
    raw = raw.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```[a-zA-Z]*\n?", "", raw)
        raw = re.sub(r"\n?```$", "", raw)
    start, end = raw.find("{"), raw.rfind("}")
    if start >= 0 and end > start:
        raw = raw[start:end + 1]
    return json.loads(raw)


def generate_blog_post(topic: str, keywords: str = "", tone: str = "친근한 전문가") -> dict:
    topic = (topic or "").strip()
    if not topic:
        raise ValueError("주제를 입력해 주세요.")
    prompt = f"""주제: {topic}
꼭 넣을 키워드: {keywords or "(없음)"}
말투: {tone}

아래 JSON 형식으로만 답하세요.
{{
  "title": "25자 안팎 제목 (지역+증상/상황+해결이 드러나게, 낚시 금지)",
  "body": "본문 (공백 제외 1,500자 안팎). 문단은 2~3줄씩. 사진 넣을 자리에 [사진 1] [사진 2] [사진 3] 처럼 표시. 마지막에 상담 안내 010-3430-6000 한 줄.",
  "tags": ["태그1", "...", "태그10"],
  "photo_notes": ["사진1 설명", "사진2 설명", "사진3 설명"]
}}
규칙: 태그는 # 없이 10개. 같은 말 반복 금지. 가격은 2in1 17~20만·벽걸이 8만~·스탠드 13만~·4way 15만 범위에서만 언급. 세탁기 청소는 하지 않는다고 쓰지 말 것(주제가 아니면 언급 금지).

{HOOK_RULES}"""
    post = _json_block(call_llm(prompt))
    post["tags"] = [t.lstrip("#") for t in post.get("tags", [])][:10]
    post["char_count"] = len(re.sub(r"\s", "", post.get("body", "")))
    logs.log(f"✍️ 블로그 초안 생성: {post.get('title', '')} (공백 제외 {post['char_count']}자)")
    return post


def generate_place_news(topic: str, season_hint: str = "") -> dict:
    prompt = f"""스마트플레이스 '새소식'에 올릴 짧은 글을 JSON으로만 써 주세요.
주제: {topic}
시즌 힌트: {season_hint or "겨울철 난방기 첫 가동"}

{{
  "title": "20자 안팎 제목",
  "body": "4~6문장, 200~350자. 첫 줄은 숫자·상황이 보이는 훅. 지역(대전·세종)과 증상, 해결(분해세척), 상담 010-3430-6000 포함",
  "tags": ["태그1", "태그2", "태그3", "태그4", "태그5"]
}}
과장·최상급 표현 금지.

{HOOK_RULES}"""
    data = _json_block(call_llm(prompt))
    data["tags"] = [t.lstrip("#") for t in data.get("tags", [])][:10]
    logs.log(f"📣 새소식 초안 생성: {data.get('title', '')}")
    return data


def generate_tistory_post(topic: str) -> dict:
    prompt = f"""티스토리 '가전백과'에 올릴 정보성 글을 JSON으로만 써 주세요.
주제: {topic}
{{
  "title": "30자 안팎 제목",
  "body": "1,200자 이상. 소제목 3개 포함. 생활가전·전기세·에러코드처럼 검색으로 들어온 사람이 바로 쓰는 정보.",
  "tags": ["태그1", "...", "태그8"]
}}

{HOOK_RULES}"""
    data = _json_block(call_llm(prompt))
    data["tags"] = [t.lstrip("#") for t in data.get("tags", [])][:10]
    return data


def generate_shorts_script(topic: str, channel_type: str = "30s_issue") -> dict:
    prompt = f"""주제: {topic}
유형: {channel_type}
유튜브 쇼츠 대본을 JSON으로만 써 주세요.
{{
  "title": "50자 이내 제목 (후킹+핵심)",
  "description": "설명란 3줄 + #해시태그",
  "hook": "첫 2초에 띄울 4~8자 큰 글씨",
  "scenes": [
    {{"narration": "1~2초 첫 문장", "caption": "화면 자막 (12자 이내)"}},
    {{"narration": "...", "caption": "..."}}
  ]
}}
규칙: 전체 35~45초(5~7문장). 첫 문장에서 바로 궁금증/갈등. 마지막은 질문으로. 유효한 JSON만.

{HOOK_RULES}"""
    return _json_block(call_llm(prompt))


def generate_maker_script(topic: str, points: str = "", channel: str = "") -> dict:
    """🎬 쇼츠 조립 탭의 [AI로 후킹·대본 자동 작성].

    주제·상품명·핵심 포인트만 받아
    - 상단 후킹 **2줄** (0~2초 노란 글씨, 한 줄 14자 안쪽)
    - 하단 대본 **4~6줄** (줄바꿈 = 자막 한 장, 한 줄 10~16자)
    을 만들어 입력칸에 그대로 넣습니다.
    `data/applied_rules.json`(영상 분석에서 [쇼츠 조립에 바로 적용]한 규칙)이 있으면 프롬프트에 반영합니다.
    """
    from . import applied_rules

    topic = (topic or "").strip()
    if not topic:
        raise ValueError("주제나 상품명을 입력해 주세요.")
    rules = applied_rules.prompt_block()
    rules_count = len(applied_rules.active_rules())
    prompt = f"""주제·상품: {topic}
핵심 포인트(사장님 메모): {points or '(없음)'}
올릴 채널: {channel or '(정하지 않음)'}

{rules}

30~40초 세로 쇼츠(9:16) 대본을 JSON으로만 써 주세요.
{{
  "hook": "상단 후킹 2줄. 줄바꿈(\\n)으로 나누고 한 줄 14자 안쪽. 첫 2초에 노란 굵은 글씨로 뜸",
  "script": "하단 자막 대본. 줄바꿈(\\n)으로 4~6줄. 한 줄 10~16자. 말로 읽었을 때 30~40초",
  "title": "업로드 제목 한 줄(선택)",
  "tags": ["해시태그1", "...", "해시태그6"]
}}
규칙:
- 첫 줄에서 바로 궁금증·손해·숫자를 던집니다. '알아보겠습니다' 금지.
- 대본은 사람이 말하듯 짧게. 한 줄에 한 가지 내용만.
- 확인되지 않은 숫자·가격·효과는 지어내지 말고 빼거나 '확인 필요'로.
- 이모지·따옴표·마크다운 없이 글자만."""
    data = _json_block(call_llm(prompt, temperature=0.8))
    hook = str(data.get("hook") or "").replace("\\n", "\n").strip()
    script = str(data.get("script") or "").replace("\\n", "\n").strip()
    hook_lines = [l.strip() for l in hook.split("\n") if l.strip()][:2]
    script_lines = [l.strip() for l in script.split("\n") if l.strip()]
    if not hook_lines or not script_lines:
        raise ValueError("AI가 후킹·대본을 만들지 못했습니다. 주제를 조금 더 구체적으로 넣고 다시 눌러 주세요.")
    out = {"hook": "\n".join(hook_lines), "script": "\n".join(script_lines[:6]),
           "title": str(data.get("title") or "").strip(),
           "tags": [str(t).lstrip("#") for t in (data.get("tags") or [])][:8],
           "rules_used": rules_count}
    logs.log(f"✨ 쇼츠 AI 대본 생성: {topic[:30]} (후킹 {len(hook_lines)}줄 · 대본 {len(script_lines[:6])}줄"
             + (f" · 적용 규칙 {rules_count}개 반영)" if rules_count else ")"))
    return out


def generate_thread_post(topic: str, keywords: str = "") -> dict:
    """인스타 릴스·스레드에 올릴 짧은 글. 본문에 링크를 넣지 않고 댓글용 링크를 따로 돌려줍니다."""
    topic = (topic or "").strip()
    if not topic:
        raise ValueError("스레드 주제를 입력해 주세요.")
    prompt = f"""주제: {topic}
꼭 넣을 키워드: {keywords or "(없음)"}

인스타그램 릴스·스레드에 올릴 글을 JSON으로만 써 주세요.
{{
  "hook": "첫 줄/영상 첫 화면에 띄울 12자 안팎",
  "body": "3~5문장 본문 (첫 문장이 훅, 마지막은 '자세한 건 댓글에' 안내). 링크는 넣지 않음",
  "link_comment": "첫 댓글에 넣을 한 줄 (링크가 있으면 링크 + 짧은 설명, 없으면 빈 문자열)",
  "tags": ["태그1", "태그2"]
}}

{THREAD_RULES}

{HOOK_RULES}"""
    data = _json_block(call_llm(prompt))
    data["body"] = re.sub(r"https?://\S+", "", data.get("body", "")).strip()
    data["tags"] = [t.lstrip("#") for t in data.get("tags", [])][:5]
    logs.log(f"🧵 스레드 초안 생성: {data.get('hook', '')}")
    return data


SOCIAL_SYSTEM = (
    "당신은 대전·세종 에어컨·냉난방기 분해세척 업체 '반짝반짝홈케어' 사장님이 블로그에 직접 남기는 댓글을 대신 씁니다. "
    "실제 사람이 짧게 남기는 말투로 씁니다. '좋은 글 잘 봤습니다', '포스팅 잘 보고 갑니다' 같은 뻔한 인사는 쓰지 않습니다. "
    "가게 홍보·전화번호·링크·가격 안내는 넣지 않습니다. 이모지는 쓰지 않거나 한 개까지만 씁니다."
)


def _short_social(raw: str, max_len: int) -> str:
    """AI가 준 댓글을 한두 문장짜리 한 줄로 다듬습니다."""
    text = (raw or "").strip()
    text = re.sub(r"^```[a-zA-Z]*\n?|\n?```$", "", text).strip()
    text = text.strip('"').strip("'").strip()
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"[\r\n\t]+", " ", text)
    text = re.sub(r"\s{2,}", " ", text).strip()
    if len(text) > max_len:
        cut = text[:max_len]
        idx = max(cut.rfind("다."), cut.rfind("요."), cut.rfind("죠."), cut.rfind(". "))
        text = cut[:idx + 2].strip() if idx > max_len * 0.5 else cut.rstrip() + "…"
    return text


def generate_comment_reply(post_title: str, post_excerpt: str, comment_text: str,
                           commenter: str = "") -> str:
    """내 글에 달린 댓글에 사장님이 다는 대댓글(한두 문장)."""
    comment_text = (comment_text or "").strip()
    if not comment_text:
        raise ValueError("대댓글을 달 댓글 내용이 없습니다.")
    prompt = f"""내 블로그 글
제목: {post_title or "(제목 없음)"}
본문 요약: {(post_excerpt or "(본문을 읽지 못함)")[:700]}

이 글에 {commenter or "독자"} 님이 남긴 댓글:
\"{comment_text[:300]}\"

이 댓글에 사장님이 직접 답글을 답니다.
- 질문이면 그 질문에 실제로 답합니다(모르는 수치·일정은 지어내지 않고 '확인해서 알려드리겠다' 정도로).
- 칭찬·후기면 그 사람이 짚은 부분을 그대로 언급하며 짧게 고마움을 전합니다.
- 한두 문장, 100자 안팎. 반말 아닌 친근한 존댓말(예: '~네요', '~드릴게요').
- 인사말로 시작하지 말고 바로 본론. 따옴표·해시태그·링크·전화번호 없이 답변 문장만."""
    return _short_social(call_llm(prompt, system=SOCIAL_SYSTEM, temperature=0.85), 140)


def generate_neighbor_comment(post_title: str, post_excerpt: str, author: str = "") -> str:
    """이웃 블로거의 글에 다는 댓글(한두 문장, 글 내용을 구체적으로 짚기)."""
    prompt = f"""이웃 블로거의 글
제목: {post_title or "(제목 없음)"}
본문: {(post_excerpt or "")[:900]}

이 글에 댓글을 남깁니다.
- 글에서 실제로 나온 소재(장소·메뉴·숫자·상황·느낌) 하나를 콕 집어 언급합니다.
- 그 글을 읽고 든 생각이나 내 경험을 한 줄 덧붙입니다.
- '잘 봤습니다', '좋은 정보 감사합니다' 같은 뻔한 인사 금지.
- 1~2문장, 80자 안팎. 상대를 '님'으로 부르지 말고 문장으로만.
- 우리 가게 이름·전화번호·홍보·링크는 절대 넣지 않습니다. 따옴표 없이 문장만."""
    return _short_social(call_llm(prompt, system=SOCIAL_SYSTEM, temperature=0.9), 110)


def generate_neighbor_greeting(blog: str = "", title: str = "", mutual: bool = False) -> str:
    """이웃/서로이웃 신청할 때 넣는 한 줄 인사말."""
    prompt = f"""네이버 블로그 이웃 신청 인사말을 한 줄 씁니다.
상대 블로그 아이디: {blog or "(모름)"}
최근 글 제목: {title or "(모름)"}
신청 종류: {"서로이웃" if mutual else "이웃"}

- 40~70자, 한 문장 또는 두 문장.
- 반짝반짝홈케어(대전·세종 에어컨청소) 사장님이 같은 지역에서 활동하며 인사하는 느낌.
- 영업·홍보 문구, 전화번호, 링크, '맞이웃 부탁' 같은 상투적 부탁은 넣지 않습니다.
- 따옴표 없이 인사말 문장만."""
    return _short_social(call_llm(prompt, system=SOCIAL_SYSTEM, temperature=0.7), 100)


def test_connection() -> dict:
    try:
        answer = call_llm("'연결 확인'이라고만 답하세요.", temperature=0)
        return {"ok": True, "answer": answer[:80]}
    except Exception as e:
        return {"ok": False, "error": str(e)}
