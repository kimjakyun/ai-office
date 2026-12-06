"""무료 체험단 신청 폼 채우기 (반자동, 제출은 사장님 확인).

프로그램은 신청 폼을 열어 이름·연락처·주소·블로그 주소까지 채워 둡니다.
'제출'은 사장님이 직접 누릅니다 — 개인정보 제공·약관 동의가 걸린 일이라서입니다.

⚠️ TODO(미검증): 체험단 사이트(tqueens 등)는 로그인해야 신청 폼이 열립니다.
   필드 이름은 후보값이고, 첫 실행 때 화면을 보며 맞춰야 합니다.
"""
import time
from datetime import datetime

from . import browser, config, logs

SELECTORS = {
    "name": ["input[name*='name']", "input[placeholder*='이름']"],
    "phone": ["input[name*='phone']", "input[placeholder*='연락처']", "input[placeholder*='휴대폰']"],
    "address": ["input[name*='addr']", "input[placeholder*='주소']"],
    "blog": ["input[name*='blog']", "input[placeholder*='블로그']", "input[placeholder*='URL']"],
    "agree": ["input[type='checkbox']"],
    "submit": ["button:has-text('신청하기')", "button:has-text('제출')"],
}


def fill_application(list_url: str = "", profile: dict | None = None) -> dict:
    """profile: {"name","phone","address","blog"} — 없으면 설정의 상호·연락처 사용."""
    cfg = config.load_config()
    brand = cfg.get("brand", {})
    data = profile or {
        "name": brand.get("name", "반짝반짝홈케어"),
        "phone": brand.get("phone", "010-3430-6000"),
        "address": "대전 유성구 덕명서로2번길 7-8 401호",
        "blog": "https://blog.naver.com/free4253",
    }
    start = list_url or cfg.get("benefit", {}).get("site", "https://www.tqueens.com/")

    with browser.session("체험단 신청", headless=False) as ctx:
        page = browser.first_page(ctx)
        browser.goto(page, start)
        time.sleep(3)

        filled = []
        for key, sel in (("name", SELECTORS["name"]), ("phone", SELECTORS["phone"]),
                         ("address", SELECTORS["address"]), ("blog", SELECTORS["blog"])):
            try:
                loc = browser.try_locator(page, sel, f"체험단 {key}", page=page, timeout=2500, note=f"TODO(미검증) 체험단 {key} 필드")
                loc.click()
                page.keyboard.insert_text(data.get(key, ""))
                filled.append(key)
            except Exception:
                continue

        try:
            boxes = page.locator("input[type='checkbox']")
            n = min(boxes.count(), 4)
            for i in range(n):
                try:
                    boxes.nth(i).check(timeout=1000)
                except Exception:
                    pass
        except Exception:
            pass

        browser.shot(page, "체험단_신청폼")
        logs.log("👉 체험단 신청 폼을 열고 채워 두었습니다. 내용을 확인하신 뒤 '신청하기'는 직접 눌러 주세요.")
        return {
            "ok": True,
            "status": "manual_wait",
            "filled": filled,
            "url": page.url,
            "at": datetime.now().isoformat(timespec="seconds"),
            "note": "제출은 사장님 확인 후 (개인정보·약관 동의)",
        }
