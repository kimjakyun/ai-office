"""영상 분석 모듈 단위 테스트 (네트워크 없이 도는 부분).

- 주소 해석(롱폼·쇼츠·라이브·youtu.be)
- yt-dlp 결과 → 영상 정보 매핑(자막 고르기 포함)
- vtt 자막 글 뽑기
- 프롬프트에 들어가야 할 항목
- AI 응답 정리(빈 값·형식이 어긋나도 터지지 않게)
- 마크다운 정리본
"""
import os
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)

from modules import video_analyzer as va

ok = 0


def check(name, cond, detail=""):
    global ok
    if not cond:
        raise AssertionError(f"{name} 실패 {detail}")
    ok += 1
    print("✔", name)


# 1) 주소
check("youtu.be", va.parse_url("https://youtu.be/HZOs4Khi4A8?si=x") == ("HZOs4Khi4A8", "watch"))
check("shorts", va.parse_url("https://www.youtube.com/shorts/AbC_123-xy") == ("AbC_123-xy", "shorts"))
check("watch", va.parse_url("youtube.com/watch?v=AbC_123-xy&t=10") == ("AbC_123-xy", "watch"))
check("live", va.parse_url("https://www.youtube.com/live/AbC_123-xy") == ("AbC_123-xy", "live"))
check("유튜브 아님", va.parse_url("https://blog.naver.com/x") == ("", ""))

# 2) vtt
va.link_analyzer._get = lambda url, referer="": type("R", (), {"text": (
    "WEBVTT\nKind: captions\n\n00:00:00.000 --> 00:00:02.000\n<v 남자>첫 문장</v>\n\n"
    "00:00:02.000 --> 00:00:04.000\n둘째 문장 &amp; 마무리\n")})()
check("vtt 글자", va._vtt_text("https://x") == "첫 문장 둘째 문장 &amp; 마무리", va._vtt_text("https://x"))

# 3) yt-dlp 결과 매핑 (자막은 가짜로)
info = {
    "title": "테스트 영상", "channel": "테스트 채널", "channel_url": "https://www.youtube.com/@t",
    "duration": 3725, "view_count": 12345, "like_count": 678, "comment_count": 90,
    "upload_date": "20261201", "description": "설명입니다", "tags": ["a", "b"],
    "thumbnails": [{"url": "small.jpg", "width": 120, "height": 90},
                   {"url": "big.jpg", "width": 1280, "height": 720}],
    "chapters": [{"title": "시작", "start_time": 0}, {"title": "본론", "start_time": 65}],
    "subtitles": {"ko": [{"ext": "json3", "url": "ko-json3"}]},
    "automatic_captions": {"en": [{"ext": "json3", "url": "en-auto"}]},
}
va._json3_text = lambda url: "한국어 자막" if url == "ko-json3" else "영어 자막"
mapped = va._from_ytdlp(info)
check("제목", mapped["title"] == "테스트 영상")
check("길이 1:02:05", mapped["length"] == "1:02:05", mapped["length"])
check("썸네일 큰 것", mapped["thumbnail"] == "big.jpg", mapped["thumbnail"])
check("조회수", mapped["views"] == 12345 and mapped["likes"] == 678 and mapped["comments"] == 90)
check("올린 날", mapped["published"] == "20261201")
check("한국어 제공 자막 우선", mapped["transcript"] == "한국어 자막" and "제공" in mapped["transcript_source"],
      mapped["transcript_source"])
check("챕터", len(mapped["chapters"]) == 2 and mapped["chapters"][1]["start"] == "1:05")
check("태그", mapped["tags"] == ["a", "b"])
check("빈 info", va._from_ytdlp({}) == {})

# 자동 자막만 있을 때
info2 = dict(info)
info2["subtitles"] = {}
info2["automatic_captions"] = {"ko": [{"ext": "json3", "url": "ko-auto"}]}
va._json3_text = lambda url: "자동 자막"
mapped2 = va._from_ytdlp(info2)
check("자동 자막", mapped2["transcript"] == "자동 자막" and "자동" in mapped2["transcript_source"])

# 4) 페이지 파싱(유튜브 페이지가 열리는 경우) — 가짜 HTML·가짜 자막 응답
import json as _json

FAKE_HTML = ("<html><script>var ytInitialPlayerResponse = " + _json.dumps({
    "playabilityStatus": {"status": "OK"},
    "videoDetails": {"title": "페이지 영상", "author": "페이지 채널", "lengthSeconds": "754",
                     "viewCount": "98765", "shortDescription": "페이지 설명",
                     "keywords": ["키워드1"], "thumbnail": {"thumbnails": [{"url": "thumb.jpg"}]}},
    "microformat": {"playerMicroformatRenderer": {"publishDate": "2026-11-28", "ownerProfileUrl": "https://www.youtube.com/@p"}},
    "captions": {"playerCaptionsTracklistRenderer": {"captionTracks": [
        {"baseUrl": "https://caption.test/ko", "languageCode": "ko", "kind": "asr"}]}},
}, ensure_ascii=False) + ";</script></html>")


class _Resp:
    def __init__(self, text="", data=None):
        self.content = text.encode("utf-8")
        self.text = text
        self.encoding = "utf-8"
        self._data = data

    def json(self):
        return self._data


_orig_get = va.link_analyzer._get


def _fake_get(url, referer=""):
    if url.startswith("https://www.youtube.com/watch"):
        return _Resp(FAKE_HTML)
    if url.startswith("https://caption.test/"):
        return _Resp(data={"events": [{"segs": [{"utf8": "페이지"}, {"utf8": " 자막"}]},
                                     {"segs": [{"utf8": "\n"}]},
                                     {"segs": [{"utf8": "둘째 줄"}]}]})
    raise AssertionError("예상하지 못한 주소: " + url)


_orig_json3 = va.link_analyzer._json3_text
va._json3_text = _orig_json3          # 3)에서 바꿔 둔 가짜를 진짜로 되돌립니다
va.link_analyzer._get = _fake_get
page = va._from_page("HZOs4Khi4A8")
check("페이지 제목", page.get("title") == "페이지 영상", str(page)[:200])
check("페이지 채널·길이·조회수", page.get("channel") == "페이지 채널" and page.get("length") == "12:34"
      and page.get("views") == 98765, str(page)[:300])
check("페이지 설명·태그·올린 날", page.get("description") == "페이지 설명" and page.get("tags") == ["키워드1"]
      and page.get("published") == "2026-11-28")
check("페이지 자동 자막", page.get("transcript") == "페이지 자막 둘째 줄" and "자동" in page.get("transcript_source", ""),
      str(page.get("transcript"))[:80])
va.link_analyzer._get = _orig_get
va._json3_text = _orig_json3

# 5) 프롬프트
video = {"title": "T", "channel": "C", "url": "u", "kind": "shorts", "length": "0:45",
         "views": 1000, "likes": 10, "comments": 2, "published": "2026-12-01",
         "tags": ["tag1"], "description": "설명", "transcript": "자막" * 5000,
         "transcript_source": "ko (자동)", "chapters": []}
prompt = va._build_prompt(video, "메모입니다", "마음뭉클")
for must in ("영상 기본 정보", "설명란", "자막", "우리 채널", "마음뭉클", "메모입니다",
             "초반 훅", "썸네일", "JSON 형식"):
    check(f"프롬프트에 '{must}'", must in prompt)
check("자막 길이 제한", len(prompt) < 12000, str(len(prompt)))

# 5) AI 응답 정리 — 키가 빠져도 기본값
norm = va._norm_analysis({"one_line": "요약"}, {"kind": "shorts"})
check("빈 분석 기본값", norm["one_line"] == "요약" and norm["format"] == "쇼츠"
      and norm["structure"] == [] and norm["apply"] == [])
norm2 = va._norm_analysis({"structure": [{"time": "0:00"}, "이상한 값"],
                           "apply": [{"channel": "마음뭉클"}]}, {"kind": "watch"})
check("이상한 항목 걸러냄", len(norm2["structure"]) == 1 and norm2["apply"][0]["channel"] == "마음뭉클")

# 6) 마크다운
full = {"at": "2026-12-08T16:00:00", "url": "u",
        "video": {"title": "제목", "channel": "채널", "url": "u", "length": "1:00", "views": 500,
                  "likes": 3, "comments": 1, "published": "2026-12-01", "transcript": "가나다",
                  "transcript_source": "ko", "tags": [], "format": "롱폼", "kind": "watch"},
        "analysis": va._norm_analysis({
            "one_line": "한 줄", "hook": {"first_5s": "훅"},
            "structure": [{"time": "0:00~0:05", "beat": "훅", "what": "시작", "role": "이탈 방지"}],
            "apply": [{"channel": "마음뭉클", "what": "바꿀 것", "how": "방법", "effort": "10분", "priority": "1순위"}],
            "risks": ["주의"], "next_action": "할 일"}, {"kind": "watch"}),
        "error": ""}
md = va.to_markdown(full)
for must in ("# 영상 분석", "## 한 줄", "## 초반 훅", "## 전개 구조", "## 우리 채널 적용 포인트", "## 지금 할 한 가지"):
    check(f"마크다운에 '{must}'", must in md)
check("표 행", "| 0:00~0:05 | 훅 | 시작 | 이탈 방지 |" in md)

print(f"\nUNIT_TEST_OK ({ok} checks)")
