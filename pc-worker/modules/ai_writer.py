import json
import os
import requests

CONFIG_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config.json")


def load_config() -> dict:
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {
        "llm_base_url": "https://api.apinex.bond/v1",
        "llm_api_key": "",
        "llm_model": "gpt-4o-mini",
        "tts_voice": "ko-KR-InJoonNeural",
        "blog_mode": "draft",
        "schedule_enabled": False,
        "schedule_blog_time": "06:00",
        "schedule_shorts_time": "07:00",
    }


def save_config(cfg: dict):
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def call_llm(prompt: str, system: str = "당신은 한국어 마케팅 및 콘텐츠 전문 작가입니다.") -> str:
    cfg = load_config()
    base_url = cfg.get("llm_base_url", "").rstrip("/")
    api_key = cfg.get("llm_api_key", "").strip()
    model = cfg.get("llm_model", "gpt-4o-mini").strip()

    if not api_key:
        raise ValueError("LLM API 키가 설정되지 않았습니다. 상단 [설정]에서 API 키를 저장해 주세요.")

    url = f"{base_url}/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.7,
    }
    resp = requests.post(url, headers=headers, json=payload, timeout=90)
    resp.raise_for_status()
    data = resp.json()
    return data["choices"][0]["message"]["content"].strip()


def generate_blog_post(topic: str, style: str = "naver") -> dict:
    if style == "tistory":
        prompt = f"""주제: {topic}
티스토리 블로그용 정보성 글을 JSON으로만 작성해 주세요.
형식:
{{
  "title": "클릭하고 싶은 제목",
  "html": "<p>...</p><h2>...</h2><p>...</p>",
  "tags": ["태그1", "태그2", "태그3", "태그4", "태그5"]
}}
규칙: 한국어, 실용적이고 구체적인 정보 위주, 1200자 이상, HTML 태그만 본문에 사용."""
    else:
        prompt = f"""주제: {topic}
네이버 블로그용 글을 JSON으로만 작성해 주세요.
형식:
{{
  "title": "검색에 잘 걸리는 자연스러운 제목",
  "body": "본문 내용 (줄바꿈 포함, 문단마다 읽기 쉽게 2~3줄씩 끊어서 작성)",
  "tags": ["태그1", "태그2", "태그3", "태그4", "태그5", "태그6", "태그7", "태그8", "태그9", "태그10"]
}}
규칙: 과장/스팸 금지, 실제 경험담처럼 자연스럽고 신뢰감 있는 톤, 1000자 이상."""

    raw = call_llm(prompt)
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1]
        if raw.endswith("```"):
            raw = raw[:-3]
    return json.loads(raw.strip())


def generate_shorts_script(topic: str, channel_type: str = "30s_issue") -> dict:
    prompt = f"""주제: {topic}
유형: {channel_type}
유튜브 쇼츠 대본을 JSON으로만 작성해 주세요.
형식:
{{
  "title": "유튜브 쇼츠 제목 (50자 이내, 후킹+핵심)",
  "description": "설명란 3줄 요약 및 해시태그",
  "hook": "상단 고정 2줄 후킹 문구 (첫 2초용)",
  "scenes": [
    {{"narration": "첫 문장 (2~3초 분량)", "caption": "화면 하단 짧은 자막"}},
    {{"narration": "둘째 문장", "caption": "화면 하단 짧은 자막"}},
    {{"narration": "셋째 문장", "caption": "화면 하단 짧은 자막"}},
    {{"narration": "넷째 문장", "caption": "화면 하단 짧은 자막"}},
    {{"narration": "마무리 질문/유도 문장", "caption": "여러분 생각은 어떤가요?"}}
  ]
}}
규칙:
- 첫 문장 1~2초 안에 '당신/우리' 시점으로 바로 핵심 갈등이나 궁금증을 던질 것.
- 전체 나레이션 길이는 35~45초 분량(약 5~7문장).
- 반드시 유효한 JSON만 출력할 것."""

    raw = call_llm(prompt)
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1]
        if raw.endswith("```"):
            raw = raw[:-3]
    return json.loads(raw.strip())
