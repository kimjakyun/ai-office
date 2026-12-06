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
규칙: 태그는 # 없이 10개. 같은 말 반복 금지. 가격은 2in1 17~20만·벽걸이 8만~·스탠드 13만~·4way 15만 범위에서만 언급. 세탁기 청소는 하지 않는다고 쓰지 말 것(주제가 아니면 언급 금지)."""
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
  "body": "4~6문장, 200~350자. 지역(대전·세종)과 증상, 해결(분해세척), 상담 010-3430-6000 포함",
  "tags": ["태그1", "태그2", "태그3", "태그4", "태그5"]
}}
과장·최상급 표현 금지."""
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
}}"""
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
규칙: 전체 35~45초(5~7문장). 첫 문장에서 바로 궁금증/갈등. 마지막은 질문으로. 유효한 JSON만."""
    return _json_block(call_llm(prompt))


def test_connection() -> dict:
    try:
        answer = call_llm("'연결 확인'이라고만 답하세요.", temperature=0)
        return {"ok": True, "answer": answer[:80]}
    except Exception as e:
        return {"ok": False, "error": str(e)}
