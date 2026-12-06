"""틱톡 받은편지함 초안 전송 (@free816623).

영상과 문구를 틱톡 '받은편지함'에 초안으로 보내 두면, 폰에서 이어서 올릴 수 있습니다.
(틱톡 로그인 세션이 살아 있을 때만 자동)

⚠️ TODO(미검증): 틱톡 메시지 화면은 로그인해야 열립니다.
   '받은편지함' 대화 선택·첨부·전송 셀렉터는 후보값이며 첫 실행 때 맞춰야 합니다.
"""
import os
import time
from datetime import datetime

from . import browser, config, logs

SELECTORS = {
    "inbox": ["div[role='list'] div:has-text('나에게 보내기')", "text=받은편지함", "text=Inbox"],
    "attach": ["input[type='file']", "button[aria-label*='첨부']", "button[aria-label*='attach']"],
    "textbox": ["div[contenteditable='true']", "textarea"],
    "send": ["button:has-text('보내기')", "button:has-text('Send')"],
}


def send_draft(video_path: str, caption: str = "") -> dict:
    if not video_path or not os.path.exists(video_path):
        raise ValueError("보낼 영상 파일을 찾지 못했습니다.")
    cfg = config.load_config()
    url = cfg.get("tiktok", {}).get("url", "https://www.tiktok.com/messages?lang=ko-KR")
    with browser.session("틱톡 받은편지함", headless=True) as ctx:
        page = browser.first_page(ctx)
        browser.goto(page, url)
        time.sleep(4)
        body = ""
        try:
            body = page.inner_text("body")[:2000]
        except Exception:
            pass
        if "로그인" in body and "비밀번호" in body:
            raise browser.NotLoggedIn("틱톡 로그인이 필요합니다. 열린 창에서 로그인한 뒤 다시 실행해 주세요.")

        try:
            box = browser.try_locator(page, SELECTORS["textbox"], "틱톡 메시지 입력칸", page=page, note="TODO(미검증) 틱톡 메시지 입력")
            box.click()
            if caption.strip():
                page.keyboard.insert_text(caption)
        except Exception as e:
            logs.log(f"틱톡 메시지 입력칸을 찾지 못했습니다: {e}", level="warn")

        try:
            inp = browser.try_locator(page, SELECTORS["attach"], "틱톡 파일 첨부", page=page, note="TODO(미검증) 틱톡 파일 첨부")
            inp.set_input_files(video_path)
            time.sleep(4)
        except Exception as e:
            logs.log(f"틱톡 파일 첨부 실패: {e}", level="warn")

        try:
            send = browser.try_locator(page, SELECTORS["send"], "틱톡 보내기 버튼", page=page, note="TODO(미검증) 틱톡 보내기")
            send.click()
            time.sleep(2)
        except Exception as e:
            logs.log(f"틱톡 보내기 버튼을 찾지 못했습니다: {e}", level="warn")
            return {"ok": False, "status": "selector_missing", "url": page.url}

        logs.bump("tiktok")
        logs.log("📮 틱톡 받은편지함으로 영상을 보냈습니다. 폰에서 이어서 올려 주세요.")
        return {"ok": True, "status": "sent", "url": page.url, "at": datetime.now().isoformat(timespec="seconds")}
