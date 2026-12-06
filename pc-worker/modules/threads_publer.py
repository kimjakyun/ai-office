"""인스타그램 릴스·스레드 게시 준비 (Publer).

Publer는 공식 API를 제공하지 않아 브라우저 자동화로 접근합니다.
그래서 이 항목은 항상 '반자동'입니다 — 본문·미디어까지 넣고, 마지막 '게시/예약'은 사장님이 누릅니다.

⚠️ TODO(미검증): Publer 로그인 화면·작성기 셀렉터는 로그인 없이 확인할 수 없습니다.
"""
import os
import time
from datetime import datetime

from . import browser, config, logs

SELECTORS = {
    "new_post": ["button:has-text('새 게시물')", "button:has-text('Create')", "a:has-text('새 게시물')"],
    "text_area": ["div[contenteditable='true']", "textarea"],
    "file_input": ["input[type='file']", "input[accept*='image']"],
    "account_pick": ["text=인스타그램", "text=Instagram"],
    "schedule": ["button:has-text('예약')", "button:has-text('게시')", "button:has-text('Schedule')"],
}


def prepare_post(text: str, media_paths=None, targets=None, when: str = "") -> dict:
    if not text.strip():
        raise ValueError("게시할 문구를 입력해 주세요.")
    url = config.load_config().get("publer", {}).get("url", "https://app.publer.com/")
    with browser.session("Publer 인스타·스레드", headless=False) as ctx:
        page = browser.first_page(ctx)
        browser.goto(page, url)
        time.sleep(3)
        body = ""
        try:
            body = page.inner_text("body")[:2000]
        except Exception:
            pass
        if "로그인" in body and "비밀번호" in body:
            raise browser.NotLoggedIn("Publer 로그인이 필요합니다. 열린 창에서 로그인한 뒤 다시 실행해 주세요.")

        try:
            btn = browser.try_locator(page, SELECTORS["new_post"], "픽블러 새 게시물 버튼", page=page, note="TODO(미검증) 픽블러 새 게시물")
            btn.click()
            time.sleep(2)
        except Exception as e:
            logs.log(f"새 게시물 버튼을 찾지 못했습니다: {e}", level="warn")

        try:
            area = browser.try_locator(page, SELECTORS["text_area"], "픽블러 글 입력칸", page=page, note="TODO(미검증) 픽블러 글 입력")
            area.click()
            page.keyboard.insert_text(text)
        except Exception as e:
            logs.log(f"게시 문구 입력 실패: {e}", level="warn")

        files = [p for p in (media_paths or []) if p and os.path.exists(p)][:10]
        if files:
            try:
                inp = browser.try_locator(page, SELECTORS["file_input"], "픽블러 미디어 선택", page=page, note="TODO(미검증) 픽블러 미디어")
                inp.set_input_files(files)
                time.sleep(3)
            except Exception as e:
                logs.log(f"미디어 첨부 실패: {e}", level="warn")

        logs.log("👉 Publer 화면에 문구·미디어를 넣었습니다. 게시(또는 예약) 버튼만 눌러 주세요. 창을 닫지 마세요.")
        return {
            "ok": True,
            "status": "manual_wait",
            "url": page.url,
            "targets": targets or ["인스타그램", "스레드"],
            "at": datetime.now().isoformat(timespec="seconds"),
        }
