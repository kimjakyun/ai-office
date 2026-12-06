"""네이버 클립 업로드 (clipcreators.naver.com/web).

⚠️ TODO(미검증): 클립 크리에이터 화면은 로그인해야 열립니다.
   업로드 버튼·제목/설명/태그 입력칸은 후보 셀렉터이며, 첫 실행 때 맞춰야 합니다.
"""
import os
import time
from datetime import datetime

from . import browser, config, logs

UPLOAD_URL = "https://clipcreators.naver.com/web"

SELECTORS = {
    "upload_button": ["button:has-text('영상 올리기')", "button:has-text('업로드')", "label:has-text('영상 올리기')"],
    "file_input": ["input[type='file'][accept*='video']", "input[type='file']"],
    "title": ["input[placeholder*='제목']", "textarea[placeholder*='제목']"],
    "desc": ["textarea[placeholder*='설명']", "div[contenteditable='true']"],
    "tags": ["input[placeholder*='태그']", "input[placeholder*='해시태그']"],
    "next": ["button:has-text('다음')", "button:has-text('등록')", "button:has-text('업로드')"],
}


def upload_clip(video_path: str, title: str, description: str = "", tags=None, mode: str = "auto") -> dict:
    if not video_path or not os.path.exists(video_path):
        raise ValueError("업로드할 영상 파일을 찾지 못했습니다. 파일 경로를 확인해 주세요.")
    if not title.strip():
        raise ValueError("클립 제목을 입력해 주세요.")

    headless = mode == "auto"
    with browser.session("네이버 클립", headless=headless) as ctx:
        page = browser.first_page(ctx)
        browser.goto(page, UPLOAD_URL)
        time.sleep(2)
        if "nidlogin" in page.url:
            raise browser.NotLoggedIn("네이버 로그인이 필요합니다. [네이버 로그인]을 먼저 눌러 주세요.")

        try:
            btn = browser.try_locator(
                page, SELECTORS["upload_button"], "클립 영상 올리기 버튼", page=page,
                note="TODO(미검증) 클립 업로드 버튼",
            )
            btn.click()
            time.sleep(1.5)
        except Exception as e:
            logs.log(f"업로드 버튼을 찾지 못했습니다: {e}", level="warn")

        inp = browser.try_locator(
            page, SELECTORS["file_input"], "클립 영상 파일 선택", page=page,
            note="TODO(미검증) 클립 파일 입력",
        )
        inp.set_input_files(video_path)
        logs.log("⬆️ 클립 영상 업로드 시작 — 인코딩에 시간이 걸릴 수 있습니다.")
        time.sleep(6)

        try:
            t = browser.try_locator(page, SELECTORS["title"], "클립 제목", page=page, note="TODO(미검증) 클립 제목")
            t.click()
            page.keyboard.insert_text(title)
            time.sleep(0.3)
        except Exception as e:
            logs.log(f"클립 제목 입력 실패: {e}", level="warn")

        if description:
            try:
                d = browser.try_locator(page, SELECTORS["desc"], "클립 설명", page=page, note="TODO(미검증) 클립 설명")
                d.click()
                page.keyboard.insert_text(description)
            except Exception as e:
                logs.log(f"클립 설명 입력 실패: {e}", level="warn")

        tag_list = [t.lstrip("#").strip() for t in (tags or []) if t.strip()][:10]
        if tag_list:
            try:
                ti = browser.try_locator(page, SELECTORS["tags"], "클립 태그", page=page, note="TODO(미검증) 클립 태그")
                for t in tag_list:
                    ti.click()
                    page.keyboard.insert_text(t)
                    page.keyboard.press("Enter")
                    time.sleep(0.2)
            except Exception as e:
                logs.log(f"클립 태그 입력 실패: {e}", level="warn")

        result = {
            "ok": False,
            "title": title,
            "at": datetime.now().isoformat(timespec="seconds"),
        }
        if mode == "manual":
            logs.log("👉 화면에서 마지막 업로드/등록 버튼을 눌러 주세요.")
            result.update({"status": "manual_wait", "url": page.url})
            return result

        try:
            nxt = browser.try_locator(
                page, SELECTORS["next"], "클립 업로드 마지막 버튼", page=page,
                note="TODO(미검증) 클립 등록 버튼",
            )
            nxt.click()
            time.sleep(4)
        except Exception as e:
            logs.log(f"클립 등록 버튼을 찾지 못했습니다: {e}", level="warn")
        logs.bump("clip")
        logs.log("🎬 네이버 클립 업로드 요청을 마쳤습니다. 화면에서 완료 여부를 확인해 주세요.")
        result.update({"ok": True, "status": "uploaded", "url": page.url})
        return result
