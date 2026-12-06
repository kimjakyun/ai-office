"""인스타그램 릴스·스레드 게시 준비 (Publer).

Publer는 공식 API를 제공하지 않아 브라우저 자동화로 접근합니다.
그래서 이 항목은 항상 '반자동'입니다 — 본문·미디어까지 넣고, 마지막 '게시/예약'은 사장님이 누릅니다.

스레드 문구 규칙(사장님 확정 2026-12-06): 본문에 외부 링크를 넣지 않고, 링크는 첫 댓글·프로필로 돌립니다.
그래서 붙여 넣기 전에 본문에서 http 주소를 빼고 '댓글에 넣을 링크'로 따로 알려 드립니다.

⚠️ TODO(미검증): Publer 로그인 화면·작성기 셀렉터는 로그인 없이 확인할 수 없습니다.
"""
import os
import re
import time
from datetime import datetime

from . import browser, config, logs

URL_RE = re.compile(r"https?://\S+")


def split_links(text: str) -> tuple[str, list[str]]:
    """본문에서 외부 링크를 빼고 (본문, 링크목록)으로 나눕니다."""
    links = URL_RE.findall(text or "")
    body = URL_RE.sub("", text or "")
    body = re.sub(r"[ \t]{2,}", " ", body)
    body = re.sub(r"\n{3,}", "\n\n", body).strip()
    return body, links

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
    body_text, links = split_links(text)
    if not body_text.strip():
        raise ValueError("본문이 비었습니다(링크만 있는 글). 본문을 한두 문장 써 주세요.")
    if links:
        logs.log("🧵 본문에 있던 링크 " + str(len(links)) + "개를 뺐습니다 — 첫 댓글에 넣어 주세요: " + " ".join(links[:3]))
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
            page.keyboard.insert_text(body_text)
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
        if links:
            logs.log("👉 링크는 본문에 넣지 않았습니다. 게시 후 첫 댓글에 그대로 붙여 넣으세요.")
        return {
            "ok": True,
            "status": "manual_wait",
            "url": page.url,
            "targets": targets or ["인스타그램", "스레드"],
            "body": body_text,
            "links": links,
            "link_comment": (links[0] if links else ""),
            "at": datetime.now().isoformat(timespec="seconds"),
        }
