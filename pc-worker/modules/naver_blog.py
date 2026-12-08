"""네이버 블로그 글쓰기 (스마트에디터 ONE).

v2.6.10 실측 반영
- 상단 '저장' 버튼: class 가 save_btn__FuUyN (button:has-text(/정규식/) 은 Playwright 에서 안 먹습니다)
- 사진 10장 초과 선택 시 뜨는 '사진 첨부 방식' 창 → [개별사진] 클릭, 10장씩 나눠 첨부
- 본문의 [사진 N] 표시 자리에 해당 사진을 넣고, 남는 사진은 끝에 붙입니다
- 임시저장 모드에서도 태그를 넣습니다
- 저장이 끝나면 화면을 캡처합니다(확인용)
"""
import os
import re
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
    # 10장을 넘게 고르면 뜨는 '사진 첨부 방식' 창 — 한 장씩 넣는 [개별사진]을 누릅니다.
    "photo_individual": ["button:has-text('개별사진')", "button:has-text('개별 사진')",
                         "a:has-text('개별사진')", "li:has-text('개별사진')",
                         "div[role='button']:has-text('개별사진')"],
    "file_input": ["input[type='file'][accept*='image']", "input[type='file']"],
    # 2026-12-08 실측: 스마트에디터 ONE 편집기 안에는 태그 입력칸이 없고, 발행(발행 설정) 화면에 있습니다.
    # 그래도 다른 판에서 생길 수 있으니 여러 형태를 후보로 둡니다.
    "tag_input": ["input[placeholder*='태그']", "input[aria-label*='태그']",
                  "textarea[placeholder*='태그']", "[contenteditable='true'][data-placeholder*='태그']",
                  "input.se-tag-input", "input[class*='tag']", "input[name*='tag']"],
    # 네이버는 '임시저장' 글자 버튼이 아니라 발행 왼쪽의 '저장' 버튼으로 임시저장합니다.
    # (실측: <button class="save_btn__FuUyN">저장</button>, aria-label 은 비어 있음)
    "draft_button": ["button.save_btn__FuUyN", "button[class*='save_btn']",
                     "button:has-text('저장')", "a:has-text('저장')",
                     "button:has-text('임시저장')", "a:has-text('임시저장')"],
    "saved_toast": ["text=임시저장이 완료되었습니다", "text=임시 저장이 완료되었습니다",
                    "text=저장이 완료되었습니다", "text=저장되었습니다"],
    "publish_button": ["button:has-text('발행')", "a:has-text('발행')"],
    "confirm_publish": ["button:has-text('발행'):visible", ".se-popup button:has-text('발행')"],
    "popup_cancel": ["button:has-text('취소')", ".se-popup-close"],
}

# 편집기에 뜨는 알림 팝업(임시저장 글 복구 등) — 먼저 닫아야 편집기가 눌립니다.
POPUP_CLOSE_TEXTS = ("취소", "아니오", "닫기", "확인")

# 본문에서 사진이 들어갈 자리 표시: [사진 1] [사진 2~3] [사진 10~12]
MARK_RE = re.compile(r"^\s*\[\s*사진\s*([0-9][0-9~\-,\s]*)\s*\]\s*$")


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


def _type_lines(page, text: str):
    """줄 단위로 입력합니다(빈 줄은 Enter 로)."""
    lines = [ln.rstrip() for ln in text.replace("\r\n", "\n").split("\n")]
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    for i, line in enumerate(lines):
        if line.strip():
            page.keyboard.insert_text(line)
        if i < len(lines) - 1:
            page.keyboard.press("Enter")
        time.sleep(0.02)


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
    _type_lines(page, body)
    time.sleep(0.5)


def _dismiss_popups(page, frame=None, tries: int = 5) -> int:
    """편집기에 뜨는 알림 팝업(임시저장된 글 복구 등)을 닫습니다.

    되돌리기 어려운 동작이 없도록 '취소/아니오/닫기'를 먼저 누릅니다.
    """
    closed = 0
    for _ in range(tries):
        acted = False
        for scope in _scopes(page, frame):
            try:
                pop = scope.locator(".se-popup-alert, .se-popup-dim").first
                if pop.count() == 0:
                    continue
            except Exception:
                continue
            try:
                txt = " ".join((pop.inner_text() or "").split())[:120]
                if txt:
                    logs.log(f"🪟 팝업: {txt}", level="warn")
            except Exception:
                pass
            for word in POPUP_CLOSE_TEXTS:
                try:
                    btn = scope.locator(f".se-popup-alert button:has-text('{word}')").first
                    if btn.count() > 0 and btn.is_visible(timeout=400):
                        btn.click()
                        logs.log(f"🪟 팝업 닫음: '{word}'")
                        acted = True
                        break
                except Exception:
                    continue
            if not acted:
                try:
                    close = scope.locator(".se-popup-close").first
                    if close.count() > 0 and close.is_visible(timeout=400):
                        close.click()
                        logs.log("🪟 팝업 닫음: X")
                        acted = True
                except Exception:
                    pass
            if acted:
                closed += 1
                time.sleep(1)
                break
        if not acted:
            break
    return closed


def _body_text(frame) -> str:
    for cand in SELECTORS["body"]:
        try:
            loc = frame.locator(cand)
            if loc.count() > 0:
                return (loc.nth(0).inner_text() or "").strip()
        except Exception:
            continue
    return ""


def _clear_body(frame, page) -> bool:
    """이미 들어가 있는 본문(자동저장분)을 비웁니다."""
    if not _body_text(frame):
        return False
    loc = browser.try_locator(
        frame, SELECTORS["body"], "블로그 본문", page=page, timeout=4000,
        note="TODO(미검증) 블로그 본문 셀렉터",
    )
    loc.click()
    time.sleep(0.3)
    page.keyboard.press("Control+A")
    page.keyboard.press("Delete")
    time.sleep(0.5)
    logs.log("🧽 편집기에 남아 있던 본문을 비우고 새 글로 시작합니다.")
    return True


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


def _focus_body_end(frame, page) -> bool:
    """사진을 넣은 뒤 커서를 본문 맨 끝으로 되돌립니다(이어서 글을 쓰기 위해)."""
    for cand in SELECTORS["body"]:
        try:
            loc = frame.locator(cand)
            n = loc.count()
            if not n:
                continue
            loc.nth(n - 1).click()
            time.sleep(0.2)
            page.keyboard.press("Control+End")
            time.sleep(0.2)
            return True
        except Exception:
            continue
    return False


def _snap(page, name: str) -> str:
    """확인용 화면을 남깁니다(성공했을 때도 남겨서 눈으로 검증할 수 있게)."""
    try:
        os.makedirs(browser.SCREENSHOT_DIR, exist_ok=True)
        fname = f"{datetime.now():%Y%m%d_%H%M%S}_{name}.png"
        path = os.path.join(browser.SCREENSHOT_DIR, fname)
        page.screenshot(path=path, full_page=False)
        logs.log(f"📸 확인용 화면 저장: {fname}")
        return path
    except Exception as e:
        logs.log(f"화면 저장 실패: {e}", level="warn")
        return ""


def _photo_count(frame) -> int:
    try:
        return frame.locator("img[src*='pstatic'], img[src*='postfiles'], img.se-image").count()
    except Exception:
        return 0


def _choose_individual_photos(frame, page, timeout_s: float = 6) -> bool:
    """'사진 첨부 방식' 창이 뜨면 [개별사진]을 누릅니다."""
    end = time.time() + timeout_s
    while time.time() < end:
        for scope in _scopes(page, frame):
            for cand in SELECTORS["photo_individual"]:
                try:
                    loc = scope.locator(cand).first
                    if loc.count() > 0 and loc.is_visible(timeout=500):
                        loc.click()
                        logs.log("🖼️ '사진 첨부 방식' 창에서 [개별사진]을 눌렀습니다.")
                        time.sleep(1.5)
                        return True
                except Exception:
                    continue
        time.sleep(0.6)
    return False


def _wait_photos(frame, expect: int, timeout_s: float = 30) -> int:
    """사진이 화면에 들어갈 때까지 기다렸다가 실제 장수를 돌려줍니다."""
    last, stable = -1, 0
    end = time.time() + timeout_s
    while time.time() < end:
        time.sleep(2)
        n = _photo_count(frame)
        if n >= expect:
            return n
        if n == last and n > 0:
            stable += 1
            if stable >= 2:
                return n
        else:
            stable = 0
        last = n
    return _photo_count(frame)


def _attach_batch(frame, page, files) -> int:
    """사진 버튼 → 내 PC → 파일 선택 창으로 한 묶음(10장 이하)을 넣습니다."""
    if not files:
        return 0
    # 도움말 패널 등이 덮고 있으면 먼저 닫습니다.
    try:
        page.keyboard.press("Escape")
        time.sleep(0.4)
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
        time.sleep(1.2)
    except Exception as e:
        logs.log(f"사진 버튼을 찾지 못했습니다: {e}", level="warn")
        return 0

    handed = 0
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
                handed = len(files)
                break
            except Exception as e:
                logs.log(f"사진 '{cand}' 시도 실패: {str(e)[:120]}", level="warn")
        if handed:
            break

    if not handed:  # 파일 입력칸이 바로 생기는 화면
        for scope in _scopes(page, frame):
            for cand in SELECTORS["file_input"]:
                try:
                    inp = scope.locator(cand).first
                    if inp.count() > 0:
                        inp.set_input_files(files)
                        handed = len(files)
                        break
                except Exception as e:
                    logs.log(f"사진 파일 입력 실패({cand}): {str(e)[:120]}", level="warn")
            if handed:
                break

    if not handed:
        browser.dump_controls(page, frame)
        logs.log("🖼️ 사진을 한 장도 넣지 못했습니다.", level="warn")
        return 0

    _choose_individual_photos(frame, page)
    return handed


def _attach_images(frame, page, image_paths):
    """여러 장을 10장씩 나눠 넣고, 실제로 넘긴 파일 목록을 돌려줍니다."""
    files = [p for p in (image_paths or []) if p and os.path.exists(p)]
    placed = []
    trust_count = None
    for i in range(0, len(files), 10):
        batch = files[i:i + 10]
        before = _photo_count(frame)
        handed = _attach_batch(frame, page, batch)
        if not handed:
            logs.log(f"🖼️ 사진 {len(batch)}장을 넣지 못했습니다(남은 {len(files) - i - len(batch)}장).", level="warn")
            break
        if trust_count is False:
            time.sleep(4)
            got = before
        else:
            got = _wait_photos(frame, before + len(batch))
            if got == 0:
                trust_count = False
        placed.extend(batch)
        logs.log(f"🖼️ 사진 {len(batch)}장 넣음 (화면 사진 {got}개 확인)")
    if placed:
        logs.log(f"🖼️ 사진 {len(placed)}/{len(files)}장 첨부 완료")
    return placed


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


def _find_page_control(page, frame, candidates, timeout: int = 1200):
    """편집기 프레임·페이지·다른 프레임 순서로 보이는 입력칸을 찾습니다."""
    for cand in candidates:
        for scope in _scopes(page, frame):
            try:
                loc = scope.locator(cand).first
                if loc.count() > 0 and loc.is_visible(timeout=timeout):
                    return loc, cand
            except Exception:
                continue
    return None, ""


def _add_tags(frame, page, tags):
    tags = [t.lstrip("#").strip() for t in (tags or []) if t and t.strip()][:10]
    if not tags:
        return []
    inp, sel = _find_page_control(page, frame, SELECTORS["tag_input"])
    if inp is None:
        logs.log("🏷️ 이 편집기에는 태그 입력칸이 없습니다(네이버가 발행 화면으로 옮김) — 발행할 때 "
                 + ", ".join("#" + t for t in tags) + " 를 넣어 주세요.", level="warn")
        return []
    try:
        logs.log(f"🏷️ 태그 입력칸: {sel}")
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


def _mark_numbers(text: str):
    """'2~3' 같은 범위를 2, 3 으로 폅니다(10~12 → 10, 11, 12)."""
    nums = []
    for part in re.split(r"[,\s]+", (text or "").strip()):
        if not part:
            continue
        m = re.match(r"^(\d+)\s*[~\-]\s*(\d+)$", part)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if a <= b and b - a <= 30:
                nums.extend(range(a, b + 1))
            else:
                nums.extend([a, b])
        elif part.isdigit():
            nums.append(int(part))
    return nums


def _split_segments(body: str):
    """본문을 ('text', 글) / ('photo', 사진번호들) 덩어리로 나눕니다."""
    segs, buf = [], []
    for line in (body or "").replace("\r\n", "\n").split("\n"):
        m = MARK_RE.match(line)
        if m:
            if buf:
                segs.append(("text", "\n".join(buf)))
                buf = []
            segs.append(("photo", _mark_numbers(m.group(1))))
        else:
            buf.append(line)
    if buf:
        segs.append(("text", "\n".join(buf)))
    return segs


def _fill_body_with_photos(frame, page, body: str, image_paths):
    """본문의 [사진 N] 자리에 그 사진을 넣습니다. 첫 장(썸네일)은 맨 위에 넣습니다."""
    images = [p for p in (image_paths or []) if p and os.path.exists(p)]
    thumb = images[0] if images else ""
    photos = images[1:] if images else []
    loc = browser.try_locator(
        frame,
        SELECTORS["body"],
        "블로그 본문",
        page=page,
        timeout=6000,
        note="TODO(미검증) 블로그 본문 셀렉터",
    )
    loc.click()
    time.sleep(0.4)
    placed = []
    if thumb:
        placed.extend(_attach_images(frame, page, [thumb]))
        _focus_body_end(frame, page)
    for kind, val in _split_segments(body):
        if kind == "text":
            _type_lines(page, val)
            continue
        files = [photos[n - 1] for n in val if 1 <= n <= len(photos) and photos[n - 1] not in placed]
        if files:
            placed.extend(_attach_images(frame, page, files))
            _focus_body_end(frame, page)
    rest = [p for p in images if p not in placed]
    if rest:
        _focus_body_end(frame, page)
        placed.extend(_attach_images(frame, page, rest))
    logs.log(f"🖼️ 사진 자리 맞춤: 본문 {len(images)}장 중 {len(placed)}장 배치")
    return placed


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
    cfg = config.load_config()
    interleave = bool((cfg.get("auto") or {}).get("blog_interleave_photos", True))

    with browser.session("네이버 블로그", headless=headless) as ctx:
        page = browser.first_page(ctx)
        browser.goto(page, WRITE_URL)
        time.sleep(2)
        if "nidlogin" in page.url:
            raise browser.NotLoggedIn("네이버 로그인이 필요합니다. [네이버 로그인] 버튼을 먼저 눌러 주세요.")

        frame = _editor(page)
        # '임시저장된 글 복구' 같은 알림 팝업이 뜨면 먼저 닫습니다(취소 기본).
        _dismiss_popups(page, frame)
        _clear_body(frame, page)
        _fill_title(frame, page, title)

        use_interleave = interleave and any(k == "photo" for k, _ in _split_segments(body))
        if use_interleave:
            try:
                placed = _fill_body_with_photos(frame, page, body, image_paths)
            except Exception as e:
                logs.log(f"사진 자리 맞추기 실패 — 본문 끝에 붙이는 방식으로 다시 합니다: {e}", level="warn")
                _fill_body(frame, page, body)
                placed = _attach_images(frame, page, image_paths)
        else:
            _fill_body(frame, page, body)
            placed = _attach_images(frame, page, image_paths)
        attached = len(placed)

        added_tags = _add_tags(frame, page, tags)

        result = {
            "ok": False,
            "mode": mode,
            "title": title,
            "images": attached,
            "tags": added_tags,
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
            shot = _snap(page, "블로그_임시저장_확인")  # 성공·실패 모두 확인용으로 남깁니다
            if not saved:
                browser.dump_controls(page, frame)
            logs.bump("blog")
            result.update({"ok": saved, "status": "draft_saved" if saved else "save_unverified",
                           "url": page.url, "screenshot": shot,
                           "message": "" if saved else "저장 완료 문구를 확인하지 못했습니다."})
            return result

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
