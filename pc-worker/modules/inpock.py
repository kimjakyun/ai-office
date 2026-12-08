"""인포크링크(link.inpock.co.kr) 블록 목록 조회 · 새 링크 블록 추가 · 기존 블록 링크 수정.

공개 페이지: https://link.inpock.co.kr/{handle}   (예: free816623 · 유자몽만물)
관리 화면   : https://link.inpock.co.kr/admin
  · 블록 목록  /admin
  · 링크 추가  /admin/block/link/post
  · 링크 수정  /admin/block/link/edit?link_id={블록 id}

읽기는 두 갈래
  1) 공개 JSON  https://link-rest.inpock.co.kr/v2/users/{handle}/public  ← 로그인 없이 읽힘(가장 안전)
  2) 관리 화면 (로그인 필요) — 쓰기(추가·수정)는 이 화면을 브라우저로 조작합니다.

쓰기는 되돌리기 어려운 일(공개 페이지에 바로 보임)이라 **기본이 미리보기(dry_run=True)** 입니다.
  - 미리보기: 입력칸을 채워 보고 화면만 확인합니다. 저장 버튼은 누르지 않습니다.
  - 실제 등록/수정: dry_run=False 로 부를 때만 저장하고, 저장 뒤 공개 JSON에서 실제로 바뀌었는지 확인합니다.

비밀번호는 코드에 넣지 않습니다. (설정 config.json 의 inpock.password 또는 브라우저 로그인 세션)
"""
import json
import os
import re
import tempfile
import time
from datetime import datetime

import requests

from . import browser, config, logs, paths

PUBLIC_API = "https://link-rest.inpock.co.kr/v2/users/{handle}/public"
LOGIN_URL = "https://link.inpock.co.kr/user/login"
ADMIN_URL = "https://link.inpock.co.kr/admin"
POST_URL = "https://link.inpock.co.kr/admin/block/link/post"
EDIT_URL = "https://link.inpock.co.kr/admin/block/link/edit?link_id={link_id}"
PUBLIC_PAGE = "https://link.inpock.co.kr/{handle}"
OUT_DIR = os.path.join(paths.OUTPUT_DIR, "inpock")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")


# ---------------------------------------------------------------- 설정
def _cfg() -> dict:
    return (config.load_config() or {}).get("inpock") or {}


def handle() -> str:
    return str(_cfg().get("handle") or "free816623").strip()


def _password() -> str:
    return str(_cfg().get("password") or "")


def _username() -> str:
    return str(_cfg().get("username") or "").strip()


def _stamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def _save(name: str, data) -> str:
    try:
        os.makedirs(OUT_DIR, exist_ok=True)
        path = os.path.join(OUT_DIR, f"{_stamp()}_{name}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return path
    except Exception as e:
        logs.log(f"인포크 근거 저장 실패: {e}", level="warn")
        return ""


# ---------------------------------------------------------------- 블록 읽기 (공개 JSON)
def normalize_block(raw: dict) -> dict:
    """공개 JSON 의 블록 하나를 화면에서 쓰기 좋은 모양으로 바꿉니다."""
    raw = raw or {}
    title = str(raw.get("title") or "")
    num = ""
    m = re.match(r"^\s*#?(\d{1,3})(?:\s*[\.\)\-번]\s*|\s+)", title)
    if m:
        num = m.group(1)
    image = str(raw.get("image") or "")
    if image.startswith("images/"):
        image = "https://link.inpock.co.kr/" + image
    return {
        "id": str(raw.get("id") or ""),
        "number": num,
        "type": str(raw.get("block_type") or ""),
        "title": title,
        "url": str(raw.get("url") or ""),
        "image": image,
        "style": str(raw.get("style") or ""),
        "is_open": raw.get("is_open"),
        "is_fixation": raw.get("is_fixation"),
    }


def fetch_public(handle_name: str = "") -> dict:
    """공개 JSON 으로 블록 목록을 읽습니다(로그인 불필요)."""
    name = (handle_name or handle()).strip()
    url = PUBLIC_API.format(handle=name)
    resp = requests.get(url, headers={"User-Agent": UA, "Accept": "application/json"}, timeout=20)
    resp.raise_for_status()
    data = resp.json()
    blocks = [normalize_block(b) for b in (data.get("blocks") or [])]
    design = ((data.get("user") or {}).get("design") or {})
    return {
        "ok": True,
        "handle": name,
        "page": PUBLIC_PAGE.format(handle=name),
        "title": design.get("title", ""),
        "count": len(blocks),
        "blocks": blocks,
    }


def blocks(handle_name: str = "") -> dict:
    try:
        res = fetch_public(handle_name)
        _save("blocks", res)
        return res
    except Exception as e:
        logs.log(f"인포크 블록 읽기 실패: {e}", level="warn")
        return {"ok": False, "handle": handle_name or handle(),
                "message": f"인포크 공개 목록을 읽지 못했습니다: {e}", "blocks": [], "count": 0}


def find_block(number: str = "", link_id: str = "", title: str = "") -> dict | None:
    """번호(103) · 블록 id · 제목 일부로 블록 하나를 찾습니다."""
    res = blocks()
    for b in res.get("blocks", []):
        if link_id and b["id"] == str(link_id):
            return b
        if number and b["number"] == str(number).strip():
            return b
        if title and title in b["title"]:
            return b
    return None


# ---------------------------------------------------------------- 로그인 상태
def _logged_in(page) -> bool:
    """로그인 화면이 아니고, 관리 화면 글자(로그아웃·베이직 플랜)가 보이면 로그인된 것으로 봅니다."""
    url = (page.url or "").lower()
    if "/user/login" in url or url.rstrip("/").endswith("/login"):
        return False
    try:
        text = page.inner_text("body")[:4000]
    except Exception:
        text = ""
    return ("로그아웃" in text) or ("베이직 플랜" in text) or ("블록 리스트" in text)


def status(headless: bool = True) -> dict:
    """관리 화면에 로그인돼 있는지 확인합니다(세션은 이 PC 브라우저 프로필에 남아 있음)."""
    out = {"ok": False, "handle": handle(), "page": PUBLIC_PAGE.format(handle=handle()),
           "checked_at": datetime.now().isoformat(timespec="seconds")}
    try:
        pub = blocks()
        out["block_count"] = pub.get("count", 0)
    except Exception:
        pass
    try:
        with browser.session("인포크 확인", headless=headless, timeout=20) as ctx:
            page = browser.first_page(ctx)
            browser.goto(page, ADMIN_URL, wait="domcontentloaded")
            page.wait_for_timeout(2500)
            ok = _logged_in(page)
            out.update({"ok": True, "logged_in": ok, "url": page.url})
            if ok:
                logs.log("✅ 인포크링크 관리자 로그인됨")
            else:
                out["message"] = ("인포크 관리자에 로그인이 필요합니다. [로그인 창 열기]로 한 번 로그인해 주시면 "
                                  "그 세션으로 계속 씁니다.")
                logs.log("⚠️ 인포크링크 관리자 로그인이 풀려 있습니다.", level="warn")
            return out
    except browser.BrowserBusy as e:
        return {**out, "error": str(e), "message": str(e)}
    except Exception as e:
        msg = str(e)
        return {**out, "error": msg[:220], "message": msg[:220]}


def _ensure_login(page, wait_min: int = 0) -> dict:
    """관리 화면에 들어가 로그인 여부를 확인합니다. 필요하면 (설정의 아이디·비밀번호로) 로그인합니다."""
    browser.goto(page, ADMIN_URL, wait="domcontentloaded")
    page.wait_for_timeout(2000)
    if _logged_in(page):
        return {"ok": True, "logged_in": True}
    username, password = _username(), _password()
    if username and password:
        done = _submit_login(page, username, password)
        if done.get("ok"):
            return done
        return done
    if wait_min > 0:
        browser.goto(page, LOGIN_URL, wait="domcontentloaded")
        logs.log("🔐 인포크링크 로그인 창을 열었습니다. 노트북 화면에서 직접 로그인해 주세요. (비밀번호는 저장하지 않습니다)")
        end = time.time() + wait_min * 60
        while time.time() < end:
            if _logged_in(page):
                logs.log("✅ 인포크링크 로그인 확인됨")
                return {"ok": True, "logged_in": True, "manual": True}
            page.wait_for_timeout(2000)
        return {"ok": False, "need": "login",
                "message": "인포크링크 로그인이 확인되지 않았습니다. 화면에서 직접 로그인해 주세요."}
    return {"ok": False, "need": "login",
            "message": ("인포크 관리자에 로그인이 필요합니다. [로그인 창 열기]를 눌러 한 번 로그인하시거나, "
                        "설정에 아이디·비밀번호를 넣어 주세요.")}


def _submit_login(page, username: str, password: str) -> dict:
    try:
        browser.goto(page, LOGIN_URL, wait="domcontentloaded")
        page.wait_for_timeout(1500)
        user_box = None
        for sel in ("input[autocomplete='username']", "input[type='text']"):
            loc = page.locator(sel).first
            if loc.count() > 0 and loc.is_visible():
                user_box = loc
                break
        pass_box = page.locator("input[type='password']").first
        if user_box is None or pass_box.count() == 0:
            return {"ok": False, "need": "selector",
                    "message": "인포크 로그인 입력칸을 찾지 못했습니다.",
                    "screenshot": browser.shot(page, "inpock_login_form")}
        user_box.click()
        user_box.fill(username)
        pass_box.click()
        pass_box.fill(password)
        for sel in ("button:has-text('로그인')", "button[type='submit']"):
            btn = page.locator(sel).first
            if btn.count() > 0 and btn.is_visible():
                btn.click()
                break
        page.wait_for_timeout(3500)
        ok = _logged_in(page)
        logs.log(("✅ 인포크링크 로그인 완료" if ok else "⚠️ 인포크링크 로그인 실패 — 아이디·비밀번호를 확인해 주세요."),
                 level="info" if ok else "warn")
        if not ok:
            return {"ok": False, "need": "login",
                    "message": "인포크링크 로그인에 실패했습니다. 아이디·비밀번호를 확인해 주세요.",
                    "screenshot": browser.shot(page, "inpock_login_failed")}
        return {"ok": True, "logged_in": True, "auto": True}
    except Exception as e:
        return {"ok": False, "error": str(e)[:220]}


def login(wait_min: int = 10, headless: bool = False) -> dict:
    """로그인 창을 열고 사장님이 직접 로그인할 시간을 줍니다(비밀번호 저장 없음)."""
    with browser.session("인포크 로그인", headless=headless, timeout=30) as ctx:
        page = browser.first_page(ctx)
        browser.goto(page, LOGIN_URL, wait="domcontentloaded")
        page.wait_for_timeout(1500)
        username, password = _username(), _password()
        if username and password:
            res = _submit_login(page, username, password)
            return res
        logs.log("🔐 인포크링크 로그인 창을 열었습니다. 노트북 화면에서 직접 로그인해 주세요.")
        end = time.time() + max(1, wait_min) * 60
        while time.time() < end:
            if _logged_in(page):
                return {"ok": True, "logged_in": True, "manual": True}
            page.wait_for_timeout(2000)
        return {"ok": False, "need": "login",
                "message": f"{wait_min}분 안에 로그인이 확인되지 않았습니다."}


# ---------------------------------------------------------------- 화면 조작 도우미
def _wait_form(page, timeout_s: float = 10) -> bool:
    """수정 화면은 값이 늦게 채워집니다. 주소·제목 칸에 값이 들어올 때까지 기다립니다."""
    end = time.time() + timeout_s
    while time.time() < end:
        try:
            url_val = page.locator("input[name='url']").first.input_value()
            title_val = page.locator("textarea[name='title']").first.input_value()
            if url_val or title_val:
                return True
        except Exception:
            pass
        page.wait_for_timeout(500)
    return False


def _fill(page, url: str = "", title: str = "") -> dict:
    got = {}
    if url:
        box = page.locator("input[name='url']").first
        box.click()
        box.fill(url)
        got["url"] = box.input_value()
    if title:
        box = page.locator("textarea[name='title']").first
        box.click()
        box.fill(title)
        got["title"] = box.input_value()
    return got


def _upload_image(page, image_path: str) -> dict:
    """이미지 파일을 올리고 자르기 창에서 [선택]을 누릅니다."""
    path = image_path
    tmp = None
    if str(image_path).lower().startswith("http"):
        resp = requests.get(image_path, headers={"User-Agent": UA}, timeout=30)
        resp.raise_for_status()
        suffix = os.path.splitext(image_path.split("?")[0])[1] or ".jpg"
        fd, tmp = tempfile.mkstemp(suffix=suffix)
        with os.fdopen(fd, "wb") as f:
            f.write(resp.content)
        path = tmp
    try:
        if not os.path.exists(path):
            return {"ok": False, "message": f"이미지 파일이 없습니다: {path}"}
        inputs = page.locator("input[type='file']")
        if inputs.count() == 0:
            return {"ok": False, "message": "이미지 올리는 칸을 찾지 못했습니다.",
                    "screenshot": browser.shot(page, "inpock_no_file_input")}
        inputs.first.set_input_files(path)
        page.wait_for_timeout(2500)
        crop = None
        for sel in ("button:has-text('선택')", "button:has-text('이미지 자르기 선택')",
                    "button:has-text('적용')", "button:has-text('확인')"):
            loc = page.locator(sel).first
            if loc.count() > 0 and loc.is_visible():
                crop = loc
                break
        if crop is not None:
            crop.click()
            page.wait_for_timeout(2000)
        return {"ok": True, "file": os.path.basename(path), "cropped": crop is not None}
    except Exception as e:
        return {"ok": False, "message": f"이미지 올리기 실패: {e}",
                "screenshot": browser.shot(page, "inpock_upload_failed")}
    finally:
        if tmp and os.path.exists(tmp):
            try:
                os.remove(tmp)
            except Exception:
                pass


def _click_save(page, label: str) -> bool:
    for sel in (f"button:has-text('{label}')", "button[type='submit']"):
        try:
            loc = page.locator(sel).first
            if loc.count() > 0 and loc.is_visible() and not loc.is_disabled():
                loc.click()
                page.wait_for_timeout(3000)
                return True
        except Exception:
            continue
    return False


def _verify(expected_url: str = "", expected_title: str = "", link_id: str = "",
            number: str = "", timeout_s: float = 20) -> dict:
    """저장 뒤 공개 JSON 에서 실제로 반영됐는지 확인합니다."""
    end = time.time() + timeout_s
    last = {}
    while time.time() < end:
        try:
            res = blocks()
            for b in res.get("blocks", []):
                if link_id and b["id"] != str(link_id):
                    continue
                if number and b["number"] != str(number):
                    continue
                if not link_id and not number and expected_url and b["url"] != expected_url:
                    continue
                last = b
                if expected_url and b["url"] != expected_url:
                    break
                if expected_title and b["title"] != expected_title:
                    break
                return {"ok": True, "verified": True, "block": b}
        except Exception:
            pass
        time.sleep(2)
    return {"ok": False, "verified": False, "block": last,
            "message": "저장은 눌렀지만 공개 페이지에서 확인되지 않았습니다. 인포크 관리 화면을 열어 확인해 주세요."}


# ---------------------------------------------------------------- 추가
def add(title: str, url: str, image_path: str = "", style: str = "",
        dry_run: bool = True, headless: bool = False, wait_min: int = 0) -> dict:
    """새 링크 블록을 추가합니다. dry_run=True 면 저장하지 않습니다."""
    title = (title or "").strip()
    url = (url or "").strip()
    if not title:
        raise ValueError("블록 제목을 넣어 주세요.")
    if not re.match(r"^https?://", url):
        raise ValueError("연결할 주소는 http:// 또는 https:// 로 시작해야 합니다.")
    with browser.session("인포크 블록 추가", headless=headless, timeout=30) as ctx:
        page = browser.first_page(ctx)
        ready = _ensure_login(page, wait_min=wait_min)
        if not ready.get("ok"):
            return ready
        browser.goto(page, POST_URL, wait="domcontentloaded")
        page.wait_for_timeout(2000)
        if "/user/login" in (page.url or ""):
            return {"ok": False, "need": "login", "message": "로그인이 풀려 추가 화면이 열리지 않았습니다."}
        if style:
            for label in ("썸네일", "심플", "카드", "배경"):
                if label == style:
                    try:
                        page.locator(f"button:has-text('{label}')").first.click()
                        page.wait_for_timeout(800)
                    except Exception:
                        pass
        filled = _fill(page, url=url, title=title)
        image_res = {"ok": True, "skipped": True}
        if image_path:
            image_res = _upload_image(page, image_path)
            if not image_res.get("ok"):
                return {"ok": False, **image_res, "filled": filled}

        shot = browser.shot(page, "inpock_add_preview")
        if dry_run:
            return {"ok": True, "dry_run": True, "saved": False, "filled": filled,
                    "image": image_res, "screenshot": shot, "url": page.url,
                    "message": "미리보기입니다. 화면에 입력만 했고 저장하지 않았습니다."}

        if not _click_save(page, "추가 완료"):
            return {"ok": False, "need": "selector",
                    "message": "[추가 완료] 버튼을 누르지 못했습니다(필수 칸이 비었을 수 있습니다).",
                    "screenshot": browser.shot(page, "inpock_add_stuck"),
                    "filled": filled, "image": image_res}
        time.sleep(1.5)
        check = _verify(expected_url=url, expected_title=title)
        _save("add", {"title": title, "url": url, "image": image_res, "verify": check})
        logs.log(("✅ 인포크 블록 추가: " if check.get("verified") else "⚠️ 인포크 블록 추가 확인 실패: ") + title)
        return {"ok": check.get("verified", False), "saved": True, "filled": filled,
                "image": image_res, "screenshot": shot, **check}


# ---------------------------------------------------------------- 수정
def update(number: str = "", link_id: str = "", url: str = "", title: str = "",
           image_path: str = "", dry_run: bool = True, headless: bool = False,
           wait_min: int = 0) -> dict:
    """기존 블록의 링크(또는 제목·이미지)를 바꿉니다. 번호(예: 104)나 블록 id 로 찾습니다."""
    if not (url or title or image_path):
        raise ValueError("바꿀 값(주소·제목·이미지)을 하나 이상 넣어 주세요.")
    if url and not re.match(r"^https?://", url):
        raise ValueError("연결할 주소는 http:// 또는 https:// 로 시작해야 합니다.")
    target = find_block(number=number, link_id=link_id)
    if not target:
        return {"ok": False, "message": f"인포크에서 그 블록을 찾지 못했습니다(번호 {number or link_id}).",
                "hint": "블록 목록을 먼저 불러와 번호를 확인해 주세요."}
    if number and not link_id:
        link_id = target["id"]

    with browser.session("인포크 블록 수정", headless=headless, timeout=30) as ctx:
        page = browser.first_page(ctx)
        ready = _ensure_login(page, wait_min=wait_min)
        if not ready.get("ok"):
            return ready
        browser.goto(page, EDIT_URL.format(link_id=link_id), wait="domcontentloaded")
        page.wait_for_timeout(1500)
        if not _wait_form(page, 12):
            return {"ok": False, "need": "selector",
                    "message": "수정 화면의 주소·제목 칸이 채워지지 않았습니다. 화면을 확인해 주세요.",
                    "screenshot": browser.shot(page, "inpock_edit_empty"), "block": target}
        filled = _fill(page, url=url, title=title)
        image_res = {"ok": True, "skipped": True}
        if image_path:
            image_res = _upload_image(page, image_path)
            if not image_res.get("ok"):
                return {"ok": False, **image_res, "block": target}
        shot = browser.shot(page, "inpock_edit_preview")

        non_field_changed = False
        if not (url or title):
            non_field_changed = True   # 이미지만 바꾸는 경우

        if dry_run:
            return {"ok": True, "dry_run": True, "saved": False, "block": target,
                    "filled": filled, "image": image_res, "screenshot": shot, "url": page.url,
                    "message": "미리보기입니다. 입력칸만 채웠고 저장하지 않았습니다."}

        if not _click_save(page, "수정 완료"):
            return {"ok": False, "need": "selector",
                    "message": "[수정 완료] 버튼을 누르지 못했습니다. 바뀐 값이 없으면 버튼이 꺼져 있습니다.",
                    "screenshot": browser.shot(page, "inpock_edit_stuck"), "block": target}
        time.sleep(1.5)
        check = _verify(expected_url=url, expected_title=title, link_id=link_id)
        _save("update", {"before": target, "url": url, "title": title, "image": image_res,
                         "verify": check})
        logs.log(("✅ 인포크 블록 수정: " if check.get("verified") else "⚠️ 인포크 블록 수정 확인 실패: ")
                 + (target.get("title") or link_id))
        return {"ok": check.get("verified", False), "saved": True, "before": target,
                "filled": filled, "image": image_res, "screenshot": shot, **check}


def replace_links(pairs: list[dict], dry_run: bool = True, headless: bool = False) -> dict:
    """[{number, url}, ...] 를 받아 차례로 수정합니다(예: 104·107번 쿠팡 → 네이버 링크)."""
    out = []
    for pair in pairs or []:
        number = str(pair.get("number") or "").strip()
        url = str(pair.get("url") or "").strip()
        if not number or not url:
            out.append({"number": number, "ok": False, "message": "번호와 주소가 모두 필요합니다."})
            continue
        try:
            res = update(number=number, url=url, dry_run=dry_run, headless=headless)
        except Exception as e:
            res = {"ok": False, "message": str(e)[:200]}
        out.append({"number": number, "url": url, **res})
    return {"ok": all(r.get("ok") for r in out) if out else False, "dry_run": dry_run, "results": out}
