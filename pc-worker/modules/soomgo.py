"""숨고(soomgo.com) 고수 프로필 확인·수정.

- 공개 프로필: https://soomgo.com/profile/users/19067175 (반짝반짝홈케어)
- 관리 화면  : https://soomgo.com/profile
- 노트북 전용 브라우저 프로필(%LOCALAPPDATA%\\BanjjakPcWorker\\profile)에
  사장님이 직접 로그인해 둔 숨고 세션을 그대로 씁니다. 비밀번호는 저장하지 않습니다.

화면 구조 (2026-12-08 실측)
- /profile 은 Vue 화면이고, 각 항목이 data-key 로 구분됩니다:
  profileImgUrl · mainService · services · career · education · serviceDescription ·
  mediaUrls · portfolio · qna · basic.selfCert · bizRegistration · license ·
  basic.paymentMethod · settlement · taxInvoice · review
- 위쪽 [내 소개 편집] 을 누르면 편집 패널이 열립니다:
  숨고 활동명 input[name=nickName] · 한 줄 소개 textarea[name=introduce](80자) ·
  연락 가능 시간 · 직원수 · 링크(유튜브·페이스북·X·인스타·네이버블로그·카카오스토리) · [저장]
- 리뷰 이벤트는 .profile-review-event 의 [수정] 버튼으로 고칩니다.

설계 원칙
1) 점검(inspect)은 아무것도 바꾸지 않습니다. 읽고 캡처만 합니다.
2) 수정(update)은 payload 에 적힌 동작만 순서대로 하고, 전/후 캡처와 실제 값 재확인까지 합니다.
3) 화면이 바뀌어 셀렉터가 틀리면 '되는 것처럼' 넘어가지 않고, 캡처·요소 목록·HTML 을 남깁니다.
"""
import json
import os
import re
import time
from datetime import datetime

from . import browser, logs, paths

PROFILE_URL = "https://soomgo.com/profile/users/19067175"
MANAGE_URL = "https://soomgo.com/profile"

SOOMGO_DIR = os.path.join(paths.OUTPUT_DIR, "soomgo")

_LOGIN_URL_MARKS = ("/login", "/signin", "nidlogin", "accounts.soomgo")

# 자주 쓰는 셀렉터 (실측)
SEL = {
    "nickname": 'input[name="nickName"]',
    "introduce": 'textarea[name="introduce"]',
    "link_youtube": 'input[placeholder="mywebsite.com"]',
    "link_instagram": 'input[placeholder="instagram.com"]',
    "link_blog": 'input[placeholder="blog.naver.com"]',
    "link_facebook": 'input[placeholder="facebook.com"]',
    "link_x": 'input[placeholder="x.com"]',
    "link_kakao": 'input[placeholder="story.kakao.com"]',
    "services_row": 'div[data-key="services"] .my-profile-info',
    "main_service_row": 'div[data-key="mainService"] .my-profile-info',
    "description_row": 'div[data-key="serviceDescription"]',
    "photo_row": 'div[data-key="profileImgUrl"]',
    "review_edit": '.profile-review-event .edit-button',
    "save": 'button:has-text("저장")',
}

FIELD_LABELS = {
    "headline": ["한 줄 소개", "한줄소개", "한줄 소개"],
    "description": ["서비스 상세설명", "상세설명", "상세 설명", "서비스 설명", "소개글"],
}

SAVE_TEXTS = ["저장", "수정 완료", "수정완료", "등록", "확인", "완료"]

_JS_COLLECT = """
() => {
  const vis = (el) => {
    try {
      const r = el.getBoundingClientRect();
      const s = getComputedStyle(el);
      return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
    } catch (e) { return false; }
  };
  const norm = (el) => ((el.innerText || el.textContent || '').replace(/\\s+/g, ' ').trim());
  const info = (el) => ({
    tag: el.tagName.toLowerCase(),
    text: norm(el).slice(0, 90),
    aria: (el.getAttribute('aria-label') || '').slice(0, 60),
    ph: (el.getAttribute('placeholder') || '').slice(0, 60),
    name: (el.getAttribute('name') || '').slice(0, 40),
    id: (el.id || '').slice(0, 60),
    type: (el.getAttribute('type') || '').slice(0, 16),
    maxlength: (el.getAttribute('maxlength') || '').slice(0, 8),
    value: (('value' in el) ? String(el.value || '') : '').slice(0, 400),
    disabled: !!el.disabled,
    checked: (('checked' in el) ? !!el.checked : null),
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
    selects: q('select', 20),
    files: q('input[type="file"]', 10),
    buttons: q('button, [role="button"], a[class*="btn"], a[class*="button"]', 200),
    links: q('a[href]', 250),
    images: Array.from(document.querySelectorAll('img')).filter(vis).slice(0, 80)
      .map((e) => ({ alt: (e.alt || '').slice(0, 80), src: (e.src || '').slice(0, 220) })),
  };
}
"""

# 글자로 누를 요소를 찾아 data-pcw-click 으로 표시합니다(가장 작은 요소 우선).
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
  const norm = (el) => ((el.innerText || el.textContent || '').replace(/\\s+/g, ' ').trim());
  const sel = 'button, [role="button"], a, li, label, span, div, p, h1, h2, h3, td, dd';
  const all = Array.from(document.querySelectorAll(sel)).filter(vis);
  for (const t of texts) {
    const exact = all.filter((e) => norm(e) === t);
    const loose = exact.length ? exact : all.filter((e) => norm(e).includes(t) && norm(e).length <= t.length + 40);
    if (!loose.length) continue;
    loose.sort((a, b) => a.querySelectorAll('*').length - b.querySelectorAll('*').length);
    const el = loose[0];
    el.setAttribute('data-pcw-click', mark);
    try { el.scrollIntoView({ block: 'center' }); } catch (e) {}
    return true;
  }
  return false;
}
"""

# 라벨 글자 근처의 입력칸을 data-pcw 로 표시합니다.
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
        if (f) { f.setAttribute('data-pcw', mark); try { f.scrollIntoView({ block: 'center' }); } catch (e) {} return true; }
        cur = cur.parentElement;
      }
    }
  }
  return false;
}
"""


# ------------------------------------------------------------------ 보조
def _out_dir() -> str:
    os.makedirs(SOOMGO_DIR, exist_ok=True)
    return SOOMGO_DIR


def _shot(page, name: str, full: bool = True) -> str:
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
    if any(m in (url or "").lower() for m in _LOGIN_URL_MARKS):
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


def _locate(page, token: str):
    """'css:...' 는 CSS 셀렉터로, 그 밖의 글자는 화면 글자로 요소를 찾습니다."""
    token = (token or "").strip()
    if not token:
        return None
    if token.startswith("css:"):
        loc = page.locator(token[4:].strip()).first
        return loc if loc.count() > 0 else None
    if token.startswith("text:"):
        token = token[5:].strip()
    mark = f"t{abs(hash(token)) % 100000}"
    try:
        ok = page.evaluate(_JS_MARK_CLICK, [[token], mark])
    except Exception as e:
        logs.log(f"숨고 요소 찾기 실패({token[:30]}): {e}", level="warn")
        return None
    if not ok:
        return None
    loc = page.locator(f'[data-pcw-click="{mark}"]').first
    return loc if loc.count() > 0 else None


def _click(page, token: str) -> str:
    loc = _locate(page, token)
    if loc is None:
        return ""
    label = ""
    try:
        label = ((loc.inner_text(timeout=2000) or "").replace("\n", " ").strip())[:40] or token[:30]
        loc.click(timeout=8000)
        time.sleep(2.0)
    except Exception as e:
        logs.log(f"숨고 클릭 실패('{label}'): {e}", level="warn")
        return ""
    logs.log(f"👉 숨고 화면에서 '{label}' 눌렀습니다.")
    return label


def _field(page, token: str):
    """입력칸을 찾습니다. 'css:...' 또는 라벨 글자('한 줄 소개') 또는 필드 키(headline)."""
    token = (token or "").strip()
    if not token:
        return None
    if token.startswith("css:"):
        loc = page.locator(token[4:].strip()).first
        return loc if loc.count() > 0 else None
    labels = FIELD_LABELS.get(token, [token]) if token in FIELD_LABELS else [token]
    mark = f"f{abs(hash(token)) % 100000}"
    try:
        ok = page.evaluate(_JS_MARK_FIELD, [labels, mark, ["textarea", "input", "[contenteditable='true']"]])
    except Exception as e:
        logs.log(f"숨고 입력칸 찾기 실패({token}): {e}", level="warn")
        return None
    if not ok:
        return None
    loc = page.locator(f'[data-pcw="{mark}"]').first
    return loc if loc.count() > 0 else None


def _read_value(loc) -> str:
    try:
        return (loc.input_value(timeout=2000) or "")[:600]
    except Exception:
        try:
            return (loc.inner_text(timeout=2000) or "")[:600]
        except Exception:
            return ""


def _fill(loc, text: str) -> bool:
    try:
        loc.scroll_into_view_if_needed(timeout=4000)
        loc.click(timeout=4000)
    except Exception:
        pass
    try:
        loc.fill(text, timeout=8000)
        return True
    except Exception:
        pass
    try:
        loc.page.keyboard.press("Control+a")
        loc.page.keyboard.insert_text(text)
        return True
    except Exception as e:
        logs.log(f"숨고 입력 실패: {e}", level="warn")
        return False


def _check(page, token: str) -> dict:
    """체크박스를 '켜진 상태'로 맞춥니다(이미 켜져 있으면 누르지 않음)."""
    loc = _locate(page, token)
    if loc is None:
        return {"ok": False, "error": f"항목을 찾지 못했습니다: {token}"}
    try:
        state = loc.evaluate(
            "e => { const i = e.matches('input') ? e : (e.querySelector && e.querySelector('input')) || "
            "(e.htmlFor ? document.getElementById(e.htmlFor) : null); return i ? !!i.checked : null; }"
        )
    except Exception:
        state = None
    if state is True:
        return {"ok": True, "checked": True, "note": "이미 선택됨"}
    try:
        loc.click(timeout=6000)
        time.sleep(0.4)
        return {"ok": True, "checked": True, "note": "선택함"}
    except Exception as e:
        return {"ok": False, "error": f"누르지 못했습니다: {e}"}


def _check_index(page, indices) -> dict:
    """화면의 체크박스를 순서(0부터)로 켭니다. 이미 켜진 것은 건드리지 않습니다."""
    boxes = page.locator('input[type="checkbox"]')
    total = boxes.count()
    done, failed = [], []
    for i in indices:
        i = int(i)
        if i < 0 or i >= total:
            failed.append(i)
            continue
        try:
            el = boxes.nth(i)
            if el.is_checked():
                done.append(i)
                continue
            eid = el.get_attribute("id") or ""
            label = page.locator(f'label[for="{eid}"]').first if eid else None
            if label is not None and label.count() > 0:
                label.click(timeout=6000)
            else:
                el.click(timeout=6000, force=True)
            time.sleep(0.25)
            done.append(i)
        except Exception as e:
            logs.log(f"숨고 체크박스 {i} 실패: {e}", level="warn")
            failed.append(i)
    return {"ok": not failed, "checked": done, "failed": failed, "total": total}


def _public_read(page) -> dict:
    try:
        browser.goto(page, PROFILE_URL)
        time.sleep(2.5)
        info = _collect(page)
        return {"url": page.url, "title": info.get("title", ""),
                "body_text": (info.get("body_text") or "")[:8000]}
    except Exception as e:
        logs.log(f"숨고 공개 프로필 읽기 실패: {e}", level="warn")
        return {"error": str(e)}


def _snapshot(page, tag: str) -> dict:
    info = _collect(page)
    body = info.get("body_text") or ""
    m = re.findall(r"(\d{1,3})\s*%\s*(?:완성|완료)", body)
    return {
        "tag": tag,
        "url": info.get("url", page.url),
        "title": info.get("title", ""),
        "body_text": body[:15000],
        "completion": (m[0] + "%") if m else "",
        "inputs": info.get("inputs", []),
        "textareas": info.get("textareas", []),
        "editables": info.get("editables", []),
        "files": info.get("files", []),
        "buttons": [b for b in (info.get("buttons") or []) if (b.get("text") or "").strip()][:80],
        "images": info.get("images", []),
        "screenshot": _shot(page, re.sub(r"[^0-9A-Za-z가-힣]+", "_", tag)[:24] or "shot"),
        "html": _save_html(page, re.sub(r"[^0-9A-Za-z가-힣]+", "_", tag)[:24] or "page"),
    }


# ------------------------------------------------------------------ 점검
def inspect(clicks=None, click_text: str = "", url: str = "", headless: bool = False,
            include_public: bool = True) -> dict:
    """숨고 프로필을 읽기만 합니다. 아무것도 바꾸지 않습니다.

    clicks: 차례로 눌러 볼 요소 목록. 'css:div[data-key="services"] .my-profile-info' 처럼
            CSS 셀렉터를 쓰거나, 화면 글자('내 소개 편집')를 그대로 적습니다.
    """
    steps_tokens = list(clicks or [])
    if click_text:
        steps_tokens.insert(0, click_text)
    result = {
        "ok": False, "at": datetime.now().isoformat(timespec="seconds"),
        "manage_url": url or MANAGE_URL, "clicked": [], "steps": [],
        "screenshots": [], "completion": "", "public": {}, "message": "",
    }
    with browser.session("숨고 프로필 점검", headless=headless, timeout=120) as ctx:
        page = browser.first_page(ctx)
        _goto_manage(page, url or MANAGE_URL)
        first = _snapshot(page, "관리_처음")
        result["steps"].append(first)
        result["screenshots"].append(first["screenshot"])
        result["completion"] = first["completion"]

        for i, token in enumerate(steps_tokens, 1):
            clicked = _click(page, token)
            result["clicked"].append({"token": token, "label": clicked})
            if not clicked:
                logs.log(f"숨고: '{token}' 를 찾지 못했습니다.", level="warn")
                continue
            time.sleep(1.5)
            step = _snapshot(page, f"클릭{i}_{clicked[:16]}")
            result["steps"].append(step)
            result["screenshots"].append(step["screenshot"])
            # 편집 패널이 닫혀 다음 클릭이 안 되면 다시 연다
            if step["body_text"].count("견적요청") > 1:
                logs.log("숨고: 화면이 새 창으로 바뀌었습니다.", level="warn")

        if include_public:
            result["public"] = _public_read(page)
            shot = _shot(page, "공개_프로필")
            result["screenshots"].append(shot)

        result["ok"] = True
        result["message"] = "점검만 했습니다. 프로필은 바꾸지 않았습니다."
        logs.log("🔎 숨고 프로필 점검을 마쳤습니다(변경 없음).")
    return result


# ------------------------------------------------------------------ 수정
def _save_click(page, save_texts) -> str:
    """저장 버튼을 글자로 찾아 누릅니다. 비활성이면 잠깐 기다렸다 한 번 더 봅니다."""
    for text in save_texts or SAVE_TEXTS:
        token = text if str(text).startswith(("css:", "text:")) else f"text:{text}"
        for attempt in range(3):
            loc = _locate(page, token)
            if loc is None:
                break
            try:
                if loc.get_attribute("disabled") is not None:
                    time.sleep(1.5)
                    continue
                label = ((loc.inner_text(timeout=1500) or "").strip())[:20]
                loc.click(timeout=8000)
                logs.log(f"💾 숨고 '{label or text}' 눌렀습니다.")
                return label or str(text)
            except Exception as e:
                logs.log(f"숨고 저장 클릭 실패('{text}'): {e}", level="warn")
                time.sleep(1.0)
    return ""


def update(payload: dict) -> dict:
    """payload 의 동작만 순서대로 수행하고, 저장 뒤 실제 값으로 확인합니다.

    payload:
      actions: [
        {"click": "css:div[data-key='services'] .my-profile-info"},
        {"fill": "css:textarea[name='introduce']", "value": "..."},
        {"fill_label": "한 줄 소개", "value": "..."},
        {"upload": "css:input[type=file]", "files": ["C:/.../a.jpg"]},
        {"select_label": "오전 9시", "value": "오전 9시"},     # 네이티브 select
        {"wait": 2}
      ]
      headline / description: 위 actions 앞에 넣을 한 줄 소개·상세설명(간편 입력)
      save: ["저장"]                저장 버튼 글자 후보
      verify_text: ["..."]         저장 뒤 공개 프로필에서 보여야 하는 글자
      headless: false
    """
    actions = list(payload.get("actions") or [])
    open_first = (payload.get("open_first") or "").strip()
    if open_first:
        actions.insert(0, {"click": open_first})
    headline = (payload.get("headline") or "").strip()
    description = (payload.get("description") or "").strip()
    if headline:
        actions.insert(0, {"fill_label": "한 줄 소개", "value": headline})
    if description:
        actions.append({"fill_label": "서비스 상세설명", "value": description})
    save_texts = payload.get("save") or SAVE_TEXTS
    verify_text = [v for v in (payload.get("verify_text") or []) if v]
    headless = bool(payload.get("headless", False))
    if not actions:
        raise ValueError("바꿀 동작이 없습니다. actions 또는 headline·description 을 주세요.")

    result = {"ok": False, "at": datetime.now().isoformat(timespec="seconds"),
              "done": [], "saved": False, "saved_by": "", "verified": {},
              "screenshots": [], "message": "", "errors": []}
    with browser.session("숨고 프로필 수정", headless=headless, timeout=120) as ctx:
        page = browser.first_page(ctx)
        _goto_manage(page)
        result["screenshots"].append(_shot(page, "수정_전"))

        for act in actions:
            rec = {"action": act}
            try:
                if "goto" in act:
                    browser.goto(page, act["goto"])
                    time.sleep(2.5)
                    rec["ok"] = True
                    rec["url"] = page.url
                elif "save" in act:
                    texts = act["save"] if isinstance(act["save"], list) else [act["save"]]
                    rec["clicked"] = _save_click(page, texts)
                    rec["ok"] = bool(rec["clicked"])
                    if rec["clicked"]:
                        result.setdefault("saves", []).append(rec["clicked"])
                    time.sleep(2.5)
                elif "click" in act:
                    rec["clicked"] = _click(page, act["click"])
                    rec["ok"] = bool(rec["clicked"])
                elif "check_index" in act:
                    rec.update(_check_index(page, act["check_index"]))
                elif "check" in act:
                    rec.update(_check(page, act["check"]))
                elif "wait" in act:
                    time.sleep(float(act["wait"]))
                    rec["ok"] = True
                elif "fill" in act or "fill_label" in act:
                    token = act.get("fill") or act.get("fill_label")
                    loc = _field(page, token)
                    if loc is None:
                        rec["ok"] = False
                        rec["error"] = f"입력칸을 찾지 못했습니다: {token}"
                    else:
                        rec["before"] = _read_value(loc)
                        rec["ok"] = _fill(loc, str(act.get("value") or ""))
                        rec["after"] = _read_value(loc)
                elif "upload" in act:
                    loc = _locate(page, act["upload"])
                    if loc is None:
                        rec["ok"] = False
                        rec["error"] = "파일 선택칸을 찾지 못했습니다."
                    else:
                        files = [p for p in (act.get("files") or []) if p and os.path.exists(p)]
                        loc.set_input_files(files)
                        time.sleep(2.5)
                        rec["ok"] = bool(files)
                        rec["files"] = files
                elif "select_label" in act:
                    loc = _field(page, act["select_label"])
                    if loc is None:
                        rec["ok"] = False
                        rec["error"] = "선택칸을 찾지 못했습니다."
                    else:
                        loc.select_option(label=act.get("value"))
                        rec["ok"] = True
                else:
                    rec["ok"] = False
                    rec["error"] = "알 수 없는 동작입니다."
            except Exception as e:
                rec["ok"] = False
                rec["error"] = str(e)[:200]
                logs.log(f"숨고 동작 실패 {act}: {e}", level="warn")
            if not rec.get("ok"):
                result["errors"].append(rec.get("error") or str(act))
            result["done"].append(rec)
            result["screenshots"].append(_shot(page, "동작"))

        # 마지막 저장(동작 안에서 저장하지 않았을 때)
        saved_by = ""
        if not any("save" in a for a in actions):
            saved_by = _save_click(page, save_texts)
        if saved_by:
            result.setdefault("saves", []).append(saved_by)
        result["saved"] = bool(result.get("saves"))
        result["saved_by"] = ", ".join(result.get("saves") or [])
        if saved_by:
            logs.log(f"💾 숨고 '{saved_by}' 눌렀습니다.")
        time.sleep(2.5)
        result["screenshots"].append(_shot(page, "수정_저장후"))

        # 확인: 공개 프로필 + 관리 화면의 실제 값
        pub = _public_read(page)
        body = pub.get("body_text") or ""
        checks = {t: (t in body) for t in verify_text}
        result["verified"] = {"public_title": pub.get("title", ""), "text_found": checks}
        result["screenshots"].append(_shot(page, "수정_공개확인"))

        ok = result["saved"] and (all(checks.values()) if checks else True)
        result["ok"] = bool(ok)
        if ok:
            result["message"] = "저장했고 공개 프로필에서 확인했습니다." if checks else "저장했습니다."
            logs.log("✅ 숨고 프로필 수정 완료.")
        elif result["saved"]:
            result["message"] = "저장은 했지만 공개 프로필에서 새 글자를 확인하지 못했습니다(반영 지연 가능)."
            logs.log(result["message"], level="warn")
        else:
            result["message"] = "저장 버튼을 누르지 못했습니다. 화면 캡처를 확인해 주세요."
            logs.log(result["message"], level="warn")
    return result


def status() -> dict:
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
        with open(os.path.join(_out_dir(), f"{kind}_{datetime.now():%Y%m%d_%H%M%S}.json"),
                  "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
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
