"""인스타 저장형 캐러셀 10장 만들기 — 카드뉴스 PNG + 캡션·해시태그·고정댓글.

왜 만들었나
  12-12 인스타 @nal._.aram 분석에서 '저장되는 카드뉴스(10장)'가 1순위 적용안으로 나왔습니다.
  사진만 여러 장 올리는 방식은 저장·공유가 안 붙어서 도달이 안 늘어납니다.

쓰는 법
  주제(상품)와 핵심 포인트만 넣고 실행하면
  1) AI가 10장 분량(표지·본문 8장·마무리) 문구와 캡션·해시태그·고정댓글을 만들고
  2) 1080×1350(또는 1080×1080) PNG 10장으로 그려서 output/carousel 에 저장합니다.
  사진 경로를 넣으면 표지 배경·본문 아래에 사진을 넣습니다(없으면 글자만으로 만듭니다).
  직접 쓴 문구를 쓰려면 slides 에 JSON 을 넣으면 AI를 건너뜁니다.

결과는 폰에서 바로 미리 볼 수 있고(각 장 주소), ZIP 으로 묶어 내려받을 수도 있습니다.
"""
import json
import os
import re
import urllib.request
import zipfile
from datetime import datetime

PLUGIN = {
    "id": "carousel_maker",
    "name": "🖼️ 인스타 캐러셀 10장",
    "description": "주제·핵심 포인트를 넣으면 10장 카드뉴스 PNG와 캡션·해시태그·고정댓글을 한 번에 만듭니다.",
    "tab": None,
    "fields": [
        {"key": "topic", "label": "주제·상품", "type": "text", "placeholder": "겨울 창틀 외풍 막는 문풍지"},
        {"key": "points", "label": "핵심 포인트(줄바꿈 가능)", "type": "textarea", "placeholder": "찬바람 원인\n붙이는 방법\n골라야 할 기준"},
        {"key": "photos", "label": "사진 경로(쉼표·줄바꿈, 없어도 됨)", "type": "textarea", "placeholder": "C:\\...\\창틀1.jpg"},
        {"key": "size", "label": "크기(1080x1350 또는 1080x1080)", "type": "text", "placeholder": "1080x1350"},
        {"key": "brand", "label": "브랜드 이름", "type": "text", "placeholder": "반짝반짝홈케어"},
        {"key": "cta", "label": "마지막 장 안내", "type": "text", "placeholder": "댓글에 '문풍지' 남겨 주시면 링크 보내 드려요"},
        {"key": "slides", "label": "직접 쓴 10장(JSON, 없으면 AI)", "type": "textarea", "placeholder": "{\"slides\":[{\"headline\":\"\",\"body\":\"\"}]}"},
    ],
    "action_label": "10장 만들기",
}

INK = (20, 32, 43)
MUTED = (110, 124, 138)
ACCENT = (31, 111, 235)
ACCENT2 = (15, 123, 69)
WARM = (255, 138, 76)
BG = (246, 248, 251)
CARD = (255, 255, 255)
OUT_ROOT = None
FONTS = [
    r"C:\Windows\Fonts\malgunbd.ttf",
    r"C:\Windows\Fonts\NotoSansKR-VF.ttf",
    r"C:\Windows\Fonts\malgun.ttf",
    "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf",
    "/System/Library/Fonts/AppleSDGothicNeo.ttc",
]
FONTS_R = [
    r"C:\Windows\Fonts\malgun.ttf",
    r"C:\Windows\Fonts\NotoSansKR-VF.ttf",
    "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
    "/System/Library/Fonts/AppleSDGothicNeo.ttc",
]


def _out_root():
    global OUT_ROOT
    if OUT_ROOT:
        return OUT_ROOT
    from modules import paths
    OUT_ROOT = os.path.join(paths.OUTPUT_DIR, "carousel")
    os.makedirs(OUT_ROOT, exist_ok=True)
    return OUT_ROOT


def _font(size, bold=True):
    from PIL import ImageFont
    for path in (FONTS if bold else FONTS_R):
        if path and os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def _wrap(text, font, max_w, max_lines=None):
    """공백 우선 + 글자 단위로 줄을 나눕니다(한글은 공백이 적어 글자 단위가 필요)."""
    text = str(text or "").replace("\r", "")
    out = []
    for para in text.split("\n"):
        cur = ""
        for word in para.split(" "):
            trial = (cur + " " + word).strip()
            if not cur or font.getlength(trial) <= max_w:
                cur = trial
            else:
                out.append(cur)
                cur = word
        if cur:
            out.append(cur)
    final = []
    for line in out:
        while font.getlength(line) > max_w and len(line) > 1:
            cut = len(line)
            while cut > 1 and font.getlength(line[:cut]) > max_w:
                cut -= 1
            final.append(line[:cut])
            line = line[cut:]
        final.append(line)
    return final[:max_lines] if max_lines else final


def _load_image(src, w, h, scrim=0.0):
    """사진을 w×h 로 꽉 채워 자르고(cover), 어둡게 덮습니다."""
    from PIL import Image, ImageEnhance
    img = None
    try:
        if str(src).startswith(("http://", "https://")):
            req = urllib.request.Request(src, headers={"User-Agent": "Mozilla/5.0"})
            data = urllib.request.urlopen(req, timeout=20).read()
            import io
            img = Image.open(io.BytesIO(data))
        elif os.path.exists(str(src)):
            img = Image.open(str(src))
        if img is None:
            return None
        img = img.convert("RGB")
        ratio = max(w / img.width, h / img.height)
        img = img.resize((max(1, int(img.width * ratio)), max(1, int(img.height * ratio))), Image.LANCZOS)
        left = (img.width - w) // 2
        top = (img.height - h) // 2
        img = img.crop((left, top, left + w, top + h))
        if scrim > 0:
            img = ImageEnhance.Brightness(img).enhance(max(0.0, 1.0 - scrim))
        return img
    except Exception:
        return None


def _round_photo(src, w, h, radius=28):
    from PIL import Image, ImageDraw
    img = _load_image(src, w, h)
    if img is None:
        return None
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, fill=255)
    out = img.convert("RGBA")
    out.putalpha(mask)
    return out


def _ai_plan(topic, points, brand, cta):
    """AI에게 10장 문구·캡션·해시태그·고정댓글을 한 번에 받습니다."""
    from modules import ai_writer
    sys_prompt = ("당신은 저장이 잘 되는 인스타그램 카드뉴스를 쓰는 편집자입니다. "
                  "과장 없이 실제로 도움이 되는 정보를, 짧고 읽히는 문장으로 씁니다.")
    prompt = f"""주제(상품): {topic}
핵심 포인트:
{points or "(비어 있음 — 주제에 맞게 알아서 구성)"}
브랜드: {brand}
마지막 장 안내: {cta or "(비어 있음)"}

인스타그램 캐러셀 10장을 만듭니다. 아래 JSON 형식으로만 답하세요.
{{
  "cover": {{"headline": "표지 큰 제목(18자 안팎, 저장하고 싶게)", "sub": "한 줄 부제(26자 안팎)"}},
  "slides": [{{"headline": "소제목(20자 안팎)", "body": "본문 2~4줄(60~140자, 줄바꿈은 \\n)"}}],
  "summary": [{{"headline": "정리 소제목", "body": "본문"}}],
  "caption": "인스타 캡션(첫 1~2줄에 핵심·저장 유도, 4~6줄, 마지막 줄에 브랜드)",
  "hashtags": ["태그15개( # 없이 )"],
  "pinned": "고정댓글 한두 줄(질문으로 끝내기)"
}}
규칙:
- slides 는 정확히 7개, summary 는 정확히 1개(체크리스트 형태로 3~4줄).
- 각 장은 한 가지 내용만. 숫자·계절·상황을 구체적으로.
- 카드 안에 '알아보겠습니다' 같은 상투적 도입 금지. 존댓말.
- 해시태그는 주제 관련 15개(지역·증상·상황 포함)."""
    raw = ai_writer.call_llm(prompt, system=sys_prompt, temperature=0.6)
    data = ai_writer._json_block(raw)
    return data


def _norm_plan(data, topic, points, cta):
    cover = data.get("cover") or {}
    slides = [s for s in (data.get("slides") or []) if isinstance(s, dict)]
    summary = [s for s in (data.get("summary") or []) if isinstance(s, dict)]
    def _clean(text):
        return re.sub(r"^\s*[0-9]{1,2}\s*[.)\]]\s*", "", str(text or "").strip())

    heads = [_clean(s.get("headline")) for s in slides if _clean(s.get("headline"))]
    bodies = [str(s.get("body") or "").strip() for s in slides if str(s.get("body") or "").strip()]
    if not heads and points:
        heads = [p.strip() for p in re.split(r"[\n,·]", points) if p.strip()][:7]
        bodies = ["" for _ in heads]
    while len(heads) < 7:
        heads.append(f"{topic} 체크 {len(heads) + 1}")
        bodies.append("")
    if not cover.get("headline"):
        cover = {"headline": topic[:30], "sub": (points or "").split("\n")[0][:40]}
    if not summary:
        summary = [{"headline": "정리하면", "body": "· " + "\n· ".join(heads[:3])}]
    caption = str(data.get("caption") or "").strip()
    if not caption:
        caption = f"{cover.get('headline', topic)}\n\n" + "\n".join(f"· {h}" for h in heads[:5])
        if cta:
            caption += f"\n\n{cta}"
    tags = [str(t).strip().lstrip("#") for t in (data.get("hashtags") or []) if str(t).strip()][:15]
    pinned = str(data.get("pinned") or cta or "궁금한 점은 댓글로 남겨 주세요!").strip()
    return {"cover": cover, "slides": list(zip(heads, bodies))[:7],
            "summary": summary[0], "caption": caption, "hashtags": tags, "pinned": pinned}


def _decor(img, w, h, idx, total, brand, page_color=ACCENT):
    from PIL import ImageDraw
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w, 14], fill=page_color)
    d.text((72, 62), brand, font=_font(28), fill=MUTED)
    tag = f"{idx:02d} / {total:02d}"
    d.text((w - 72 - _font(28).getlength(tag), 62), tag, font=_font(28), fill=MUTED)
    d.line([72, h - 96, w - 72, h - 96], fill=(226, 232, 240), width=2)
    d.text((72, h - 74), "저장해 두고 필요할 때 다시 보세요", font=_font(24, False), fill=MUTED)
    return d


def _cover(plan, size, brand, photo, chips=None):
    from PIL import Image, ImageDraw
    w, h = size
    img = Image.new("RGB", (w, h), CARD)
    pic = _load_image(photo, w, h, scrim=0.52) if photo else None
    if pic is not None:
        img.paste(pic, (0, 0))
        d = ImageDraw.Draw(img)
        f_head = _font(int(w * 0.082))
        lines = _wrap(plan["cover"].get("headline", ""), f_head, w - 160, 4)
        y = int(h * 0.30)
        d.rectangle([80, y - 46, 80 + 120, y - 38], fill=WARM)
        for line in lines:
            d.text((80, y), line, font=f_head, fill=(255, 255, 255))
            y += int(f_head.size * 1.22)
        f_sub = _font(38, False)
        y += 26
        for line in _wrap(plan["cover"].get("sub", ""), f_sub, w - 200, 3):
            d.text((80, y), line, font=f_sub, fill=(232, 238, 246))
            y += int(f_sub.size * 1.35)
        d.text((80, h - 150), "옆으로 넘겨 보세요 →", font=_font(32), fill=(255, 255, 255))
        d.text((80, h - 96), brand, font=_font(28, False), fill=(226, 232, 240))
        return img
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w, 16], fill=ACCENT)
    d.text((80, 90), brand, font=_font(30), fill=MUTED)
    d.text((80, int(h * 0.15)), "SAVE", font=_font(30), fill=WARM)
    f_head = _font(int(w * 0.085))
    y = int(h * 0.21)
    d.rectangle([80, y, 80 + 140, y + 10], fill=WARM)
    y += 46
    for line in _wrap(plan["cover"].get("headline", ""), f_head, w - 160, 4):
        d.text((80, y), line, font=f_head, fill=INK)
        y += int(f_head.size * 1.2)
    f_sub = _font(40, False)
    y += 30
    for line in _wrap(plan["cover"].get("sub", ""), f_sub, w - 200, 3):
        d.text((80, y), line, font=f_sub, fill=MUTED)
        y += int(f_sub.size * 1.35)
    y += 40
    for i, chip in enumerate((chips or [])[:3]):
        f_chip = _font(30, False)
        label = str(chip)[:22]
        cw = int(f_chip.getlength(label)) + 64
        d.rounded_rectangle([80, y, 80 + cw, y + 66], radius=33, fill=BG)
        d.text((80 + 32, y + 16), label, font=f_chip, fill=(60, 74, 88))
        d.rectangle([80, y, 88, y + 66], fill=WARM)
        y += 84
    d.rectangle([80, h - 210, w - 80, h - 120], fill=BG)
    d.text((108, h - 190), "10장으로 정리했습니다 · 저장해 두세요", font=_font(32), fill=INK)
    return img


def _content(idx, headline, body, size, brand, photo, accent):
    from PIL import Image, ImageDraw
    w, h = size
    s = h / 1350.0
    img = Image.new("RGB", (w, h), CARD)
    d = ImageDraw.Draw(img)
    d.text((w - 350, h - 430), f"{idx:02d}", font=_font(270), fill=(242, 245, 249))
    d = _decor(img, w, h, idx, 10, brand, accent)
    d.rounded_rectangle([72, 138 * s, 72 + 132, 138 * s + 96], radius=22, fill=accent)
    d.text((88, 146 * s), f"{idx:02d}", font=_font(74), fill=(255, 255, 255))
    f_head = _font(int(w * 0.058))
    y = 274 * s
    for line in _wrap(headline, f_head, w - 150, 3):
        d.text((76, y), line, font=f_head, fill=INK)
        y += int(f_head.size * 1.2)
    y += 30
    f_body = _font(38, False)
    body_lines = _wrap(body, f_body, w - 220, 6 if photo else 9)
    panel_h = int(len(body_lines) * f_body.size * 1.45) + 72
    panel_bottom = min(h - 200, y + panel_h)
    d.rounded_rectangle([56, y - 6, w - 56, panel_bottom], radius=30, fill=BG)
    d.rectangle([56, y - 6, 64, panel_bottom], fill=accent)
    ty = y + 30
    for line in body_lines:
        d.text((100, ty), line, font=f_body, fill=(52, 66, 80))
        ty += int(f_body.size * 1.45)
    if photo:
        pic = _round_photo(photo, w - 152, int(h * 0.30))
        if pic is not None:
            img.paste(pic, (76, h - 130 - int(h * 0.30)), pic)
    return img


def _summary(slide, size, brand, photo):
    from PIL import Image, ImageDraw
    w, h = size
    s = h / 1350.0
    img = Image.new("RGB", (w, h), CARD)
    d = ImageDraw.Draw(img)
    d.text((w - 350, h - 430), "09", font=_font(270), fill=(240, 245, 242))
    d = _decor(img, w, h, 9, 10, brand, ACCENT2)
    d.rounded_rectangle([72, 138 * s, 72 + 132, 138 * s + 96], radius=22, fill=ACCENT2)
    d.text((88, 146 * s), "09", font=_font(74), fill=(255, 255, 255))
    f_head = _font(int(w * 0.062))
    y = 274 * s
    for line in _wrap(slide.get("headline", "정리하면"), f_head, w - 150, 2):
        d.text((76, y), line, font=f_head, fill=INK)
        y += int(f_head.size * 1.2)
    y += 30
    items = [ln.strip(" ·-•\t") for ln in str(slide.get("body", "")).split("\n") if ln.strip()]
    if not items:
        items = ["한 번 더 확인해 보세요"]
    f_body = _font(36, False)
    top = y - 6
    box_h = int(len(items[:6]) * 96 * s) + int(26 * s)
    d.rounded_rectangle([56, top, w - 56, min(h - 200, top + box_h)], radius=30, fill=BG)
    d.rectangle([56, top, 64, min(h - 200, top + box_h)], fill=ACCENT2)
    ty = y + 30
    for item in items[:6]:
        d.rounded_rectangle([100, ty + 4, 100 + 44, ty + 48], radius=12, fill=(214, 236, 224))
        d.line([112, ty + 28, 120, ty + 38, 136, ty + 14], fill=ACCENT2, width=5, joint="curve")
        for line in _wrap(item, f_body, w - 300, 2):
            d.text((166, ty), line, font=f_body, fill=(52, 66, 80))
            ty += int(f_body.size * 1.35)
        ty += 24
    if photo:
        pic = _round_photo(photo, w - 152, int(h * 0.26))
        if pic is not None:
            img.paste(pic, (76, h - 130 - int(h * 0.26)), pic)
    return img


def _cta(size, brand, cta, topic):
    from PIL import Image, ImageDraw
    w, h = size
    img = Image.new("RGB", (w, h), BG)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w, 14], fill=ACCENT)
    d.text((80, 84), brand, font=_font(30), fill=MUTED)
    f_big = _font(int(w * 0.066))
    y = int(h * 0.20)
    for line in _wrap("저장해 두고\n필요할 때 꺼내 보세요", f_big, w - 160, 4):
        d.text((80, y), line, font=f_big, fill=INK)
        y += int(f_big.size * 1.22)
    y += 40
    f_sub = _font(38, False)
    for line in _wrap(cta or "궁금한 점은 댓글로 남겨 주세요", f_sub, w - 170, 4):
        d.text((80, y), line, font=f_sub, fill=(60, 74, 88))
        y += int(f_sub.size * 1.4)
    y += 54
    rows = [("저장", "다음에 또 볼 때 바로 꺼내기"),
            ("댓글", "키워드 남기면 링크 보내 드려요"),
            ("공유", "외풍 시달리는 이웃에게")]
    for i, (label, desc) in enumerate(rows):
        top = y + i * 140
        if top + 124 > h - 340:
            break
        d.rounded_rectangle([80, top, w - 80, top + 124], radius=22, fill=CARD,
                            outline=(226, 232, 240), width=2)
        d.rectangle([80, top, 90, top + 124], fill=ACCENT if i % 2 == 0 else WARM)
        d.text((122, top + 18), label, font=_font(38), fill=INK)
        d.text((122, top + 72), desc, font=_font(27, False), fill=MUTED)
    d.rounded_rectangle([80, h - 300, w - 80, h - 170], radius=26, fill=ACCENT)
    d.text((116, h - 274), f"@{brand}", font=_font(38), fill=(255, 255, 255))
    d.text((116, h - 222), "대전·세종 에어컨·냉난방기 분해세척", font=_font(28, False), fill=(226, 236, 250))
    d.text((80, h - 120), f"10 / 10 · {topic[:22]}", font=_font(24, False), fill=MUTED)
    return img


def _parse_slides(text):
    text = str(text or "").strip()
    if not text:
        return None
    try:
        data = json.loads(text)
    except Exception:
        return None
    if isinstance(data, list):
        data = {"slides": data}
    if not isinstance(data, dict):
        return None
    return data


def run(fields):
    fields = fields or {}
    topic = str(fields.get("topic") or "").strip()
    if not topic:
        raise ValueError("주제나 상품 이름을 넣어 주세요(예: 겨울 창틀 외풍 막는 문풍지).")
    points = str(fields.get("points") or "").strip()
    brand = str(fields.get("brand") or "").strip() or "반짝반짝홈케어"
    cta = str(fields.get("cta") or "").strip()
    photo_raw = str(fields.get("photos") or "").replace("\n", ",")
    photos = [p.strip().strip('"') for p in photo_raw.split(",") if p.strip()]
    size_raw = str(fields.get("size") or "1080x1350").lower().replace("×", "x")
    m = re.search(r"(\d{3,4})\s*x\s*(\d{3,4})", size_raw)
    w, h = (int(m.group(1)), int(m.group(2))) if m else (1080, 1350)

    data = _parse_slides(fields.get("slides"))
    used_ai = False
    ai_error = ""
    if data is None:
        for attempt in range(2):
            try:
                data = _ai_plan(topic, points, brand, cta or "댓글로 문의해 주세요")
                used_ai = True
                ai_error = ""
                break
            except Exception as e:
                ai_error = str(e)[:200]
                data = None
                if attempt == 0:
                    import time
                    time.sleep(4)
    if data is None:
        pt_list = [p for p in re.split(r"[\n,·]", points) if p.strip()]
        if len(pt_list) < 5:
            return {"ok": False, "ai_error": ai_error,
                    "message": ("AI가 문구를 만들지 못했습니다"
                                + (f" ({ai_error[:80]})" if ai_error else "")
                                + ". 1분 뒤 다시 눌러 주세요. 급하면 슬라이드 칸에 10장 문구를 직접 넣을 수도 있습니다.")}
        data = {"_ai_error": ai_error}
    plan = _norm_plan(data, topic, points, cta)

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    folder = os.path.join(_out_root(), f"{stamp}_{re.sub(r'[^0-9A-Za-z가-힣]+', '_', topic)[:18]}")
    os.makedirs(folder, exist_ok=True)
    size = (w, h)
    accs = [ACCENT, ACCENT2, WARM]
    shots = []
    chips = [p.strip() for p in re.split(r"[\n,·]", points) if p.strip()][:3]
    cover = _cover(plan, size, brand, photos[0] if photos else "", chips)
    p = os.path.join(folder, "01.png")
    cover.save(p, "PNG")
    shots.append(p)
    total_photo = max(0, len(photos) - 1)
    for i, (head, body) in enumerate(plan["slides"], start=1):
        photo = ""
        if total_photo:
            photo = photos[1 + ((i - 1) % total_photo)]
        img = _content(i + 1, head, body, size, brand, photo, accs[(i - 1) % 3])
        p = os.path.join(folder, f"{i + 1:02d}.png")
        img.save(p, "PNG")
        shots.append(p)
    img = _summary(plan["summary"], size, brand, photos[-1] if len(photos) > 2 else "")
    p = os.path.join(folder, "09.png")
    img.save(p, "PNG")
    shots.append(p)
    img = _cta(size, brand, cta, topic)
    p = os.path.join(folder, "10.png")
    img.save(p, "PNG")
    shots.append(p)

    tags = plan["hashtags"] or [topic.replace(" ", ""), "대전에어컨청소", "세종에어컨청소",
                                "에어컨분해세척", "반짝반짝홈케어"]
    caption_text = plan["caption"] + "\n\n" + " ".join(f"#{t}" for t in tags)
    with open(os.path.join(folder, "caption.txt"), "w", encoding="utf-8") as f:
        f.write(caption_text + "\n\n[고정댓글]\n" + plan["pinned"] + "\n")
    zip_path = folder + ".zip"
    try:
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
            for shot in shots:
                z.write(shot, os.path.basename(shot))
            z.write(os.path.join(folder, "caption.txt"), "caption.txt")
    except Exception:
        zip_path = ""

    try:
        from modules import logs
        logs.log(f"🖼️ 캐러셀 10장 만듦: {topic} ({w}×{h}) · {folder}")
    except Exception:
        pass
    return {
        "ok": True,
        "topic": topic,
        "count": len(shots),
        "size": f"{w}×{h}",
        "images": shots,
        "caption": plan["caption"],
        "hashtags": tags,
        "pinned": plan["pinned"],
        "caption_text": caption_text,
        "folder": folder,
        "zip": zip_path,
        "used_ai": used_ai,
        "ai_error": data.get("_ai_error", "") or ai_error,
        "message": f"{len(shots)}장 만들었습니다 · {w}×{h} · 캡션·해시태그 {len(tags)}개 준비",
    }


def state():
    try:
        rows = sorted(os.listdir(_out_root()), reverse=True)[:5]
    except Exception:
        rows = []
    return {"안내": "10장 카드뉴스 PNG + 캡션·해시태그·고정댓글을 만듭니다.", "최근": rows[:3]}
