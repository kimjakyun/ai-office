"""네이버 블로그 글쓰기 (스마트에디터 ONE).

⚠️ 스마트에디터 ONE의 실제 DOM 셀렉터는 로그인 없이 확인할 수 없습니다.
   아래 SELECTORS 는 '후보 목록'이고, 맞는 것이 없으면 화면을 캡처해 실패로 기록합니다.
   TODO(미검증): 제목/본문/태그/사진/발행 셀렉터 — 첫 실행 때 화면을 보며 맞춰야 합니다.
"""
import os
import time
from datetime import datetime

from . import browser, config, logs

WRITE_URL = "https://blog.naver.com/GoBlogWrite.naver"

SELECTORS = {
    "title": ["div.se-title-text", "div[data-placeholder*='제목']", ".se-title-text [contenteditable='true']"],
    "body": [".se-component-content .se-text-paragraph", "div.se-text-paragraph", ".se-content [contenteditable='true']"],
    "photo_button": ["button.se-image-button", "button[data-name='image']", "button:has-text('사진')"],
    "file_input": ["input[type='file'][accept*='image']", "input[type='file']"],
    "tag_input": ["input[placeholder*='태그']", "input.se-tag-input"],
    "draft_button": ["button:has-text('임시저장')", "a:has-text('임시저장')"],
    "publish_button": ["button:has-text('발행')", "a:has-text('발행')"],
    "confirm_publish": ["button:has-text('발행'):visible", ".se-popup button:has-text('발행')"],
    "popup_cancel": ["button:has-text('취소')", ".se-popup-close"],
}


def _editor(page):
    """스마트에디터가 들어 있는 프레임을 찾습니다."""
    for _ in range(10):
        for f in page.frames:
            try:
                if f.locator("div.se-title-text, div[data-placeholder*='제목']").count() > 0:
                    return f
            except Exception:
                continue
        time.sleep(1)
    return page.main_frame


def _fill_title(frame, page, title: str):
    loc = browser.try_locator(
        frame,
        SELECTORS["title"],
        "블로그 제목",
        page=page,
        note="TODO(미검증) 블로그 제목 셀렉터",
    )
    loc.click()
    time.sleep(0.3)
    page.keyboard.press("Control+A")
    page.keyboard.insert_text(title)
    time.sleep(0.4)


def _fill_body(frame, page, body: str):
    loc = browser.try_locator(
        frame,
        SELECTORS["body"],
        "블로그 본문",
        page=page,
        timeout=6000,
        note="TODO(미검증) 블로그 본문 셀렉터",
    )
    loc.click()
    time.sleep(0.3)
    lines = [ln.rstrip() for ln in body.replace("\r\n", "\n").split("\n")]
    for i, line in enumerate(lines):
        if line.strip():
            page.keyboard.insert_text(line)
        if i < len(lines) - 1:
            page.keyboard.press("Enter")
        time.sleep(0.03)
    time.sleep(0.5)


def _attach_images(frame, page, image_paths):
    files = [p for p in (image_paths or []) if p and os.path.exists(p)]
    if not files:
        return 0
    try:
        btn = browser.try_locator(
            frame,
            SELECTORS["photo_button"],
            "블로그 사진 버튼",
            page=page,
            note="TODO(미검증) 블로그 사진 버튼 셀렉터",
        )
        btn.click()
        time.sleep(1.2)
    except Exception as e:
        logs.log(f"사진 버튼을 찾지 못했습니다: {e}", level="warn")
    try:
        inp = browser.try_locator(
            frame,
            SELECTORS["file_input"],
            "블로그 사진 파일 선택",
            page=page,
            note="TODO(미검증) 블로그 사진 파일 입력 셀렉터",
        )
        inp.set_input_files(files)
        time.sleep(2.5)
        logs.log(f"🖼️ 사진 {len(files)}장 업로드 시도 완료")
        return len(files)
    except Exception as e:
        logs.log(f"사진 업로드 실패: {e}", level="warn")
        return 0


def _add_tags(frame, page, tags):
    tags = [t.lstrip("#").strip() for t in (tags or []) if t and t.strip()][:10]
    if not tags:
        return []
    try:
        inp = browser.try_locator(
            frame,
            SELECTORS["tag_input"],
            "블로그 태그 입력칸",
            page=page,
            timeout=3000,
            note="TODO(미검증) 블로그 태그 셀렉터",
        )
        for t in tags:
            inp.click()
            page.keyboard.insert_text(t)
            page.keyboard.press("Enter")
            time.sleep(0.2)
        logs.log(f"🏷️ 태그 {len(tags)}개 입력: " + ", ".join("#" + t for t in tags))
        return tags
    except Exception as e:
        logs.log(f"태그 입력은 건너뜁니다(셀렉터 미확인): {e}", level="warn")
        return []


def _daily_cap_ok() -> bool:
    cfg = config.load_config()
    cap = int(cfg.get("limits", {}).get("blog_per_day", 1))
    used = logs.count_today("blog")
    if used >= cap:
        logs.log(f"오늘 블로그 작업 {used}건 / 상한 {cap}건 — 더 하지 않습니다.", level="warn")
        return False
    return True


def write_post(title: str, body: str, tags=None, image_paths=None, mode: str = "draft") -> dict:
    """mode: draft(임시저장) | publish_manual(발행 버튼만 사장님) | publish(바로 발행)"""
    if not title.strip() or not body.strip():
        raise ValueError("제목과 본문을 모두 입력해 주세요.")
    if not _daily_cap_ok():
        return {"ok": False, "status": "cap_reached", "message": "오늘 블로그 상한에 도달했습니다."}

    headless = mode == "publish"
    with browser.session("네이버 블로그", headless=headless) as ctx:
        page = browser.first_page(ctx)
        browser.goto(page, WRITE_URL)
        time.sleep(2)
        if "nidlogin" in page.url:
            raise browser.NotLoggedIn("네이버 로그인이 필요합니다. [네이버 로그인] 버튼을 먼저 눌러 주세요.")

        # '임시저장된 글 복구' 팝업이 뜨면 닫습니다.
        try:
            for sel in SELECTORS["popup_cancel"]:
                loc = page.locator(sel).first
                if loc.count() > 0 and loc.is_visible(timeout=1200):
                    loc.click()
                    time.sleep(1)
                    break
        except Exception:
            pass

        frame = _editor(page)
        _fill_title(frame, page, title)
        _fill_body(frame, page, body)
        _attach_images(frame, page, image_paths)

        result = {
            "ok": False,
            "mode": mode,
            "title": title,
            "at": datetime.now().isoformat(timespec="seconds"),
        }

        if mode == "draft":
            btn = browser.try_locator(
                frame, SELECTORS["draft_button"], "블로그 임시저장 버튼", page=page,
                note="TODO(미검증) 블로그 임시저장 셀렉터",
            )
            btn.click()
            time.sleep(2.5)
            logs.log("💾 네이버 블로그에 임시저장했습니다. 폰/PC에서 이어 쓰거나 그대로 발행하세요.")
            logs.bump("blog")
            result.update({"ok": True, "status": "draft_saved", "url": page.url})
            return result

        _add_tags(frame, page, tags)

        if mode == "publish_manual":
            logs.log("👉 본문·사진·태그를 넣었습니다. 화면에서 [발행]을 눌러 주세요. (최대 10분 대기)")
            start_url = page.url
            done = browser.wait_for(
                lambda: page.url != start_url and "blog.naver.com" in page.url and "PostWrite" not in page.url,
                600, 1.5, "사장님 발행",
            )
            logs.bump("blog")
            result.update({
                "ok": done,
                "status": "published_manual" if done else "waiting",
                "url": page.url,
                "message": "" if done else "발행이 확인되지 않았습니다. 화면에서 발행했는지 확인해 주세요.",
            })
            return result

        # 완전 자동 발행 (설정에서 명시적으로 켠 경우만)
        btn = browser.try_locator(
            frame, SELECTORS["publish_button"], "블로그 발행 버튼", page=page,
            note="TODO(미검증) 블로그 발행 셀렉터",
        )
        btn.click()
        time.sleep(2)
        try:
            confirm = page.locator("button:has-text('발행')").last
            if confirm.count() > 0 and confirm.is_visible(timeout=3000):
                confirm.click()
        except Exception:
            pass
        time.sleep(4)
        logs.bump("blog")
        result.update({"ok": True, "status": "published", "url": page.url})
        logs.log(f"🚀 네이버 블로그 발행 완료: {page.url}")
        return result
