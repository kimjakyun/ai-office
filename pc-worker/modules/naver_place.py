"""네이버 스마트플레이스 '새소식' 1건 게시.

관리자 번호 11782012 / 공개 플레이스 2047663721 (반짝반짝홈케어)

⚠️ TODO(미검증): 스마트플레이스 관리자 화면은 로그인해야 열립니다.
   아래 메뉴 이름·셀렉터는 공개 페이지에서 확인한 주소만 근거로 한 '후보'입니다.
   첫 실행 때 화면을 보며 맞춰야 하고, 실패하면 logs/screenshots 에 캡처가 남습니다.
"""
import os
import time
from datetime import datetime

from . import browser, config, logs

ADMIN_BASE = "https://new.smartplace.naver.com"

SELECTORS = {
    "news_menu": ["a:has-text('소식')", "button:has-text('소식')", "a:has-text('새소식')"],
    "write_button": ["button:has-text('새소식 쓰기')", "a:has-text('새소식 쓰기')", "button:has-text('글쓰기')"],
    "title": ["input[placeholder*='제목']", "textarea[placeholder*='제목']"],
    "body": ["textarea[placeholder*='내용']", "div[contenteditable='true']", ".se-text-paragraph"],
    "file_input": ["input[type='file'][accept*='image']", "input[type='file']"],
    "publish_button": ["button:has-text('등록')", "button:has-text('게시')", "button:has-text('올리기')"],
    "confirm_button": ["button:has-text('확인')", "button:has-text('등록')"],
}


def _goto_admin(page) -> str:
    cfg = config.load_config()
    manager_id = cfg.get("naver", {}).get("place_manager_id", "11782012")
    tried = [
        f"{ADMIN_BASE}/place/{manager_id}/notice",
        f"{ADMIN_BASE}/place/{manager_id}",
        ADMIN_BASE,
    ]
    for url in tried:
        try:
            browser.goto(page, url)
            time.sleep(2)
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
        _open_news_writer(page)

        title_loc = browser.try_locator(
            page, SELECTORS["title"], "새소식 제목", page=page,
            note="TODO(미검증) 새소식 제목 입력칸",
        )
        title_loc.click()
        page.keyboard.insert_text(title)
        time.sleep(0.4)

        body_loc = browser.try_locator(
            page, SELECTORS["body"], "새소식 내용", page=page,
            note="TODO(미검증) 새소식 본문 입력칸",
        )
        body_loc.click()
        for i, line in enumerate(body.replace("\r\n", "\n").split("\n")):
            if line.strip():
                page.keyboard.insert_text(line)
            page.keyboard.press("Enter")
            time.sleep(0.03)

        files = [p for p in (image_paths or []) if p and os.path.exists(p)][:2]
        attached = 0
        if files:
            try:
                inp = browser.try_locator(
                    page, SELECTORS["file_input"], "새소식 사진 선택", page=page,
                    note="TODO(미검증) 새소식 사진 입력",
                )
                inp.set_input_files(files)
                attached = len(files)
                time.sleep(2.5)
            except Exception as e:
                logs.log(f"새소식 사진 첨부 실패: {e}", level="warn")

        result = {
            "ok": False,
            "title": title,
            "images": attached,
            "entered_at": entered,
            "at": datetime.now().isoformat(timespec="seconds"),
        }

        if mode == "manual":
            logs.log("👉 화면에서 등록 버튼을 눌러 주세요. (최대 10분 대기)")
            done = browser.wait_for(lambda: "nidlogin" not in page.url and (page.url != entered), 600, 2, "새소식 등록")
            result.update({"ok": done, "status": "manual_wait" if done else "waiting", "url": page.url})
            return result

        btn = browser.try_locator(
            page, SELECTORS["publish_button"], "새소식 등록 버튼", page=page,
            note="TODO(미검증) 새소식 등록 버튼",
        )
        btn.click()
        time.sleep(1.5)
        try:
            confirm = page.locator("button:has-text('확인')").first
            if confirm.count() > 0 and confirm.is_visible(timeout=2000):
                confirm.click()
        except Exception:
            pass
        time.sleep(3)
        logs.bump("place")
        logs.log("📣 스마트플레이스 새소식을 올렸습니다(등록 완료 화면 확인 필요).")
        result.update({"ok": True, "status": "posted", "url": page.url})
        return result
