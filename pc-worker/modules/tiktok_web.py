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
CONTENT_URL = "https://www.tiktok.com/tiktokstudio/content"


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


def _close_modal(page, out=None) -> bool:
    """화면을 가리는 확인 창(예: '이 게시물을 삭제할까요?')을 [나중에]/[확인]으로 닫습니다."""
    closed = False
    for _ in range(3):
        try:
            ov = page.locator(".TUXModal-overlay, [role='dialog']")
            if ov.count() == 0 or not ov.first.is_visible():
                return closed
        except Exception:
            return closed
        picked = ""
        for label in ("나중에", "닫기", "확인"):
            for sel in (f"[role='dialog'] button:has-text('{label}')", f"button:has-text('{label}')"):
                try:
                    loc = page.locator(sel).first
                    if loc.count() > 0 and loc.is_visible():
                        loc.click()
                        picked = f"{label},{sel}"
                        break
                except Exception:
                    continue
            if picked:
                break
        if not picked:
            try:
                page.keyboard.press("Escape")
                picked = "Escape"
            except Exception:
                pass
        time.sleep(1.2)
        closed = True
        if out is not None:
            out.setdefault("modals_closed", []).append(picked)
    return closed


def _close_restore_dialog(page, out=None) -> bool:
    """'편집 중인 동영상이 저장되지 않았습니다. 계속 편집할까요?' 창은 [취소]로 닫습니다.

    [취소] 뒤에 '이 게시물을 삭제할까요?' 확인 창이 뜨면 [나중에]로 넘깁니다(지우지 않고 보류).
    """
    try:
        if "편집 중인 동영상" not in _text(page, 1500):
            return False
    except Exception:
        return False
    for label in ("취소",):
        try:
            loc = page.locator(f"button:has-text('{label}')").first
            if loc.count() > 0 and loc.is_visible():
                loc.click()
                logs.log(f"🖱️ 이전 편집본 안내창 [{label}]로 닫음")
                time.sleep(1.5)
                if out is not None:
                    out["restore_dialog"] = label
                _close_modal(page, out)
                return True
        except Exception:
            continue
    return False


def _open(page, out):
    for url in URLS:
        try:
            browser.goto(page, url)
        except Exception as e:
            out.setdefault("open_errors", []).append(f"{url}: {e}")
            continue
        time.sleep(6)
        out["opened"] = page.url
        _close_restore_dialog(page, out)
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


def _dismiss_joyride(page, out=None) -> bool:
    """처음 업로드 화면에 뜨는 안내 투어(react-joyride) 오버레이를 닫습니다."""
    closed = False
    for _ in range(4):
        try:
            overlay = page.locator("div[data-test-id='overlay'], .react-joyride__overlay")
            if overlay.count() == 0 or not overlay.first.is_visible():
                return closed
        except Exception:
            return closed
        clicked = ""
        for sel in ("#react-joyride-portal button:has-text('확인')",
                    "#react-joyride-portal button:has-text('완료')",
                    "#react-joyride-portal button:has-text('다음')",
                    "#react-joyride-portal button:has-text('닫기')",
                    "#react-joyride-portal button"):
            try:
                loc = page.locator(sel).first
                if loc.count() > 0 and loc.is_visible():
                    loc.click()
                    clicked = sel
                    break
            except Exception:
                continue
        if not clicked:
            try:
                page.keyboard.press("Escape")
            except Exception:
                pass
        time.sleep(1.0)
        closed = True
        if out is not None:
            out.setdefault("joyride", []).append(clicked or "Escape")
    return closed


def _fill_caption(page, caption, out):
    _dismiss_joyride(page, out)
    _close_modal(page, out)
    sels = ["div.public-DraftEditor-content", "div[contenteditable='true'][role='combobox']",
            "div[contenteditable='true'][data-e2e*='caption']", "div[contenteditable='true']",
            "textarea"]
    for sel in sels:
        try:
            loc = page.locator(sel).first
            if loc.count() == 0 or not loc.is_visible():
                continue
            loc.click()
            time.sleep(0.4)
            page.keyboard.press("Control+A")
            page.keyboard.press("Delete")
            time.sleep(0.2)
            page.keyboard.insert_text(caption)
            out["caption_ok"] = sel
            out["caption_len"] = len(caption)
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
        if action in ("content_dump", "set_public"):
            if action == "content_dump":
                _content_page(page, out)
                out["ok"] = True
                return out
            out["ok"] = _set_public(page, out, index=int(kw.get("index") or 0),
                                     want=str(kw.get("want") or "모두"))
            return out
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
        _dismiss_joyride(page, out)
        if caption:
            out["caption_filled"] = _fill_caption(page, caption, out)
        time.sleep(2)
        out["buttons_after"] = _buttons(page)
        out["screenshot_filled"] = _snap(page, "틱톡_작성")

        if action == "fill":
            out["ok"] = bool(out.get("attached"))
            return out

        clicked = _click_button(page, ("게시",), out)
        out["publish_clicked"] = clicked
        time.sleep(4)
        # 게시 확인 창이 한 번 더 뜨는 경우
        confirm = _click_button(page, ("지금 게시", "게시하기", "게시"), out, note="(확인 창)")
        out["confirm_clicked"] = confirm
        time.sleep(12)
        out["url_after"] = page.url
        out["page_head_after"] = _text(page, 600)
        out["screenshot_after"] = _snap(page, "틱톡_게시후")
        out["ok"] = bool(clicked)
        return out


def _content_page(page, out):
    browser.goto(page, CONTENT_URL)
    time.sleep(7)
    _close_restore_dialog(page, out)
    out["content_url"] = page.url
    out["content_head"] = _text(page, 1200)
    out["content_buttons"] = _buttons(page)
    out["screenshot_content"] = _snap(page, "틱톡_콘텐츠관리")
    return True


def _set_public(page, out, index: int = 0, want: str = "모두") -> bool:
    """콘텐츠 관리 목록에서 게시물 공개 범위를 '모두'로 바꿉니다."""
    _content_page(page, out)
    row_sel = ("button:has-text('나만')", "button:has-text('모두')",
               "[role='button']:has-text('나만')", "[role='button']:has-text('모두')")
    target = None
    for sel in row_sel:
        try:
            loc = page.locator(sel)
            n = loc.count()
        except Exception:
            continue
        if n > index:
            target = loc.nth(index)
            out["visibility_button"] = sel
            break
    if target is None:
        out["error"] = "공개 범위 버튼을 찾지 못했습니다."
        return False
    try:
        out["visibility_before"] = (target.inner_text() or "").strip()
    except Exception:
        pass
    target.click()
    time.sleep(1.5)
    out["screenshot_menu"] = _snap(page, "틱톡_공개범위_메뉴")
    out["menu_buttons"] = _buttons(page)
    picked = ""
    for sel in (f"li:has-text('{want}')", f"[role='menuitem']:has-text('{want}')",
                f"button:has-text('{want}')", f"[role='option']:has-text('{want}')",
                f"label:has-text('{want}')"):
        try:
            loc = page.locator(sel).first
            if loc.count() > 0 and loc.is_visible():
                loc.click()
                picked = sel
                break
        except Exception:
            continue
    out["visibility_picked"] = picked
    time.sleep(2)
    if picked:
        for sel in ("button:has-text('확인')", "button:has-text('저장')"):
            try:
                loc = page.locator(sel).first
                if loc.count() > 0 and loc.is_visible():
                    loc.click()
                    out["visibility_confirm"] = sel
                    break
            except Exception:
                continue
    time.sleep(3)
    out["screenshot_after_visibility"] = _snap(page, "틱톡_공개범위_후")
    out["content_head_after"] = _text(page, 500)
    return bool(picked)


def _click_button(page, texts, out=None, note: str = ""):
    for t in texts:
        try:
            loc = page.locator(f"button:has-text('{t}')")
            n = loc.count()
        except Exception:
            continue
        for i in range(n):
            try:
                el = loc.nth(i)
                if not el.is_visible():
                    continue
                txt = (el.inner_text() or "").strip()
                if txt != t and t in ("게시",):   # '초안 저장' 같은 버튼 제외
                    continue
                el.click()
                logs.log(f"🖱️ 틱톡 [{txt or t}] 누름 {note}")
                return t
            except Exception:
                continue
    return ""
