"""쇼츠 공장: 대본 → 음성(Edge TTS, 무료) → 9:16 MP4 (FFmpeg).

이 조립은 이 PC 안에서만 돌아가서 무료입니다.
생성형 영상(B-roll)·이미지·AI 음악은 유료 크레딧이 있어야 해서 이 프로그램에서는 '불가'로 표시합니다.
"""
import asyncio
import os
import subprocess
import time

from . import logs, paths

OUT_DIR = paths.OUTPUT_DIR


def _find_korean_font() -> str:
    for c in [
        "C:/Windows/Fonts/malgunbd.ttf",
        "C:/Windows/Fonts/malgun.ttf",
        "C:/Windows/Fonts/NanumGothicBold.ttf",
        "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf",
        "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.otf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]:
        if os.path.exists(c):
            return c
    return ""


def _wrap(text: str, max_chars: int = 14) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 <= max_chars:
            cur = (cur + " " + w).strip()
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines or [text]


def _render_scene(hook: str, caption: str, idx: int, out_path: str):
    from PIL import Image, ImageDraw, ImageFont

    W, H = 1080, 1920
    colors = [(20, 33, 56), (32, 26, 50), (16, 40, 48), (44, 28, 44)]
    img = Image.new("RGB", (W, H), colors[idx % len(colors)])
    draw = ImageDraw.Draw(img)
    draw.rectangle([60, 520, W - 60, 1400], fill=(255, 255, 255), outline=(228, 232, 240), width=4)

    fp = _find_korean_font()
    f_big = ImageFont.truetype(fp, 76) if fp else ImageFont.load_default()
    f_sub = ImageFont.truetype(fp, 62) if fp else ImageFont.load_default()

    if idx == 0 and hook:
        y = 240
        for line in _wrap(hook, 10):
            draw.text((W // 2, y), line, font=f_big, fill=(255, 224, 64), anchor="mm",
                      stroke_width=6, stroke_fill=(0, 0, 0))
            y += 96

    y = H // 2
    for line in _wrap(caption, 12):
        draw.text((W // 2, y), line, font=f_sub, fill=(18, 22, 30), anchor="mm")
        y += 86

    img.save(out_path, quality=95)


async def _tts_async(text: str, voice: str, out_mp3: str):
    import edge_tts
    await edge_tts.Communicate(text, voice).save(out_mp3)


def _duration(path: str) -> float:
    res = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", path],
        capture_output=True, text=True, check=True,
    )
    return float(res.stdout.strip())


def _need_ffmpeg():
    try:
        subprocess.run(["ffmpeg", "-version"], capture_output=True, check=True)
    except Exception:
        raise RuntimeError(
            "FFmpeg가 없습니다. [설치하기.bat]를 실행하거나 https://ffmpeg.org 에서 설치 후 다시 시도해 주세요."
        )


def build_shorts_video(script_data: dict, voice: str = "ko-KR-InJoonNeural") -> str:
    _need_ffmpeg()
    os.makedirs(OUT_DIR, exist_ok=True)
    job_id = time.strftime("%Y%m%d_%H%M%S")
    job_dir = os.path.join(OUT_DIR, f"shorts_{job_id}")
    os.makedirs(job_dir, exist_ok=True)

    hook = script_data.get("hook", "")
    scenes = script_data.get("scenes", [])
    if not scenes:
        raise ValueError("장면(scenes)이 비어 있습니다. 대본을 먼저 만들어 주세요.")

    segments = []
    for i, sc in enumerate(scenes):
        narration = (sc.get("narration") or "").strip()
        caption = (sc.get("caption") or narration).strip()
        if not narration:
            continue
        logs.log(f"[{i+1}/{len(scenes)}] 음성·장면 준비 중...")
        mp3 = os.path.join(job_dir, f"scene_{i}.mp3")
        png = os.path.join(job_dir, f"scene_{i}.png")
        seg = os.path.join(job_dir, f"scene_{i}.mp4")
        asyncio.run(_tts_async(narration, voice, mp3))
        dur = _duration(mp3) + 0.15
        _render_scene(hook, caption, i, png)
        subprocess.run([
            "ffmpeg", "-y", "-loop", "1", "-i", png, "-i", mp3, "-t", f"{dur:.2f}",
            "-vf", "scale=1080:1920,format=yuv420p",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
            "-c:a", "aac", "-b:a", "128k", "-shortest", seg,
        ], capture_output=True, check=True)
        segments.append(seg)

    list_path = os.path.join(job_dir, "concat.txt")
    with open(list_path, "w", encoding="utf-8") as f:
        for s in segments:
            f.write(f"file '{s}'\n")

    final = os.path.join(job_dir, f"shorts_{job_id}.mp4")
    logs.log("최종 MP4 병합 중...")
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", list_path, "-c", "copy", final],
                   capture_output=True, check=True)
    logs.log(f"🎬 쇼츠 완성: {final}")
    return final
