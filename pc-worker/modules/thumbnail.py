"""썸네일 생성 (Pillow, 로컬 · 무료).

우리 규칙
- 1080×1080 (정사각) 기본, 유튜브용은 1280×720
- 사진 위에 굵은 고딕, 검정 외곽선 큰 글씨
- 핵심 4~8자, 최대 2줄, 화면 위쪽 50% 안에 배치
- 글씨 크기는 칸에 맞춰 자동으로 키우고 줄입니다(작을수록 크게).
"""
import os
from datetime import datetime

from . import paths

FONT_CANDIDATES = [
    "C:/Windows/Fonts/malgunbd.ttf",
    "C:/Windows/Fonts/malgun.ttf",
    "C:/Windows/Fonts/NanumGothicBold.ttf",
    "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf",
    "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
    "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.otf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/System/Library/Fonts/AppleSDGothicNeo.ttc",
]


def _font_path() -> str:
    for p in FONT_CANDIDATES:
        if os.path.exists(p):
            return p
    return ""


def _split_lines(text: str, max_lines: int = 2) -> list[str]:
    text = " ".join((text or "").split())
    if not text:
        return [""]
    if len(text) <= 8:
        return [text]
    # 공백 기준으로 두 줄, 공백이 없으면 글자 수 기준으로 자릅니다.
    if " " in text:
        words = text.split(" ")
        best = None
        for i in range(1, len(words)):
            a, b = " ".join(words[:i]), " ".join(words[i:])
            score = abs(len(a) - len(b))
            if best is None or score < best[0]:
                best = (score, [a, b])
        lines = best[1] if best else [text]
    else:
        mid = (len(text) + 1) // 2
        lines = [text[:mid], text[mid:]]
    return lines[:max_lines]


def make_thumbnail(photo_path: str, text: str, out_path: str = "", size: int = 1080,
                   ratio: str = "1:1", brand: str = "") -> str:
    from PIL import Image, ImageDraw, ImageFilter, ImageFont

    if ratio == "16:9":
        W, H = 1280, 720
    else:
        W, H = size, size

    if photo_path and os.path.exists(photo_path):
        img = Image.open(photo_path).convert("RGB")
        # 가운데 기준으로 꽉 채우기
        sw, sh = img.size
        scale = max(W / sw, H / sh)
        img = img.resize((int(sw * scale) + 1, int(sh * scale) + 1), Image.LANCZOS)
        left = (img.width - W) // 2
        top = (img.height - H) // 2
        img = img.crop((left, top, left + W, top + H))
    else:
        img = Image.new("RGB", (W, H), (32, 64, 120))

    # 위쪽에 어두운 그라데이션을 깔아 흰 글씨가 묻히지 않게 합니다.
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    for y in range(int(H * 0.62)):
        alpha = int(170 * (1 - y / (H * 0.62)))
        od.line([(0, y), (W, y)], fill=(0, 0, 0, alpha))
    img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")

    draw = ImageDraw.Draw(img)
    fp = _font_path()
    lines = _split_lines(text, 2)

    max_w = int(W * 0.88)
    font_size = int(H * (0.20 if len(lines) == 1 else 0.17))
    font = None
    while font_size > 28:
        try:
            font = ImageFont.truetype(fp, font_size) if fp else ImageFont.load_default()
        except Exception:
            font = ImageFont.load_default()
            break
        widest = max(draw.textlength(ln, font=font) for ln in lines)
        if widest <= max_w:
            break
        font_size -= 6

    line_h = int(font_size * 1.22)
    total_h = line_h * len(lines)
    y = int(H * 0.30) - total_h // 2
    stroke = max(4, font_size // 12)
    for ln in lines:
        w = draw.textlength(ln, font=font)
        draw.text(((W - w) / 2, y), ln, font=font, fill=(255, 255, 255),
                  stroke_width=stroke, stroke_fill=(0, 0, 0))
        y += line_h

    if brand:
        small = ImageFont.truetype(fp, max(22, int(H * 0.028))) if fp else ImageFont.load_default()
        draw.text((int(W * 0.045), int(H * 0.92)), brand, font=small, fill=(255, 255, 255),
                  stroke_width=2, stroke_fill=(0, 0, 0))

    os.makedirs(paths.OUTPUT_DIR, exist_ok=True)
    if not out_path:
        out_path = os.path.join(paths.OUTPUT_DIR, f"thumb_{datetime.now():%Y%m%d_%H%M%S}.png")
    img.save(out_path, "PNG")
    return out_path
