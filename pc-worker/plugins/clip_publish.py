"""네이버 클립 — 임시저장(draft) 이어서 마무리 (2026-12-09 · 2차).

1차(clip_field_upload)에서 영상 업로드·임시저장까지 확인했고, 이 파일은 그 draft 를 열어
본문·커버·카테고리·장소 정보태그·공개 설정을 채우고 등록까지 진행합니다.

mode
- fill    : 채우기만 하고 등록은 누르지 않습니다(캡처·화면 덤프 반환).
- publish : 채운 뒤 등록 버튼까지 누릅니다.
"""
import importlib
import json
import os
import re
import sys
import time

PLUGIN = {
    "id": "clip_publish",
    "name": "🎬 클립 마무리(임시저장→등록)",
    "description": "네이버 클립 임시저장 글에 본문·해시태그·카테고리·장소 정보태그를 채우고 등록합니다. fill 은 등록 전까지만.",
    "icon": "🎬",
    "fields": [
        {"key": "mode", "label": "모드 (fill / publish / show)", "type": "text", "placeholder": "fill"},
        {"key": "draft_url", "label": "임시저장 주소", "type": "text",
         "placeholder": "https://clipcreators.naver.com/web/draft/2449619"},
        {"key": "body", "label": "본문 (해시태그 포함)", "type": "textarea", "placeholder": ""},
        {"key": "place", "label": "장소 정보태그 검색어", "type": "text", "placeholder": "반짝반짝홈케어"},
        {"key": "cat1", "label": "1차 카테고리 후보(쉼표, 앞에서부터 우선)", "type": "text", "placeholder": "생활,리빙,홈,노하우"},
        {"key": "cat2", "label": "2차 카테고리 후보(쉼표)", "type": "text", "placeholder": "청소,살림,인테리어"},
    ],
    "action_label": "실행",
}


def _fresh(name: str):
    full = f"modules.{name}"
    if full in sys.modules:
        return importlib.reload(sys.modules[full])
    return importlib.import_module(full)


_DUMP_JS = r"""() => {
  const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  const clean = s => (s || '').replace(/\s+/g, ' ').trim();
  const fields = [...document.querySelectorAll('input,textarea,[contenteditable="true"]')]
    .filter(vis)
    .map(el => ({tag: el.tagName.toLowerCase(), type: el.type || '', ph: el.placeholder || '',
                 aria: el.getAttribute('aria-label') || '', name: el.name || '',
                 cls: (el.className || '').toString().slice(0, 50),
                 val: (el.type === 'checkbox' || el.type === 'radio') ? String(el.checked) : String(el.value || el.innerText || '').slice(0, 60),
                 len: (el.value || el.innerText || '').length}));
  const buttons = [...document.querySelectorAll('button,[role="button"],[role="switch"],[role="checkbox"],[role="option"],[role="radio"]')]
    .filter(vis)
    .map(el => ({t: clean(el.innerText || el.textContent).slice(0, 40),
                 aria: el.getAttribute('aria-label') || '', role: el.getAttribute('role') || '',
                 sel: el.getAttribute('aria-selected') || el.getAttribute('aria-checked') || '',
                 dis: !!el.disabled}))
    .filter(b => b.t || b.aria);
  return {url: location.href, text: (document.body.innerText || '').slice(0, 6000), fields, buttons};
}"""


def _dump(page):
    try:
        return page.evaluate(_DUMP_JS)
    except Exception as e:
        return {"error": str(e)}


def _shot(page, b, name):
    try:
        return b.shot(page, name)
    except Exception:
        return ""


def _click_text(page, text, timeout=5000):
    try:
        loc = page.get_by_text(text, exact=True).first
        loc.click(timeout=timeout)
        time.sleep(0.8)
        return True
    except Exception:
        pass
    try:
        loc = page.get_by_text(text, exact=False).first
        loc.click(timeout=timeout)
        time.sleep(0.8)
        return True
    except Exception:
        return False


def _type_into(page, selector, text):
    """textarea 를 클릭해 글자를 넣고, 값이 들어갔는지 확인."""
    el = page.locator(selector).first
    el.click(timeout=8000)
    try:
        el.fill(text, timeout=8000)
    except Exception:
        page.keyboard.insert_text(text)
    time.sleep(0.5)
    return el.input_value()


def run(fields):
    b = _fresh("browser")
    mode = (fields.get("mode") or "fill").strip().lower()
    draft = (fields.get("draft_url") or "https://clipcreators.naver.com/web/draft/2449619").strip()
    body = (fields.get("body") or "").strip()
    place = (fields.get("place") or "").strip()
    cat1 = [c.strip() for c in (fields.get("cat1") or "생활,리빙,홈,노하우").split(",") if c.strip()]
    cat2 = [c.strip() for c in (fields.get("cat2") or "청소,살림,인테리어").split(",") if c.strip()]

    out = {"ok": False, "mode": mode, "steps": [], "shots": {}, "dialogs": []}

    with b.session("네이버 클립 마무리", headless=True) as ctx:
        page = b.first_page(ctx)
        page.on("dialog", lambda d: (out["dialogs"].append(d.message), d.accept()))
        b.goto(page, draft)
        time.sleep(4)
        out["url"] = page.url
        if "nidlogin" in page.url:
            raise b.NotLoggedIn("네이버 로그인이 필요합니다.")
        out["shots"]["00_open"] = _shot(page, b, "clp00_open")
        out["open"] = _dump(page)

        # 인코딩 대기
        for i in range(30):
            try:
                txt = page.inner_text("body")
            except Exception:
                txt = ""
            if "인코딩 진행 중" not in txt and "인코딩 중" not in txt:
                out["steps"].append({"encoding_done_at": f"{(i + 1) * 5}s"})
                break
            time.sleep(5)

        # 본문
        if body:
            try:
                got = _type_into(page, "textarea[name='description']", body)
                out["steps"].append({"body_len": len(got), "head": got[:40]})
            except Exception as e:
                out["steps"].append({"body_error": str(e)})
            time.sleep(1)
            out["shots"]["01_body"] = _shot(page, b, "clp01_body")

        # 커버 (기본 선택이 없으면 다음 커버를 한 번 눌러 확정)
        if not mode == "show":
            try:
                page.get_by_role("button", name=re.compile("다음 커버")).first.click(timeout=3000)
                time.sleep(0.5)
                page.get_by_role("button", name=re.compile("이전 커버")).first.click(timeout=3000)
                out["steps"].append({"cover": "기본 프레임 확정 클릭"})
            except Exception as e:
                out["steps"].append({"cover": f"클릭 실패 {e}"})

        # 카테고리
        if not mode == "show":
            if _click_text(page, "1차 카테고리"):
                time.sleep(1.2)
                out["cat1_options"] = _dump(page)
                out["shots"]["02_cat1_open"] = _shot(page, b, "clp02_cat1")
                picked = ""
                for c in cat1:
                    if _click_text(page, c):
                        picked = c
                        break
                out["steps"].append({"cat1_pick": picked or "못 찾음"})
                time.sleep(1.2)
                out["shots"]["03_cat1_after"] = _shot(page, b, "clp03_cat1_after")
                if _click_text(page, "2차 카테고리"):
                    time.sleep(1.2)
                    out["cat2_options"] = _dump(page)
                    out["shots"]["04_cat2_open"] = _shot(page, b, "clp04_cat2")
                    picked2 = ""
                    for c in cat2:
                        if _click_text(page, c):
                            picked2 = c
                            break
                    out["steps"].append({"cat2_pick": picked2 or "못 찾음"})
                    time.sleep(1)
                    out["shots"]["05_cat2_after"] = _shot(page, b, "clp05_cat2_after")

        # 장소 정보태그
        if place and mode != "show":
            if _click_text(page, "장소"):
                time.sleep(1.5)
                out["place_open"] = _dump(page)
                out["shots"]["06_place_open"] = _shot(page, b, "clp06_place")
                typed = False
                for sel in ["input[placeholder*='장소']", "input[placeholder*='검색']", "input[type='text']"]:
                    try:
                        el = page.locator(sel).first
                        if el.is_visible(timeout=1500):
                            el.click()
                            el.fill(place, timeout=5000)
                            typed = True
                            out["steps"].append({"place_input": sel})
                            break
                    except Exception:
                        continue
                if not typed:
                    try:
                        page.keyboard.insert_text(place)
                        typed = True
                        out["steps"].append({"place_input": "keyboard"})
                    except Exception as e:
                        out["steps"].append({"place_input": f"실패 {e}"})
                time.sleep(3)
                out["place_results"] = _dump(page)
                out["shots"]["07_place_results"] = _shot(page, b, "clp07_place_results")

        out["final_page"] = _dump(page)
        out["shots"]["08_before_register"] = _shot(page, b, "clp08_before_register")

        if mode == "publish":
            clicked = False
            try:
                page.get_by_role("button", name=re.compile("^등록$")).first.click(timeout=5000)
                clicked = True
            except Exception:
                clicked = _click_text(page, "등록")
            out["steps"].append({"register_click": clicked})
            for i in range(12):
                time.sleep(3)
                u = page.url
                if "/web/draft/" not in u:
                    break
            out["after_url"] = page.url
            out["shots"]["09_after_register"] = _shot(page, b, "clp09_after")
            out["after"] = _dump(page)
            out["ok"] = "/web/draft/" not in page.url
        else:
            out["ok"] = True
            out["note"] = "등록 버튼은 누르지 않았습니다."
        return out
