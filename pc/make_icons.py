"""PC작업실 홈 화면 아이콘 생성 (외부 라이브러리 없이 Pillow 만 사용).

실행: python make_icons.py  → icons/ 폴더에 PNG 5종을 만듭니다.
"""
import math
import os

from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "icons")
S = 4  # 4배로 그린 뒤 줄여서 가장자리를 부드럽게


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def gradient(size, top, bottom):
    img = Image.new("RGB", (size, size), top)
    d = ImageDraw.Draw(img)
    for y in range(size):
        d.line([(0, y), (size, y)], fill=lerp(top, bottom, y / max(1, size - 1)))
    return img


def rounded_mask(size, radius):
    m = Image.new("L", (size, size), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, size - 1, size - 1], radius=radius, fill=255)
    return m


def draw_icon(size=512, maskable=False):
    n = size * S
    # 배경: 남색 → 보라 세로 그라데이션 + 왼쪽 위 은은한 빛
    bg = gradient(n, (18, 22, 46), (74, 54, 158)).convert("RGBA")
    glow = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    cx, cy, r = n * 0.24, n * 0.16, n * 0.60
    gd.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(124, 92, 255, 70))
    glow = glow.filter(ImageFilter.GaussianBlur(n * 0.09))
    bg = Image.alpha_composite(bg, glow)

    # 안전 영역: maskable 은 내용을 80% 로 줄입니다
    k = 0.78 if maskable else 1.0

    def X(v):
        return n / 2 + (v - 0.5) * n * k

    def Y(v):
        return n / 2 + (v - 0.5) * n * k

    def box(x0, y0, x1, y1):
        return [X(x0), Y(y0), X(x1), Y(y1)]

    def layer():
        return Image.new("RGBA", (n, n), (0, 0, 0, 0))

    # 1) 노트북 화면(유리) + 받침
    lay = layer()
    d = ImageDraw.Draw(lay)
    d.rounded_rectangle(box(0.20, 0.255, 0.80, 0.655), radius=n * 0.045 * k,
                        fill=(20, 26, 52, 150), outline=(255, 255, 255, 135), width=max(2, int(n * 0.009)))
    d.rounded_rectangle(box(0.135, 0.655, 0.865, 0.722), radius=n * 0.026 * k, fill=(255, 255, 255, 225))
    d.rounded_rectangle(box(0.435, 0.678, 0.565, 0.694), radius=n * 0.009 * k, fill=(96, 84, 168, 235))
    bg = Image.alpha_composite(bg, lay)

    # 2) 화면 속 작업 줄 3개 + 연결 초록 점
    lay = layer()
    d = ImageDraw.Draw(lay)
    for i, w in enumerate((0.40, 0.30, 0.345)):
        y = 0.355 + i * 0.088
        d.rounded_rectangle(box(0.265, y, 0.265 + w, y + 0.038), radius=n * 0.019 * k,
                            fill=(255, 255, 255, int(235 - i * 45)))
    r0 = n * 0.024 * k
    d.ellipse([X(0.700) - r0, Y(0.325) - r0, X(0.700) + r0, Y(0.325) + r0], fill=(52, 211, 153, 255))
    bg = Image.alpha_composite(bg, lay)

    # 3) 원격 전파 — 오른쪽 위
    lay = layer()
    d = ImageDraw.Draw(lay)
    for rad, alpha, w in ((0.070, 240, 0.018), (0.122, 175, 0.016), (0.174, 110, 0.014)):
        bbox = [X(0.812) - n * rad * k, Y(0.168) - n * rad * k, X(0.812) + n * rad * k, Y(0.168) + n * rad * k]
        d.arc(bbox, start=-62, end=62, fill=(34, 211, 238, alpha), width=max(2, int(n * w)))
    d.ellipse([X(0.812) - n * 0.019 * k, Y(0.168) - n * 0.019 * k,
               X(0.812) + n * 0.019 * k, Y(0.168) + n * 0.019 * k], fill=(34, 211, 238, 255))
    bg = Image.alpha_composite(bg, lay)

    # 4) 반짝임
    lay = layer()
    d = ImageDraw.Draw(lay)

    def spark(cx_, cy_, r_, color, alpha=255):
        pts = []
        for i in range(4):
            ang = math.pi / 2 * i
            pts.append((X(cx_) + math.cos(ang) * n * r_ * k, Y(cy_) + math.sin(ang) * n * r_ * k))
            mid = ang + math.pi / 4
            pts.append((X(cx_) + math.cos(mid) * n * r_ * 0.28 * k, Y(cy_) + math.sin(mid) * n * r_ * 0.28 * k))
        d.polygon(pts, fill=color + (alpha,))

    spark(0.232, 0.140, 0.058, (255, 255, 255))
    spark(0.300, 0.810, 0.028, (34, 211, 238))
    bg = Image.alpha_composite(bg, lay)

    img = bg.resize((size, size), Image.LANCZOS)
    img.putalpha(rounded_mask(size, int(size * 0.219)))
    return img


def main():
    os.makedirs(OUT, exist_ok=True)
    for name, size, maskable in (
        ("icon-192.png", 192, False),
        ("icon-512.png", 512, False),
        ("icon-maskable-512.png", 512, True),
        ("apple-touch-icon.png", 180, False),
        ("favicon-64.png", 64, False),
    ):
        img = draw_icon(size, maskable)
        if name.startswith("apple-touch"):
            # iOS 는 자체적으로 둥글게 깎으므로 꽉 찬 사각형으로 둡니다
            flat = Image.new("RGBA", (size, size), (18, 22, 46, 255))
            flat.alpha_composite(img)
            img = flat
        img.save(os.path.join(OUT, name), optimize=True)
        print("saved", name, os.path.getsize(os.path.join(OUT, name)), "bytes")


if __name__ == "__main__":
    main()
