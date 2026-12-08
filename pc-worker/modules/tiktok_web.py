"""틱톡 웹 업로드 (노트북에 로그인된 세션 사용).

플러그인(plugins/tiktok_exec.py)이 실행할 때마다 이 파일을 디스크에서 다시 읽습니다.
→ 앱을 다시 켜지 않아도 이 파일만 새로 배포하면 고친 코드가 바로 쓰입니다.

동작(action)
- probe  : 업로드 화면을 열어 로그인 상태·화면 요소만 읽고 캡처 (아무것도 올리지 않음)
- fill   : 영상을 붙이고 문구를 넣은 뒤 올리기 직전에 멈춤
- upload : 붙이고 문구를 넣은 뒤 [게시]까지 누름

틱톡 화면은 자주 바뀌므로, 실패하면 캡처 경로와 화면 요소를 결과에 담아 돌려줍니다.
"""
import os
import time
from datetime import datetime

from . import browser, logs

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


def _text(page, limit: int = 1500) -> str:
    try:
        return (page.inner_text("body") or "")[:limit]
    except Exception:
        return ""


def _buttons(page, limit: int = 80):
    out = []
    try:
        els = page.locator("button, [role='button'], input[type='file'], input[type='submit']")
        n = min(els.count(), 150)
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


def _login_state(page, body: str) -> str:
    u = (page.url or "").lower()
    if "login" in u or "/signup" in u:
        return "logged_out"
    if "로그아웃" in body or "Log out" in body:
        return "logged_in"
    try:
        if page.locator("[data-e2e='profile-icon'], a[href*='/@']").count() > 0:
            return "likely_logged_in"
    except Exception:
        pass
    return "unknown"


def _open(page, out):
    for url in URLS:
        try:
            browser.goto(page, url)
        except Exception as e:
            out.setdefault("open_errors", []).append(f"{url}: {e}")
            continue
        time.sleep(6)
        out["opened"] = page.url
        try:
            has_file = page.locator("input[type='file']").count() > 0
        except Exception:
            has_file = False
        if has_file:
            out["file_input"] = True
            return True
        out.setdefault("tried", []).append(url)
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
    sels = ["div[contenteditable='true'][data-e2e*='caption']",
            "div[contenteditable='true'][data-contents='true']", ".public-DraftEditor-content",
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


def run_action(action: str = "probe", video_path: str = "", caption: str = "",
               headless: bool = True, **kw) -> dict:
    action = (action or "probe").strip().lower()
    out = {"ok": False, "action": action, "started": datetime.now().isoformat(timespec="seconds")}
    with browser.session("틱톡 웹", headless=bool(headless)) as ctx:
        page = browser.first_page(ctx)
        _open(page, out)
        body = _text(page)
        out["login_state"] = _login_state(page, body)
        out["url"] = page.url
        out["page_head"] = body[:400]
        out["buttons"] = _buttons(page)
        out["screenshot"] = _snap(page, "틱톡_probe")

        if action == "probe":
            out["ok"] = True
            return out

        if not video_path or not os.path.exists(video_path):
            out["error"] = f"영상 파일을 찾지 못했습니다: {video_path}"
            return out

        out["attached"] = _attach(page, video_path, out)
        time.sleep(10)
        if caption:
            out["caption_filled"] = _fill_caption(page, caption, out)
        time.sleep(2)
        out["buttons_after"] = _buttons(page)
        out["screenshot_filled"] = _snap(page, "틱톡_작성")

        if action == "fill":
            out["ok"] = bool(out.get("attached"))
            return out

        clicked = ""
        for text in ("예약", "Schedule", "게시", "Post", "공개"):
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
        time.sleep(10)
        out["url_after"] = page.url
        out["page_head_after"] = _text(page, 600)
        out["screenshot_after"] = _snap(page, "틱톡_게시후")
        out["ok"] = bool(clicked)
        return out
