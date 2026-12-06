"""당근 비즈프로필 소식 1건.

비즈프로필 ID 3054118 (반짝반짝홈케어 · 주 2~3회 소식 · 08:00~20:00)

⚠️ TODO(미검증): 당근 비즈프로필 관리 화면은 로그인해야 열립니다.
   소식 작성 화면 주소와 셀렉터는 후보값이며 첫 실행 때 맞춰야 합니다.
   로그인 세션이 만료되면 '반자동'으로 떨어집니다(화면을 띄우고 마지막 등록만 사장님).
"""
import os
import time
from datetime import datetime

from . import browser, config, logs

CANDIDATE_URLS = [
    "https://business.daangn.com/",
    "https://www.daangn.com/business",
]

SELECTORS = {
    "news_menu": ["a:has-text('소식')", "button:has-text('소식')", "a:has-text('동네생활')"],
    "write_button": ["button:has-text('글쓰기')", "a:has-text('소식 쓰기')", "button:has-text('새 소식')"],
    "title": ["input[placeholder*='제목']", "textarea[placeholder*='제목']"],
    "body": ["textarea[placeholder*='내용']", "div[contenteditable='true']"],
    "file_input": ["input[type='file'][accept*='image']", "input[type='file']"],
    "publish_button": ["button:has-text('등록')", "button:has-text('게시')", "button:has-text('올리기')"],
    "login_mark": ["button:has-text('로그인')", "a:has-text('로그인')"],
}


def _session_alive(page) -> bool:
    try:
        body = page.inner_text("body")[:3000]
        if "로그인" in body and "비밀번호" in body:
            return False
        return True
    except Exception:
        return True


def post_news(title: str, body: str, image_paths=None, mode: str = "auto") -> dict:
    if not title.strip() or not body.strip():
        raise ValueError("당근 소식 제목과 내용을 모두 입력해 주세요.")

    with browser.session("당근 비즈프로필", headless=(mode == "auto")) as ctx:
        page = browser.first_page(ctx)
        entered = None
        for url in CANDIDATE_URLS:
            try:
                browser.goto(page, url)
                time.sleep(2)
                entered = page.url
                break
            except Exception as e:
                logs.log(f"당근 접속 실패({url}): {e}", level="warn")
        if not entered:
            raise RuntimeError("당근 비즈프로필 화면에 접속하지 못했습니다.")

        if not _session_alive(page):
            if mode == "auto":
                logs.log("⚠️ 당근 로그인 세션이 만료되었습니다. 반자동으로 전환합니다.", level="warn")
            mode = "manual"

        try:
            menu = browser.try_locator(
                page, SELECTORS["news_menu"], "당근 소식 메뉴", page=page,
                note="TODO(미검증) 당근 소식 메뉴",
            )
            menu.click()
            time.sleep(1.5)
        except Exception as e:
            logs.log(f"당근 소식 메뉴를 찾지 못했습니다: {e}", level="warn")

        write = browser.try_locator(
            page, SELECTORS["write_button"], "당근 소식 쓰기 버튼", page=page,
            note="TODO(미검증) 당근 소식 쓰기 버튼",
        )
        write.click()
        time.sleep(2)

        t = browser.try_locator(page, SELECTORS["title"], "당근 소식 제목", page=page, note="TODO(미검증) 당근 제목")
        t.click()
        page.keyboard.insert_text(title)

        b = browser.try_locator(page, SELECTORS["body"], "당근 소식 내용", page=page, note="TODO(미검증) 당근 본문")
        b.click()
        for line in body.splitlines():
            if line.strip():
                page.keyboard.insert_text(line)
            page.keyboard.press("Enter")

        files = [p for p in (image_paths or []) if p and os.path.exists(p)][:4]
        if files:
            try:
                inp = browser.try_locator(page, SELECTORS["file_input"], "당근 사진 선택", page=page, note="TODO(미검증) 당근 사진")
                inp.set_input_files(files)
                time.sleep(2)
            except Exception as e:
                logs.log(f"당근 사진 첨부 실패: {e}", level="warn")

        if mode != "auto":
            logs.log("👉 당근 소식 화면을 열어 두었습니다. 마지막 '등록'만 눌러 주세요.")
            return {"ok": True, "status": "manual_wait", "url": page.url}

        try:
            btn = browser.try_locator(
                page, SELECTORS["publish_button"], "당근 등록 버튼", page=page,
                note="TODO(미검증) 당근 등록 버튼",
            )
            btn.click()
            time.sleep(3)
        except Exception as e:
            logs.log(f"당근 등록 버튼을 찾지 못했습니다: {e}", level="warn")
            return {"ok": False, "status": "selector_missing", "url": page.url, "at": datetime.now().isoformat(timespec="seconds")}

        logs.bump("daangn")
        logs.log("🥕 당근 비즈프로필 소식을 올렸습니다.")
        return {"ok": True, "status": "posted", "url": page.url, "at": datetime.now().isoformat(timespec="seconds")}
