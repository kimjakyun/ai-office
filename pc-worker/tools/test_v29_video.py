"""v2.9 영상 분석 확장 테스트 — 네트워크·AI 키 없이 도는 부분.

1) 틱톡·인스타·로컬 파일 주소 판별
2) OpenGraph 메타 읽기(틱톡·인스타가 yt-dlp를 막았을 때의 fallback)
3) 로컬 샘플 MP4(`예시_글자배치.mp4`)에서 프레임 3장 뽑기
4) AI 호출을 가짜로 바꾼 '전체 분석' — 프레임을 실제로 보냈는지, 저장 파일·보고문
5) 분석 → [쇼츠 조립에 바로 적용] → applied_rules.json → AI 대본 프롬프트 반영

실행: python tools/test_v29_video.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)

from modules import ai_writer, applied_rules, video_analyzer as va  # noqa: E402

ok = 0


def check(name, cond, detail=""):
    global ok
    if not cond:
        raise AssertionError(f"{name} 실패 {detail}")
    ok += 1
    print("✔", name)


# ---------------------------------------------------------------- 1) 주소 판별
check("유튜브 watch", va.detect("https://www.youtube.com/watch?v=HZOs4Khi4A8")["platform"] == "youtube")
check("유튜브 shorts", va.detect("https://www.youtube.com/shorts/AbC123")["kind"] == "shorts")
check("youtu.be", va.detect("youtu.be/HZOs4Khi4A8")["id"] == "HZOs4Khi4A8")

tt = va.detect("https://www.tiktok.com/@free816623/video/7301234567890123456?is_from_webapp=1")
check("틱톡 video", tt["platform"] == "tiktok" and tt["id"] == "7301234567890123456", tt)
tt2 = va.detect("https://vt.tiktok.com/ZS6abcdEF/")
check("틱톡 짧은 주소", tt2["platform"] == "tiktok" and tt2["id"] == "ZS6abcdEF", tt2)
ig = va.detect("https://www.instagram.com/reel/C9xYzAbCdEf/")
check("인스타 릴스", ig["platform"] == "instagram" and ig["id"] == "C9xYzAbCdEf" and ig["kind"] == "reel", ig)
ig2 = va.detect("instagram.com/p/C9xYzAbCdEf/?igsh=1")
check("인스타 게시물", ig2["platform"] == "instagram" and ig2["id"] == "C9xYzAbCdEf", ig2)

sample = os.path.join(BASE, "예시_글자배치.mp4")
if not os.path.isfile(sample):
    # 배포본에는 예시 영상이 없으므로, 없으면 ffmpeg 로 짧은 시험 영상을 만듭니다.
    sample = os.path.join(tempfile.mkdtemp(prefix="v29_sample_"), "예시_글자배치.mp4")
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi",
                    "-i", "testsrc=size=1080x1920:rate=30:duration=6",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=6",
                    "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                    "-y", sample], check=True)
check("시험 영상 준비", os.path.isfile(sample), sample)
loc = va.detect(sample)
check("로컬 파일", loc["platform"] == "local" and loc["path"] == os.path.abspath(sample), loc)
check("지원 안 함", va.detect("https://blog.naver.com/free4253")["platform"] == "")
check("유튜브 아닌 일반 주소", va.parse_url("https://www.tiktok.com/@a/video/12345") == ("", ""))
try:
    va.extract("https://blog.naver.com/free4253")
    check("지원 안 하는 주소는 ValueError", False)
except ValueError as e:
    check("지원 안 하는 주소는 ValueError", "틱톡" in str(e) and "인스타" in str(e), str(e))

# ---------------------------------------------------------------- 2) OpenGraph
HTML = """<html><head><title>틱톡 영상</title>
<meta property="og:title" content="이불 빨래 3분 만에 끝내는 법">
<meta property="og:description" content="건조기 없이도 가능 #살림 #꿀팁 #겨울">
<meta property="og:image" content="https://p16-sign.tiktokcdn.com/thumb.jpg">
<meta property="og:video" content="https://v16.tiktokcdn.com/video.mp4">
</head></html>"""
og = va._og_from_html(HTML)
check("og 제목", og.get("og:title") == "이불 빨래 3분 만에 끝내는 법", str(og))
check("og 설명·이미지", "건조기" in og.get("og:description", "") and og.get("og:image", "").endswith("thumb.jpg"))
check("og 비디오", og.get("og:video", "").endswith("video.mp4"))
page_part = va._from_og.__globals__  # noqa: F841 (문서용)
orig_get = va.link_analyzer._get


class _Resp:
    def __init__(self, text):
        self.content = text.encode("utf-8")
        self.text = text
        self.encoding = "utf-8"


va.link_analyzer._get = lambda url, referer="": _Resp(HTML)
part = va._from_og("https://www.tiktok.com/@a/video/12345")
va.link_analyzer._get = orig_get
check("og → 영상 정보", part.get("title") == "이불 빨래 3분 만에 끝내는 법"
      and part.get("thumbnail", "").endswith("thumb.jpg"), str(part)[:200])
check("og 해시태그", part.get("tags") == ["살림", "꿀팁", "겨울"], part.get("tags"))

# ---------------------------------------------------------------- 3) 프레임 추출
tmp = tempfile.mkdtemp(prefix="v29_frames_")
frames = va.extract_frames(sample, tmp, count=3)
check("프레임 3장", len(frames) == 3, frames)
check("프레임 시각(0.5·중간·후반)", [f["at"] for f in frames][0].startswith("0.50")
      and float(frames[-1]["at"].replace("초", "")) > 5, [f["at"] for f in frames])
check("프레임 파일 크기", all(os.path.getsize(f["path"]) > 2000 for f in frames),
      [os.path.getsize(f["path"]) for f in frames])

info = va._from_local(sample)
check("로컬 정보 길이", info["length_seconds"] in (6, 20) and info["length"], info)
check("로컬 해상도", info["resolution"] == "1080x1920" and info["fps"] == "30", info)
check("로컬 제목", info["title"] in ("예시_글자배치", "예시_글자배치"), info["title"])

# ---------------------------------------------------------------- 4) 가짜 AI로 전체 분석
PROMPT_SEEN = {}


def fake_llm(prompt, image_b64=""):
    images = image_b64 if isinstance(image_b64, list) else ([image_b64] if image_b64 else [])
    PROMPT_SEEN["prompt"] = prompt
    PROMPT_SEEN["images"] = len(images)
    return json.dumps({
        "one_line": "첫 0.5초부터 큰 글씨로 시선을 잡는 자막형 쇼츠",
        "format": "직접 올린 영상", "platform": "직접 올린 영상",
        "target_viewer": "겨울 난방기 냄새를 겪는 집주인",
        "hook": {"first_5s": "에어컨 냄새 참지 마세요", "type": "질문형",
                 "why": "냄새를 참는 사람의 상황을 바로 짚음", "strength": "강"},
        "structure": [{"time": "0:00~0:02", "beat": "훅", "what": "노란 후킹 2줄", "role": "이탈 방지"}],
        "captions": {"style": "하단 흰 굵은 자막", "examples": ["분해세척 3가지 순서"],
                     "pacing": "2초마다 교체", "note": "프레임에서 직접 봄"},
        "edit": {"tempo": "2초 컷 10개", "cuts": "같은 현장 영상 구간을 나눠 씀",
                 "effects": "외곽선 글씨, 페이드 없음",
                 "frames": [{"index": 1, "at": "0.50초", "sees": "노란 후킹 두 줄"},
                            {"index": 2, "at": "10.00초", "sees": "흰 자막 한 줄"}]},
        "thumbnail": {"seen": True, "text": "에어컨 냄새 참지 마세요", "layout": "가운데 정렬",
                      "colors": "검정 배경 + 노랑", "why_click": "냄새 고민을 바로 짚음"},
        "success_factors": [{"factor": "첫 2초 후킹", "evidence": "0.5초 프레임에 큰 글씨",
                             "copyable": "그대로"}],
        "apply": [{"channel": "유자몽만물", "what": "첫 2줄 후킹을 손해형으로",
                   "how": "냄새·먼지 손해를 첫 줄에", "effort": "10분", "priority": "1순위"}],
        "risks": ["자막이 화면을 가리면 안 됨"], "next_action": "같은 문구로 30초 쇼츠 1편 만들기",
        "data_note": "프레임 3장과 길이를 보고 판단",
    }, ensure_ascii=False), True


va.call_llm = fake_llm
res = va.analyze(sample, memo="테스트", channel="유자몽만물")
check("분석 mode ai", res["mode"] == "ai" and not res.get("error"), res.get("error"))
check("프레임 3장을 AI에 보냄", PROMPT_SEEN["images"] == 3, PROMPT_SEEN["images"])
check("프롬프트에 플랫폼·프레임 규칙", "직접 올린 영상" in PROMPT_SEEN["prompt"]
      and "편집 템포" in PROMPT_SEEN["prompt"])
check("분석 edit 채워짐", res["analysis"]["edit"]["tempo"] == "2초 컷 10개", res["analysis"]["edit"])
check("썸네일 봄", res["analysis"]["thumbnail"]["seen"] is True)
check("보고문에 플랫폼·적용", "[영상 분석 보고] 직접 올린 영상" in res["report"]
      and "유자몽만물" in res["report"], res["report"][:200])
check("보고문에 편집 템포", "편집 템포" in res["report"])

saved = res["saved"]["path"]
for name in ("result.json", "분석.md", "보고.txt", "프레임_1.jpg", "프레임_3.jpg"):
    check(f"저장 파일 {name}", os.path.exists(os.path.join(saved, name)), saved)
with open(os.path.join(saved, "result.json"), encoding="utf-8") as f:
    saved_json = json.load(f)
check("저장된 프레임 경로가 결과 폴더", saved_json["video"]["frames"][0]["path"].startswith(saved),
      saved_json["video"]["frames"][0]["path"])
check("최근 목록에 플랫폼", va.recent(5)[0]["platform"] == "local", va.recent(1))

# ---------------------------------------------------------------- 5) 쇼츠 조립에 적용
applied = va.apply_to_shorts(res["saved"]["folder"])
check("적용 성공", applied.get("ok") and applied.get("applied", 0) >= 3, applied)
rules = applied_rules.load()
check("applied_rules.json 저장", os.path.exists(applied_rules.rules_path()) and len(rules["rules"]) >= 3)
kinds = {r["kind"] for r in rules["rules"]}
check("후킹·자막·편집 규칙 포함", {"후킹", "자막", "편집"} <= kinds, kinds)
block = applied_rules.prompt_block()
check("프롬프트 블록", "[영상 분석에서 적용한 규칙" in block and "첫 2줄 후킹" in block, block[:200])
with open(os.path.join(saved, "result.json"), encoding="utf-8") as f:
    check("저장된 분석에 적용 표시", "applied" in json.load(f))

AI_PROMPT = {}


def fake_writer(prompt, system=None, temperature=0.7):
    AI_PROMPT["prompt"] = prompt
    return json.dumps({"hook": "겨울 난방기\n먼지 냄새 3분 정리",
                       "script": "난방기를 처음 켜면\n퀴퀴한 냄새가 납니다\n필터만 닦으면\n다음 주에 또 돌아오죠\n열교환기 먼지가 원인입니다\n분해세척 3단계로 끝냅니다",
                       "title": "겨울 난방기 냄새 정리", "tags": ["에어컨청소", "난방기"]},
                      ensure_ascii=False)


ai_writer.call_llm = fake_writer
draft = ai_writer.generate_maker_script("겨울 난방기 냄새", "열교환기 먼지", "반짝반짝홈케어")
check("AI 대본 후킹 2줄", len(draft["hook"].split("\n")) == 2, draft["hook"])
check("AI 대본 6줄", len(draft["script"].split("\n")) == 6, draft["script"])
check("적용 규칙 수 반영", draft["rules_used"] >= 3, draft["rules_used"])
check("대본 프롬프트에 규칙", "영상 분석에서 적용한 규칙" in AI_PROMPT["prompt"]
      and "첫 2줄 후킹" in AI_PROMPT["prompt"])

applied_rules.clear()
check("규칙 비우기", applied_rules.summary()["count"] == 0)

shutil.rmtree(tmp, ignore_errors=True)
print(f"\nV29_VIDEO_TEST_OK ({ok} checks)")
