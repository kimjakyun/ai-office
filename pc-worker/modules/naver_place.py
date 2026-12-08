"""네이버 스마트플레이스 '새소식' 1건 게시.

관리자 번호 11782012 / 공개 플레이스 2047663721 (반짝반짝홈케어)

v2.6.10 실측 반영(2026-12-08 화면 캡처 기준)
- 작성 화면: smartplace.naver.com/bizes/place/{번호}/feeds/new (제목 입력칸은 input[placeholder*='제목'])
- 본문은 '고객에게 알리고 싶은 공지, 소식, 근황을 자유롭게 적어주세요. (10자 이상)' 안내가 있는
  리치 에디터(contenteditable) — placeholder 글자로 찾습니다.
- 사진은 위쪽 '+ 사진추가' 버튼으로 넣습니다.
- 등록 버튼은 화면 맨 아래에 있어 스크롤한 뒤 찾습니다.
"""
import os
import time
from datetime import datetime

from . import browser, config, logs

ADMIN_BASE = "https://smartplace.naver.com"

SELECTORS = {
    "news_menu": ["a:has-text('소식')", "button:has-text('소식')", "a:has-text('새소식')"],
    "write_button": ["button:has-text('새소식 쓰기')", "a:has-text('새소식 쓰기')", "button:has-text('글쓰기')"],
    "title": ["input[placeholder*='제목']", "input[name='title']", "textarea[placeholder*='제목']"],
    # 본문: placeholder 글자('고객에게 알리고 싶은 공지…')가 있는 리치 에디터를 먼저 찾습니다.
    "body": ["div[contenteditable='true'][data-placeholder*='고객']",
             "[data-placeholder*='고객에게']",
             "div[contenteditable='true'][aria-label*='내용']",
             "div[role='textbox'][data-placeholder*='고객']",
             "div[contenteditable='true']",
             "div[role='textbox']",
             "textarea[placeholder*='공지']",
             "textarea[placeholder*='내용']",
             ".se-text-paragraph",
             "textarea[name='content']"],
    "photo_add": ["button:has-text('사진추가')", "button:has-text('사진 추가')",
                  "button:has-text('+사진')", "button:has-text('+ 사진')",
                  "label:has-text('사진추가')"],
    "file_input": ["input[type='file'][accept*='image']", "input[type='file']"],
    "publish_button": ["button:has-text('등록')", "button:has-text('게시')", "button:has-text('올리기')",
                       "button:has-text('저장')"],
    "confirm_button": ["button:has-text('소식 등록')", "button:has-text('등록하기')",
                       "button:has-text('확인')", "button:has-text('등록')"],
}

# 등록 직전 확인 창의 '확인' 버튼 글자 (2026-12-08 실측: [취소하기] [소식 등록])
CONFIRM_TEXTS = ["소식 등록", "등록하기", "확인", "등록", "게시"]
# 공지 자리(최대 5개)가 가득 찼을 때 뜨는 창 — 기존 공지를 내리지 않고 '나중에'로 넘깁니다.
NOTICE_FULL_TEXTS = ["나중에 할게요", "나중에할게요", "다음에 할게요"]

PUBLISH_TEXTS = {"등록", "등록하기", "게시", "게시하기", "올리기", "저장", "소식 등록", "새소식 등록"}


def _scopes(page):
    out = [page]
    try:
        for f in page.frames:
            if f not in out:
                out.append(f)
    except Exception:
        pass
    return out


def _snap(page, name: str) -> str:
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


def _goto_admin(page) -> str:
    cfg = config.load_config()
    manager_id = cfg.get("naver", {}).get("place_manager_id", "11782012")
    # 새소식 작성 화면은 smartplace.naver.com/bizes/place/{번호}/feeds/new 입니다.
    # (new.smartplace.naver.com 은 업체 허브만 열려 소식 메뉴가 없습니다)
    tried = [
        f"{ADMIN_BASE}/bizes/place/{manager_id}/feeds/new",
        f"{ADMIN_BASE}/bizes/place/{manager_id}",
        f"{ADMIN_BASE}/bizes",
    ]
    for url in tried:
        try:
            browser.goto(page, url)
            time.sleep(2.5)
            if "nidlogin" in page.url:
                raise browser.NotLoggedIn(
                    "네이버 로그인이 필요합니다. [네이버 로그인]을 먼저 눌러 주세요."
                )
            return page.url
        except browser.NotLoggedIn:
            raise
        except Exception as e:
            logs.log(f"관리자 주소 접속 실패({url}): {e}", level="warn")
    raise RuntimeError("스마트플레이스 관리자 화면에 접속하지 못했습니다. 인터넷 연결을 확인해 주세요.")


def _open_news_writer(page):
    """소식 메뉴 → 새소식 쓰기 로 이동합니다."""
    try:
        menu = browser.try_locator(
            page, SELECTORS["news_menu"], "스마트플레이스 소식 메뉴", page=page,
            note="TODO(미검증) 스마트플레이스 소식 메뉴",
        )
        menu.click()
        time.sleep(1.5)
    except Exception as e:
        logs.log(f"소식 메뉴를 찾지 못했습니다: {e}", level="warn")

    write = browser.try_locator(
        page, SELECTORS["write_button"], "새소식 쓰기 버튼", page=page,
        note="TODO(미검증) 스마트플레이스 새소식 쓰기 버튼",
    )
    write.click()
    time.sleep(2)


def _find_visible(page, candidates):
    """여러 후보를 페이지·프레임 순서로 찾아 처음 보이는 것을 돌려줍니다."""
    last = None
    for cand in candidates:
        for scope in _scopes(page):
            try:
                loc = scope.locator(cand).first
                if loc.count() > 0 and loc.is_visible(timeout=1000):
                    return loc, cand
            except Exception as e:
                last = e
                continue
    if last is not None:
        logs.log(f"본문 찾기 마지막 오류: {last}", level="warn")
    return None, ""


def _attach_photo(page, files, shot_name="새소식_사진") -> int:
    """'+ 사진추가' → 파일 선택, 안 되면 input[type=file] 에 직접 넣습니다."""
    if not files:
        return 0
    for cand in SELECTORS["photo_add"]:
        for scope in _scopes(page):
            try:
                loc = scope.locator(cand).first
                if loc.count() == 0 or not loc.is_visible(timeout=800):
                    continue
                try:
                    with page.expect_file_chooser(timeout=6000) as fci:
                        loc.click()
                    fci.value.set_files(files)
                    logs.log(f"🖼️ 새소식 사진 {len(files)}장 넣음 ('{cand}')")
                    time.sleep(1.5)
                    return len(files)
                except Exception:
                    loc.click()  # 파일 선택 창이 바로 안 뜨는 화면 — 아래 input 으로 이어서 시도
                    time.sleep(1.2)
            except Exception:
                continue
    for scope in _scopes(page):
        for cand in SELECTORS["file_input"]:
            try:
                inp = scope.locator(cand).first
                if inp.count() > 0:
                    inp.set_input_files(files)
                    logs.log(f"🖼️ 새소식 사진 {len(files)}장 넣음 (파일 입력칸 직접)")
                    time.sleep(1.5)
                    return len(files)
            except Exception as e:
                logs.log(f"새소식 사진 입력 실패({cand}): {str(e)[:100]}", level="warn")
    _snap(page, shot_name + "_실패")
    logs.log("🖼️ 새소식 사진을 넣지 못했습니다.", level="warn")
    return 0


def _click_publish(page) -> str:
    """맨 아래 '등록' 버튼을 찾아 누릅니다. 누른 버튼 글자를 돌려줍니다."""
    try:
        page.keyboard.press("End")
        page.mouse.wheel(0, 3000)
        time.sleep(1)
    except Exception:
        pass
    for scope in _scopes(page):
        try:
            btns = scope.locator("button")
            n = min(btns.count(), 60)
        except Exception:
            continue
        for i in range(n):
            try:
                el = btns.nth(i)
                if not el.is_visible(timeout=500):
                    continue
                txt = " ".join((el.inner_text() or "").split())
                if txt in PUBLISH_TEXTS:
                    el.scroll_into_view_if_needed(timeout=2000)
                    el.click()
                    return txt
            except Exception:
                continue
    btn = browser.try_locator(
        page, SELECTORS["publish_button"], "새소식 등록 버튼", page=page,
        note="TODO(미검증) 스마트플레이스 새소식 등록 버튼",
    )
    clicked = ((btn.inner_text() or "").strip()[:20])
    btn.click()
    return clicked


def _click_confirm(page) -> str:
    """'이 소식을 플레이스에 등록하시겠어요?' 창의 [소식 등록]을 누릅니다."""
    for _ in range(3):
        for scope in _scopes(page):
            try:
                btns = scope.locator("button")
                n = min(btns.count(), 40)
            except Exception:
                continue
            for i in range(n):
                try:
                    el = btns.nth(i)
                    if not el.is_visible(timeout=400):
                        continue
                    txt = " ".join((el.inner_text() or "").split())
                    if txt in CONFIRM_TEXTS:
                        el.click()
                        return txt
                except Exception:
                    continue
        time.sleep(1)
    return ""


def _click_by_text(page, texts, limit: int = 40) -> str:
    """보이는 버튼 중 글자가 정확히 일치하는 것을 누릅니다."""
    for scope in _scopes(page):
        try:
            btns = scope.locator("button")
            n = min(btns.count(), limit)
        except Exception:
            continue
        for i in range(n):
            try:
                el = btns.nth(i)
                if not el.is_visible(timeout=400):
                    continue
                txt = " ".join((el.inner_text() or "").split())
                if txt in texts:
                    el.click()
                    return txt
            except Exception:
                continue
    return ""


def _form_empty(page) -> bool:
    """작성 화면의 제목칸이 비었는지(등록 뒤 폼이 초기화됐는지) 봅니다."""
    try:
        loc = page.locator("textarea[placeholder*='제목']").first
        if loc.count() == 0:
            return True
        return not (loc.input_value() or "").strip()
    except Exception:
        return False


def _wait_posted(page, url_before: str, timeout_s: float = 12) -> bool:
    """등록이 끝났는지 봅니다(완료 문구 · 작성 화면 이탈 · 제목칸 사라짐)."""
    end = time.time() + timeout_s
    while time.time() < end:
        time.sleep(1.5)
        try:
            txt = page.inner_text("body")[:3000]
        except Exception:
            txt = ""
        if any(k in txt for k in ("등록되었습니다", "등록 완료", "게시되었습니다", "소식이 등록",
                                  "저장되었습니다", "소식 등록이 완료")):
            return True
        try:
            if browser.count_selector(page, SELECTORS["title"]) == 0:
                return True
        except Exception:
            pass
        try:
            if page.url != url_before and "feeds/new" not in page.url:
                return True
        except Exception:
            pass
    return False


def post_news(title: str, body: str, image_paths=None, mode: str = "auto") -> dict:
    if not title.strip() or not body.strip():
        raise ValueError("새소식 제목과 내용을 모두 입력해 주세요.")
    cfg = config.load_config()
    cap = int(cfg.get("limits", {}).get("place_per_day", 1))
    used = logs.count_today("place")
    if used >= cap:
        logs.log(f"오늘 새소식 {used}건 / 상한 {cap}건 — 더 하지 않습니다.", level="warn")
        return {"ok": False, "status": "cap_reached", "message": "오늘 새소식 상한에 도달했습니다."}

    headless = mode == "auto"
    with browser.session("스마트플레이스 새소식", headless=headless) as ctx:
        page = browser.first_page(ctx)
        entered = _goto_admin(page)
        # feeds/new 로 바로 들어가면 이미 작성 화면입니다. 제목칸이 없을 때만 메뉴를 찾습니다.
        if browser.count_selector(page, SELECTORS["title"]) == 0:
            try:
                _open_news_writer(page)
            except Exception as e:
                logs.log(f"새소식 작성 화면으로 이동하지 못했습니다: {e}", level="warn")
                browser.dump_controls(page)

        title_loc = browser.try_locator(
            page, SELECTORS["title"], "새소식 제목", page=page,
            note="TODO(미검증) 새소식 제목 입력칸",
        )
        title_loc.click()
        page.keyboard.insert_text(title)
        time.sleep(0.4)

        body_loc, body_sel = _find_visible(page, SELECTORS["body"])
        if body_loc is None:
            browser.dump_controls(page)
            _snap(page, "새소식_본문_못찾음")
            raise browser.SelectorMissing(
                "'새소식 내용' 입력칸을 찾지 못했습니다. 화면 캡처·요소 덤프를 logs 에 남겼습니다."
            )
        logs.log(f"✍️ 새소식 본문 입력칸: {body_sel}")
        body_loc.click()
        for line in body.replace("\r\n", "\n").split("\n"):
            if line.strip():
                page.keyboard.insert_text(line)
            page.keyboard.press("Enter")
            time.sleep(0.03)

        files = [p for p in (image_paths or []) if p and os.path.exists(p)][:2]
        attached = _attach_photo(page, files) if files else 0
        _snap(page, "새소식_작성_직전")

        result = {
            "ok": False,
            "title": title,
            "images": attached,
            "body_selector": body_sel,
            "entered_at": entered,
            "at": datetime.now().isoformat(timespec="seconds"),
        }

        if mode == "manual":
            logs.log("👉 화면에서 등록 버튼을 눌러 주세요. (최대 10분 대기)")
            done = browser.wait_for(lambda: "nidlogin" not in page.url and (page.url != entered), 600, 2, "새소식 등록")
            result.update({"ok": done, "status": "manual_wait" if done else "waiting", "url": page.url})
            return result

        posted = False
        clicked_btn = ""
        url_before = page.url
        for attempt in range(3):
            try:
                clicked_btn = _click_publish(page)
                logs.log(f"👉 누른 버튼: '{clicked_btn}'" + ("" if attempt == 0 else f" (재시도 {attempt})"))
            except Exception as e:
                logs.log(f"새소식 등록 버튼을 찾지 못했습니다: {e}", level="warn")
                browser.dump_controls(page)
                _snap(page, "새소식_등록버튼_못찾음")
                result.update({"ok": False, "status": "publish_button_missing", "url": page.url,
                               "message": "등록 버튼을 찾지 못했습니다."})
                return result
            time.sleep(1.5)

            confirmed = _click_confirm(page)
            if confirmed:
                logs.log(f"👉 확인 창: '{confirmed}' 눌렀습니다.")
            time.sleep(1.0)

            # 공지 자리가 가득 찼다는 창이 뜨면 기존 공지를 건드리지 않고 넘깁니다.
            # ('나중에 할게요'를 고르면 공지 토글이 꺼진 채 작성 화면으로 돌아오므로 다시 등록을 누릅니다.)
            skipped_notice = _click_by_text(page, NOTICE_FULL_TEXTS)
            if skipped_notice:
                logs.log(f"👉 공지 자리(최대 5개)가 가득 차 '{skipped_notice}' 를 눌렀습니다 — "
                         f"이번 소식은 공지 없이 올립니다.")
                time.sleep(1.5)

            posted = _wait_posted(page, url_before, 12)
            if posted:
                break
            if _form_empty(page):  # 폼이 비었으면 등록된 것으로 봅니다(중복 등록 방지)
                logs.log("👉 작성 화면이 비워져 등록이 끝난 것으로 봅니다.")
                posted = True
                break

        shot = _snap(page, "새소식_등록_확인")
        if posted:
            logs.bump("place")
            logs.log("📣 스마트플레이스 새소식 등록을 마쳤습니다.")
        else:
            logs.log("⚠️ 등록 버튼은 눌렀지만 완료를 확인하지 못했습니다.", level="warn")
            browser.dump_controls(page)
        result.update({"ok": posted, "status": "posted" if posted else "publish_unverified", "url": page.url,
                       "screenshot": shot, "clicked": clicked_btn,
                       "message": "" if posted else "등록 완료를 확인하지 못했습니다."})
        return result
