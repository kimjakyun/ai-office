"""네이버 블로그 글쓰기 (스마트에디터 ONE).

⚠️ 스마트에디터 ONE의 실제 DOM 셀렉터는 로그인 없이 확인할 수 없습니다.
   아래 SELECTORS 는 '후보 목록'이고, 맞는 것이 없으면 화면을 캡처해 실패로 기록합니다.
   TODO(미검증): 제목/본문/태그/사진/발행 셀렉터 — 첫 실행 때 화면을 보며 맞춰야 합니다.
"""
import os
import time
from datetime import datetime

from . import browser, config, logs

WRITE_URL = "https://blog.naver.com/GoBlogWrite.naver"

SELECTORS = {
    "title": ["div.se-title-text", "div[data-placeholder*='제목']", ".se-title-text [contenteditable='true']"],
    "body": [".se-component-content .se-text-paragraph", "div.se-text-paragraph", ".se-content [contenteditable='true']"],
    "photo_button": ["button:has-text('사진')", "button.se-image-button", "button[data-name='image']"],
    # 사진 버튼을 누르면 뜨는 '내 PC' 메뉴 (파일 선택 창을 엽니다)
    "photo_local": ["button:has-text('내 PC')", "button:has-text('내 컴퓨터')",
                    "div[role='menuitem']:has-text('내 PC')", "li:has-text('내 PC')",
                    "a:has-text('내 PC')", "span:has-text('내 PC')",
                    "button:has-text('파일 선택')", "button:has-text('컴퓨터에서')"],
    "file_input": ["input[type='file'][accept*='image']", "input[type='file']"],
    "tag_input": ["input[placeholder*='태그']", "input.se-tag-input"],
    # 네이버는 '임시저장' 글자 버튼이 아니라 발행 왼쪽의 '저장' 버튼으로 임시저장합니다.
    "draft_button": ["button:has-text(/^\\s*저장/)", "button[aria-label='저장']",
                     "a:has-text(/^\\s*저장/)", "button:has-text('임시저장')", "a:has-text('임시저장')"],
    "saved_toast": ["text=임시저장이 완료되었습니다", "text=임시 저장이 완료되었습니다",
                    "text=저장이 완료되었습니다", "text=저장되었습니다"],
    "publish_button": ["button:has-text('발행')", "a:has-text('발행')"],
    "confirm_publish": ["button:has-text('발행'):visible", ".se-popup button:has-text('발행')"],
    "popup_cancel": ["button:has-text('취소')", ".se-popup-close"],
}


def _editor(page):
    """스마트에디터가 들어 있는 프레임을 찾습니다."""
    for _ in range(10):
        for f in page.frames:
            try:
                if f.locator("div.se-title-text, div[data-placeholder*='제목']").count() > 0:
                    return f
            except Exception:
                continue
        time.sleep(1)
    return page.main_frame


def _fill_title(frame, page, title: str):
    loc = browser.try_locator(
        frame,
        SELECTORS["title"],
        "블로그 제목",
        page=page,
        note="TODO(미검증) 블로그 제목 셀렉터",
    )
    loc.click()
    time.sleep(0.3)
    page.keyboard.press("Control+A")
    page.keyboard.insert_text(title)
    time.sleep(0.4)


def _fill_body(frame, page, body: str):
    loc = browser.try_locator(
        frame,
        SELECTORS["body"],
        "블로그 본문",
        page=page,
        timeout=6000,
        note="TODO(미검증) 블로그 본문 셀렉터",
    )
    loc.click()
    time.sleep(0.3)
    lines = [ln.rstrip() for ln in body.replace("\r\n", "\n").split("\n")]
    for i, line in enumerate(lines):
        if line.strip():
            page.keyboard.insert_text(line)
        if i < len(lines) - 1:
            page.keyboard.press("Enter")
        time.sleep(0.03)
    time.sleep(0.5)


def _attach_images(frame, page, image_paths):
    files = [p for p in (image_paths or []) if p and os.path.exists(p)]
    if not files:
        return 0
    # 도움말 패널 등이 덮고 있으면 먼저 닫습니다.
    try:
        page.keyboard.press("Escape")
        time.sleep(0.5)
    except Exception:
        pass
    try:
        btn = browser.try_locator(
            frame,
            SELECTORS["photo_button"],
            "블로그 사진 버튼",
            page=page,
            note="TODO(미검증) 블로그 사진 버튼 셀렉터",
        )
        btn.click()
        time.sleep(1.5)
    except Exception as e:
        logs.log(f"사진 버튼을 찾지 못했습니다: {e}", level="warn")
        browser.dump_controls(page, frame)
        return 0

    attached = 0
    # 사진 버튼 → '내 PC' → 파일 선택 창(Playwright filechooser)
    for cand in SELECTORS["photo_local"]:
        for scope in _scopes(page, frame):
            try:
                loc = scope.locator(cand).first
                if loc.count() == 0 or not loc.is_visible(timeout=800):
                    continue
                with page.expect_file_chooser(timeout=8000) as fci:
                    loc.click()
                fci.value.set_files(files)
                attached = len(files)
                break
            except Exception as e:
                logs.log(f"사진 '{cand}' 시도 실패: {str(e)[:120]}", level="warn")
        if attached:
            break

    if not attached:  # 파일 입력칸이 바로 생기는 화면
        for scope in _scopes(page, frame):
            for cand in SELECTORS["file_input"]:
                try:
                    inp = scope.locator(cand).first
                    if inp.count() > 0:
                        inp.set_input_files(files)
                        attached = len(files)
                        break
                except Exception as e:
                    logs.log(f"사진 파일 입력 실패({cand}): {str(e)[:120]}", level="warn")
            if attached:
                break

    if not attached:
        browser.dump_controls(page, frame)
        logs.log("🖼️ 사진을 한 장도 넣지 못했습니다.", level="warn")
        return 0

    logs.log(f"🖼️ 사진 {attached}장 업로드 시작 — 끝날 때까지 기다립니다.")
    last, stable = -1, 0
    for _ in range(40):
        time.sleep(2)
        try:
            n = frame.locator("img[src*='pstatic'], img[src*='postfiles']").count()
        except Exception:
            n = 0
        if n == last and n > 0:
            stable += 1
            if stable >= 3:
                break
        else:
            stable = 0
        last = n
    logs.log(f"🖼️ 사진 {attached}장 넣기 완료(화면 사진 {max(last, 0)}개 확인)")
    return attached


def _scopes(page, frame):
    """누를 곳을 찾을 범위: 편집기 프레임 → 페이지 → 나머지 프레임."""
    out = [frame, page]
    try:
        for f in page.frames:
            if f not in out:
                out.append(f)
    except Exception:
        pass
    return out


def _click_topmost(scopes, candidates, what: str, page=None):
    """보이는 후보 중 가장 위(상단 바)에 있는 것을 누릅니다.

    '저장'은 편집 영역에도 글자로 있을 수 있어서, 발행 옆 상단 '저장'을 고르기 위한 것입니다.
    """
    if not isinstance(scopes, (list, tuple)):
        scopes = [scopes]
    best = None
    best_y = None
    for scope in scopes:
        for cand in candidates:
            try:
                loc = scope.locator(cand)
                cnt = min(loc.count(), 8)
            except Exception:
                continue
            for i in range(cnt):
                el = loc.nth(i)
                try:
                    if not el.is_visible(timeout=800):
                        continue
                    box = el.bounding_box() or {}
                    y = float(box.get("y", 0))
                    if best is None or y < best_y:
                        best, best_y = el, y
                except Exception:
                    continue
    if best is None:
        if page is not None:
            browser.shot(page, what.replace(" ", "_"))
        raise browser.SelectorMissing(f"'{what}' 버튼을 찾지 못했습니다.")
    return best


def _add_tags(frame, page, tags):
    tags = [t.lstrip("#").strip() for t in (tags or []) if t and t.strip()][:10]
    if not tags:
        return []
    try:
        inp = browser.try_locator(
            frame,
            SELECTORS["tag_input"],
            "블로그 태그 입력칸",
            page=page,
            timeout=3000,
            note="TODO(미검증) 블로그 태그 셀렉터",
        )
        for t in tags:
            inp.click()
            page.keyboard.insert_text(t)
            page.keyboard.press("Enter")
            time.sleep(0.2)
        logs.log(f"🏷️ 태그 {len(tags)}개 입력: " + ", ".join("#" + t for t in tags))
        return tags
    except Exception as e:
        logs.log(f"태그 입력은 건너뜁니다(셀렉터 미확인): {e}", level="warn")
        return []


def _daily_cap_ok() -> bool:
    cfg = config.load_config()
    cap = int(cfg.get("limits", {}).get("blog_per_day", 1))
    used = logs.count_today("blog")
    if used >= cap:
        logs.log(f"오늘 블로그 작업 {used}건 / 상한 {cap}건 — 더 하지 않습니다.", level="warn")
        return False
    return True


def write_post(title: str, body: str, tags=None, image_paths=None, mode: str = "draft") -> dict:
    """mode: draft(임시저장) | publish_manual(발행 버튼만 사장님) | publish(바로 발행)"""
    if not title.strip() or not body.strip():
        raise ValueError("제목과 본문을 모두 입력해 주세요.")
    if not _daily_cap_ok():
        return {"ok": False, "status": "cap_reached", "message": "오늘 블로그 상한에 도달했습니다."}

    headless = mode == "publish"
    with browser.session("네이버 블로그", headless=headless) as ctx:
        page = browser.first_page(ctx)
        browser.goto(page, WRITE_URL)
        time.sleep(2)
        if "nidlogin" in page.url:
            raise browser.NotLoggedIn("네이버 로그인이 필요합니다. [네이버 로그인] 버튼을 먼저 눌러 주세요.")

        # '임시저장된 글 복구' 팝업이 뜨면 닫습니다.
        try:
            for sel in SELECTORS["popup_cancel"]:
                loc = page.locator(sel).first
                if loc.count() > 0 and loc.is_visible(timeout=1200):
                    loc.click()
                    time.sleep(1)
                    break
        except Exception:
            pass

        frame = _editor(page)
        _fill_title(frame, page, title)
        _fill_body(frame, page, body)
        attached = _attach_images(frame, page, image_paths)

        result = {
            "ok": False,
            "mode": mode,
            "title": title,
            "images": attached,
            "at": datetime.now().isoformat(timespec="seconds"),
        }

        if mode == "draft":
            try:
                btn = _click_topmost(_scopes(page, frame), SELECTORS["draft_button"],
                                     "블로그 임시저장(저장)", page=page)
                btn.click()
            except Exception as e:
                logs.log(f"임시저장(저장) 버튼을 누르지 못했습니다: {e}", level="warn")
                browser.dump_controls(page, frame)
                result.update({"ok": False, "status": "save_failed", "url": page.url,
                               "message": "저장 버튼을 찾지 못했습니다."})
                return result
            saved = False
            for sel in SELECTORS["saved_toast"]:
                for scope in _scopes(page, frame):
                    try:
                        scope.locator(sel).first.wait_for(state="visible", timeout=6000)
                        saved = True
                        break
                    except Exception:
                        continue
                if saved:
                    break
            if saved:
                logs.log("💾 네이버 블로그에 임시저장했습니다. 폰/PC에서 이어 쓰거나 그대로 발행하세요.")
            else:
                logs.log("⚠️ '저장'을 눌렀지만 완료 문구를 확인하지 못했습니다.", level="warn")
                browser.shot(page, "블로그_임시저장_확인")
                browser.dump_controls(page, frame)
            logs.bump("blog")
            result.update({"ok": saved, "status": "draft_saved" if saved else "save_unverified",
                           "url": page.url,
                           "message": "" if saved else "저장 완료 문구를 확인하지 못했습니다."})
            return result

        _add_tags(frame, page, tags)

        if mode == "publish_manual":
            logs.log("👉 본문·사진·태그를 넣었습니다. 화면에서 [발행]을 눌러 주세요. (최대 10분 대기)")
            start_url = page.url
            done = browser.wait_for(
                lambda: page.url != start_url and "blog.naver.com" in page.url and "PostWrite" not in page.url,
                600, 1.5, "사장님 발행",
            )
            logs.bump("blog")
            result.update({
                "ok": done,
                "status": "published_manual" if done else "waiting",
                "url": page.url,
                "message": "" if done else "발행이 확인되지 않았습니다. 화면에서 발행했는지 확인해 주세요.",
            })
            return result

        # 완전 자동 발행 (설정에서 명시적으로 켠 경우만)
        btn = browser.try_locator(
            frame, SELECTORS["publish_button"], "블로그 발행 버튼", page=page,
            note="TODO(미검증) 블로그 발행 셀렉터",
        )
        btn.click()
        time.sleep(2)
        try:
            confirm = page.locator("button:has-text('발행')").last
            if confirm.count() > 0 and confirm.is_visible(timeout=3000):
                confirm.click()
        except Exception:
            pass
        time.sleep(4)
        logs.bump("blog")
        result.update({"ok": True, "status": "published", "url": page.url})
        logs.log(f"🚀 네이버 블로그 발행 완료: {page.url}")
        return result
