"""브라우저 자동화 공통 도구 (Playwright, 영구 프로필).

설계 원칙
1) 프로필은 한 번에 한 프로그램만 열 수 있습니다. 그래서 전역 잠금을 둡니다.
   (로그인 창이 열려 있으면 다른 작업은 '로그인 창을 닫아 주세요'로 안내합니다.)
2) 네이버·당근·픽블러·틱톡 화면의 실제 DOM 셀렉터는 로그인 없이 확인할 수 없습니다.
   그래서 셀렉터는 '후보 목록'으로 두고, 맞는 것이 없으면 화면을 캡처해 남깁니다.
   → 사장님은 캡처만 보내 주시면 다음 판에서 정확히 맞출 수 있습니다.
3) 셀렉터 때문에 실패해도 '되는 것처럼' 넘어가지 않습니다. 실패는 실패로 기록합니다.
"""
import os
import threading
import time
from contextlib import contextmanager
from datetime import datetime

from . import logs, paths

_LOCK = threading.Lock()
_OWNER = {"who": None}

SCREENSHOT_DIR = paths.SCREENSHOT_DIR

# 이번 실행에서 '추측 셀렉터'로 넘어간 기록 (대시보드에 표시)
TODO_HITS: list[dict] = []


class BrowserBusy(RuntimeError):
    pass


class SelectorMissing(RuntimeError):
    pass


class NotLoggedIn(RuntimeError):
    pass


def _playwright():
    try:
        from playwright.sync_api import sync_playwright
    except Exception as e:  # pragma: no cover
        raise RuntimeError(
            "Playwright가 설치되지 않았습니다. [설치하기.bat]를 먼저 실행해 주세요. "
            f"(원인: {e})"
        )
    return sync_playwright


@contextmanager
def session(owner: str, headless: bool = False, timeout: int = 180):
    """영구 프로필로 브라우저를 엽니다. 같은 프로필을 두 번 열 수 없습니다."""
    got = _LOCK.acquire(timeout=timeout)
    if not got:
        raise BrowserBusy(
            f"브라우저가 '{_OWNER['who'] or '다른 작업'}'에서 사용 중입니다. "
            "그 창을 닫은 뒤 다시 눌러 주세요."
        )
    _OWNER["who"] = owner
    logs.log(f"🌐 브라우저 프로필 열기 ({owner})")
    pw = None
    ctx = None
    try:
        sync_playwright = _playwright()
        pw = sync_playwright().start()
        try:
            ctx = pw.chromium.launch_persistent_context(
                paths.PROFILE_DIR,
                headless=headless,
                viewport={"width": 1280, "height": 900},
                locale="ko-KR",
                timezone_id="Asia/Seoul",
                args=["--disable-blink-features=AutomationControlled"],
            )
        except Exception as e:
            msg = str(e)
            if "Executable doesn't exist" in msg or "playwright install" in msg:
                raise RuntimeError(
                    "브라우저 엔진이 설치되지 않았습니다. [설치하기.bat]을 한 번 실행해 주세요."
                ) from None
            if "ProcessSingleton" in msg or "user data directory" in msg or "lock" in msg.lower():
                raise BrowserBusy(
                    "이미 열려 있는 브라우저 창이 있습니다. 그 창을 닫고 다시 시도해 주세요."
                ) from None
            raise RuntimeError(f"브라우저를 열지 못했습니다: {msg[:180]}") from None
        ctx.set_default_timeout(15000)
        yield ctx
    finally:
        try:
            if ctx is not None:
                ctx.close()
        except Exception:
            pass
        try:
            if pw is not None:
                pw.stop()
        except Exception:
            pass
        _OWNER["who"] = None
        _LOCK.release()


def first_page(ctx):
    return ctx.pages[0] if ctx.pages else ctx.new_page()


def goto(page, url: str, wait: str = "domcontentloaded", timeout: int = 30000):
    page.goto(url, wait_until=wait, timeout=timeout)
    return page


def shot(page, name: str) -> str:
    """문제가 생긴 화면을 남깁니다. 파일 경로를 돌려줍니다."""
    os.makedirs(SCREENSHOT_DIR, exist_ok=True)
    fname = f"{datetime.now():%Y%m%d_%H%M%S}_{name}.png"
    path = os.path.join(SCREENSHOT_DIR, fname)
    try:
        page.screenshot(path=path, full_page=False)
        logs.log(f"📸 화면 캡처 저장: {path}", level="warn")
        return path
    except Exception as e:
        logs.log(f"화면 캡처 실패: {e}", level="warn")
        return ""


def try_locator(scope, candidates, what: str, page=None, timeout: int = 4000, note: str = ""):
    """후보 셀렉터를 차례로 시도해 처음 '보이는' 것을 돌려줍니다.

    모두 실패하면 캡처를 남기고 SelectorMissing 을 냅니다.
    note 는 README '첫 실행 시 맞춰야 하는 항목'에 그대로 들어갑니다.
    """
    last_err = None
    for cand in candidates:
        try:
            loc = scope.locator(cand).first
            if loc.count() > 0 and loc.is_visible(timeout=timeout):
                if "TODO" in note:
                    TODO_HITS.append({"what": what, "selector": cand, "at": datetime.now().strftime("%H:%M:%S")})
                return loc
        except Exception as e:
            last_err = e
            continue
    if page is not None:
        shot(page, what.replace(" ", "_"))
    raise SelectorMissing(
        f"'{what}' 입력칸을 찾지 못했습니다. 네이버/사이트 화면이 바뀐 것일 수 있습니다. "
        f"화면 캡처가 logs/screenshots 에 저장되었으니 그 파일을 보내 주시면 다음 판에서 맞춰 드립니다."
        + (f" (마지막 오류: {last_err})" if last_err else "")
    )


def looks_logged_out(text: str) -> bool:
    """페이지 글자만으로 로그아웃 화면인지 대략 판단합니다."""
    t = (text or "")[:20000]
    marks = ["로그인", "아이디", "비밀번호"]
    return sum(1 for m in marks if m in t) >= 2 and "로그아웃" not in t


def naver_cookies_logged_in(ctx) -> bool:
    try:
        for c in ctx.cookies("https://www.naver.com"):
            if c.get("name") in ("NID_AUT", "NID_SES"):
                return True
    except Exception:
        pass
    return False


def wait_for(predicate, timeout_s: int = 60, interval: float = 1.0, what: str = "작업"):
    """사람이 화면에서 마무리하는 동안 기다립니다."""
    end = time.time() + timeout_s
    while time.time() < end:
        try:
            if predicate():
                return True
        except Exception:
            pass
        time.sleep(interval)
    logs.log(f"⏱️ {what} 대기 시간({timeout_s}초)이 끝났습니다.", level="warn")
    return False


def dump_controls(page, scope=None, limit: int = 30) -> list[str]:
    """화면에서 누를 수 있는 요소의 글자를 로그로 남깁니다(셀렉터를 맞출 때 근거).

    실패했을 때 '무엇이 있는 화면인지'를 남겨 두면 다음 판에서 한 번에 맞출 수 있습니다.
    """
    out: list[str] = []
    try:
        els = (scope or page).locator("button, a, input, textarea, [role='button'], [contenteditable='true']")
        n = min(els.count(), 80)
        for i in range(n):
            el = els.nth(i)
            try:
                if not el.is_visible():
                    continue
                tag = el.evaluate("e => e.tagName.toLowerCase()")
                txt = (el.inner_text() or "").strip().replace("\n", " ")[:40]
                aria = (el.get_attribute("aria-label") or "")[:30]
                ph = (el.get_attribute("placeholder") or "")[:30]
                typ = (el.get_attribute("type") or "")[:12]
                cls = (el.get_attribute("class") or "")[:40]
                out.append(f"{tag} text='{txt}' aria='{aria}' ph='{ph}' type='{typ}' class='{cls}'")
            except Exception:
                continue
    except Exception as e:
        out.append(f"(요소 읽기 실패: {e})")
    for line in out[:limit]:
        logs.log("🔎 화면 요소: " + line, level="warn")
    return out


def count_selector(scope, candidates) -> int:
    for cand in candidates:
        try:
            n = scope.locator(cand).count()
            if n:
                return n
        except Exception:
            continue
    return 0
