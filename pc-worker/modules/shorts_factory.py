import asyncio
import os
import subprocess
import time
import edge_tts
from PIL import Image, ImageDraw, ImageFont

BASE_DIR = os.path.dirname(os.path.dirname(__file__))
OUT_DIR = os.path.join(BASE_DIR, "output")


def _find_korean_font() -> str:
    candidates = [
        "C:/Windows/Fonts/malgunbd.ttf",
        "C:/Windows/Fonts/malgun.ttf",
        "C:/Windows/Fonts/NanumGothicBold.ttf",
        "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf",
    ]
    for c in candidates:
        if os.path.exists(c):
            return c
    return ""


def _wrap_text(text: str, max_chars: int = 16) -> list[str]:
    words = text.split()
    lines = []
    cur = ""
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


def _render_scene_image(hook: str, caption: str, idx: int, out_path: str):
    W, H = 1080, 1920
    img = Image.new("RGB", (W, H), (18, 22, 32))
    draw = ImageDraw.Draw(img)

    # 부드러운 그라데이션 느낌의 배경 박스
    colors = [(26, 36, 58), (34, 28, 54), (20, 44, 52), (42, 30, 46)]
    bg = colors[idx % len(colors)]
    draw.rectangle([0, 0, W, H], fill=bg)
    draw.rectangle([60, 420, W - 60, H - 460], fill=(255, 255, 255), outline=(220, 225, 235), width=4)

    font_path = _find_korean_font()
    font_big = ImageFont.truetype(font_path, 68) if font_path else ImageFont.load_default()
    font_sub = ImageFont.truetype(font_path, 58) if font_path else ImageFont.load_default()

    # 상단 후킹 문구 (첫 장면에만 강하게)
    if idx == 0 and hook:
        y = 180
        for line in _wrap_text(hook, 15):
            draw.text((W // 2, y), line, font=font_big, fill=(255, 220, 70), anchor="mm")
            y += 88

    # 중앙 카드 자막
    y = H // 2 - 40
    for line in _wrap_text(caption, 14):
        draw.text((W // 2, y), line, font=font_sub, fill=(20, 24, 34), anchor="mm")
        y += 82

    img.save(out_path, quality=95)


async def _tts_async(text: str, voice: str, out_mp3: str):
    communicate = edge_tts.Communicate(text, voice)
    await communicate.save(out_mp3)


def _get_audio_duration(path: str) -> float:
    cmd = [
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", path
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return float(res.stdout.strip())


def build_shorts_video(script_data: dict, voice: str = "ko-KR-InJoonNeural", log_fn=None) -> str:
    def log(msg):
        if log_fn:
            log_fn(msg)

    os.makedirs(OUT_DIR, exist_ok=True)
    job_id = time.strftime("%Y%m%d_%H%M%S")
    job_dir = os.path.join(OUT_DIR, f"shorts_{job_id}")
    os.makedirs(job_dir, exist_ok=True)

    hook = script_data.get("hook", "")
    scenes = script_data.get("scenes", [])
    if not scenes:
        raise ValueError("장면(scenes) 데이터가 비어 있습니다.")

    concat_list_path = os.path.join(job_dir, "concat.txt")
    segment_paths = []

    for i, sc in enumerate(scenes):
        nar = sc.get("narration", "").strip()
        cap = sc.get("caption", nar).strip()
        if not nar:
            continue

        log(f"[{i+1}/{len(scenes)}] 음성 생성 및 장면 렌더링 중...")
        mp3_path = os.path.join(job_dir, f"scene_{i}.mp3")
        img_path = os.path.join(job_dir, f"scene_{i}.png")
        seg_path = os.path.join(job_dir, f"scene_{i}.mp4")

        asyncio.run(_tts_async(nar, voice, mp3_path))
        dur = _get_audio_duration(mp3_path) + 0.15
        _render_scene_image(hook, cap, i, img_path)

        cmd = [
            "ffmpeg", "-y",
            "-loop", "1", "-i", img_path,
            "-i", mp3_path,
            "-t", f"{dur:.2f}",
            "-vf", "scale=1080:1920,format=yuv420p",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
            "-c:a", "aac", "-b:a", "128k",
            "-shortest", seg_path
        ]
        subprocess.run(cmd, capture_output=True, check=True)
        segment_paths.append(seg_path)

    with open(concat_list_path, "w", encoding="utf-8") as f:
        for sp in segment_paths:
            f.write(f"file '{sp}'\n")

    final_mp4 = os.path.join(job_dir, f"shorts_{job_id}.mp4")
    log("최종 쇼츠 MP4 병합 중...")
    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0",
        "-i", concat_list_path, "-c", "copy", final_mp4
    ], capture_output=True, check=True)

    log(f"쇼츠 완성! {final_mp4}")
    return final_mp4
