"""v2.9 쇼츠 자막 줄바꿈(단어 중간 끊김) 테스트 + 실제 1편 조립.

- `_wrap_chars`: '대전 세종 반짝반짝홈케어는' 같은 문장이 단어 중간(반짝반짝홈케/어는)에서
  끊기지 않는지, 공백·쉼표 기준으로만 나뉘는지 (글자 크기 7단계 모두)
- `_chunk`: 긴 대본 줄이 단어 중간에서 잘리지 않는지
- `split_script`: 자막 줄 목록에 단어 조각이 남지 않는지
- 실제 조립: 8초 음성 + 대본 2줄 → 1080x1920 MP4, cues 가 원문 그대로인지

실행: python tools/test_v29_shorts.py
"""
import os
import subprocess
import sys
import tempfile

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)

from modules import shorts_maker as sm  # noqa: E402

ok = 0


def check(name, cond, detail=""):
    global ok
    if not cond:
        raise AssertionError(f"{name} 실패 {detail}")
    ok += 1
    print("✔", name)


def words_of(text):
    return [w for w in text.replace(",", " , ").split(" ") if w and w != ","]


# ---------------------------------------------------------------- 1) _wrap_chars
SENT = "대전 세종 반짝반짝홈케어는"
for size in (96, 88, 80, 72, 64, 56, 48):
    font = sm._font(size)
    lines = sm._wrap_chars(SENT, font, 960)
    check(f"{size}px 단어 유지", "반짝반짝홈케" not in lines and "어는" not in lines, lines)
    check(f"{size}px 원문 유지", " ".join(lines) == SENT, lines)
    check(f"{size}px 폭 안", all(sm._text_width(l, font) <= 960.5 for l in lines),
          [(l, sm._text_width(l, font)) for l in lines])

LONG = "대전 세종 반짝반짝홈케어는 겨울 난방기 분해세척 전문입니다"
font86 = sm._font(86)
lines = sm._wrap_chars(LONG, font86, 960)
check("긴 문장 단어 조각 없음", all(w in words_of(LONG) for l in lines for w in l.split()), lines)
check("긴 문장 글자 손실 없음", "".join(lines).replace(" ", "") == LONG.replace(" ", ""), lines)
check("긴 문장 폭 안", all(sm._text_width(l, font86) <= 960.5 for l in lines))

COMMA = "먼지,곰팡이,냄새"
lines = sm._wrap_chars(COMMA, sm._font(96), 300)
check("쉼표에서 끊김", "".join(lines) == COMMA and len(lines) >= 2, lines)

NOVER = "아주아주아주아주아주긴단어입니다"
lines = sm._wrap_chars(NOVER, sm._font(96), 500)
check("공백 없는 긴 단어는 폭에 맞춰 나눔", all(sm._text_width(l, sm._font(96)) <= 500.5 for l in lines),
      [(l, sm._text_width(l, sm._font(96))) for l in lines])
check("공백 없는 긴 단어 글자 손실 없음", "".join(lines) == NOVER, lines)

# _caption_image 가 실제로 고르는 줄 (2줄 제한 + 글자 크기 조절)
pick = None
for size in (86, 80, 74, 68, 62, 56, 50, 44):
    f = sm._font(size)
    wrapped = sm._wrap_chars(SENT, f, 960)
    if len(wrapped) <= 2 and all(sm._text_width(l, f) <= 980 for l in wrapped):
        pick = (size, wrapped)
        break
check("자막 2줄 안에 들어감", pick is not None, pick)
check("자막 줄에 단어 조각 없음", pick and "반짝반짝홈케" not in pick[1], pick)
print("  · 자막으로 고른 크기:", pick[0] if pick else None, "→", pick[1] if pick else None)

# ---------------------------------------------------------------- 2) _chunk
chunk = sm._chunk(LONG, 26)
check("_chunk 단어 조각 없음", all(w in words_of(LONG) for p in chunk for w in p.split()), chunk)
check("_chunk 글자 손실 없음", "".join(chunk).replace(" ", "") == LONG.replace(" ", ""), chunk)
chunk2 = sm._chunk("아주아주아주아주아주긴단어입니다", 26)
check("_chunk 긴 단어는 그대로 둠", chunk2 == ["아주아주아주아주아주긴단어입니다"], chunk2)

cues = sm.split_script("대전 세종 반짝반짝홈케어는 겨울 난방기 분해세척 전문입니다\n필터만 닦으면 다음 주에 또 돌아옵니다")
check("split_script 단어 조각 없음",
      all(w in words_of(" ".join(cues)) for c in cues for w in c.split()), cues)
check("split_script 줄 수", 2 <= len(cues) <= 4, cues)

# ---------------------------------------------------------------- 3) 실제 조립
tmp = tempfile.mkdtemp(prefix="v29_shorts_")
audio = os.path.join(tmp, "voice.mp3")
subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi",
                "-i", "sine=frequency=320:duration=8", "-q:a", "6", "-y", audio], check=True)
res = sm.assemble(clips=[], hook="에어컨 냄새 참지 마세요\n분해세척 3가지 순서",
                  script="대전 세종 반짝반짝홈케어는\n겨울 난방기 분해세척 전문입니다",
                  voice="", rate="+0%", audio_path=audio, on_progress=lambda m: None)
check("조립 성공", res.get("ok") and os.path.exists(res["mp4"]), res)
check("9:16 · 10MB 이하", res["size_mb"] <= 10, res["size_mb"])
check("자막 cues 원문 그대로", [c["text"] for c in res["cues"]] == ["대전 세종 반짝반짝홈케어는", "겨울 난방기 분해세척 전문입니다"],
      res["cues"])
probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height",
                        "-of", "csv=p=0", res["mp4"]], capture_output=True, text=True)
check("1080x1920", "1080,1920" in probe.stdout, probe.stdout)
frame = os.path.join(tmp, "check.jpg")
subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-ss", "1.2", "-i", res["mp4"],
                "-frames:v", "1", "-y", frame], check=True)
check("확인 프레임 저장", os.path.getsize(frame) > 5000, frame)
print("  · 확인 프레임:", frame)
print("  · 결과 영상:", res["mp4"], f'{res["duration"]}초 · {res["size_mb"]}MB')

from PIL import Image  # noqa: E402
img = Image.open(frame)
check("프레임 크기 1080x1920", img.size == (1080, 1920), img.size)

print(f"\nV29_SHORTS_TEST_OK ({ok} checks)")
