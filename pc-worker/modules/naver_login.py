"""네이버 로그인 창 + 로그인 상태 확인.

비밀번호를 저장하지 않습니다.
사장님이 열린 창에서 직접 아이디·비밀번호·2단계를 입력하면,
그 로그인 상태는 이 PC의 브라우저 프로필(%LOCALAPPDATA%\\BanjjakPcWorker\\profile)에 남습니다.
"""
import time
from datetime import datetime

from . import browser, logs

LOGIN_URL = "https://nid.naver.com/nidlogin.login?mode=form&url=https://www.naver.com/"


def open_login_window(timeout_min: int = 15) -> dict:
    """로그인 창을 띄우고, 로그인이 확인되거나 창을 닫을 때까지 기다립니다."""
    with browser.session("네이버 로그인", headless=False, timeout=30) as ctx:
        page = browser.first_page(ctx)
        browser.goto(page, LOGIN_URL)
        logs.log("🔐 네이버 로그인 창을 열었습니다. 노트북 화면에서 직접 로그인해 주세요. (비밀번호는 저장하지 않습니다)")
        ok = False
        end = time.time() + timeout_min * 60
        while time.time() < end:
            if browser.naver_cookies_logged_in(ctx):
                ok = True
                break
            if not ctx.pages:
                logs.log("로그인 창이 닫혔습니다.", level="warn")
                break
            time.sleep(2)
        if ok:
            # 쿠키가 브라우저 프로필에 확실히 기록되도록 잠깐 더 둡니다.
            time.sleep(2)
            logs.log("✅ 네이버 로그인 확인됨. 이제 새소식·클립·애드포스트를 쓸 수 있습니다.")
            return {"ok": True, "checked_at": datetime.now().isoformat(timespec="seconds")}
        return {"ok": False, "reason": "로그인이 확인되지 않았습니다. 다시 시도해 주세요."}


def check_login(headless: bool = True) -> dict:
    """프로필에 저장된 네이버 로그인이 아직 살아 있는지 확인합니다."""
    try:
        with browser.session("네이버 로그인 확인", headless=headless, timeout=10) as ctx:
            page = browser.first_page(ctx)
            try:
                browser.goto(page, "https://www.naver.com/")
            except Exception as e:
                logs.log(f"네이버 접속 확인 실패: {e}", level="warn")
            cookie_ok = browser.naver_cookies_logged_in(ctx)
            page_ok = False
            try:
                body = page.inner_text("body")[:3000]
                page_ok = ("로그아웃" in body) or ("MY" in body)
            except Exception:
                pass
            logged_in = bool(cookie_ok)
            logs.log(
                ("✅ 네이버 로그인 유지 중" if logged_in else "⚠️ 네이버 로그인이 만료되었습니다. [네이버 로그인]을 다시 눌러 주세요.")
            )
            return {
                "logged_in": logged_in,
                "cookie": cookie_ok,
                "page_hint": page_ok,
                "checked_at": datetime.now().isoformat(timespec="seconds"),
            }
    except browser.BrowserBusy as e:
        return {"logged_in": None, "error": str(e), "checked_at": datetime.now().isoformat(timespec="seconds")}
    except Exception as e:
        msg = str(e)
        if "Executable doesn't exist" in msg or "playwright install" in msg:
            msg = "브라우저 엔진이 없습니다. [설치하기.bat]를 먼저 실행해 주세요."
        elif len(msg) > 220:
            msg = msg[:220] + "…"
        return {"logged_in": None, "error": msg, "checked_at": datetime.now().isoformat(timespec="seconds")}
