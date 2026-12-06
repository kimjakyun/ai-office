"""티스토리 '가전백과' 글 발행 (gajeonbaekgwa.tistory.com).

⚠️ TODO(미검증): 티스토리 에디터는 카카오 로그인 뒤에 열립니다.
   제목/본문/태그/발행 셀렉터는 후보값이며 첫 실행 때 화면을 보며 맞춰야 합니다.
"""
import os
import time
from datetime import datetime

from . import browser, config, logs

SELECTORS = {
    "title": ["#post-title-inp", "textarea[placeholder*='제목']", "input[placeholder*='제목']"],
    "body": ["#post-content-inp", ".ProseMirror", "div[contenteditable='true']"],
    "tag_input": ["#tagText", "input[placeholder*='태그']"],
    "publish_open": ["#publish-layer-btn", "button:has-text('완료')", "button:has-text('발행')"],
    "publish_confirm": ["#publish-btn", "button:has-text('공개 발행')", "button:has-text('발행')"],
    "file_input": ["input[type='file'][accept*='image']", "input[type='file']"],
}


def publish_post(title: str, body: str, tags=None, image_paths=None, mode: str = "semi") -> dict:
    if not title.strip() or not body.strip():
        raise ValueError("제목과 본문을 모두 입력해 주세요.")
    blog = config.load_config().get("tistory", {}).get("blog", "gajeonbaekgwa")
    url = f"https://{blog}.tistory.com/manage/newpost/"
    headless = mode == "auto"

    with browser.session("티스토리", headless=headless) as ctx:
        page = browser.first_page(ctx)
        browser.goto(page, url)
        time.sleep(3)
        if "accounts.kakao.com" in page.url or "login" in page.url:
            raise browser.NotLoggedIn(
                "티스토리(카카오) 로그인이 필요합니다. 열린 창에서 로그인한 뒤 다시 실행해 주세요."
            )

        try:
            t = browser.try_locator(page, SELECTORS["title"], "티스토리 제목", page=page, note="TODO(미검증) 티스토리 제목")
            t.click()
            page.keyboard.insert_text(title)
        except Exception as e:
            logs.log(f"티스토리 제목 입력 실패: {e}", level="warn")

        try:
            b = browser.try_locator(page, SELECTORS["body"], "티스토리 본문", page=page, note="TODO(미검증) 티스토리 본문")
            b.click()
            for line in body.splitlines():
                if line.strip():
                    page.keyboard.insert_text(line)
                page.keyboard.press("Enter")
        except Exception as e:
            logs.log(f"티스토리 본문 입력 실패: {e}", level="warn")

        files = [p for p in (image_paths or []) if p and os.path.exists(p)][:10]
        if files:
            try:
                inp = browser.try_locator(page, SELECTORS["file_input"], "티스토리 사진 선택", page=page, note="TODO(미검증) 티스토리 사진")
                inp.set_input_files(files)
                time.sleep(3)
            except Exception as e:
                logs.log(f"티스토리 사진 첨부 실패: {e}", level="warn")

        tag_list = [t.lstrip("#").strip() for t in (tags or []) if t.strip()][:10]
        if tag_list:
            try:
                ti = browser.try_locator(page, SELECTORS["tag_input"], "티스토리 태그", page=page, note="TODO(미검증) 티스토리 태그")
                for t in tag_list:
                    ti.click()
                    page.keyboard.insert_text(t)
                    page.keyboard.press("Enter")
                    time.sleep(0.2)
            except Exception as e:
                logs.log(f"티스토리 태그 입력 실패: {e}", level="warn")

        if mode != "auto":
            logs.log("👉 티스토리 발행 화면까지 준비했습니다. 마지막 '발행'만 눌러 주세요.")
            return {"ok": True, "status": "manual_wait", "url": page.url, "at": datetime.now().isoformat(timespec="seconds")}

        try:
            op = browser.try_locator(page, SELECTORS["publish_open"], "티스토리 발행 열기", page=page, note="TODO(미검증) 티스토리 발행 열기")
            op.click()
            time.sleep(1.5)
            cf = browser.try_locator(page, SELECTORS["publish_confirm"], "티스토리 발행 확인", page=page, note="TODO(미검증) 티스토리 발행 확인")
            cf.click()
            time.sleep(4)
        except Exception as e:
            logs.log(f"티스토리 발행 버튼을 찾지 못했습니다: {e}", level="warn")
            return {"ok": False, "status": "selector_missing", "url": page.url}

        logs.bump("tistory")
        logs.log("📗 티스토리 글 발행을 마쳤습니다. 화면 주소를 확인해 주세요.")
        return {"ok": True, "status": "published", "url": page.url, "at": datetime.now().isoformat(timespec="seconds")}
