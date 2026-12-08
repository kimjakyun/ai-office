"""네이버 클립 — 최종 마무리 (2026-12-09 · 4차).

3차에서 확인한 것:
- 1차 카테고리 '리빙, 홈' 선택됨, 2차 후보는 '리빙, 홈 / 인테리어, DIY / 원예, 재배 / 공간정리'
- 커버는 첫 프레임이 기본 선택됨
- 정보태그 '장소' 창은 [role=dialog] 안 input[placeholder='장소 검색']
- '반짝반짝홈케어' 를 넣어도 결과가 안 떠서 Enter·다른 검색어를 더 시험해야 함

mode
- search  : 검색어 여러 개를 차례로 시험하고 화면을 덤프 (아무것도 저장 안 함)
- publish : 본문·카테고리·장소태그까지 채우고 등록
"""
import importlib
import json
import re
import sys
import time

PLUGIN = {
    "id": "clip_final",
    "name": "🎬 클립 최종 등록",
    "description": "클립 임시저장을 열어 본문·카테고리·장소 정보태그를 채우고 등록합니다. search 는 장소 검색만 시험합니다.",
    "icon": "🎬",
    "fields": [
        {"key": "mode", "label": "모드 (search / publish)", "type": "text", "placeholder": "search"},
        {"key": "draft_url", "label": "임시저장 주소", "type": "text",
         "placeholder": "https://clipcreators.naver.com/web/draft/2449619"},
        {"key": "queries", "label": "장소 검색어 후보(쉼표)", "type": "text", "placeholder": "반짝반짝홈케어,반짝반짝 홈케어"},
        {"key": "pick_index", "label": "검색 결과에서 몇 번째 '선택'을 누를지(1부터)", "type": "text", "placeholder": "1"},
        {"key": "body", "label": "본문", "type": "textarea", "placeholder": ""},
        {"key": "cat1", "label": "1차 카테고리", "type": "text", "placeholder": "리빙, 홈"},
        {"key": "cat2", "label": "2차 카테고리", "type": "text", "placeholder": "공간정리"},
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
                 val: (el.type === 'checkbox' || el.type === 'radio') ? String(el.checked) : String(el.value || '').slice(0, 40)}));
  const buttons = [...scope.querySelectorAll('button,[role="button"],[role="switch"],li')]
    .filter(vis)
    .map((el, i) => ({i, t: clean(el.innerText || el.textContent).slice(0, 40),
                      aria: el.getAttribute('aria-label') || '',
                      sel: el.getAttribute('aria-checked') || '', dis: !!el.disabled}))
    .filter(b => b.t || b.aria);
  return {url: location.href, dialog: !!document.querySelector('[role="dialog"]'),
          text: (scope.innerText || '').slice(0, 4000), fields, buttons};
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
    try:
        (root or page).get_by_text(text, exact=True).first.click(timeout=4000)
        time.sleep(0.7)
        return True
    except Exception:
        return False


def _place_search(page, query):
    """장소 창을 열어 검색어를 넣고 Enter. 결과 덤프를 돌려줍니다."""
    try:
        inp = page.locator("[role='dialog'] input").first
        inp.click(timeout=5000)
        inp.fill("")
        inp.fill(query, timeout=5000)
        page.keyboard.press("Enter")
    except Exception as e:
        return {"error": str(e)}
    time.sleep(6)
    return None


def run(fields):
    b = _fresh("browser")
    mode = (fields.get("mode") or "search").strip().lower()
    draft = (fields.get("draft_url") or "https://clipcreators.naver.com/web/draft/2449619").strip()
    queries = [q.strip() for q in (fields.get("queries") or "반짝반짝홈케어").split(",") if q.strip()]
    pick = int(str(fields.get("pick_index") or "1").strip() or "1")
    body = (fields.get("body") or "").strip()
    cat1 = (fields.get("cat1") or "리빙, 홈").strip()
    cat2 = (fields.get("cat2") or "공간정리").strip()

    out = {"ok": False, "mode": mode, "steps": [], "shots": {}, "dialogs": [], "searches": []}

    with b.session("네이버 클립 최종", headless=True) as ctx:
        page = b.first_page(ctx)
        page.on("dialog", lambda d: (out["dialogs"].append(d.message), d.accept()))
        b.goto(page, draft)
        time.sleep(4)
        out["url"] = page.url
        if "nidlogin" in page.url:
            raise b.NotLoggedIn("네이버 로그인이 필요합니다.")

        # 인코딩 대기
        for i in range(30):
            if "인코딩 진행 중" not in page.inner_text("body"):
                break
            time.sleep(5)

        # 본문
        if body:
            try:
                el = page.locator("textarea[name='description']").first
                el.click()
                el.fill(body)
                out["steps"].append({"body_len": len(el.input_value())})
            except Exception as e:
                out["steps"].append({"body_error": str(e)})

        # 카테고리
        if mode == "publish":
            if _exact(page, "1차 카테고리"):
                time.sleep(1)
                if _exact(page, cat1):
                    out["steps"].append({"cat1": cat1})
                else:
                    out["steps"].append({"cat1": "못 누름"})
                time.sleep(1)
                if _exact(page, "2차 카테고리"):
                    time.sleep(1)
                    if _exact(page, cat2):
                        out["steps"].append({"cat2": cat2})
                    else:
                        out["steps"].append({"cat2": "못 누름"})
                time.sleep(1)
            out["shots"]["c_after"] = _shot(page, b, "cfn_cat")

        # 장소 태그
        if _exact(page, "장소"):
            time.sleep(2)
            out["shots"]["p_open"] = _shot(page, b, "cfn_p_open")
            for q in queries:
                err = _place_search(page, q)
                if err:
                    out["searches"].append({"q": q, **err})
                    continue
                d = _dump(page)
                out["searches"].append({"q": q, "buttons": [x["t"] for x in d.get("buttons", [])][:20],
                                        "text": (d.get("text") or "")[:700], "dialog": d.get("dialog")})
                out["shots"][f"p_{q}"] = _shot(page, b, "cfn_p_search")
            if mode == "publish" and queries:
                try:
                    btns = page.locator("[role='dialog'] button", has_text="선택")
                    total = btns.count()
                    out["steps"].append({"place_buttons": total})
                    if total >= pick:
                        btns.nth(pick - 1).click(timeout=5000)
                        out["steps"].append({"place_pick": pick})
                except Exception as e:
                    out["steps"].append({"place_pick": f"실패 {e}"})
                time.sleep(2)
                out["shots"]["p_after"] = _shot(page, b, "cfn_p_after")

        out["before_publish"] = _dump(page)
        out["shots"]["before_publish"] = _shot(page, b, "cfn_before")

        if mode == "publish":
            try:
                page.get_by_role("button", name=re.compile("^등록$")).first.click(timeout=5000)
                out["steps"].append({"register": "clicked"})
            except Exception as e:
                out["steps"].append({"register": f"실패 {e}"})
            for i in range(14):
                time.sleep(3)
                if "/web/draft/" not in page.url:
                    break
            out["after_url"] = page.url
            out["shots"]["after"] = _shot(page, b, "cfn_after")
            out["after"] = _dump(page)
            out["ok"] = "/web/draft/" not in page.url
        else:
            out["ok"] = True
        return out
