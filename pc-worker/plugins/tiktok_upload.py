"""🎬 틱톡 웹 업로드 — 노트북 브라우저(로그인 세션)로 틱톡에 영상을 올립니다.

단계(step)
- probe  : 틱톡 업로드 화면을 열어 로그인 상태·화면 요소만 읽고 캡처합니다(아무것도 올리지 않음).
- fill   : 영상을 붙이고 문구를 넣은 뒤, 올리기 직전에 멈춥니다(초안 확인용).
- upload : 붙이고 문구를 넣은 뒤 [게시]까지 누릅니다.

주의: 틱톡 화면은 자주 바뀝니다. 실패하면 캡처와 화면 요소를 결과에 담아 돌려줍니다.
"""
import os
import time
from datetime import datetime

from modules import browser, logs

PLUGIN = {
    "id": "tiktok_upload",
    "name": "🎬 틱톡 웹 업로드",
    "description": "노트북에 로그인된 틱톡 웹에서 영상을 올리거나 화면 상태를 점검합니다.",
    "fields": [
        {"key": "step", "label": "단계(probe/fill/upload)", "type": "text", "placeholder": "probe"},
        {"key": "video_path", "label": "영상 파일 경로(업로드한 파일)", "type": "text", "placeholder": ""},
        {"key": "caption", "label": "문구", "type": "textarea", "placeholder": ""},
    ],
    "action_label": "실행",
}

URLS = ["https://www.tiktok.com/tiktokstudio/upload?from=upload",
        "https://www.tiktok.com/upload?lang=ko-KR"]


def _snap(page, name: str) -> str:
    try:
        os.makedirs(browser.SCREENSHOT_DIR, exist_ok=True)
        path = os.path.join(browser.SCREENSHOT_DIR, f"{datetime.now():%Y%m%d_%H%M%S}_{name}.png")
        page.screenshot(path=path, full_page=False)
        logs.log(f"📸 캡처: {path}")
        return path
    except Exception as e:
        logs.log(f"캡처 실패: {e}", level="warn")
        return ""


def _text(page, limit: int = 1200) -> str:
    try:
        return (page.inner_text("body") or "")[:limit]
    except Exception:
        return ""


def _buttons(page, limit: int = 80):
    out = []
    try:
        els = page.locator("button, [role='button'], a[role='button'], input[type='file'], input[type='submit']")
        n = min(els.count(), 120)
    except Exception:
        n = 0
    for i in range(n):
        try:
            el = els.nth(i)
            if not el.is_visible():
                continue
            txt = ((el.inner_text() or "").strip() or el.get_attribute("value") or "")[:30]
            aria = (el.get_attribute("aria-label") or "")[:30]
            typ = (el.get_attribute("type") or "")[:10]
            cls = (el.get_attribute("class") or "")[:40]
            if txt or aria or typ == "file":
                out.append(f"{txt!r} aria={aria!r} type={typ!r} class={cls}")
        except Exception:
            continue
        if len(out) >= limit:
            break
    return out


def _logged_in(page, body: str) -> bool:
    marks = ["로그인", "Log in", "Sign up", "로그아웃"]
    if "로그아웃" in body or "Log out" in body:
        return True
    return not (("로그인" in body or "Log in" in body) and "업로드" not in body and "Upload" not in body)


def _open(page, out):
    for url in URLS:
        try:
            browser.goto(page, url)
        except Exception as e:
            out.setdefault("open_errors", []).append(f"{url}: {e}")
            continue
        time.sleep(6)
        body = _text(page)
        if "captcha" in page.url or "로그인" in body[:400] and "비밀번호" in body:
            out["login_wall"] = True
        if page.locator("input[type='file']").count() > 0 or "업로드" in body or "Upload" in body:
            out["opened"] = page.url
            return True
    out["opened"] = page.url
    return False


def _attach(page, path, out):
    try:
        inp = page.locator("input[type='file']").first
        if inp.count() == 0:
            out["attach"] = "파일 입력칸 없음"
            return False
        inp.set_input_files(path)
        out["attach"] = "ok"
        logs.log("📎 틱톡에 영상 파일을 붙였습니다.")
        return True
    except Exception as e:
        out["attach"] = str(e)
        return False


def _fill_caption(page, caption, out):
    sels = ["div[contenteditable='true'][data-contents='true']", ".public-DraftEditor-content",
            "div[contenteditable='true']", "textarea"]
    for sel in sels:
        try:
            loc = page.locator(sel).first
            if loc.count() == 0 or not loc.is_visible():
                continue
            loc.click()
            time.sleep(0.4)
            page.keyboard.insert_text(caption)
            out["caption_ok"] = sel
            return True
        except Exception as e:
            out.setdefault("caption_errors", []).append(f"{sel}: {e}")
    out["caption_ok"] = ""
    return False


def run(fields):
    step = ((fields or {}).get("step") or "probe").strip().lower()
    path = ((fields or {}).get("video_path") or "").strip()
    caption = ((fields or {}).get("caption") or "").strip()

    out = {"ok": False, "step": step, "started": datetime.now().isoformat(timespec="seconds")}
    with browser.session("틱톡 웹", headless=True) as ctx:
        page = browser.first_page(ctx)
        _open(page, out)
        body = _text(page)
        out["logged_in"] = _logged_in(page, body)
        out["url"] = page.url
        out["page_head"] = body[:400]
        out["buttons"] = _buttons(page)
        out["screenshot"] = _snap(page, "틱톡_probe")

        if step == "probe":
            out["ok"] = True
            return out

        if not path or not os.path.exists(path):
            out["error"] = f"영상 파일을 찾지 못했습니다: {path}"
            return out

        out["attached"] = _attach(page, path, out)
        time.sleep(8)
        if caption:
            out["caption"] = _fill_caption(page, caption, out)
        time.sleep(2)
        out["screenshot_filled"] = _snap(page, "틱톡_작성")
        out["buttons_after"] = _buttons(page)

        if step == "fill":
            out["ok"] = True
            return out

        # upload: [게시]/[Post] 누르기
        clicked = ""
        for text in ("게시", "Post", "공개"):
            try:
                loc = page.locator(f"button:has-text('{text}')")
                n = loc.count()
                for i in range(n):
                    el = loc.nth(i)
                    if el.is_visible():
                        el.click()
                        clicked = text
                        logs.log(f"🖱️ 틱톡 [{text}] 누름")
                        break
            except Exception:
                continue
            if clicked:
                break
        out["publish_clicked"] = clicked
        time.sleep(8)
        out["url_after"] = page.url
        out["screenshot_after"] = _snap(page, "틱톡_게시후")
        out["ok"] = bool(clicked)
        return out


def state():
    return {"안내": "노트북에 로그인된 틱톡 웹 세션으로 영상을 올립니다."}
