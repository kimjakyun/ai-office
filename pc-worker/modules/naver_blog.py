import os
import time
from playwright.sync_api import sync_playwright

BASE_DIR = os.path.dirname(os.path.dirname(__file__))
PROFILE_DIR = os.path.join(BASE_DIR, "browser_profile")


def open_naver_login_window():
    os.makedirs(PROFILE_DIR, exist_ok=True)
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            PROFILE_DIR,
            headless=False,
            viewport={"width": 1280, "height": 860},
        )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto("https://nid.naver.com/nidlogin.login", wait_until="domcontentloaded")
        # 사용자가 로그인을 마치고 창을 닫을 때까지 최대 5분 대기
        for _ in range(300):
            if not ctx.pages:
                break
            time.sleep(1)
        try:
            ctx.close()
        except Exception:
            pass


def post_naver_blog(title: str, body: str, tags: list[str], publish: bool = False, log_fn=None) -> dict:
    def log(msg):
        if log_fn:
            log_fn(msg)

    os.makedirs(PROFILE_DIR, exist_ok=True)
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            PROFILE_DIR,
            headless=False,
            viewport={"width": 1280, "height": 900},
        )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        log("네이버 블로그 글쓰기 페이지 열기...")
        page.goto("https://blog.naver.com/GoBlogWrite.naver", wait_until="domcontentloaded", timeout=30000)
        time.sleep(3)

        if "nidlogin" in page.url:
            ctx.close()
            raise RuntimeError("네이버 로그인이 필요합니다. 먼저 [네이버 로그인 연결] 버튼을 눌러 로그인해 주세요.")

        # 스마트에디터 ONE iframe 진입 시도
        frame = page
        for f in page.frames:
            if "PostWriteForm" in f.url or "blog.naver.com" in f.url:
                if f != page.main_frame:
                    frame = f
                    break

        time.sleep(2)
        # 임시저장 복구 팝업 등이 있으면 닫기
        try:
            cancel_btn = frame.locator("button:has-text('취소')").first
            if cancel_btn.is_visible(timeout=2000):
                cancel_btn.click()
                time.sleep(1)
        except Exception:
            pass

        log("제목 입력 중...")
        title_area = frame.locator(".se-title-text, [placeholder*='제목']").first
        title_area.click()
        time.sleep(0.5)
        page.keyboard.type(title, delay=20)
        time.sleep(0.5)

        log("본문 입력 중...")
        body_area = frame.locator(".se-component-content, .se-text-paragraph").last
        body_area.click()
        time.sleep(0.5)
        for line in body.split("\n"):
            page.keyboard.type(line, delay=8)
            page.keyboard.press("Enter")
        time.sleep(1)

        if publish:
            log("발행 버튼 클릭...")
            pub_btn = frame.locator("button:has-text('발행')").first
            pub_btn.click()
            time.sleep(2)
            # 태그 입력
            try:
                tag_input = frame.locator("input[placeholder*='태그']").first
                if tag_input.is_visible(timeout=2000):
                    for t in tags[:10]:
                        clean_t = t.lstrip("#").strip()
                        if clean_t:
                            tag_input.fill(clean_t)
                            page.keyboard.press("Enter")
                            time.sleep(0.2)
            except Exception:
                pass
            confirm_btn = frame.locator("button:has-text('발행')").last
            confirm_btn.click()
            time.sleep(3)
            result_url = page.url
            ctx.close()
            return {"status": "published", "url": result_url}
        else:
            log("임시저장(저장) 버튼 클릭...")
            save_btn = frame.locator("button:has-text('저장')").first
            save_btn.click()
            time.sleep(2)
            result_url = page.url
            ctx.close()
            return {"status": "draft_saved", "url": result_url}
