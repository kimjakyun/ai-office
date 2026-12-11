"""쇼츠 가격·할인 모션 — 정가 취소선 → 할인가 강조 배지, 상단 2줄 후킹, 끝 1초 '여러분은?'.

왜 만들었나
  Remotion·HyperFrames 분석에서 '가격이 움직이는 장면'이 저장·클릭을 만든다고 나왔습니다.
  기존 쇼츠 조립은 상단 후킹과 자막만 있어서 가격 강조가 없었습니다.

쓰는 법
  이미 만든 MP4(쇼츠 조립 결과)와 정가·할인가를 넣고 실행하면
  1) 상단 후킹 2줄(0~3초)
  2) 가격 배지(정가 취소선 + 할인가 + 할인율, 1초 뒤부터 끝 1.3초 전까지)
  3) 마지막 1.3초 '여러분은?' 마무리 화면
  을 얹어 output/shorts 에 새 MP4로 저장합니다. 원본은 그대로 둡니다.

폰에서 결과 주소를 바로 눌러 확인할 수 있고, 조립 탭에서 만든 영상에 이어 쓰면 됩니다.
"""
import os
import re
import subprocess
from datetime import datetime

PLUGIN = {
    "id": "shorts_badge",
    "name": "🏷️ 쇼츠 가격·할인 배지",
    "description": "조립한 쇼츠에 정가 취소선·할인가 배지, 상단 2줄 후킹, 끝 1초 '여러분은?'을 얹습니다.",
    "tab": None,
    "fields": [
        {"key": "video", "label": "영상 경로(latest=가장 최근 MP4)", "type": "text", "placeholder": "latest"},
        {"key": "list_price", "label": "정가(원)", "type": "text", "placeholder": "129000"},
        {"key": "sale_price", "label": "할인가(원)", "type": "text", "placeholder": "89000"},
        {"key": "badge", "label": "배지 문구(비우면 '할인')", "type": "text", "placeholder": "오늘만"},
        {"key": "hook1", "label": "상단 후킹 1줄", "type": "text", "placeholder": "이 가격이면 고민 끝"},
        {"key": "hook2", "label": "상단 후킹 2줄", "type": "text", "placeholder": "리뷰 2,500개 제품"},
        {"key": "ending", "label": "마지막 1초 문구", "type": "text", "placeholder": "여러분은 어떻게 생각하세요?"},
        {"key": "out_name", "label": "저장 파일 이름(비우면 자동)", "type": "text", "placeholder": ""},
    ],
    "action_label": "배지 얹기",
}

FONT_B = [r"C:\Windows\Fonts\malgunbd.ttf", r"C:\Windows\Fonts\NotoSansKR-VF.ttf",
          "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf",
          "/System/Library/Fonts/AppleSDGothicNeo.ttc"]
FONT_R = [r"C:\Windows\Fonts\malgun.ttf", r"C:\Windows\Fonts\NotoSansKR-VF.ttf",
          "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
          "/System/Library/Fonts/AppleSDGothicNeo.ttc"]
RED = (232, 48, 58)
INK = (18, 24, 32)


def _ff():
    from modules import shorts_maker
    exe = shorts_maker._tool("ffmpeg")
    if not exe:
        raise RuntimeError("FFmpeg를 찾지 못했습니다. [설치하기.bat]를 실행해 주세요.")
    return exe


def _probe():
    from modules import shorts_maker
    exe = shorts_maker._tool("ffprobe")
    return exe


def _run(cmd, timeout=900):
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                         errors="replace", timeout=timeout)
    return res


def _meta(path):
    """영상 크기·길이."""
    from modules import shorts_maker
    dur = shorts_maker._duration(path)
    w = h = 0
    probe = _probe()
    if probe:
        res = _run([probe, "-v", "error", "-select_streams", "v:0", "-show_entries",
                    "stream=width,height", "-of", "csv=p=0", path], timeout=60)
        m = re.search(r"(\d+)\D+(\d+)", (res.stdout or "").strip())
        if m:
            w, h = int(m.group(1)), int(m.group(2))
    if not w or not h:
        w, h = 1080, 1920
    return dur, w, h


def _font(size, bold=True):
    from PIL import ImageFont
    for path in (FONT_B if bold else FONT_R):
        if path and os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def _wrap(text, font, max_w, max_lines=None):
    out = []
    for para in str(text or "").replace("\r", "").split("\n"):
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


def _money(value):
    try:
        return f"{int(float(str(value).replace(',', '').replace('원', '').strip())):,}"
    except Exception:
        return ""


def _latest_video():
    from modules import paths
    best, best_t = "", 0
    for base, dirs, names in os.walk(paths.OUTPUT_DIR):
        dirs[:] = [d for d in dirs if d not in ("carousel", "blog", "affiliate", "connect")]
        for name in names:
            if not name.lower().endswith((".mp4", ".mov")):
                continue
            full = os.path.join(base, name)
            try:
                t = os.path.getmtime(full)
            except Exception:
                continue
            if t > best_t:
                best, best_t = full, t
    if not best:
        raise ValueError("output 폴더에 MP4가 없습니다. 먼저 쇼츠를 조립하거나 영상 경로를 넣어 주세요.")
    return best


def _png_hook(w, h, lines):
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    size = int(w * 0.082)
    font = _font(size)
    wrapped = []
    for line in lines:
        wrapped += _wrap(line, font, w - 120, 2)
    wrapped = wrapped[:3]
    if not wrapped:
        return ""
    line_h = int(size * 1.3)
    box_h = line_h * len(wrapped) + int(w * 0.06)
    top = int(h * 0.07)
    d.rounded_rectangle([int(w * 0.03), top, w - int(w * 0.03), top + box_h],
                        radius=28, fill=(0, 0, 0, 165))
    y = top + int(w * 0.03)
    for i, line in enumerate(wrapped):
        color = (255, 228, 92, 255) if i == 0 else (255, 255, 255, 255)
        tw = font.getlength(line)
        d.text(((w - tw) / 2, y), line, font=font, fill=color)
        y += line_h
    return img


def _png_price(w, h, list_price, sale_price, badge):
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    lp = _money(list_price)
    sp = _money(sale_price)
    rate = ""
    try:
        if float(list_price) > 0 and float(sale_price) > 0:
            rate = f"{round((1 - float(sale_price) / float(list_price)) * 100)}%"
    except Exception:
        rate = ""
    card_w = int(w * 0.9)
    card_h = int(h * 0.165)
    left = (w - card_w) // 2
    top = int(h * 0.73)
    d.rounded_rectangle([left, top, left + card_w, top + card_h], radius=36,
                        fill=(255, 255, 255, 245))
    d.rectangle([left, top, left + 16, top + card_h], fill=(RED[0], RED[1], RED[2], 255))
    x = left + int(w * 0.05)
    y = top + int(card_h * 0.14)
    f_lab = _font(int(w * 0.034))
    d.text((x, y), (badge or "할인") + " 가격", font=f_lab, fill=(110, 120, 132, 255))
    y += int(w * 0.05)
    if rate:
        bw = int(f_lab.getlength(rate)) + int(w * 0.05)
        d.rounded_rectangle([x, y - 4, x + bw, y + int(w * 0.062)], radius=18,
                            fill=(RED[0], RED[1], RED[2], 255))
        d.text((x + int(w * 0.018), y + 4), rate, font=_font(int(w * 0.042)), fill=(255, 255, 255, 255))
    f_price = _font(int(w * 0.072))
    px = x + (int(f_lab.getlength(rate)) + int(w * 0.07) if rate else 0)
    d.text((px, y - int(w * 0.012)), (sp + "원") if sp else "가격 확인", font=f_price,
           fill=(RED[0], RED[1], RED[2], 255))
    if lp:
        f_old = _font(int(w * 0.036), False)
        oy = y + int(w * 0.085)
        text = lp + "원"
        d.text((x, oy), text, font=f_old, fill=(140, 148, 158, 255))
        tw = f_old.getlength(text)
        d.line([x, oy + int(w * 0.024), x + tw, oy + int(w * 0.024)], fill=(140, 148, 158, 255), width=4)
    return img


def _png_end(w, h, ending):
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (w, h), (6, 10, 18, 118))
    d = ImageDraw.Draw(img)
    head = "여러분은?"
    f_big = _font(int(w * 0.115))
    tw = f_big.getlength(head)
    top = int(h * 0.40)
    box_w = int(tw) + int(w * 0.16)
    d.rounded_rectangle([(w - box_w) // 2, top - int(w * 0.05), (w + box_w) // 2,
                         top + int(w * 0.19)], radius=42, fill=(10, 16, 26, 205))
    d.text(((w - tw) / 2, top), head, font=f_big, fill=(255, 228, 92, 255))
    sub = str(ending or "어떻게 생각하세요?").strip()
    if sub.replace(" ", "").startswith("여러분은"):
        sub = sub.replace("여러분은", "").strip(" ?？,.")
    if sub:
        f_sub = _font(int(w * 0.046), False)
        y = top + int(w * 0.155)
        for line in _wrap(sub, f_sub, w - 160, 2):
            tw2 = f_sub.getlength(line)
            d.text(((w - tw2) / 2, y), line, font=f_sub, fill=(255, 255, 255, 255))
            y += int(w * 0.062)
    return img


def run(fields):
    fields = fields or {}
    from modules import paths
    src = str(fields.get("video") or "").strip().strip('"')
    if not src or src.lower() in ("latest", "최근"):
        src = _latest_video()
    if not os.path.exists(src):
        raise ValueError(f"영상을 찾지 못했습니다: {src}")
    dur, w, h = _meta(src)
    if dur < 3:
        raise ValueError(f"영상이 너무 짧습니다({dur:.1f}초). 3초 이상 영상에 얹어 주세요.")

    hook_lines = [str(fields.get("hook1") or "").strip(), str(fields.get("hook2") or "").strip()]
    hook_lines = [x for x in hook_lines if x]
    ending = str(fields.get("ending") or "").strip()
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    name = str(fields.get("out_name") or "").strip()
    name = re.sub(r"[^\w가-힣._-]", "", name) or f"badge_{stamp}"
    if not name.lower().endswith(".mp4"):
        name += ".mp4"
    out_dir = os.path.join(paths.OUTPUT_DIR, "shorts")
    os.makedirs(out_dir, exist_ok=True)
    tmp_dir = os.path.join(paths.OUTPUT_DIR, "shorts", f"_tmp_{stamp}")
    os.makedirs(tmp_dir, exist_ok=True)

    layers = []
    if hook_lines:
        img = _png_hook(w, h, hook_lines)
        if img:
            p = os.path.join(tmp_dir, "hook.png")
            img.save(p, "PNG")
            layers.append((p, f"between(t,0,{min(3.2, dur * 0.35):.2f})"))
    price_img = _png_price(w, h, fields.get("list_price"), fields.get("sale_price"),
                           str(fields.get("badge") or "").strip())
    p_price = os.path.join(tmp_dir, "price.png")
    price_img.save(p_price, "PNG")
    start = 1.0 if dur > 6 else 0.4
    end_at = max(start + 0.5, dur - 1.3)
    layers.append((p_price, f"between(t,{start:.2f},{end_at:.2f})"))
    end_img = _png_end(w, h, ending)
    p_end = os.path.join(tmp_dir, "end.png")
    end_img.save(p_end, "PNG")
    layers.append((p_end, f"gte(t,{max(0.0, dur - 1.3):.2f})"))

    ff = _ff()
    cmd = [ff, "-y", "-hide_banner", "-loglevel", "error", "-i", src]
    for path, _win in layers:
        cmd += ["-loop", "1", "-i", path]
    parts = []
    prev = "0:v"
    for i, (_path, win) in enumerate(layers, start=1):
        out_label = f"v{i}"
        parts.append(f"[{prev}][{i}:v]overlay=0:0:enable='{win}'[{out_label}]")
        prev = out_label
    cmd += ["-filter_complex", ";".join(parts), "-map", f"[{prev}]", "-map", "0:a?",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "copy", "-shortest", os.path.join(out_dir, name)]
    res = _run(cmd, timeout=900)
    if res.returncode != 0:
        tail = (res.stderr or res.stdout or "").strip().splitlines()[-4:]
        raise RuntimeError("FFmpeg 실패: " + " / ".join(tail)[:400])
    out_path = os.path.join(out_dir, name)
    if not os.path.exists(out_path) or os.path.getsize(out_path) < 10000:
        raise RuntimeError("결과 파일이 만들어지지 않았습니다. 영상 코덱을 확인해 주세요.")
    size_mb = round(os.path.getsize(out_path) / (1024 * 1024), 2)
    try:
        for path, _win in layers:
            os.remove(path)
        os.rmdir(tmp_dir)
    except Exception:
        pass
    try:
        from modules import logs
        logs.log(f"🏷️ 가격·할인 배지 얹음: {os.path.basename(out_path)} ({size_mb}MB)")
    except Exception:
        pass
    return {
        "ok": True,
        "video": out_path,
        "source": src,
        "size_mb": size_mb,
        "seconds": round(dur, 1),
        "resolution": f"{w}×{h}",
        "layers": [("후킹" if i == 0 and hook_lines else "가격" if "price" in os.path.basename(p)
                    else "마무리") for i, (p, _w) in enumerate(layers)],
        "message": f"{os.path.basename(out_path)} · {size_mb}MB · {w}×{h} · {dur:.1f}초"
                   + ("" if hook_lines else " · 후킹 문구 없음"),
    }


def state():
    try:
        from modules import paths
        folder = os.path.join(paths.OUTPUT_DIR, "shorts")
        rows = sorted([x for x in os.listdir(folder) if x.lower().endswith(".mp4")],
                      key=lambda x: os.path.getmtime(os.path.join(folder, x)), reverse=True)[:5]
    except Exception:
        rows = []
    return {"안내": "정가 취소선 + 할인가 배지 + 상단 후킹 + 마지막 '여러분은?'을 얹습니다.",
            "최근": rows[:3]}
