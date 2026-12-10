"""쇼츠 자동 조립 — 클립 컷편집 + 음성 + 상단 후킹 2줄 + 하단 굵은 자막.

사장님이 쓰는 '전자책 방식' 그대로입니다.
  ① 클립·사진을 9:16(1080×1920)으로 가운데 크롭하고, 소리를 없앤 뒤
     1.5~2.5초씩 잘라 음성 길이에 맞춰 이어 붙입니다.
  ② 대본을 줄(문장) 단위로 나눠 음성 길이에 비례해 자막 시간을 배분합니다.
  ③ 상단 0~2초에 노란색 굵은 후킹 2줄(검정 외곽선)을 띄우고,
     하단 안전영역(Y=1020~1210)에 흰색 굵은 자막(검정 외곽선)을 깝니다.
  ④ 음성은 무료 edge-tts(한국어 남/여) 또는 사장님이 올린 오디오 파일(타입캐스트 등).
  ⑤ 배경음악을 올리면 -18~-22dB로 낮춰 섞습니다.
  ⑥ 결과는 output/shorts_YYYYMMDD_HHMMSS.mp4 (10MB 이하, H.264/AAC).

모든 처리는 이 PC 안에서만 돕니다(외부로 영상·대본을 보내지 않음).
Edge TTS만 마이크로소프트 음성 서버에 글자를 보냅니다(무료).
"""
import asyncio
import math
import os
import re
import shutil
import subprocess
import time

from . import logs, paths

W, H = 1080, 1920
FPS = 30
MAX_SECONDS = 180          # 쇼츠 상한(3분). 넘으면 자르고 알립니다.
MAX_BYTES = 10 * 1024 * 1024
CUT_MIN, CUT_MAX = 1.5, 2.5

VIDEO_EXT = {".mp4", ".mov", ".m4v", ".webm", ".avi", ".mkv", ".wmv"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
AUDIO_EXT = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}

# 화면에서 고를 수 있는 음성(무료 Edge TTS 한국어)
VOICES = [
    {"id": "ko-KR-SunHiNeural", "name": "선희 · 여성(차분)"},
    {"id": "ko-KR-JiMinNeural", "name": "지민 · 여성(밝은 톤)"},
    {"id": "ko-KR-SeoHyeonNeural", "name": "서현 · 여성(또렷)"},
    {"id": "ko-KR-YuJinNeural", "name": "유진 · 여성(부드러움)"},
    {"id": "ko-KR-InJoonNeural", "name": "인준 · 남성(낮은 톤)"},
    {"id": "ko-KR-HyunsuMultilingualNeural", "name": "현수 · 남성(다국어)"},
    {"id": "ko-KR-BongJinNeural", "name": "봉진 · 남성(안정)"},
    {"id": "ko-KR-GookMinNeural", "name": "국민 · 남성(힘 있음)"},
]

# 한글 굵은 글씨 폰트 후보(윈도우 → 리눅스·맥 순)
FONT_CANDIDATES = [
    "C:/Windows/Fonts/malgunbd.ttf",
    "C:/Windows/Fonts/malgun.ttf",
    "C:/Windows/Fonts/NanumGothicBold.ttf",
    "C:/Windows/Fonts/NanumGothic.ttf",
    "C:/Windows/Fonts/gulim.ttc",
    "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Bold.otf",
    "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.otf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/System/Library/Fonts/AppleSDGothicNeo.ttc",
    "/Library/Fonts/AppleGothic.ttf",
]

HOOK_TOP = 150            # 후킹 띠 위치(화면 Y). 글자는 180~340 부근에 앉습니다.
HOOK_STRIP_H = 230
CAP_TOP = 960             # 자막 띠 위치. 글자는 1020~1210 부근.
CAP_STRIP_H = 300


# ---------------------------------------------------------------- 도구 찾기
def _tool(name: str) -> str:
    """ffmpeg·ffprobe 를 PATH → imageio_ffmpeg → 흔한 설치 경로 순으로 찾습니다."""
    found = shutil.which(name)
    if found:
        return found
    if name == "ffmpeg":
        try:
            import imageio_ffmpeg  # 설치돼 있으면 함께 온 ffmpeg 를 씁니다
            exe = imageio_ffmpeg.get_ffmpeg_exe()
            if exe and os.path.exists(exe):
                return exe
        except Exception:
            pass
    if os.name == "nt":
        for c in (rf"C:\ffmpeg\bin\{name}.exe",
                  rf"C:\Program Files\ffmpeg\bin\{name}.exe",
                  os.path.join(paths.APP_DIR, "tools", "ffmpeg", f"{name}.exe"),
                  os.path.join(paths.APP_DIR, "tools", f"{name}.exe")):
            if os.path.exists(c):
                return c
    return ""


def _run(cmd: list, timeout: int = 900, cwd: str = None) -> subprocess.CompletedProcess:
    """ffmpeg 실행. 윈도우에서 한글 경로가 있어도 깨지지 않게 utf-8 로 받습니다."""
    res = subprocess.run(cmd, capture_output=True, text=True,
                         encoding="utf-8", errors="replace", timeout=timeout, cwd=cwd)
    return res


def _fail(cmd: list, res: subprocess.CompletedProcess, what: str):
    tail = (res.stderr or res.stdout or "").strip().splitlines()[-6:]
    raise RuntimeError(f"{what} 실패: " + " / ".join(tail)[:400])


def _duration(path: str) -> float:
    """영상·음성 길이(초). ffprobe 가 없으면 ffmpeg -i 출력에서 읽습니다."""
    probe = _tool("ffprobe")
    if probe:
        res = _run([probe, "-v", "error", "-show_entries", "format=duration",
                    "-of", "default=noprint_wrappers=1:nokey=1", path], timeout=60)
        try:
            return float((res.stdout or "").strip())
        except Exception:
            pass
    ffmpeg = _tool("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg를 찾지 못했습니다. [설치하기.bat]를 실행해 주세요.")
    res = _run([ffmpeg, "-hide_banner", "-i", path], timeout=60)
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", res.stderr or "")
    if m:
        return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    raise RuntimeError(f"길이를 읽지 못했습니다: {os.path.basename(path)}")


def _find_font() -> str:
    for c in FONT_CANDIDATES:
        if c and os.path.exists(c):
            return c
    return ""


def capabilities() -> dict:
    """화면에 보여 줄 준비 상태(무엇이 없으면 어떻게 설치하는지)."""
    ffmpeg, ffprobe = _tool("ffmpeg"), _tool("ffprobe")
    try:
        import PIL  # noqa: F401
        pillow = True
    except Exception:
        pillow = False
    try:
        import edge_tts  # noqa: F401
        edge = True
    except Exception:
        edge = False
    font = _find_font()
    hints = []
    if not ffmpeg:
        hints.append("FFmpeg가 없습니다. [설치하기.bat]를 다시 실행해 주세요.")
    if not pillow:
        hints.append("Pillow(자막 그리기)가 없습니다. [설치하기.bat]를 다시 실행하거나 "
                     "검은 창에서 `pip install pillow` 를 실행해 주세요.")
    if not edge:
        hints.append("edge-tts(무료 음성)가 없습니다. 검은 창에서 `pip install edge-tts` 를 실행해 주세요. "
                     "(직접 올린 음성 파일을 쓰면 edge-tts 없이도 됩니다)")
    if not font:
        hints.append("한글 굵은 글씨 폰트를 찾지 못했습니다. 윈도우 기본 글꼴(맑은 고딕)이 있으면 자동으로 씁니다.")
    return {
        "ok": bool(ffmpeg and pillow),
        "ffmpeg": ffmpeg, "ffprobe": ffprobe,
        "imageio_ffmpeg": (not bool(shutil.which("ffmpeg")) and bool(ffmpeg)),
        "pillow": pillow, "edge_tts": edge, "font": font,
        "voices": VOICES, "hints": hints,
        "size": f"{W}x{H}", "max_seconds": MAX_SECONDS, "max_mb": MAX_BYTES // (1024 * 1024),
    }


# ---------------------------------------------------------------- 입력 정리
def scan_folder(folder: str, limit: int = 60) -> dict:
    """노트북 폴더에서 영상·사진을 찾습니다(사장님 PC 안에서만 읽음)."""
    folder = (folder or "").strip().strip('"')
    if not folder:
        raise ValueError("폴더 경로를 넣어 주세요. 예: C:\\Users\\사장님\\Desktop\\클립")
    if not os.path.isdir(folder):
        raise ValueError(f"폴더를 찾지 못했습니다: {folder}")
    rows = []
    for name in sorted(os.listdir(folder)):
        full = os.path.join(folder, name)
        if not os.path.isfile(full):
            continue
        ext = os.path.splitext(name)[1].lower()
        if ext in VIDEO_EXT:
            rows.append({"path": full, "name": name, "kind": "영상"})
        elif ext in IMAGE_EXT:
            rows.append({"path": full, "name": name, "kind": "사진"})
        if len(rows) >= limit:
            break
    return {"folder": folder, "files": rows, "count": len(rows)}


def _clean_clips(clips: list) -> list:
    out, seen = [], set()
    for p in clips or []:
        p = (p or "").strip().strip('"')
        if not p:
            continue
        if not os.path.exists(p):
            raise ValueError(f"파일이 없습니다: {p}")
        ext = os.path.splitext(p)[1].lower()
        if ext not in VIDEO_EXT and ext not in IMAGE_EXT:
            raise ValueError(f"지원하지 않는 파일입니다(영상 mp4·mov / 사진 jpg·png): {os.path.basename(p)}")
        if p in seen:
            continue
        seen.add(p)
        out.append({"path": p, "kind": "image" if ext in IMAGE_EXT else "video",
                    "name": os.path.basename(p)})
    if len(out) > 60:
        raise ValueError("클립은 한 번에 60개까지 넣을 수 있습니다.")
    return out


def _chunk(line: str, limit: int = 26) -> list:
    """긴 줄을 비슷한 길이로 나눕니다 — **단어(공백) 기준**으로만 끊습니다.

    v2.9 수정: 예전에는 글자 수 목표(±7자) 안에 공백이 없으면 글자 중간을 잘라
    '반짝반짝홈케' / '어는' 처럼 단어가 갈라졌습니다. 이제는
      ① 공백에서만 나누고
      ② 한 단어가 혼자 길면(공백이 없는 긴 단어) 그 단어는 자르지 않고 한 줄로 둡니다.
         (그 줄은 _wrap_chars 가 화면 폭에 맞춰 다시 나누고, 그래도 넘치면 글자를 줄입니다)
    """
    line = (line or "").strip()
    if len(line) <= limit + 5:
        return [line]
    words = [w for w in re.split(r"\s+", line) if w]
    parts, cur = [], []
    for word in words:
        trial = " ".join(cur + [word])
        if cur and len(trial) > limit + 5:
            parts.append(" ".join(cur))
            cur = [word]
        else:
            cur.append(word)
    if cur:
        parts.append(" ".join(cur))
    return [p for p in parts if p]


def split_script(text: str) -> list:
    """대본 → 자막 줄. 줄바꿈을 우선하고, 한 줄이 길면 비슷한 길이로 나눕니다."""
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        return []
    raw = [l.strip() for l in text.split("\n") if l.strip()]
    if len(raw) == 1 and len(raw[0]) > 34:
        one = raw[0]
        parts = [s.strip() for s in re.split(r"(?<=[.!?。！？])\s*", one) if s.strip()]
        if len(parts) > 1 and max(len(s) for s in parts) <= 45:
            raw = parts
    rows = []
    for line in raw:
        line = re.sub(r"\s+", " ", line).strip()
        if line:
            rows.extend(_chunk(line))
    return [r for r in rows if r]


def _timeline(cues: list, total: float) -> list:
    """글자 수에 비례해 자막 시간을 배분합니다(최소 0.7초, 겹치지 않게)."""
    if not cues:
        return []
    weights = [len(c) + 4 for c in cues]
    every = sum(weights)
    rows, t = [], 0.0
    for c, w in zip(cues, weights):
        dur = max(0.7, total * w / every)
        rows.append({"text": c, "start": round(t, 3), "end": round(t + dur, 3)})
        t += dur
    # 마지막 자막은 음성 끝까지
    rows[-1]["end"] = round(max(rows[-1]["start"] + 0.7, total), 3)
    # 앞 자막이 다음 자막을 넘지 않게
    for i in range(len(rows) - 1):
        if rows[i]["end"] > rows[i + 1]["start"]:
            rows[i]["end"] = rows[i + 1]["start"]
    return rows


def cut_plan(total: float) -> list:
    """음성 길이를 1.5~2.5초 컷으로 나눕니다(합 = total, 조금씩 길이를 바꿔 리듬)."""
    total = max(0.5, float(total))
    n = max(1, int(round(total / 2.0)))
    if total / n > CUT_MAX:
        n = int(math.ceil(total / CUT_MAX))
    if n > 1 and total / n < CUT_MIN:
        n = max(1, int(math.floor(total / CUT_MIN)))
    base = total / n
    if n == 1:
        return [round(total, 3)]
    a = min(CUT_MAX, max(CUT_MIN, base * 0.88))
    b = 2 * base - a
    if not (CUT_MIN <= b <= CUT_MAX):
        a = b = base
    durs = [a if i % 2 == 0 else b for i in range(n)]
    last = total - sum(durs[:-1])
    if CUT_MIN - 0.001 <= last <= CUT_MAX + 0.001:
        durs[-1] = last
    else:
        durs = [base] * n
    return [round(d, 3) for d in durs]


# ---------------------------------------------------------------- 글자 그리기
def _font(size: int):
    from PIL import ImageFont
    path = _find_font()
    if path:
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            pass
    return ImageFont.load_default()


def _text_width(text: str, font) -> float:
    try:
        return font.getlength(text)
    except Exception:
        return len(text) * font.size * 0.95


def _wrap_chars(text: str, font, max_w: int) -> list:
    """화면 폭에 맞춰 줄을 나눕니다 — **공백(단어) 기준 우선**.

    v2.9 수정(단어 중간 끊김 버그):
    - 줄 안에 공백이 하나라도 있으면 예전의 '55% 이후에서만 자르기' 규칙을 쓰지 않고
      단어 단위로 먼저 나눕니다. (예: '대전 세종 반짝반짝홈케어는' → 단어가 갈라지지 않음)
    - 쉼표·가운뎃점·콜론 뒤에서도 끊을 수 있게 토큰을 나눕니다.
    - 공백 없이 한 단어가 화면보다 길 때만 그 단어를 글자 단위로 나눕니다(마지막 수단).
    """
    text = (text or "").replace("\r", " ").replace("\n", " ").strip()
    if not text:
        return []
    if _text_width(text, font) <= max_w:
        return [text]

    # 공백·쉼표 뒤에서 끊을 수 있는 토큰으로 나눔(구분자는 앞 토큰에 붙여 둠)
    tokens = re.findall(r"[^\s,、·:;—]+[\s,、·:;—]*", text) or [text]
    lines, cur = [], ""
    for token in tokens:
        candidate = (cur + token).rstrip()
        if not cur:
            cur = token
        elif _text_width(candidate, font) <= max_w:
            cur = cur + token
        else:
            lines.append(cur.strip())
            cur = token.lstrip()
        # 한 토큰이 혼자 화면보다 길면 그때만 글자 단위로 나눔
        while _text_width(cur.rstrip(), font) > max_w and len(cur.strip()) > 1:
            piece = ""
            for ch in cur.rstrip():
                if piece and _text_width(piece + ch, font) > max_w:
                    break
                piece += ch
            if piece:
                lines.append(piece.strip())
                cur = cur.rstrip()[len(piece):].lstrip()
            else:
                break
    if cur.strip():
        lines.append(cur.strip())
    # 빈 줄 제거
    lines = [l for l in lines if l]
    return lines or [text]


def _render_strip(lines: list, font, fill, stroke_w: int, strip_h: int,
                  top_line_y: float, line_gap: float, width: int = W):
    """투명 띠 위에 가운데 정렬 글자를 그립니다(외곽선 + 살짝 그림자)."""
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (width, strip_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    y = top_line_y
    for line in lines:
        x = width // 2
        draw.text((x, y + 5), line, font=font, fill=(0, 0, 0, 170), anchor="mm",
                  stroke_width=stroke_w, stroke_fill=(0, 0, 0, 170))
        draw.text((x, y), line, font=font, fill=fill, anchor="mm",
                  stroke_width=stroke_w, stroke_fill=(0, 0, 0, 255))
        y += line_gap
    return img


def _hook_image(hook: str, path: str) -> bool:
    """상단 후킹 2줄(노란 글씨 + 검정 외곽선). 내용이 없으면 False."""
    lines = [l.strip() for l in (hook or "").replace("\r", "").split("\n") if l.strip()]
    if not lines:
        return False
    lines = lines[:2]
    pick = None
    for size in (96, 88, 80, 72, 64, 56, 48):
        font = _font(size)
        wrapped = []
        for line in lines:
            wrapped.extend(_wrap_chars(line, font, 960))
        if len(wrapped) <= 2 and all(_text_width(l, font) <= 980 for l in wrapped):
            pick = (font, wrapped, size)
            break
    if not pick:
        font = _font(48)
        wrapped = []
        for line in lines:
            wrapped.extend(_wrap_chars(line, font, 980))
        pick = (font, wrapped[:2], 48)
    font, wrapped, size = pick
    gap = size * 1.16
    top = HOOK_STRIP_H / 2 - gap * (len(wrapped) - 1) / 2
    img = _render_strip(wrapped, font, (255, 214, 10, 255), max(6, size // 11),
                        HOOK_STRIP_H, top, gap)
    img.save(path)
    return True


def _caption_image(lines: list, path: str):
    """하단 자막(흰 글씨 + 검정 외곽선). 2줄까지, 넘치면 글자를 줄입니다."""
    pick = None
    for size in (86, 80, 74, 68, 62, 56, 50, 44):
        font = _font(size)
        wrapped = []
        for line in lines:
            wrapped.extend(_wrap_chars(line, font, 960))
        if len(wrapped) <= 2 and all(_text_width(l, font) <= 980 for l in wrapped):
            pick = (font, wrapped, size)
            break
    if not pick:
        font = _font(44)
        wrapped = []
        for line in lines:
            wrapped.extend(_wrap_chars(line, font, 980))
        pick = (font, wrapped[:2], 44)
    font, wrapped, size = pick
    gap = size * 1.16
    top = CAP_STRIP_H / 2 - gap * (len(wrapped) - 1) / 2
    img = _render_strip(wrapped, font, (255, 255, 255, 255), max(6, size // 9),
                        CAP_STRIP_H, top, gap)
    img.save(path)


def _background_image(path: str, idx: int):
    """클립을 하나도 안 넣었을 때 쓰는 어두운 그라데이션 배경."""
    from PIL import Image
    colors = [((18, 28, 46), (58, 44, 32)), ((30, 22, 40), (18, 44, 52)),
              ((16, 34, 30), (44, 30, 46)), ((36, 28, 22), (16, 26, 44))]
    c0, c1 = colors[idx % len(colors)]
    img = Image.new("RGB", (W, H), c0)
    px = img.load()
    for y in range(H):
        r = (y / H)
        row = tuple(int(c0[i] + (c1[i] - c0[i]) * r) for i in range(3))
        for x in range(W):
            px[x, y] = row
    img.save(path, quality=92)


# ---------------------------------------------------------------- 음성
def _tts(text: str, voice: str, rate: str, out_mp3: str, on_progress=None):
    try:
        import edge_tts
    except Exception:
        raise RuntimeError(
            "무료 음성(edge-tts)이 설치되어 있지 않습니다. 검은 창에서 `pip install edge-tts` 를 실행하거나, "
            "직접 만든 음성 파일(mp3·wav)을 올려 주세요.")

    async def go():
        talk = edge_tts.Communicate(text, voice or "ko-KR-SunHiNeural", rate=rate or "+0%")
        await talk.save(out_mp3)

    last = None
    for attempt in (1, 2):
        try:
            asyncio.run(go())
            if os.path.exists(out_mp3) and os.path.getsize(out_mp3) > 800:
                return
            last = "음성 파일이 비어 있습니다"
        except Exception as e:      # 인터넷이 잠깐 끊긴 경우 한 번 더
            last = e
            if on_progress:
                on_progress(f"음성 다시 시도({attempt}/2)…")
            time.sleep(1.5)
    raise RuntimeError(f"무료 음성(edge-tts) 생성에 실패했습니다: {last}. 인터넷 연결을 확인해 주세요.")


def _norm_audio(src: str, dst: str, total: float, bgm: str = "", bgm_db: int = -19):
    """음성을 44.1kHz 스테레오 AAC 로 맞추고, 배경음악이 있으면 낮춰 섞습니다."""
    ffmpeg = _tool("ffmpeg")
    cmd = [ffmpeg, "-y", "-i", src]
    if bgm:
        cmd += ["-stream_loop", "-1", "-i", bgm]
        fc = ("[0:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,"
              "apad[a0];"
              "[1:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,"
              f"volume={bgm_db}dB[a1];"
              "[a0][a1]amix=inputs=2:duration=first:normalize=0[a]")
        cmd += ["-filter_complex", fc, "-map", "[a]"]
    else:
        cmd += ["-af", "aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo"]
    cmd += ["-t", f"{total:.3f}", "-c:a", "aac", "-b:a", "160k", dst]
    res = _run(cmd)
    if res.returncode != 0 or not os.path.exists(dst):
        _fail(cmd, res, "음성 준비")


# ---------------------------------------------------------------- 영상 컷
def _make_cut(item: dict, dur: float, dst: str, start: float = 0.0):
    """한 컷(1.5~2.5초)을 1080×1920 무음 mp4 로 만듭니다.

    같은 클립을 여러 번 쓸 때는 start 만큼 건너뛰어 앞부분만 반복되지 않게 합니다.
    """
    ffmpeg = _tool("ffmpeg")
    vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase,"
          f"crop={W}:{H},setsar=1,fps={FPS},format=yuv420p")
    src = item["path"]
    cmd = [ffmpeg, "-y"]
    if item["kind"] == "image":
        cmd += ["-loop", "1", "-t", f"{dur:.3f}", "-i", src]
    else:
        if start > 0.05:
            cmd += ["-ss", f"{start:.3f}"]
        cmd += ["-stream_loop", "-1", "-t", f"{dur:.3f}", "-i", src]
    cmd += ["-vf", vf, "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
            "-g", str(FPS * 2), "-pix_fmt", "yuv420p", dst]
    res = _run(cmd)
    if res.returncode != 0 or not os.path.exists(dst):
        _fail(cmd, res, f"컷 만들기({item['name']})")


def _concat(segments: list, dst: str):
    """컷들을 이어 붙입니다. 목록 파일에는 파일 이름만 적고 그 폴더에서 돌립니다
    (윈도우에서 한글 경로가 목록 파일에서 깨지는 문제를 피합니다)."""
    ffmpeg = _tool("ffmpeg")
    work = os.path.dirname(os.path.abspath(dst))
    names = [os.path.basename(s) for s in segments]
    list_path = os.path.join(work, "concat_list.txt")
    with open(list_path, "w", encoding="utf-8") as f:
        for name in names:
            f.write("file '" + name.replace("'", "'\\''") + "'\n")
    cmd = [ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", os.path.basename(list_path),
           "-c", "copy", os.path.basename(dst)]
    res = _run(cmd, cwd=work)
    if res.returncode != 0 or not os.path.exists(dst):
        _fail(cmd, res, "컷 이어 붙이기")


# ---------------------------------------------------------------- 최종 합성
def _finalize(video: str, audio: str, hook_png: str, caps: list, total: float,
              dst: str, on_progress=None) -> float:
    ffmpeg = _tool("ffmpeg")
    cmd = [ffmpeg, "-y", "-i", video, "-i", audio]
    inputs = 2
    hook_idx = cap_start = None
    if hook_png:
        cmd += ["-loop", "1", "-i", hook_png]
        hook_idx = inputs
        inputs += 1
    if caps:
        cap_start = inputs
        for c in caps:
            cmd += ["-loop", "1", "-i", c["png"]]
            inputs += 1

    parts = [f"[0:v]scale={W}:{H},setsar=1,fps={FPS},format=yuv420p[b0]"]
    cur = "b0"
    n = 1
    if hook_idx is not None:
        parts.append(f"[{cur}][{hook_idx}:v]overlay=0:{HOOK_TOP}:"
                     f"enable='lt(t,2.0)'[b{n}]")
        cur = f"b{n}"
        n += 1
    if caps:
        for k, c in enumerate(caps):
            s, e = c["start"], c["end"]
            parts.append(f"[{cur}][{cap_start + k}:v]overlay=0:{CAP_TOP}:"
                         f"enable='between(t,{s:.3f},{e:.3f})'[b{n}]")
            cur = f"b{n}"
            n += 1

    # 10MB 를 넘지 않게 영상 비트레이트를 미리 계산(1080×1920)
    budget_kbps = int(MAX_BYTES * 8 / max(1.0, total) / 1000 * 0.9) - 140
    budget_kbps = max(650, min(2600, budget_kbps))
    fc = ";".join(parts)
    cmd += ["-filter_complex", fc, "-map", f"[{cur}]", "-map", "1:a",
            "-t", f"{total:.3f}",
            "-c:v", "libx264", "-preset", "veryfast", "-profile:v", "high",
            "-b:v", f"{budget_kbps}k", "-maxrate", f"{budget_kbps}k",
            "-bufsize", f"{int(budget_kbps * 1.6)}k",
            "-pix_fmt", "yuv420p", "-g", str(FPS * 2),
            "-c:a", "aac", "-b:a", "128k", "-ar", "44100",
            "-movflags", "+faststart", dst]
    if on_progress:
        on_progress(f"최종 합성 중… (영상 {budget_kbps}kbps)")
    res = _run(cmd)
    if res.returncode != 0 or not os.path.exists(dst):
        _fail(cmd, res, "최종 합성")

    # 혹시 10MB 를 넘으면 한 번 더 낮춰 인코딩
    if os.path.getsize(dst) > MAX_BYTES:
        if on_progress:
            on_progress("10MB를 넘어 조금 더 압축합니다…")
        retry = dst + ".small.mp4"
        cmd2 = [c if c != dst else retry for c in cmd]
        idx = cmd2.index(f"{budget_kbps}k")
        cmd2[idx] = f"{int(budget_kbps * 0.65)}k"
        res2 = _run(cmd2)
        if res2.returncode == 0 and os.path.exists(retry):
            os.replace(retry, dst)
    return budget_kbps


# ---------------------------------------------------------------- 조립
def assemble(clips=None, hook: str = "", script: str = "", voice: str = "",
             rate: str = "+0%", audio_path: str = "", bgm_path: str = "",
             bgm_db: int = -19, on_progress=None) -> dict:
    """쇼츠 한 편을 만듭니다. 결과 dict 에 mp4 경로·길이·자막 목록을 담아 돌려줍니다."""
    say = on_progress or (lambda m: logs.log("🎬 " + m))

    if not _tool("ffmpeg"):
        raise RuntimeError("FFmpeg를 찾지 못했습니다. [설치하기.bat]를 다시 실행해 주세요.")
    items = _clean_clips(clips or [])
    script = (script or "").strip()
    audio_path = (audio_path or "").strip()
    bgm_path = (bgm_path or "").strip()
    if bgm_path:
        if not os.path.exists(bgm_path):
            raise ValueError(f"배경음악 파일이 없습니다: {bgm_path}")
        if os.path.splitext(bgm_path)[1].lower() not in AUDIO_EXT:
            raise ValueError("배경음악은 mp3·wav 같은 음성 파일이어야 합니다.")
    if audio_path:
        if not os.path.exists(audio_path):
            raise ValueError(f"음성 파일이 없습니다: {audio_path}")
        if os.path.splitext(audio_path)[1].lower() not in AUDIO_EXT:
            raise ValueError("올린 음성은 mp3·wav 같은 음성 파일이어야 합니다. (영상은 클립으로 넣어 주세요)")
    if not script and not audio_path:
        raise ValueError("대본을 넣거나 음성 파일을 올려 주세요.")

    os.makedirs(paths.OUTPUT_DIR, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    final = os.path.join(paths.OUTPUT_DIR, f"shorts_{stamp}.mp4")
    work = os.path.join(paths.OUTPUT_DIR, f"shorts_{stamp}_work")
    os.makedirs(work, exist_ok=True)

    # 1) 음성 ------------------------------------------------------------
    if audio_path:
        say("올려 주신 음성을 준비합니다…")
        narr_src = audio_path
    else:
        say(f"무료 음성으로 읽는 중… ({voice or 'ko-KR-SunHiNeural'})")
        narr_src = os.path.join(work, "voice.mp3")
        _tts(script, voice, rate, narr_src, say)
    total = _duration(narr_src)
    if total <= 0.2:
        raise RuntimeError("음성 길이가 0초입니다. 대본이나 음성 파일을 확인해 주세요.")
    trimmed = False
    if total > MAX_SECONDS:
        total = MAX_SECONDS
        trimmed = True
    say(f"음성 길이 {total:.1f}초" + (" (3분에서 자름)" if trimmed else ""))

    audio_m4a = os.path.join(work, "audio.m4a")
    _norm_audio(narr_src, audio_m4a, total, bgm_path, bgm_db)

    # 2) 자막 시간표 ------------------------------------------------------
    cue_texts = split_script(script)
    cues = _timeline(cue_texts, total)
    say(f"자막 {len(cues)}줄을 음성에 맞춰 배분했습니다.")

    # 3) 컷 배분 ----------------------------------------------------------
    cuts = cut_plan(total)
    if not items:
        for i in range(min(len(cuts), 4)):
            p = os.path.join(work, f"bg_{i}.png")
            _background_image(p, i)
            items.append({"path": p, "kind": "image", "name": "배경"})
        say("클립이 없어 어두운 배경으로 채웁니다.")
    plan = []
    for i, d in enumerate(cuts):
        plan.append((items[i % len(items)], d))

    # 원본 영상 길이(같은 클립을 다시 쓸 때 앞부분만 반복되지 않게 건너뛸 위치 계산)
    src_len = {}
    for item in items:
        if item["kind"] == "video":
            try:
                src_len[item["path"]] = _duration(item["path"])
            except Exception:
                src_len[item["path"]] = 0.0

    # 4) 컷 만들기 --------------------------------------------------------
    segs, cursor = [], {}
    for i, (item, d) in enumerate(plan):
        seg = os.path.join(work, f"cut_{i:03d}.mp4")
        start = 0.0
        if item["kind"] == "video":
            total_src = src_len.get(item["path"], 0.0)
            cur = cursor.get(item["path"], 0.0)
            if total_src > d + 0.1 and cur + d > total_src - 0.05:
                cur = 0.0                       # 끝까지 갔으면 처음부터 다시
            start = cur if total_src > d + 0.1 else 0.0
            cursor[item["path"]] = start + d
        _make_cut(item, d, seg, start)
        segs.append(seg)
        if i % 4 == 3 or i == len(plan) - 1:
            say(f"컷 {i + 1}/{len(plan)} 준비")
    joined = os.path.join(work, "joined.mp4")
    _concat(segs, joined)

    # 5) 글자 -------------------------------------------------------------
    hook_png = ""
    if hook and hook.strip():
        hp = os.path.join(work, "hook.png")
        if _hook_image(hook, hp):
            hook_png = hp
            say("상단 후킹 2줄을 넣었습니다(0~2초).")
    cap_rows = []
    for i, c in enumerate(cues):
        p = os.path.join(work, f"cap_{i:03d}.png")
        _caption_image([c["text"]], p)
        cap_rows.append({"png": p, "start": c["start"], "end": c["end"], "text": c["text"]})
    if cap_rows:
        say(f"하단 자막 {len(cap_rows)}개를 그렸습니다.")

    # 6) 최종 -------------------------------------------------------------
    kbps = _finalize(joined, audio_m4a, hook_png, cap_rows, total, final, say)
    size = os.path.getsize(final)
    if size > MAX_BYTES:
        raise RuntimeError(f"영상을 10MB 아래로 줄이지 못했습니다({size / 1048576:.1f}MB). "
                           "클립을 줄이거나 대본을 짧게 해 주세요.")

    # 작업 폴더는 남기지 않습니다(결과 mp4 만)
    try:
        shutil.rmtree(work, ignore_errors=True)
    except Exception:
        pass

    say(f"완성: {os.path.basename(final)} · {total:.1f}초 · {size / 1048576:.1f}MB")
    return {
        "ok": True, "mp4": final, "name": os.path.basename(final),
        "duration": round(total, 2), "size": size, "size_mb": round(size / 1048576, 2),
        "clips": len(items), "cuts": len(plan), "cut_seconds": round(sum(cuts) / len(cuts), 2),
        "cues": [{"text": c["text"], "start": c["start"], "end": c["end"]} for c in cues],
        "hook": (hook or "").strip(), "voice": (voice or "ko-KR-SunHiNeural") if not audio_path else "올린 음성",
        "audio": "올린 음성" if audio_path else "edge-tts", "bgm": bool(bgm_path),
        "bitrate_kbps": kbps, "trimmed": trimmed,
    }
