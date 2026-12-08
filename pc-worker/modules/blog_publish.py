"""네이버 블로그 임시저장 글을 실제로 발행합니다 (스마트에디터 ONE).

왜 이 파일이 있나
- 편집기 안에는 태그 입력칸이 없고, 상단 초록색 [발행]을 누르면 뜨는 '발행 설정' 창에 태그칸이 있습니다.
- 그래서 '임시저장된 글 보기' → 제목으로 글 열기 → [발행] → 태그 10개 → 최종 [발행] 순서로 처리합니다.

플러그인(plugins/blog_publish_exec.py)이 실행할 때마다 이 파일을 디스크에서 다시 읽습니다.
→ 앱을 다시 켜지 않아도 이 파일만 새로 배포하면 고친 코드가 바로 쓰입니다.

동작(action)
- probe      : 글쓰기 화면만 열어 제목·버튼·팝업을 읽고 캡처 (아무것도 누르지 않음)
- list       : '임시저장된 글 보기(N개)'를 눌러 목록만 읽음
- open_draft : 목록에서 제목이 같은 글을 열어 내용을 확인
- publish_dry: [발행]을 눌러 설정 창을 열고 입력칸·버튼만 읽은 뒤 [취소]
- publish    : 태그를 넣고 최종 [발행]까지 누른 뒤 공개 주소 확인
- cleanup    : 이 기능을 처음 만들 때 남긴 옛 플러그인 파일을 지움

안전장치: 발행 직전에 편집기 제목이 요청한 제목과 같은지 확인합니다. 다르면 발행하지 않습니다.
"""
import os
import time
from datetime import datetime

from . import browser, logs

WRITE_URL = "https://blog.naver.com/GoBlogWrite.naver"

TAG_SELECTORS = ["input[placeholder*='태그']", "textarea[placeholder*='태그']",
                 "[contenteditable='true'][data-placeholder*='태그']",
                 "input[aria-label*='태그']", "input.se-tag-input", "input[class*='tag']",
                 "input[name*='tag']"]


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


def _scopes(page, frame):
    out = [frame, page]
    try:
        for f in page.frames:
            if f not in out:
                out.append(f)
    except Exception:
        pass
    return out


def _editor(page):
    for _ in range(12):
        for f in page.frames:
            try:
                if f.locator("div.se-title-text, div[data-placeholder*='제목']").count() > 0:
                    return f
            except Exception:
                continue
        time.sleep(1)
    return page.main_frame


def _text(scope, limit: int = 300) -> str:
    try:
        return (scope.inner_text("body") or "")[:limit]
    except Exception:
        return ""


def _visible_buttons(page, frame, limit: int = 60):
    out = []
    for scope_i, scope in enumerate(_scopes(page, frame)):
        try:
            els = scope.locator("button, a[role='button'], [role='button'], input[type='button'], input[type='submit']")
            n = min(els.count(), 80)
        except Exception:
            continue
        for i in range(n):
            try:
                el = els.nth(i)
                if not el.is_visible():
                    continue
                txt = ((el.inner_text() or "").strip() or el.get_attribute("value") or "")[:30]
                aria = (el.get_attribute("aria-label") or "")[:30]
                cls = (el.get_attribute("class") or "")[:40]
                if txt or aria:
                    out.append(f"[{scope_i}] {txt!r} aria={aria!r} class={cls}")
            except Exception:
                continue
        if len(out) >= limit:
            break
    return out[:limit]


def _dialog_texts(page, frame, limit: int = 6):
    out, seen = [], set()
    for scope in _scopes(page, frame):
        for sel in (".se-popup-alert", ".se-popup-dim", "[role='dialog']", ".se-popup", ".se-modal"):
            try:
                loc = scope.locator(sel)
                for i in range(min(loc.count(), limit)):
                    el = loc.nth(i)
                    if not el.is_visible():
                        continue
                    txt = " ".join((el.inner_text() or "").split())[:400]
                    if txt and txt not in seen:
                        seen.add(txt)
                        out.append(f"{sel}: {txt}")
            except Exception:
                continue
    return out[:limit]


def _dim_visible(page, frame):
    for scope in _scopes(page, frame):
        try:
            loc = scope.locator(".se-popup-dim")
            for i in range(min(loc.count(), 4)):
                el = loc.nth(i)
                if el.is_visible():
                    return el
        except Exception:
            continue
    return None


def _dismiss_overlay(page, frame, out=None, tries: int = 3) -> bool:
    """편집기 위에 뜬 딤(dim) 팝업을 '취소/닫기/나중에'로 닫습니다(되돌리기 쉬운 것만)."""
    closed = False
    for _ in range(tries):
        if _dim_visible(page, frame) is None:
            return closed
        picked = _click_text_in_dialogs(page, frame, ("취소", "닫기", "나중에", "아니오"), "(딤 팝업 닫기)")
        if not picked:
            try:
                page.keyboard.press("Escape")
            except Exception:
                pass
        time.sleep(1.0)
        closed = True
        if out is not None:
            out.setdefault("overlays_closed", []).append(picked or "Escape")
    return closed


def _click_text_in_dialogs(page, frame, words, note: str = "") -> str:
    for scope in _scopes(page, frame):
        for sel in (".se-popup-alert", ".se-popup", "[role='dialog']", ".se-modal"):
            try:
                dlg = scope.locator(sel).first
                if dlg.count() == 0 or not dlg.is_visible():
                    continue
            except Exception:
                continue
            for w in words:
                try:
                    btn = dlg.locator(f"button:has-text('{w}'), a:has-text('{w}')").first
                    if btn.count() > 0 and btn.is_visible():
                        btn.click()
                        logs.log(f"🖱️ 팝업에서 '{w}' 누름 {note}")
                        time.sleep(1.2)
                        return w
                except Exception:
                    continue
    return ""


def _title_text(frame) -> str:
    for sel in ("div.se-title-text", "div[data-placeholder*='제목']", ".se-title-text"):
        try:
            loc = frame.locator(sel).first
            if loc.count() > 0:
                t = (loc.inner_text() or "").strip()
                if t and t != "제목":
                    return t
        except Exception:
            continue
    return ""


def _body_len(frame) -> int:
    """본문 글자 수(모든 문단 합). 한 문단만 세지 않도록 합니다."""
    try:
        loc = frame.locator("div.se-text-paragraph")
        n = min(loc.count(), 400)
        if n:
            return sum(len(loc.nth(i).inner_text() or "") for i in range(n))
    except Exception:
        pass
    for sel in (".se-component-content .se-text-paragraph", ".se-content [contenteditable='true']"):
        try:
            loc = frame.locator(sel).first
            if loc.count() > 0:
                return len(loc.inner_text() or "")
        except Exception:
            continue
    return 0


def _component_stats(frame) -> dict:
    """본문 구성 요소 수(사진/글상자 등)를 셉니다."""
    stats = {}
    try:
        loc = frame.locator("div.se-component")
        n = min(loc.count(), 300)
    except Exception:
        return stats
    for i in range(n):
        try:
            cls = loc.nth(i).get_attribute("class") or ""
        except Exception:
            continue
        for key in ("se-image", "se-text", "se-video", "se-quotation", "se-oglink", "se-horizontalLine"):
            if key in cls:
                stats[key] = stats.get(key, 0) + 1
                break
    return stats


def _photo_count(frame) -> int:
    try:
        return frame.locator("div.se-component.se-image img, img[src*='pstatic'], img[src*='postfiles']").count()
    except Exception:
        return 0


def _find_tag_input(page, frame):
    for scope in _scopes(page, frame):
        for sel in TAG_SELECTORS:
            try:
                loc = scope.locator(sel).first
                if loc.count() > 0 and loc.is_visible():
                    return loc, sel
            except Exception:
                continue
    return None, ""


def _topmost(page, frame, candidates):
    best, best_y = None, None
    for scope in _scopes(page, frame):
        for cand in candidates:
            try:
                loc = scope.locator(cand)
                n = min(loc.count(), 8)
            except Exception:
                continue
            for i in range(n):
                el = loc.nth(i)
                try:
                    if not el.is_visible():
                        continue
                    box = el.bounding_box() or {}
                    y = float(box.get("y", 0))
                    if best is None or y < best_y:
                        best, best_y = el, y
                except Exception:
                    continue
    return best


# --------------------------------------------------------------- 단계
def _probe(page, frame, out):
    out["url"] = page.url
    out["title"] = _title_text(frame)
    out["body_len"] = _body_len(frame)
    out["photos"] = _photo_count(frame)
    out["dialogs"] = _dialog_texts(page, frame)
    out["buttons"] = _visible_buttons(page, frame)
    out["screenshot"] = _snap(page, "블로그_발행_probe")
    return out


def _open_list(page, frame, out):
    btn, sel = None, ""
    for scope in _scopes(page, frame):
        for s in ("button[aria-label*='임시저장된 글']", "button[class*='save_count']",
                  "button[aria-label*='임시저장']"):
            try:
                loc = scope.locator(s).first
                if loc.count() > 0 and loc.is_visible():
                    btn, sel = loc, s
                    break
            except Exception:
                continue
        if btn is not None:
            break
    if btn is None:
        out["list_error"] = "'임시저장된 글 보기' 버튼을 찾지 못했습니다."
        return False
    _dismiss_overlay(page, frame, out)   # 딤 팝업이 열려 있으면 먼저 닫습니다
    try:
        out["list_button"] = sel
        out["list_button_aria"] = btn.get_attribute("aria-label") or ""
    except Exception:
        pass
    try:
        btn.click(timeout=6000)
    except Exception:
        _dismiss_overlay(page, frame, out)   # 팝업이 남아 있으면 한 번 더 닫고 재시도
        btn.click(timeout=8000)
    logs.log("🖱️ '임시저장된 글 보기'를 눌렀습니다.")
    time.sleep(2.5)

    items, seen = [], set()
    for scope in _scopes(page, frame):
        for s in ("[class*='save_list'] *", "[class*='saveList'] *", "[class*='draft'] *",
                  "[role='dialog'] *", "[role='listbox'] *"):
            try:
                loc = scope.locator(s)
                n = min(loc.count(), 60)
            except Exception:
                continue
            for i in range(n):
                try:
                    el = loc.nth(i)
                    if not el.is_visible():
                        continue
                    txt = " ".join((el.inner_text() or "").split())[:90]
                    cls = (el.get_attribute("class") or "")[:40]
                    if txt and (txt, cls) not in seen:
                        seen.add((txt, cls))
                        items.append(f"{txt!r} class={cls}")
                except Exception:
                    continue
            if len(items) > 40:
                break
    out["list_dump"] = items[:40]
    out["dialogs_after_list"] = _dialog_texts(page, frame)
    out["screenshot_list"] = _snap(page, "블로그_임시저장_목록")
    return True


def _pick_draft(page, frame, title, out):
    if not title:
        out["pick_error"] = "제목이 비어 있어 고르지 않았습니다."
        return False
    clicked = ""
    for scope in _scopes(page, frame):
        for s in (f"text=\"{title}\"", f"*:has-text('{title}')"):
            try:
                loc = scope.locator(s)
                n = min(loc.count(), 6)
            except Exception:
                continue
            for i in range(n):
                try:
                    el = loc.nth(i)
                    if not el.is_visible():
                        continue
                    el.click()
                    clicked = s
                    logs.log(f"🖱️ 임시저장 목록에서 '{title}' 누름")
                    break
                except Exception:
                    continue
            if clicked:
                break
        if clicked:
            break
    out["pick_clicked"] = clicked
    time.sleep(4)
    frame = _editor(page)
    out["title"] = _title_text(frame)
    out["body_len"] = _body_len(frame)
    out["photos"] = _photo_count(frame)
    out["components"] = _component_stats(frame)
    out["screenshot_picked"] = _snap(page, "블로그_임시저장_불러옴")
    return bool(clicked)


def _open_publish_popup(page, frame, out):
    btn = _topmost(page, frame, ["button.publish_btn__v_kS9", "button:has-text('발행')", "a:has-text('발행')"])
    if btn is None:
        out["error"] = "상단 [발행] 버튼을 찾지 못했습니다."
        out["screenshot"] = _snap(page, "블로그_발행_버튼없음")
        return False
    btn.click()
    logs.log("🖱️ 상단 [발행] 누름 — 발행 설정 창을 기다립니다.")
    time.sleep(3)
    out["popup_dialogs"] = _dialog_texts(page, frame)
    out["popup_buttons"] = _visible_buttons(page, frame)
    inp, sel = _find_tag_input(page, frame)
    out["tag_input"] = sel
    out["screenshot_popup"] = _snap(page, "블로그_발행_설정창")
    return inp is not None or bool(out["popup_buttons"])


def _fill_tags(page, frame, tags, out):
    inp, sel = _find_tag_input(page, frame)
    if inp is None:
        out["tags_added"] = []
        out["tag_note"] = "태그 입력칸을 찾지 못했습니다."
        return []
    added = []
    for t in tags:
        try:
            inp.click()
            time.sleep(0.15)
            page.keyboard.insert_text(t)
            time.sleep(0.15)
            page.keyboard.press("Enter")
            time.sleep(0.3)
            added.append(t)
        except Exception as e:
            out["tag_note"] = f"{t}: {e}"
    out["tags_added"] = added
    out["tag_selector"] = sel
    out["screenshot_tags"] = _snap(page, "블로그_발행_태그")
    return added


def _final_publish(page, frame, out, before_url) -> bool:
    clicked = ""
    for scope in _scopes(page, frame):
        for sel in ("button.confirm_btn__byZZW",
                    "button[class*='confirm_btn']:has-text('발행')",
                    ".se-popup button:has-text('발행')",
                    "[role='dialog'] button:has-text('발행')",
                    "button:has-text('발행')"):
            try:
                loc = scope.locator(sel)
                n = loc.count()
                for i in range(n - 1, -1, -1):
                    el = loc.nth(i)
                    if el.is_visible():
                        el.click()
                        clicked = sel
                        logs.log(f"🖱️ 최종 [발행] 누름 ({sel})")
                        break
            except Exception:
                continue
            if clicked:
                break
        if clicked:
            break
    out["final_clicked"] = clicked
    if not clicked:
        out["error"] = "발행 설정 창의 [발행] 버튼을 찾지 못했습니다."
        return False
    ok = browser.wait_for(lambda: page.url != before_url and "PostWrite" not in page.url,
                          90, 2, "블로그 발행")
    time.sleep(3)
    out["url"] = page.url
    out["dialogs_after"] = _dialog_texts(page, frame)
    out["screenshot_done"] = _snap(page, "블로그_발행_완료")
    return ok


def cleanup_old_plugins(names=("blog_publish_draft.py", "tiktok_upload.py")):
    """처음 배포 때 만든 옛 플러그인 파일을 지웁니다(이 모듈 방식으로 옮긴 뒤)."""
    from . import paths
    removed = []
    for n in names:
        p = os.path.join(paths.PLUGIN_DIR, n)
        try:
            if os.path.exists(p):
                os.remove(p)
                removed.append(n)
        except Exception as e:
            logs.log(f"옛 플러그인 삭제 실패({n}): {e}", level="warn")
    return removed


def run_action(action: str = "probe", title: str = "", tags=None, headless: bool = False, **kw) -> dict:
    action = (action or "probe").strip().lower()
    want_title = (title or "").strip()
    tags = [str(t).strip().lstrip("#") for t in (tags or []) if str(t).strip()][:10]

    out = {"ok": False, "action": action, "started": datetime.now().isoformat(timespec="seconds")}
    if action == "cleanup":
        out["removed"] = cleanup_old_plugins()
        out["ok"] = True
        return out

    with browser.session("블로그 임시저장 발행", headless=bool(headless)) as ctx:
        page = browser.first_page(ctx)
        browser.goto(page, WRITE_URL)
        time.sleep(3)
        if "nidlogin" in page.url:
            raise browser.NotLoggedIn("네이버 로그인이 필요합니다.")
        frame = _editor(page)
        _dismiss_overlay(page, frame, out)
        _probe(page, frame, out)
        out["probe_title"] = out.get("title")
        if want_title and out.get("title") != want_title:
            logs.log(f"⚠️ 편집기 제목이 기대와 다릅니다: {out.get('title')!r}", level="warn")

        if action in ("list", "open_draft", "publish_dry", "publish"):
            _open_list(page, frame, out)
            if action == "list":
                out["ok"] = bool(out.get("list_dump"))
                return out
            _pick_draft(page, frame, want_title, out)
            frame = _editor(page)

        if action in ("publish_dry", "publish"):
            if want_title and _title_text(frame) != want_title:
                out["error"] = f"제목이 맞지 않아 발행하지 않았습니다(현재: {_title_text(frame)!r})."
                out["title"] = _title_text(frame)
                out["body_len"] = _body_len(frame)
                out["screenshot_abort"] = _snap(page, "블로그_발행_중단_제목불일치")
                return out
            before_url = page.url
            if not _open_publish_popup(page, frame, out):
                return out
            if action == "publish_dry":
                out["tags_added"] = _fill_tags(page, frame, tags, out)   # 태그가 들어가는지까지 확인
                out["screenshot_tags"] = _snap(page, "블로그_발행_태그")
                closed = ""
                for scope in _scopes(page, frame):
                    for sel in ("button.publish_fold_btn__SE02d", "button:has-text('발행 설정 닫기')"):
                        try:
                            loc = scope.locator(sel).first
                            if loc.count() > 0 and loc.is_visible():
                                loc.click()
                                closed = sel
                                break
                        except Exception:
                            continue
                    if closed:
                        break
                out["closed_with"] = closed or _click_text_in_dialogs(page, frame, ("취소", "닫기"), "(발행 설정 닫기)")
                out["ok"] = bool(out["closed_with"])
                out["screenshot_dry"] = _snap(page, "블로그_발행_드라이")
                return out
            out["tags_added"] = _fill_tags(page, frame, tags, out)
            out["ok"] = _final_publish(page, frame, out, before_url)
            out["at"] = datetime.now().isoformat(timespec="seconds")
            return out

        if action == "open_draft":
            out["ok"] = (out.get("title") == want_title) if want_title else True
            return out

        out["ok"] = True  # probe
        return out
