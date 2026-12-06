"""네이버 애드포스트 읽기 (쓰기 없음).

로그인 세션으로 adpost.naver.com 의 화면 글자를 읽어 금액·검수 상태만 요약합니다.
⚠️ TODO(미검증): 애드포스트 화면 구조(숫자 위치·클래스)는 로그인해야 보입니다.
   그래서 '화면 글자에서 숫자·상태를 뽑는' 방식으로 만들었고, 정확한 항목명은 첫 실행 때 맞춥니다.
   네이버가 보안 확인(퀴즈)을 요구하면 사장님이 폰에서 확인해야 합니다.
"""
import re
from datetime import datetime

from . import browser, config, logs

SELECTORS = {
    "money_area": ["#money_area", ".money_area", ".today_money", "main", "body"],
}

MONEY_RE = re.compile(r"([0-9][0-9,]{2,})\s*원")


def read_adpost(headless: bool = True) -> dict:
    cfg = config.load_config()
    url = cfg.get("naver", {}).get("adpost_url", "https://adpost.naver.com/")
    with browser.session("애드포스트 읽기", headless=headless) as ctx:
        page = browser.first_page(ctx)
        browser.goto(page, url)
        page.wait_for_timeout(3000)
        if "nidlogin" in page.url:
            raise browser.NotLoggedIn("네이버 로그인이 필요합니다. [네이버 로그인]을 먼저 눌러 주세요.")

        text = ""
        try:
            text = page.inner_text("body")
        except Exception as e:
            logs.log(f"애드포스트 화면 글자를 읽지 못했습니다: {e}", level="warn")

        block = ""
        security = any(k in text for k in ("보안", "퀴즈", "인증")) and ("애드포스트" not in text[:200])
        status_line = ""
        for line in text.splitlines():
            if "검수" in line:
                status_line = line.strip()
                break

        amounts = []
        for m in MONEY_RE.finditer(text):
            amounts.append(m.group(0).replace(" ", ""))
        amounts = amounts[:8]

        summary = {
            "ok": True,
            "checked_at": datetime.now().isoformat(timespec="seconds"),
            "url": page.url,
            "검수상태": status_line or "화면에서 확인하지 못했습니다",
            "금액후보": amounts,
            "security_block": bool(security),
            "raw_excerpt": text[:1200],
        }
        if security:
            logs.log("⚠️ 네이버 보안 확인(퀴즈/인증)이 필요해 보입니다. 폰에서 애드포스트를 열어 확인해 주세요.", level="warn")
        logs.log(
            "💰 애드포스트 읽기 완료"
            + (f" · {status_line}" if status_line else "")
            + (f" · 금액 후보 {', '.join(amounts)}" if amounts else " · 금액 표시를 찾지 못함")
        )
        return summary
