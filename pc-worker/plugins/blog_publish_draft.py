"""📤 블로그 임시저장 발행 — 네이버 블로그에 저장해 둔 글을 열어 태그를 넣고 발행합니다.

배경
- 스마트에디터 ONE 편집기 안에는 태그 입력칸이 없고, 상단 초록색 [발행]을 누르면 뜨는
  '발행 설정' 창 안에 태그 입력칸이 있습니다.
- 그래서 임시저장 글을 불러와 [발행] → (팝업) 태그 10개 → (팝업) [발행] 순서로 처리합니다.

단계(step)
- probe      : 글쓰기 화면을 열어 제목·팝업·버튼만 읽고 캡처합니다(아무것도 누르지 않음).
- list       : 상단 '임시저장된 글 보기(N개)'를 눌러 목록만 읽습니다(아무 글도 열지 않음).
- open_draft : 목록에서 제목이 같은 글을 찾아 엽니다.
- load       : '임시저장 글 불러오기' 팝업/버튼이 있으면 눌러 내용을 불러옵니다.
- publish_dry: [발행]을 눌러 팝업을 연 뒤, 팝업 안의 입력칸·버튼만 읽고 [취소]로 닫습니다.
- publish    : 태그를 넣고 최종 [발행]까지 누른 뒤 공개 주소를 확인합니다.

안전장치
- 발행 전에 제목이 입력한 제목과 같은지 확인합니다. 다르면 발행하지 않고 멈춥니다.
  (빈 자동저장본이나 다른 글이 실수로 올라가지 않게)
"""
import os
import time
from datetime import datetime

from modules import browser, logs  # 플러그인은 plugins 폴더에 있어 modules 를 절대 이름으로 가져옵니다

WRITE_URL = "https://blog.naver.com/GoBlogWrite.naver"

PLUGIN = {
    "id": "blog_publish_draft",
    "name": "📤 블로그 임시저장 발행",
    "description": "임시저장한 글을 열어 태그를 넣고 실제로 발행합니다.",
    "fields": [
        {"key": "step", "label": "단계(probe/load/publish_dry/publish)", "type": "text",
         "placeholder": "probe"},
        {"key": "title", "label": "제목(일치 확인용)", "type": "text",
         "placeholder": "대전·세종 2구 스탠드2in1·벽걸이 에어컨청소"},
        {"key": "tags", "label": "태그(쉼표 구분, # 없이)", "type": "textarea",
         "placeholder": "대전에어컨청소,세종에어컨청소"},
    ],
    "action_label": "실행",
}


# ------------------------------------------------------------------ 작은 도구들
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


def _text(scope, limit: int = 200) -> str:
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
    out = []
    sels = [".se-popup-alert", ".se-popup-dim", "[role='dialog']", ".se-popup", ".se-modal"]
    for scope in _scopes(page, frame):
        for sel in sels:
            try:
                loc = scope.locator(sel)
                for i in range(min(loc.count(), limit)):
                    el = loc.nth(i)
                    if not el.is_visible():
                        continue
                    txt = " ".join((el.inner_text() or "").split())[:200]
                    if txt:
                        out.append(f"{sel}: {txt}")
            except Exception:
                continue
    # 중복 제거
    seen, uniq = set(), []
    for t in out:
        if t not in seen:
            seen.add(t)
            uniq.append(t)
    return uniq[:limit]


def _click_text_in_dialogs(page, frame, words, note: str = "") -> str:
    """팝업 안에서 주어진 글자를 가진 버튼을 누릅니다(되돌리기 쉬운 것만 넘깁니다)."""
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
                if t:
                    return t
        except Exception:
            continue
    return ""


def _body_len(frame) -> int:
    for sel in (".se-component-content .se-text-paragraph", "div.se-text-paragraph",
                ".se-content [contenteditable='true']"):
        try:
            loc = frame.locator(sel)
            if loc.count() > 0:
                return len(loc.nth(0).inner_text() or "")
        except Exception:
            continue
    return 0


def _photo_count(frame) -> int:
    try:
        return frame.locator("img[src*='pstatic'], img[src*='postfiles'], img.se-image").count()
    except Exception:
        return 0


def _find_tag_input(page, frame):
    sels = ["input[placeholder*='태그']", "textarea[placeholder*='태그']",
            "[contenteditable='true'][data-placeholder*='태그']",
            "input[aria-label*='태그']", "input.se-tag-input", "input[class*='tag']",
            "input[name*='tag']"]
    for scope in _scopes(page, frame):
        for sel in sels:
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


# ------------------------------------------------------------------ 단계들
def _open(page):
    browser.goto(page, WRITE_URL)
    time.sleep(3)
    if "nidlogin" in page.url:
        raise browser.NotLoggedIn("네이버 로그인이 필요합니다.")
    return _editor(page)


def _probe(page, frame, out):
    out["url"] = page.url
    out["title"] = _title_text(frame)
    out["body_len"] = _body_len(frame)
    out["photos"] = _photo_count(frame)
    out["dialogs"] = _dialog_texts(page, frame)
    out["buttons"] = _visible_buttons(page, frame)
    out["page_head"] = _text(page, 300)
    # '임시저장' 글자가 있는 요소(목록 열기 단서)
    hits = []
    for scope in _scopes(page, frame):
        for sel in ("text=임시저장", "text=임시 저장", "text=불러오기", "text=이어서"):
            try:
                loc = scope.locator(sel)
                for i in range(min(loc.count(), 4)):
                    el = loc.nth(i)
                    if el.is_visible():
                        hits.append(((el.inner_text() or "").strip()[:40], el.evaluate("e => e.tagName")))
            except Exception:
                continue
    out["draft_hits"] = hits[:12]
    out["screenshot"] = _snap(page, "블로그_발행_probe")
    return out


def _open_list(page, frame, out):
    """상단 '임시저장된 글 보기(N개)' 버튼을 눌러 목록을 엽니다."""
    btn = None
    for scope in _scopes(page, frame):
        for sel in ("button[aria-label*='임시저장된 글']", "button[class*='save_count']",
                    "button[aria-label*='임시저장']"):
            try:
                loc = scope.locator(sel).first
                if loc.count() > 0 and loc.is_visible():
                    btn, out["list_button"] = loc, sel
                    break
            except Exception:
                continue
        if btn is not None:
            break
    if btn is None:
        out["list_error"] = "'임시저장된 글 보기' 버튼을 찾지 못했습니다."
        return False
    try:
        out["list_button_text"] = (btn.inner_text() or "").strip()[:40]
        out["list_button_aria"] = btn.get_attribute("aria-label") or ""
    except Exception:
        pass
    btn.click()
    logs.log("🖱️ '임시저장된 글 보기'를 눌렀습니다.")
    time.sleep(2.5)

    # 목록 패널 안쪽 글자 모으기
    items = []
    seen = set()
    for scope in _scopes(page, frame):
        for sel in ("[class*='save_list'] *", "[class*='saveList'] *", "[class*='draft'] *",
                    "[role='dialog'] *", "[role='listbox'] *", "li *"):
            try:
                loc = scope.locator(sel)
                n = min(loc.count(), 60)
            except Exception:
                continue
            for i in range(n):
                try:
                    el = loc.nth(i)
                    if not el.is_visible():
                        continue
                    txt = " ".join((el.inner_text() or "").split())[:80]
                    cls = (el.get_attribute("class") or "")[:40]
                    key = (txt, cls)
                    if txt and "임시저장" not in txt and key not in seen:
                        seen.add(key)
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
    """목록에서 제목이 같은 글을 눌러 엽니다."""
    if not title:
        out["pick_error"] = "제목이 비어 있어 고르지 않았습니다."
        return False
    clicked = ""
    for scope in _scopes(page, frame):
        for sel in (f"text=\"{title}\"", f"*:has-text('{title}')"):
            try:
                loc = scope.locator(sel)
                n = min(loc.count(), 6)
            except Exception:
                continue
            for i in range(n):
                try:
                    el = loc.nth(i)
                    if not el.is_visible():
                        continue
                    el.click()
                    clicked = sel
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
    out["screenshot_picked"] = _snap(page, "블로그_임시저장_불러옴")
    return bool(clicked)


def _load_draft(page, frame, out):
    """'임시저장 글 불러오기' 팝업/버튼을 눌러 내용을 불러옵니다."""
    picked = _click_text_in_dialogs(page, frame, ("불러오기", "이어서 쓰기", "이어서", "예", "확인"), "(임시저장 불러오기)")
    if not picked:
        for scope in _scopes(page, frame):
            for sel in ("button:has-text('불러오기')", "a:has-text('불러오기')",
                        "button:has-text('임시저장')", "a:has-text('임시저장')"):
                try:
                    loc = scope.locator(sel).first
                    if loc.count() > 0 and loc.is_visible():
                        loc.click()
                        picked = sel
                        logs.log(f"🖱️ '{sel}' 누름(임시저장 불러오기)")
                        time.sleep(2)
                        break
                except Exception:
                    continue
            if picked:
                break
    time.sleep(2)
    out["load_picked"] = picked
    out["title"] = _title_text(frame)
    out["body_len"] = _body_len(frame)
    out["photos"] = _photo_count(frame)
    out["screenshot"] = _snap(page, "블로그_발행_불러오기")
    return out


def _open_publish_popup(page, frame, out):
    btn = _topmost(page, frame, ["button:has-text('발행')", "a:has-text('발행')"])
    if btn is None:
        out["error"] = "상단 [발행] 버튼을 찾지 못했습니다."
        out["screenshot"] = _snap(page, "블로그_발행_버튼없음")
        return False
    btn.click()
    logs.log("🖱️ 상단 [발행] 누름 — 발행 설정 창을 기다립니다.")
    time.sleep(2.5)
    out["popup_dialogs"] = _dialog_texts(page, frame)
    out["popup_buttons"] = _visible_buttons(page, frame)
    inp, sel = _find_tag_input(page, frame)
    out["tag_input"] = sel
    out["screenshot"] = _snap(page, "블로그_발행_설정창")
    return True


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
            time.sleep(0.25)
            added.append(t)
        except Exception as e:
            out["tag_note"] = f"{t}: {e}"
    out["tags_added"] = added
    out["tag_selector"] = sel
    return added


def _final_publish(page, frame, out, before_url: str) -> bool:
    clicked = ""
    for scope in _scopes(page, frame):
        for sel in (".se-popup button:has-text('발행')", "[role='dialog'] button:has-text('발행')",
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
    out["screenshot"] = _snap(page, "블로그_발행_완료")
    return ok


def run(fields):
    step = ((fields or {}).get("step") or "probe").strip().lower()
    want_title = ((fields or {}).get("title") or "").strip()
    raw_tags = (fields or {}).get("tags") or ""
    tags = [t.strip().lstrip("#") for t in raw_tags.replace("\n", ",").replace(" ", ",").split(",") if t.strip()][:10]

    out = {"ok": False, "step": step, "started": datetime.now().isoformat(timespec="seconds")}
    with browser.session("블로그 임시저장 발행", headless=False) as ctx:
        page = browser.first_page(ctx)
        frame = _open(page)
        out["opened"] = page.url
        _probe(page, frame, out)
        out["probe_title"] = out.get("title")

        if want_title and out.get("title") != want_title:
            logs.log(f"⚠️ 편집기 제목이 기대와 다릅니다: {out.get('title')!r}", level="warn")

        if step in ("list", "open_draft", "publish_dry", "publish"):
            _open_list(page, frame, out)
            if step == "list":
                out["ok"] = bool(out.get("list_dump"))
                return out
            _pick_draft(page, frame, want_title, out)
            frame = _editor(page)

        if step in ("load", "publish_dry", "publish"):
            if out.get("title") != want_title or not out.get("body_len"):
                out.update(_load_draft(page, frame, {}))
                frame = _editor(page)

        if step in ("publish_dry", "publish"):
            if want_title and _title_text(frame) != want_title:
                out["error"] = f"제목이 맞지 않아 발행하지 않았습니다(현재: {_title_text(frame)!r})."
                out["title"] = _title_text(frame)
                out["body_len"] = _body_len(frame)
                out["screenshot"] = _snap(page, "블로그_발행_중단_제목불일치")
                out["ok"] = False
                return out
            before_url = page.url
            if not _open_publish_popup(page, frame, out):
                return out
            if step == "publish_dry":
                closed = _click_text_in_dialogs(page, frame, ("취소", "닫기"), "(발행 설정 창 닫기)")
                out["closed_with"] = closed or "못 닫음"
                out["ok"] = bool(closed)
                out["screenshot"] = _snap(page, "블로그_발행_드라이")
                return out
            out["tags_added"] = _fill_tags(page, frame, tags, out)
            out["ok"] = _final_publish(page, frame, out, before_url)
            out["at"] = datetime.now().isoformat(timespec="seconds")
            return out

        if step in ("load", "open_draft"):
            out["ok"] = (out.get("title") == want_title) if want_title else True
            return out

        out["ok"] = True  # probe
        return out


def state():
    return {"안내": "임시저장 글을 열어 [발행] 설정 창에서 태그를 넣고 발행합니다."}
