"""숨고(soomgo.com) 고수 프로필 확인·수정.

- 공개 프로필: https://soomgo.com/profile/users/19067175 (반짝반짝홈케어)
- 관리 화면  : https://soomgo.com/profile
- 노트북 전용 브라우저 프로필(%LOCALAPPDATA%\\BanjjakPcWorker\\profile)에
  사장님이 직접 로그인해 둔 숨고 세션을 그대로 씁니다. 비밀번호는 저장하지 않습니다.

설계 원칙 (browser.py 와 같음)
1) 숨고 관리 화면의 실제 셀렉터는 로그인해야만 보여서 미리 확인할 수 없습니다.
   그래서 ① 라벨 글자로 입력칸 찾기 → ② 후보 셀렉터 → ③ 실패하면 화면 캡처·요소 목록·HTML 저장
   순서로 시도하고, '되는 것처럼' 넘어가지 않습니다.
2) 점검(inspect)은 아무것도 바꾸지 않습니다. 읽고 캡처만 합니다.
   수정(update)은 payload 에 적힌 항목만 건드리고, 전/후 캡처와 실제 값 재확인까지 합니다.
3) 확인용 산출물은 output/soomgo/ 에 남깁니다(대시보드 /api/file 로 내려받을 수 있음).
"""
import json
import os
import time
from datetime import datetime

from . import browser, logs, paths

PROFILE_URL = "https://soomgo.com/profile/users/19067175"
MANAGE_URL = "https://soomgo.com/profile"

SOOMGO_DIR = os.path.join(paths.OUTPUT_DIR, "soomgo")

# 로그인 화면으로 튕겼는지 판단할 때 쓰는 표시
_LOGIN_URL_MARKS = ("/login", "/signin", "nidlogin", "accounts.soomgo")
# 관리 화면이 열렸는지 판단할 때 쓰는 표시
_MANAGE_MARKS = ("프로필", "제공 서비스", "완성도", "한줄소개", "소개")

# 입력칸을 라벨 글자로 찾을 때 쓰는 이름 후보
FIELD_LABELS = {
    "headline": ["한줄소개", "한 줄 소개", "한줄 소개"],
    "description": ["서비스 상세설명", "상세설명", "상세 설명", "서비스 설명", "소개글"],
    "photo": ["프로필 사진", "프로필사진"],
}

# 저장 버튼 후보 글자
SAVE_TEXTS = ["저장", "수정 완료", "수정완료", "등록", "확인", "완료"]

# 화면에서 읽어 올 요소 정보 (JS)
_JS_COLLECT = """
() => {
  const vis = (el) => {
    try {
      const r = el.getBoundingClientRect();
      const s = getComputedStyle(el);
      return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
    } catch (e) { return false; }
  };
  const txt = (el) => ((el.innerText || el.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 90));
  const info = (el) => ({
    tag: el.tagName.toLowerCase(),
    text: txt(el),
    aria: (el.getAttribute('aria-label') || '').slice(0, 60),
    ph: (el.getAttribute('placeholder') || '').slice(0, 60),
    name: (el.getAttribute('name') || '').slice(0, 40),
    id: (el.id || '').slice(0, 60),
    type: (el.getAttribute('type') || '').slice(0, 16),
    maxlength: (el.getAttribute('maxlength') || '').slice(0, 8),
    value: (('value' in el) ? String(el.value || '') : '').slice(0, 300),
    cls: (typeof el.className === 'string' ? el.className : '').slice(0, 120),
    href: (el.getAttribute('href') || '').slice(0, 200),
  });
  const q = (sel, lim) => Array.from(document.querySelectorAll(sel)).filter(vis).slice(0, lim || 200).map(info);
  return {
    url: location.href,
    title: document.title,
    body_text: (document.body ? document.body.innerText : '').slice(0, 30000),
    inputs: q('input', 120),
    textareas: q('textarea', 60),
    editables: q('[contenteditable="true"]', 60),
    buttons: q('button, [role="button"], a[class*="btn"], a[class*="button"], span[class*="btn"]', 200),
    links: q('a[href]', 250),
    images: Array.from(document.querySelectorAll('img')).filter(vis).slice(0, 80)
      .map((e) => ({ alt: (e.alt || '').slice(0, 80), src: (e.src || '').slice(0, 220) })),
  };
}
"""

# 라벨 글자 근처의 입력칸을 data-pcw 로 표시합니다 (Playwright 로 안전하게 채우기 위해)
_JS_MARK_FIELD = """
(args) => {
  const [labels, mark, kinds] = args;
  const vis = (el) => {
    try {
      const r = el.getBoundingClientRect();
      const s = getComputedStyle(el);
      return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
    } catch (e) { return false; }
  };
  const wanted = kinds.join(',');
  const pick = (root) => Array.from(root.querySelectorAll(wanted)).filter(vis)[0];
  for (const label of labels) {
    // 1) 글자가 정확히 같은 요소 → 가까운 조상 안의 입력칸
    let nodes = Array.from(document.querySelectorAll('body *'))
      .filter((e) => e.children.length === 0 && (e.textContent || '').trim() === label && vis(e));
    if (!nodes.length) {
      nodes = Array.from(document.querySelectorAll('body *'))
        .filter((e) => e.children.length === 0 && (e.textContent || '').includes(label) && vis(e));
    }
    for (const n of nodes) {
      let cur = n;
      for (let up = 0; up < 7 && cur; up++) {
        const f = pick(cur);
        if (f) { f.setAttribute('data-pcw', mark); f.scrollIntoView({ block: 'center' }); return true; }
        cur = cur.parentElement;
      }
    }
  }
  return false;
}
"""

# 글자로 버튼/링크를 data-pcw-click 으로 표시합니다
_JS_MARK_CLICK = """
(args) => {
  const [texts, mark] = args;
  const vis = (el) => {
    try {
      const r = el.getBoundingClientRect();
      const s = getComputedStyle(el);
      return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
    } catch (e) { return false; }
  };
  const sel = 'button, [role="button"], a, span[class*="btn"], div[class*="btn"]';
  const els = Array.from(document.querySelectorAll(sel)).filter(vis);
  for (const t of texts) {
    const exact = els.find((e) => ((e.innerText || e.textContent || '').replace(/\\s+/g, ' ').trim()) === t);
    const loose = exact || els.find((e) => ((e.innerText || e.textContent || '').replace(/\\s+/g, ' ').trim()).includes(t));
    if (loose) { loose.setAttribute('data-pcw-click', mark); loose.scrollIntoView({ block: 'center' }); return true; }
  }
  return false;
}
"""


# ------------------------------------------------------------------ 보조
def _out_dir() -> str:
    os.makedirs(SOOMGO_DIR, exist_ok=True)
    return SOOMGO_DIR


def _shot(page, name: str, full: bool = True) -> str:
    """화면 캡처를 logs/screenshots 에 남기고 경로를 돌려줍니다(대시보드에서 바로 열림)."""
    os.makedirs(paths.SCREENSHOT_DIR, exist_ok=True)
    fname = f"{datetime.now():%Y%m%d_%H%M%S}_soomgo_{name}.png"
    path = os.path.join(paths.SCREENSHOT_DIR, fname)
    try:
        page.screenshot(path=path, full_page=full)
        logs.log(f"📸 숨고 화면 캡처: {path}")
        return path
    except Exception as e:
        logs.log(f"숨고 화면 캡처 실패({name}): {e}", level="warn")
        return ""


def _save_html(page, name: str) -> str:
    path = os.path.join(_out_dir(), f"{datetime.now():%Y%m%d_%H%M%S}_{name}.html")
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(page.content())
        return path
    except Exception as e:
        logs.log(f"숨고 HTML 저장 실패({name}): {e}", level="warn")
        return ""


def _collect(page) -> dict:
    try:
        data = page.evaluate(_JS_COLLECT)
        return data if isinstance(data, dict) else {}
    except Exception as e:
        logs.log(f"숨고 화면 읽기 실패: {e}", level="warn")
        return {}


def _looks_logged_out(url: str, info: dict) -> bool:
    u = (url or "").lower()
    if any(m in u for m in _LOGIN_URL_MARKS):
        return True
    body = (info or {}).get("body_text", "")
    inputs = (info or {}).get("inputs") or []
    has_pw = any((i.get("type") or "").lower() == "password" for i in inputs)
    marks = sum(1 for m in ("로그인", "아이디", "비밀번호") if m in body)
    return has_pw and marks >= 2 and "로그아웃" not in body


def _goto_manage(page, url: str = MANAGE_URL) -> dict:
    browser.goto(page, url)
    time.sleep(3.0)
    try:
        page.wait_for_load_state("networkidle", timeout=8000)
    except Exception:
        pass
    info = _collect(page)
    if _looks_logged_out(page.url, info):
        raise browser.NotLoggedIn(
            "숨고 로그인이 필요합니다. 대시보드 [네이버 로그인] 옆 [틱톡·기타 로그인] 창에서 "
            "숨고 탭에 로그인한 뒤 다시 실행해 주세요."
        )
    return info


def _mark_field(page, labels, mark: str, kinds=None) -> bool:
    kinds = kinds or ["textarea", "input", "[contenteditable='true']"]
    try:
        return bool(page.evaluate(_JS_MARK_FIELD, [labels, mark, kinds]))
    except Exception as e:
        logs.log(f"숨고 입력칸 찾기 실패({mark}): {e}", level="warn")
        return False


def _field_value(page, mark: str) -> str:
    try:
        loc = page.locator(f'[data-pcw="{mark}"]').first
        if loc.count() == 0:
            return ""
        try:
            return (loc.input_value(timeout=2000) or "")[:500]
        except Exception:
            return (loc.inner_text(timeout=2000) or "")[:500]
    except Exception:
        return ""


def _fill_field(page, mark: str, text: str) -> bool:
    """표시해 둔 입력칸에 글을 넣습니다. React 입력칸도 인식하도록 사람처럼 입력합니다."""
    loc = page.locator(f'[data-pcw="{mark}"]').first
    if loc.count() == 0:
        return False
    loc.scroll_into_view_if_needed(timeout=4000)
    try:
        loc.click(timeout=4000)
    except Exception:
        pass
    try:
        loc.fill(text, timeout=6000)          # textarea · input
        return True
    except Exception:
        pass
    try:                                       # contenteditable
        page.keyboard.press("Control+a")
        page.keyboard.insert_text(text)
        return True
    except Exception as e:
        logs.log(f"숨고 입력 실패({mark}): {e}", level="warn")
        return False


def _click_text(page, texts, mark: str = "go") -> str:
    """글자로 버튼을 찾아 누릅니다. 누른 버튼 글자를 돌려줍니다(못 찾으면 빈 글자)."""
    try:
        ok = page.evaluate(_JS_MARK_CLICK, [list(texts), mark])
    except Exception as e:
        logs.log(f"숨고 버튼 찾기 실패({texts}): {e}", level="warn")
        return ""
    if not ok:
        return ""
    loc = page.locator(f'[data-pcw-click="{mark}"]').first
    label = ""
    try:
        label = ((loc.inner_text(timeout=2000) or "").replace("\n", " ").strip())[:30]
        loc.click(timeout=6000)
        time.sleep(2.0)
    except Exception as e:
        logs.log(f"숨고 버튼 클릭 실패('{label}'): {e}", level="warn")
        return ""
    logs.log(f"👉 숨고 화면에서 '{label}' 눌렀습니다.")
    return label


def _public_read(page) -> dict:
    """고객에게 보이는 공개 프로필에서 제목·소개·서비스 글자를 읽습니다."""
    try:
        browser.goto(page, PROFILE_URL)
        time.sleep(2.5)
        info = _collect(page)
        return {"url": page.url, "title": info.get("title", ""),
                "body_text": (info.get("body_text") or "")[:6000]}
    except Exception as e:
        logs.log(f"숨고 공개 프로필 읽기 실패: {e}", level="warn")
        return {"error": str(e)}


# ------------------------------------------------------------------ 점검
def inspect(click_text: str = "", url: str = "", headless: bool = False,
            include_public: bool = True) -> dict:
    """숨고 프로필을 읽기만 합니다. 아무것도 바꾸지 않습니다.

    click_text: 관리 화면에서 눌러 볼 버튼 글자(예: '한줄소개 수정'). 비우면 누르지 않습니다.
    url       : 다른 관리 주소를 열어 보고 싶을 때.
    """
    target = (url or MANAGE_URL).strip()
    result = {
        "ok": False, "at": datetime.now().isoformat(timespec="seconds"),
        "manage_url": target, "clicked": "", "screenshots": [], "html": "",
        "page": {}, "public": {}, "completion": "", "message": "",
    }
    with browser.session("숨고 프로필 점검", headless=headless, timeout=120) as ctx:
        page = browser.first_page(ctx)
        info = _goto_manage(page, target)
        result["screenshots"].append(_shot(page, "관리_처음"))
        result["html"] = _save_html(page, "manage")

        if click_text:
            clicked = _click_text(page, [click_text], "inspect")
            result["clicked"] = clicked
            if clicked:
                time.sleep(1.5)
                info = _collect(page)
                result["screenshots"].append(_shot(page, "관리_클릭후"))
                result["html"] = _save_html(page, "manage_after_click")
            else:
                logs.log(f"숨고 관리 화면에서 '{click_text}' 버튼을 찾지 못했습니다.", level="warn")

        body = info.get("body_text") or ""
        # 완성도 표시(예: '90% 완성')를 찾아 둡니다.
        import re
        m = re.findall(r"(\d{1,3})\s*%\s*(?:완성|완료)", body)
        result["completion"] = (m[0] + "%") if m else ""

        result["page"] = {
            "url": info.get("url", page.url),
            "title": info.get("title", ""),
            "body_text": body[:12000],
            "inputs": info.get("inputs", []),
            "textareas": info.get("textareas", []),
            "editables": info.get("editables", []),
            "buttons": [b for b in (info.get("buttons") or [])
                        if (b.get("text") or "").strip()][:80],
            "links": [l for l in (info.get("links") or [])
                      if any(k in (l.get("href") or "") for k in ("profile", "service", "edit", "manage"))][:60],
            "images": info.get("images", []),
        }

        if include_public:
            result["public"] = _public_read(page)
            result["screenshots"].append(_shot(page, "공개_프로필"))

        result["ok"] = True
        result["message"] = "점검만 했습니다. 프로필은 바꾸지 않았습니다."
        logs.log("🔎 숨고 프로필 점검을 마쳤습니다(변경 없음).")
    return result


# ------------------------------------------------------------------ 수정
def update(payload: dict) -> dict:
    """payload 에 적힌 항목만 숨고 프로필에서 고칩니다.

    payload 예:
      {"headline": "한줄소개 새 문구",
       "description": "서비스 상세설명 새 문구",
       "open_first": "한줄소개 수정",     # 먼저 눌러야 편집칸이 열리는 화면이면 그 버튼 글자
       "save": ["저장"],                 # 저장 버튼 글자 후보(기본값 SAVE_TEXTS)
       "portrait": true}                 # 9:16 세로 캡처로 남길지
    반환: 단계별 결과 + 전/후 캡처 경로 + 실제 값 재확인 결과.
    """
    headline = (payload.get("headline") or "").strip()
    description = (payload.get("description") or "").strip()
    open_first = (payload.get("open_first") or "").strip()
    save_texts = payload.get("save") or SAVE_TEXTS
    headless = bool(payload.get("headless", False))
    if not (headline or description):
        raise ValueError("바꿀 내용이 없습니다. 한줄소개나 상세설명을 적어 주세요.")

    result = {
        "ok": False, "at": datetime.now().isoformat(timespec="seconds"),
        "headline": {"tried": bool(headline)}, "description": {"tried": bool(description)},
        "screenshots": [], "saved": False, "saved_by": "", "verified": {},
        "message": "",
    }
    with browser.session("숨고 프로필 수정", headless=headless, timeout=120) as ctx:
        page = browser.first_page(ctx)
        _goto_manage(page)
        result["screenshots"].append(_shot(page, "수정_전"))

        if open_first:
            clicked = _click_text(page, [open_first], "open")
            result["screenshots"].append(_shot(page, "수정_열기"))
            if not clicked:
                result["message"] = f"'{open_first}' 버튼을 찾지 못해 아무것도 바꾸지 않았습니다."
                logs.log(result["message"], level="warn")
                return result

        # 1) 한줄소개
        if headline:
            if _mark_field(page, FIELD_LABELS["headline"], "headline", ["input", "textarea"]):
                before = _field_value(page, "headline")
                result["headline"]["before"] = before
                if _fill_field(page, "headline", headline):
                    result["headline"]["after_input"] = _field_value(page, "headline")
                    logs.log(f"✏️ 한줄소개 입력: {result['headline']['after_input'][:60]}")
                else:
                    result["headline"]["error"] = "입력칸에 글을 넣지 못했습니다."
            else:
                result["headline"]["error"] = "한줄소개 입력칸을 찾지 못했습니다."
            result["screenshots"].append(_shot(page, "수정_한줄소개"))

        # 2) 서비스 상세설명
        if description:
            if _mark_field(page, FIELD_LABELS["description"], "description",
                           ["textarea", "[contenteditable='true']"]):
                before = _field_value(page, "description")
                result["description"]["before"] = before
                if _fill_field(page, "description", description):
                    result["description"]["after_input"] = _field_value(page, "description")
                    logs.log(f"✏️ 상세설명 입력: {len(result['description']['after_input'])}자")
                else:
                    result["description"]["error"] = "입력칸에 글을 넣지 못했습니다."
            else:
                result["description"]["error"] = "상세설명 입력칸을 찾지 못했습니다."
            result["screenshots"].append(_shot(page, "수정_상세설명"))

        # 3) 저장
        saved_by = _click_text(page, save_texts, "save")
        result["saved_by"] = saved_by
        result["saved"] = bool(saved_by)
        time.sleep(2.0)
        result["screenshots"].append(_shot(page, "수정_저장후"))

        # 4) 확인 — 공개 프로필에서 실제 글자를 다시 읽습니다.
        pub = _public_read(page)
        result["verified"] = {
            "headline_in_public": bool(headline) and headline[:12] in (pub.get("body_text") or ""),
            "description_in_public": bool(description) and description[:20] in (pub.get("body_text") or ""),
            "public_title": pub.get("title", ""),
        }
        result["screenshots"].append(_shot(page, "수정_공개확인"))

        ok = result["saved"] and (
            result["verified"]["headline_in_public"] or result["verified"]["description_in_public"]
            or not (headline or description)
        )
        result["ok"] = bool(ok)
        if ok:
            logs.log("✅ 숨고 프로필 수정을 저장하고 공개 화면에서 확인했습니다.")
            result["message"] = "저장했고 공개 프로필에서 새 문구를 확인했습니다."
        elif result["saved"]:
            result["message"] = ("저장 버튼은 눌렀지만 공개 프로필에서 새 문구를 아직 확인하지 못했습니다. "
                                 "숨고는 반영에 몇 분 걸릴 수 있습니다.")
            logs.log(result["message"], level="warn")
        else:
            result["message"] = "저장 버튼을 찾지 못해 저장하지 못했습니다. 화면 캡처를 확인해 주세요."
            logs.log(result["message"], level="warn")
    return result


def status() -> dict:
    """마지막 점검·수정 결과 요약(대시보드 상태 표시용)."""
    path = os.path.join(SOOMGO_DIR, "last.json")
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"note": "아직 숨고 점검을 하지 않았습니다.", "profile": PROFILE_URL}


def _remember(kind: str, data: dict) -> None:
    try:
        row = {"kind": kind, "at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
               "ok": data.get("ok"), "message": data.get("message", ""),
               "screenshots": data.get("screenshots", [])}
        with open(os.path.join(_out_dir(), "last.json"), "w", encoding="utf-8") as f:
            json.dump(row, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def inspect_and_remember(**kw) -> dict:
    res = inspect(**kw)
    _remember("inspect", res)
    return res


def update_and_remember(payload: dict) -> dict:
    res = update(payload)
    _remember("update", res)
    return res
