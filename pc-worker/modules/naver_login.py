"""네이버 로그인 창 + 로그인 상태 확인 + 전용 브라우저(직접 로그인).

비밀번호를 저장하지 않습니다.
사장님이 열린 창에서 직접 아이디·비밀번호·2단계를 입력하면,
그 로그인 상태는 이 PC의 브라우저 프로필(%LOCALAPPDATA%\\BanjjakPcWorker\\profile)에 남습니다.
전용 브라우저는 같은 프로필로 틱톡·티스토리·Publer·당근·숨고에 직접 로그인할 때 씁니다.
"""
import time
from datetime import datetime

from . import browser, logs

LOGIN_URL = "https://nid.naver.com/nidlogin.login?mode=form&url=https://www.naver.com/"

# 전용 브라우저에서 한 번에 열어 두는 로그인 탭 (위에서부터 차례로 로그인)
MANUAL_LOGIN_SITES = [
    ("틱톡", "https://www.tiktok.com/login"),
    ("티스토리", "https://www.tistory.com/auth/login"),
    ("Publer", "https://app.publer.com/"),
    ("당근", "https://business.daangn.com/"),
    ("숨고", "https://soomgo.com/login"),
]
MANUAL_LOGIN_URL = MANUAL_LOGIN_SITES[0][1]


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


def open_manual_browser(timeout_min: int = 15) -> dict:
    """틱톡·티스토리·Publer·당근·숨고에 직접 로그인할 수 있는 전용 브라우저를 엽니다.

    다섯 사이트의 로그인 탭을 한 번에 열어 두고, 자동으로 닫지 않고
    사장님이 창을 닫을 때까지(최대 timeout_min 분) 기다립니다.
    로그인 상태는 같은 브라우저 프로필에 저장되어 이후 자동 작업에서 그대로 쓰입니다.
    """
    started = time.time()
    with browser.session("전용 브라우저(직접 로그인)", headless=False, timeout=30) as ctx:
        page = browser.first_page(ctx)
        opened = 0
        for idx, (name, url) in enumerate(MANUAL_LOGIN_SITES):
            try:
                target = page if idx == 0 else ctx.new_page()
                browser.goto(target, url)
                opened += 1
            except Exception as e:
                # 한 사이트가 느리거나 막혀도 나머지 탭과 창은 그대로 둡니다.
                logs.log(f"전용 브라우저 '{name}' 탭을 열지 못했습니다: {e}", level="warn")
        logs.log(f"🌐 전용 브라우저에 로그인 탭 {opened}개를 열었습니다. "
                 "틱톡·티스토리·Publer·당근·숨고 탭에서 로그인 후 창을 닫아 주세요.")
        end = time.time() + timeout_min * 60
        closed_by_user = False
        while time.time() < end:
            try:
                if not ctx.pages:
                    closed_by_user = True
                    break
            except Exception:
                # 사장님이 창을 닫아 브라우저 연결이 끊긴 경우도 '닫힘'으로 봅니다.
                closed_by_user = True
                break
            time.sleep(1.5)
        # 창이 닫히기 전에 프로필 쿠키가 디스크에 기록될 여유를 둡니다.
        time.sleep(1)
        if closed_by_user:
            logs.log("✅ 전용 브라우저를 닫았습니다. 로그인 상태가 저장되었습니다.")
        else:
            logs.log(f"⏱️ {timeout_min}분이 지나 전용 브라우저를 닫았습니다. 로그인 상태는 저장되었습니다.", level="warn")
        return {
            "ok": True,
            "closed_by_user": closed_by_user,
            "tabs_opened": opened,
            "sites": [name for name, _ in MANUAL_LOGIN_SITES],
            "waited_sec": round(time.time() - started),
            "checked_at": datetime.now().isoformat(timespec="seconds"),
        }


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
