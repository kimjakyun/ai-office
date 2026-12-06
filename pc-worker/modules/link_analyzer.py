"""링크(유튜브·웹페이지)를 읽고, 우리 채널 관점의 '적용 회의'를 거쳐 실행안·초안을 만듭니다.

흐름
1) 링크 종류 판별 → 유튜브면 제목·설명·자막, 일반 웹페이지면 본문 글을 뽑습니다.
   (유튜브 자막은 공개 페이지에서 유료 도구 없이 가져옵니다. 막히면 제목·설명만으로 봅니다)
2) 설정에 저장된 AI 키(ai_writer.call_llm, OpenAI 호환)로 역할 3명(기획·제작·수익화) 회의를 돌립니다.
3) 적용안·보류안과 바로 쓸 프롬프트/규칙/초안을 data/applied_ideas/ 아래에 파일로 남깁니다.
4) AI 키가 없어도 뽑은 내용을 그대로 복사해 피클에게 보낼 수 있는 문구를 함께 만듭니다.

이 모듈은 읽기만 합니다(링크를 읽고, 내 PC 폴더에 결과를 씁니다).
"""
import json
import os
import re
from datetime import datetime
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlsplit

import requests

from . import ai_writer, logs, paths

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
TIMEOUT = 25
MAX_TEXT = 20000          # 저장하는 본문 길이
MAX_PROMPT_TEXT = 7000    # AI에게 보내는 본문 길이

OUR_ASSETS = (
    "본업: 대전·세종 에어컨·냉난방기 분해세척 '반짝반짝홈케어' (블로그·스마트플레이스·클립·당근·티스토리)\n"
    "유튜브: 유자몽만물(만물 리뷰) · 마음뭉클(감동 스토리) · 1분컷시네마(영화 요약 50~55초) · 웹툰극장 · "
    "원피스극장 · 인생 한 페이지 · 오늘의 30초 이슈 · Warm Note Café · Velvet Lyric Café(음악) · 명품실속상회(WDRB PICK)\n"
    "운영: 피클(AI 비서) 7명이 채널·제작을 나눠 맡고 사장님이 최종 결정. 무료 도구 우선, 유료는 사장님 확인 후.\n"
    "프로그램: pc-worker (이 노트북 대시보드. 하루 루틴·업로드·점검·쇼츠 조립)"
)

MEETING_SYSTEM = (
    "당신은 '반짝반짝홈케어' 사장님의 AI 비서실 회의 진행자입니다. "
    "링크에서 뽑은 남의 콘텐츠를 우리 채널·업무에 적용할지 냉정하게 따집니다. "
    "과장하지 않고, 확인하지 못한 것은 '확인 필요'라고 씁니다. 실제 시청자가 끝까지 보는지를 기준으로 판단합니다."
)


# ---------------------------------------------------------------- 링크 읽기
class _TextParser(HTMLParser):
    """HTML에서 화면에 보이는 글만 뽑습니다(스크립트·스타일 제외)."""

    SKIP = {"script", "style", "noscript", "svg", "iframe", "template", "head"}
    BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6",
             "section", "article", "header", "footer", "blockquote", "table", "ul", "ol"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip = 0
        self.parts = []
        self.meta = {}
        self.title = ""

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        if tag == "meta":
            d = {k.lower(): (v or "") for k, v in attrs}
            name = (d.get("property") or d.get("name") or "").lower()
            content = d.get("content", "").strip()
            if content and name in ("og:title", "og:description", "description",
                                    "twitter:title", "twitter:description"):
                self.meta.setdefault(name, content)
        if tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip:
            self.skip -= 1
        if tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if self.skip:
            return
        text = data.strip()
        if text:
            self.parts.append(text + " ")

    def text(self) -> str:
        raw = "".join(self.parts)
        lines = [re.sub(r"[ \t]+", " ", line).strip() for line in raw.split("\n")]
        return "\n".join(line for line in lines if line)


def _decode(resp) -> str:
    raw = resp.content or b""
    m = re.search(rb'charset=["\']?([\w.-]+)', raw[:4000], re.I)
    candidates = []
    if m:
        candidates.append(m.group(1).decode("ascii", "ignore"))
    if resp.encoding:
        candidates.append(resp.encoding)
    candidates += ["utf-8", "euc-kr", "cp949"]
    for enc in candidates:
        try:
            return raw.decode(enc)
        except Exception:
            continue
    return raw.decode("utf-8", "ignore")


def _get(url: str, referer: str = "") -> requests.Response:
    headers = {"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.6"}
    if referer:
        headers["Referer"] = referer
    resp = requests.get(url, headers=headers, timeout=TIMEOUT)
    if resp.status_code >= 400:
        raise RuntimeError(f"HTTP {resp.status_code}")
    return resp


def video_id(url: str) -> str:
    """유튜브 주소에서 영상 ID를 뽑습니다. 유튜브가 아니면 빈 값."""
    try:
        parts = urlsplit(url)
    except Exception:
        return ""
    host = (parts.hostname or "").lower()
    if host.endswith("youtu.be"):
        return parts.path.strip("/").split("/")[0][:20]
    if "youtube.com" not in host:
        return ""
    if parts.path.startswith("/watch"):
        return (parse_qs(parts.query).get("v") or [""])[0][:20]
    m = re.match(r"^/(shorts|embed|live)/([A-Za-z0-9_-]{6,20})", parts.path)
    if m:
        return m.group(2)
    return ""


def _json_after(html: str, marker: str) -> dict:
    """`marker = {...}` 뒤의 JSON 덩어리를 중괄호 짝으로 잘라 읽습니다."""
    pos = html.find(marker)
    if pos < 0:
        return {}
    start = html.find("{", pos)
    if start < 0:
        return {}
    depth, in_str, esc, end = 0, False, False, -1
    for i in range(start, min(len(html), start + 3_000_000)):
        ch = html[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                end = i + 1
                break
    if end < 0:
        return {}
    try:
        return json.loads(html[start:end])
    except Exception:
        return {}


def _json3_text(url: str) -> str:
    """json3 자막(타임라인 이벤트)을 한 덩어리 글로 만듭니다."""
    try:
        data = _get(url).json()
        rows = []
        for ev in data.get("events") or []:
            segs = ev.get("segs") or []
            line = "".join(s.get("utf8", "") for s in segs).replace("\n", " ").strip()
            if line:
                rows.append(line)
        return " ".join(rows)[:MAX_TEXT]
    except Exception:
        return ""


def _transcript(base_url: str) -> str:
    """자막 트랙 baseUrl 로 자막 글을 받습니다(json3)."""
    url = base_url + ("" if "fmt=" in base_url else "&fmt=json3")
    return _json3_text(url)


def _ytdlp(vid: str, url: str) -> dict:
    """yt-dlp 가 깔려 있으면 그걸로 제목·설명·자막을 받습니다(무료, 설치돼 있으면 가장 정확).

    요즘 유튜브는 브라우저 흔적 없이 자막 주소만 부르면 빈 응답을 줍니다.
    yt-dlp 는 그 통과 절차를 대신 해 줘서 자막이 살아 있습니다.
    (pip install yt-dlp — requirements.txt 에 포함)
    """
    try:
        import yt_dlp
    except Exception:
        return {}
    try:
        opts = {"quiet": True, "no_warnings": True, "skip_download": True,
                "noplaylist": True, "socket_timeout": 20}
        with yt_dlp.YoutubeDL(opts) as y:
            info = y.extract_info(f"https://www.youtube.com/watch?v={vid}", download=False)
    except Exception as e:
        logs.log(f"yt-dlp 로 유튜브를 읽지 못했습니다(페이지 파싱으로 대체): {e}", level="warn")
        return {}
    if not isinstance(info, dict):
        return {}
    dur = info.get("duration") or 0
    out = {
        "kind": "youtube", "video_id": vid, "url": url,
        "title": (info.get("title") or "").strip(),
        "author": (info.get("channel") or info.get("uploader") or "").strip(),
        "length": f"{int(dur) // 60}:{int(dur) % 60:02d}" if dur else "",
        "description": (info.get("description") or "")[:6000],
        "transcript": "", "transcript_source": "",
    }
    subs = info.get("subtitles") or {}
    autos = info.get("automatic_captions") or {}
    for lang in ("ko", "en"):
        for pool, tag in ((subs, "제공 자막"), (autos, "자동")):
            for fmt in pool.get(lang) or []:
                if fmt.get("ext") == "json3" and fmt.get("url"):
                    text = _json3_text(fmt["url"])
                    if text:
                        out["transcript"] = text
                        out["transcript_source"] = f"{lang} ({tag})"
                        return out
    return out


def _youtube(vid: str, url: str) -> dict:
    out = {"kind": "youtube", "video_id": vid, "url": url, "title": "", "author": "",
           "length": "", "description": "", "transcript": "", "transcript_source": "", "note": ""}
    out.update({k: v for k, v in _ytdlp(vid, url).items() if v})
    if out["title"] and out["transcript"]:
        return out

    html = ""
    if not out["title"]:
        try:
            html = _decode(_get(f"https://www.youtube.com/watch?v={vid}&hl=ko"))
        except Exception as e:
            out["note"] = f"유튜브 페이지를 열지 못했습니다({e}). 제목은 다른 경로로 확인합니다."

    player = _json_after(html, "ytInitialPlayerResponse") if html else {}
    details = player.get("videoDetails") or {}
    if details:
        out["title"] = out["title"] or (details.get("title") or "").strip()
        out["author"] = out["author"] or (details.get("author") or "").strip()
        if not out["length"]:
            try:
                secs = int(details.get("lengthSeconds") or 0)
                out["length"] = f"{secs // 60}:{secs % 60:02d}" if secs else ""
            except Exception:
                out["length"] = ""
        out["description"] = out["description"] or (details.get("shortDescription") or "")[:6000]

        if not out["transcript"]:
            tracks = ((((player.get("captions") or {}).get("playerCaptionsTracklistRenderer") or {})
                       .get("captionTracks")) or [])
            # 한국어 → 자동 → 나머지 순서
            tracks = sorted(tracks, key=lambda t: (0 if str(t.get("languageCode", "")).startswith("ko") else
                                                   1 if t.get("kind") == "asr" else 2))
            for track in tracks[:3]:
                text = _transcript(track.get("baseUrl", ""))
                if text:
                    lang = track.get("languageCode", "")
                    out["transcript"] = text
                    out["transcript_source"] = lang + (" (자동)" if track.get("kind") == "asr" else " (제공 자막)")
                    break

    if not out["title"]:
        try:
            o = _get("https://www.youtube.com/oembed?format=json&url=" +
                     requests.utils.quote(f"https://www.youtube.com/watch?v={vid}", safe="")).json()
            out["title"] = (o.get("title") or "").strip()
            out["author"] = out["author"] or (o.get("author_name") or "").strip()
        except Exception as e:
            out["note"] = (out["note"] + " " if out["note"] else "") + f"제목도 확인하지 못했습니다({e})."

    if not out["transcript"] and not out["note"]:
        out["note"] = ("자막을 가져오지 못했습니다(자막 없는 영상·유튜브 차단). 제목·설명으로만 봅니다. "
                       "자막까지 보려면 [설치하기.bat]을 한 번 실행해 yt-dlp 를 설치해 주세요.")
    return out


def _web(url: str) -> dict:
    out = {"kind": "web", "url": url, "title": "", "site": (urlsplit(url).hostname or ""),
           "description": "", "text": "", "note": ""}
    resp = _get(url)
    ctype = (resp.headers.get("content-type") or "").lower()
    if "html" not in ctype and "text" not in ctype and ctype:
        out["note"] = f"웹페이지가 아니라 파일입니다({ctype}). 내려받아 열지 않고 주소만 남깁니다."
        return out
    html = _decode(resp)
    parser = _TextParser()
    try:
        parser.feed(html)
    except Exception:
        pass
    out["text"] = parser.text()[:MAX_TEXT]
    out["title"] = (parser.meta.get("og:title") or parser.meta.get("twitter:title") or "").strip()
    if not out["title"]:
        m = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
        out["title"] = re.sub(r"\s+", " ", m.group(1)).strip()[:200] if m else out["site"]
    out["description"] = (parser.meta.get("og:description") or parser.meta.get("description") or "").strip()
    if len(out["text"]) < 120:
        out["note"] = "본문 글자가 거의 없습니다(로그인·스크립트로 그리는 페이지일 수 있음)."
    return out


def extract(url: str, memo: str = "") -> dict:
    url = (url or "").strip()
    if not url:
        raise ValueError("링크를 입력해 주세요.")
    if not re.match(r"^https?://", url, re.I):
        url = "https://" + url
    vid = video_id(url)
    if vid:
        data = _youtube(vid, url)
    else:
        data = _web(url)
    data["memo"] = (memo or "").strip()
    data["fetched_at"] = datetime.now().isoformat(timespec="seconds")
    chars = len(data.get("transcript") or data.get("text") or "")
    logs.log(f"🔗 링크 읽음: {data.get('title', '')[:50] or url[:50]} · 글자 {chars:,}자")
    return data


# ---------------------------------------------------------------- 회의
def _source_text(ext: dict) -> str:
    body = ext.get("transcript") or ext.get("text") or ""
    return body[:MAX_PROMPT_TEXT]


def _meeting(ext: dict, memo: str) -> dict:
    source = _source_text(ext)
    if len(source) < 40 and not ext.get("description"):
        raise ValueError("읽은 내용이 너무 적어 회의를 돌릴 수 없습니다. 다른 링크로 시도해 주세요.")
    prompt = f"""아래 링크 내용을 우리 회사에 적용할지 회의해 주세요.

[우리 자산]
{OUR_ASSETS}

[링크]
주소: {ext.get('url', '')}
제목: {ext.get('title', '')}
채널/사이트: {ext.get('author') or ext.get('site', '')}
길이/글자: {ext.get('length') or f"{len(source):,}자"}
사장님 메모: {memo or '(없음)'}

[설명]
{(ext.get('description') or '')[:2000]}

[본문/자막]
{source}

[회의 규칙]
- 역할 3명: 기획자(우리 채널에 맞나), 제작자(지금 만들 수 있나·얼마나 걸리나), 수익화 담당(돈이 되나·위험은).
- 각자 찬성/반대/조건부 중 하나, 이유 1~2문장. 서로 다른 의견이 나오게.
- 기준은 '실제 시청자가 끝까지 보는가'. 조회수만 높은 자극적 방식은 위험도 같이 적기.
- 우리가 이미 하는 일(겨울 설정·줄맞춤·1~2초 후킹·썸네일 시인성·채널별 톤)과 겹치면 '이미 함'이라고 표시.
- 적용안은 담당(채널/피클)과 걸리는 시간을 적고, 확인 못 한 건 '확인 필요'라고 씁니다.

아래 JSON 형식으로만 답하세요. (앞뒤 설명 없이)
{{
  "summary": {{"one_line": "한 줄 요약", "key_points": ["핵심 1", "핵심 2", "핵심 3"], "source_note": "자막/본문 중 무엇으로 봤는지"}},
  "meeting": [
    {{"role": "기획자", "stance": "찬성", "point": "핵심 발언", "why": "이유"}},
    {{"role": "제작자", "stance": "조건부", "point": "...", "why": "..."}},
    {{"role": "수익화", "stance": "반대", "point": "...", "why": "..."}}
  ],
  "apply": [
    {{"title": "적용 아이디어", "target": "마음뭉클", "verdict": "적용", "action": "무엇을 어떻게", "effort": "10분", "why": "근거"}}
  ],
  "drafts": [
    {{"name": "초안 이름", "kind": "프롬프트", "content": "그대로 복사해 쓸 글"}}
  ],
  "risks": ["위험 1", "위험 2"],
  "next_step": "사장님이 지금 할 한 가지"
}}
apply 의 verdict 는 "적용" 또는 "보류" 만. drafts 는 적용할 것에 대해서만 1~3개. drafts 의 kind 는 "프롬프트"/"규칙"/"초안" 중 하나."""
    idea = ai_writer._json_block(ai_writer.call_llm(prompt, system=MEETING_SYSTEM, temperature=0.4))
    idea.setdefault("summary", {})
    idea.setdefault("meeting", [])
    idea.setdefault("apply", [])
    idea.setdefault("drafts", [])
    idea.setdefault("risks", [])
    logs.log(f"🧠 링크 회의 완료: 적용 {sum(1 for a in idea['apply'] if a.get('verdict') == '적용')}건 · "
             f"보류 {sum(1 for a in idea['apply'] if a.get('verdict') != '적용')}건 · 초안 {len(idea['drafts'])}개")
    return idea


# ---------------------------------------------------------------- 복사용 문구
def copy_text(ext: dict, memo: str = "") -> str:
    body = _source_text(ext)
    return f"""링크 하나 분석해서 우리 채널에 적용할지 봐줘.

[링크] {ext.get('url', '')}
[제목] {ext.get('title', '')}
[채널/사이트] {ext.get('author') or ext.get('site', '')}
[사장님 메모] {memo or '(없음)'}

[추출한 내용]
{(ext.get('description') or '')[:1500]}

{body[:3500]}

[요청]
위 내용을 {OUR_ASSETS.splitlines()[1] if len(OUR_ASSETS.splitlines()) > 1 else ''} 관점에서 회의해서
1) 적용할 것 / 보류할 것과 이유
2) 적용할 것의 실행 순서(누가·얼마나 걸리는지)
3) 바로 쓸 프롬프트·규칙·초안
을 정리해 줘."""


# ---------------------------------------------------------------- 저장·불러오기
def _safe_name(text: str, fallback: str = "link") -> str:
    name = re.sub(r"[^0-9A-Za-z가-힣]+", "-", text or "").strip("-")
    return (name[:30] or fallback)


def _save(result: dict) -> dict:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    title = (result.get("extract", {}).get("title") or "링크")
    folder = f"{stamp}_{_safe_name(title)}"
    dest = os.path.join(paths.APPLIED_DIR, folder)
    os.makedirs(dest, exist_ok=True)

    drafts = []
    for i, draft in enumerate((result.get("idea") or {}).get("drafts", []) or [], start=1):
        content = str(draft.get("content") or "")
        if not content.strip():
            continue
        file_name = f"{i:02d}_{_safe_name(draft.get('name') or 'draft', 'draft')}.md"
        with open(os.path.join(dest, file_name), "w", encoding="utf-8") as f:
            f.write(f"# {draft.get('name', '')}\n\n종류: {draft.get('kind', '')}\n출처: {result.get('url', '')}\n\n{content}\n")
        drafts.append({"name": draft.get("name", ""), "kind": draft.get("kind", ""), "file": file_name,
                       "content": content[:4000]})

    with open(os.path.join(dest, "result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    with open(os.path.join(dest, "복사용_요청문.txt"), "w", encoding="utf-8") as f:
        f.write(result.get("pickle_prompt", ""))

    logs.log(f"💾 링크 분석 저장: data/applied_ideas/{folder} (초안 {len(drafts)}개)")
    return {"folder": folder, "path": dest, "drafts": drafts}


def recent(limit: int = 8) -> list[dict]:
    rows = []
    try:
        names = [n for n in os.listdir(paths.APPLIED_DIR) if os.path.isdir(os.path.join(paths.APPLIED_DIR, n))]
    except Exception:
        return rows
    names.sort(reverse=True)
    for name in names[:limit]:
        path = os.path.join(paths.APPLIED_DIR, name, "result.json")
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            continue
        idea = data.get("idea") or {}
        rows.append({"id": name, "at": data.get("at", ""), "url": data.get("url", ""),
                     "title": (data.get("extract") or {}).get("title", ""),
                     "mode": data.get("mode", ""),
                     "one_line": (idea.get("summary") or {}).get("one_line", "")})
    return rows


def load_item(item_id: str) -> dict:
    if not re.fullmatch(r"[0-9A-Za-z가-힣_.\-]{1,120}", item_id or ""):
        raise ValueError("잘못된 항목 이름입니다.")
    path = os.path.join(paths.APPLIED_DIR, item_id, "result.json")
    if not os.path.exists(path):
        raise ValueError("저장된 분석을 찾지 못했습니다.")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def analyze(url: str, memo: str = "") -> dict:
    url = (url or "").strip()
    if not url:
        raise ValueError("링크를 입력해 주세요.")
    if not re.match(r"^https?://", url, re.I):
        url = "https://" + url
    logs.log(f"🔗 링크 분석 시작: {url[:100]}")
    now = datetime.now().isoformat(timespec="seconds")

    try:
        ext = extract(url, memo)
    except Exception as e:
        logs.log(f"링크를 읽지 못했습니다: {e}", level="warn")
        return {"ok": False, "mode": "extract_failed", "url": url, "memo": memo, "at": now,
                "error": f"링크 내용을 가져오지 못했습니다: {e}",
                "pickle_prompt": copy_text({"url": url}, memo),
                "extract": {"kind": "unknown", "url": url, "note": str(e)}}

    result = {"ok": True, "url": url, "memo": memo, "at": now, "extract": ext,
              "pickle_prompt": copy_text(ext, memo), "mode": "meeting"}
    try:
        result["idea"] = _meeting(ext, memo)
    except Exception as e:
        result["mode"] = "extract_only"
        result["error"] = str(e)
        logs.log(f"링크 회의는 건너뜁니다(추출 정보만 제공): {e}", level="warn")

    result["saved"] = _save(result)
    return result
