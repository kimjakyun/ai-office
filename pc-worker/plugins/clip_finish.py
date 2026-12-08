"""네이버 클립 — 임시저장 마무리 3차 (2026-12-09).

2차(clip_publish)에서 본문 입력은 성공했고, 카테고리 후보가 '리빙, 홈' 임을 확인했다.
이 파일은 한 번에 한 가지씩 처리하고 매번 화면을 덤프합니다.

do
- show     : 열어서 화면 구조만 덤프
- category : 1차/2차 카테고리 선택 (cat1, cat2 값 그대로 클릭)
- place    : 장소 정보태그 검색·선택
- save     : 임시저장
- publish  : 등록
"""
import importlib
import json
import re
import sys
import time

PLUGIN = {
    "id": "clip_finish",
    "name": "🎬 클립 마무리 도구",
    "description": "네이버 클립 임시저장 화면에서 카테고리·장소태그·임시저장·등록을 하나씩 처리합니다.",
    "icon": "🎬",
    "fields": [
        {"key": "do", "label": "할 일 (show / category / place / save / publish)", "type": "text", "placeholder": "show"},
        {"key": "draft_url", "label": "임시저장 주소", "type": "text",
         "placeholder": "https://clipcreators.naver.com/web/draft/2449619"},
        {"key": "cat1", "label": "1차 카테고리", "type": "text", "placeholder": "리빙, 홈"},
        {"key": "cat2", "label": "2차 카테고리", "type": "text", "placeholder": ""},
        {"key": "place", "label": "장소 검색어", "type": "text", "placeholder": "반짝반짝홈케어"},
        {"key": "body", "label": "본문(비우면 그대로)", "type": "textarea", "placeholder": ""},
    ],
    "action_label": "실행",
}


def _fresh(name):
    full = f"modules.{name}"
    if full in sys.modules:
        return importlib.reload(sys.modules[full])
    return importlib.import_module(full)


_DUMP_JS = r"""() => {
  const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  const clean = s => (s || '').replace(/\s+/g, ' ').trim();
  const scope = document.querySelector('[role="dialog"]') || document.body;
  const fields = [...scope.querySelectorAll('input,textarea,[contenteditable="true"]')]
    .filter(vis)
    .map(el => ({tag: el.tagName.toLowerCase(), type: el.type || '', ph: el.placeholder || '',
                 aria: el.getAttribute('aria-label') || '', name: el.name || '',
                 val: (el.type === 'checkbox' || el.type === 'radio') ? String(el.checked) : String(el.value || el.innerText || '').slice(0, 50),
                 len: (el.value || el.innerText || '').length}));
  const buttons = [...scope.querySelectorAll('button,[role="button"],[role="switch"],[role="option"],[role="radio"],li')]
    .filter(vis)
    .map(el => ({t: clean(el.innerText || el.textContent).slice(0, 40),
                 aria: el.getAttribute('aria-label') || '', role: el.getAttribute('role') || '',
                 sel: el.getAttribute('aria-selected') || el.getAttribute('aria-checked') || '',
                 dis: !!el.disabled}))
    .filter(b => b.t || b.aria);
  return {url: location.href,
          dialog: !!document.querySelector('[role="dialog"]'),
          text: (scope.innerText || '').slice(0, 4000),
          fields, buttons};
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


def _exact(page, text, root=None):
    """정확히 같은 글자인 요소만 클릭."""
    try:
        loc = (root or page).get_by_text(text, exact=True).first
        loc.click(timeout=4000)
        time.sleep(0.7)
        return True
    except Exception:
        return False


def run(fields):
    b = _fresh("browser")
    do = (fields.get("do") or "show").strip().lower()
    draft = (fields.get("draft_url") or "https://clipcreators.naver.com/web/draft/2449619").strip()
    cat1 = (fields.get("cat1") or "리빙, 홈").strip()
    cat2 = (fields.get("cat2") or "").strip()
    place = (fields.get("place") or "").strip()
    body = (fields.get("body") or "").strip()

    out = {"ok": False, "do": do, "steps": [], "shots": {}, "dialogs": []}

    with b.session("네이버 클립 마무리", headless=True) as ctx:
        page = b.first_page(ctx)
        page.on("dialog", lambda d: (out["dialogs"].append(d.message), d.accept()))
        b.goto(page, draft)
        time.sleep(4)
        out["url"] = page.url
        if "nidlogin" in page.url:
            raise b.NotLoggedIn("네이버 로그인이 필요합니다.")

        # 떠 있는 창이 있으면 닫기
        try:
            close = page.locator("[role='dialog'] button[aria-label*='닫기']").first
            if close.is_visible(timeout=1000):
                close.click()
                out["steps"].append({"closed_modal": True})
                time.sleep(1)
        except Exception:
            pass

        for i in range(30):
            txt = page.inner_text("body")
            if "인코딩 진행 중" not in txt:
                break
            time.sleep(5)

        if body:
            try:
                el = page.locator("textarea[name='description']").first
                el.click()
                el.fill(body)
                out["steps"].append({"body_len": len(el.input_value())})
            except Exception as e:
                out["steps"].append({"body_error": str(e)})

        if do == "category":
            if _exact(page, "1차 카테고리"):
                time.sleep(1)
                out["cat1_options"] = _dump(page)
                out["shots"]["c1_open"] = _shot(page, b, "clf_c1_open")
                if _exact(page, cat1):
                    out["steps"].append({"cat1": cat1})
                else:
                    out["steps"].append({"cat1": "못 누름"})
                time.sleep(1.5)
                out["shots"]["c1_done"] = _shot(page, b, "clf_c1_done")
                if cat2 and _exact(page, "2차 카테고리"):
                    time.sleep(1)
                    out["cat2_options"] = _dump(page)
                    out["shots"]["c2_open"] = _shot(page, b, "clf_c2_open")
                    if _exact(page, cat2):
                        out["steps"].append({"cat2": cat2})
                    else:
                        out["steps"].append({"cat2": "못 누름"})
                    time.sleep(1)
                    out["shots"]["c2_done"] = _shot(page, b, "clf_c2_done")

        if do == "place":
            if _exact(page, "장소"):
                time.sleep(2)
                out["place_open"] = _dump(page)
                out["shots"]["p1_open"] = _shot(page, b, "clf_p1_open")
                typed = False
                for sel in ["[role='dialog'] input[type='text']", "[role='dialog'] input",
                            "input[placeholder*='장소']", "input[placeholder*='검색']"]:
                    try:
                        el = page.locator(sel).first
                        if el.is_visible(timeout=1200):
                            el.click()
                            el.fill(place, timeout=5000)
                            typed = True
                            out["steps"].append({"place_input": sel})
                            break
                    except Exception:
                        continue
                time.sleep(4)
                out["place_results"] = _dump(page)
                out["shots"]["p2_results"] = _shot(page, b, "clf_p2_results")
                # 첫 결과 선택
                try:
                    first = page.locator("[role='dialog'] li").first
                    if first.is_visible(timeout=2000):
                        first.click()
                        out["steps"].append({"place_pick": "first li"})
                except Exception as e:
                    out["steps"].append({"place_pick": f"실패 {e}"})
                time.sleep(1.5)
                out["place_after"] = _dump(page)
                out["shots"]["p3_after"] = _shot(page, b, "clf_p3_after")

        if do == "save":
            if _exact(page, "임시저장"):
                out["steps"].append({"saved": True})
            else:
                out["steps"].append({"saved": False})
            time.sleep(4)
            out["after"] = _dump(page)
            out["shots"]["save"] = _shot(page, b, "clf_save")

        if do == "publish":
            try:
                page.get_by_role("button", name=re.compile("^등록$")).first.click(timeout=5000)
                out["steps"].append({"register": "clicked"})
            except Exception as e:
                out["steps"].append({"register": f"실패 {e}"})
            for i in range(12):
                time.sleep(3)
                if "/web/draft/" not in page.url:
                    break
            out["after_url"] = page.url
            out["after"] = _dump(page)
            out["shots"]["after_publish"] = _shot(page, b, "clf_after_publish")
            out["ok"] = "/web/draft/" not in page.url
        else:
            out["ok"] = True
        out["final"] = _dump(page)
        return out
