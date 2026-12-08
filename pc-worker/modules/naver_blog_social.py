"""네이버 블로그 이웃 소통 자동화 (댓글 대댓글·이웃 새글 댓글·키워드 이웃하기).

이 모듈이 하는 세 가지
1) reply_my_comments()      내 최근 글에 달린 댓글을 읽고, 답이 없는 댓글에 AI 대댓글을 답니다.
2) comment_neighbor_posts() 이웃 새글(최근 7일, 이웃커넥트)을 읽고, 글 내용을 짚는 AI 댓글을 달고 공감합니다.
3) add_neighbors()          키워드로 검색한 블로거에게 이웃/서로이웃을 신청합니다.

안전장치
- 1회 실행 상한 + 하루 상한(SAFE_CAPS / DAILY_CAPS)을 코드에서 강제합니다. 화면에서 더 크게 넣어도 잘립니다.
- 작업 사이 랜덤 대기(4~9초). 이웃 새글은 '내가 쓴 글이 아닌 글'만 댓글을 답니다.
- 같은 댓글·글·블로거는 data/blog_social_history.json 에 영구 기록해 다시 달지 않습니다.
- dry_run(미리보기) 이면 글을 읽고 AI 댓글만 만들어 보여 주고, 실제로 달지 않습니다.
- 홍보 문구·전화번호·링크가 들어간 댓글은 달지 않습니다(이웃 소통은 광고가 아니어야 합니다).

화면 구조(2026-12 확인, PC blog.naver.com PostView)
- 댓글 목록 : ul.u_cbox_list > li.u_cbox_comment (답글은 div.u_cbox_reply_area 안에 한 번 더)
- 댓글 열기 : a#Comi{logNo} / a.btn_comment
- 본문 댓글 : div.u_cbox_write_area 안의 div.u_cbox_text[contenteditable] → a.u_cbox_btn_upload(등록)
- 답글 달기 : li 안의 a.u_cbox_btn_reply(답글) → 위와 같은 입력칸
- 글 공감   : a.u_likeit_button (class off → on)
- 이웃 새글 : https://section.blog.naver.com/connect/ViewMoreBuddyPosts.naver?blogId={id}
- 이웃 신청 : https://blog.naver.com/BuddyAddFormBridge.naver?blogId={id}
"""
import json
import os
import random
import re
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

from . import ai_writer, browser, config, logs, paths

HISTORY_NAME = "blog_social_history.json"

# 화면에서 몇 건을 넣어도 이 값을 넘지 않습니다(계정 보호).
SAFE_CAPS = {"reply_my": 15, "neighbor_comment": 8, "add_neighbor": 8}
DEFAULT_LIMITS = {"reply_my": 10, "neighbor_comment": 5, "add_neighbor": 5}
DAILY_CAPS = {"reply_my": 20, "neighbor_comment": 12, "add_neighbor": 15}
DELAY_RANGE = (4.0, 9.0)          # 작업 사이 랜덤 대기(초)
MAX_CONSECUTIVE_FAILURES = 3      # 연속 실패가 이만큼 나면 실행을 멈춥니다
DEFAULT_KEYWORDS = ["대전", "유성구", "세종", "에어컨청소", "청소"]
POST_VIEW = "https://blog.naver.com/PostView.naver?blogId={blog_id}&logNo={log_no}"
BLOG_HOME = "https://blog.naver.com/{blog_id}"
BUDDY_POSTS = ("https://section.blog.naver.com/connect/ViewMoreBuddyPosts.naver"
               "?blogId={blog_id}&widgetSeq=1")
BUDDY_ADD = "https://blog.naver.com/BuddyAddFormBridge.naver?blogId={blog_id}"
BLOG_SEARCH = ("https://section.blog.naver.com/Search/Post.naver?pageNo=1&rangeType=ALL"
               "&orderBy=sim&keyword={keyword}")
RSS_URL = "https://rss.blog.naver.com/{blog_id}.xml"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

# 홍보 문구가 섞이면 이웃 소통 댓글로 보내지 않습니다.
PROMO_MARKS = ["010-", "3430-6000", "반짝반짝", "홈케어", "예약 문의", "출장", "견적", "http://", "https://", "naver.me"]


class SocialError(RuntimeError):
    pass


# ------------------------------------------------------------------ 이력 저장
_LOCK = threading.RLock()


def history_path() -> str:
    return os.path.join(paths.DATA_DIR, HISTORY_NAME)


def load_history() -> dict:
    with _LOCK:
        try:
            with open(history_path(), "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                for key in ("replied", "commented", "liked", "neighbors", "runs", "counters"):
                    data.setdefault(key, {} if key != "runs" else [])
                return data
        except Exception:
            pass
        return {"version": 1, "replied": {}, "commented": {}, "liked": {}, "neighbors": {},
                "runs": [], "counters": {}}


def save_history(data: dict) -> dict:
    with _LOCK:
        os.makedirs(paths.DATA_DIR, exist_ok=True)
        data["version"] = 1
        runs = data.get("runs") or []
        data["runs"] = runs[-80:]
        tmp = history_path() + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, history_path())
        return data


def _today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def daily_used(kind: str) -> int:
    return int(((load_history().get("counters") or {}).get(_today()) or {}).get(kind, 0))


def _bump(kind: str, n: int = 1) -> None:
    with _LOCK:
        data = load_history()
        day = (data.setdefault("counters", {})).setdefault(_today(), {})
        day[kind] = int(day.get(kind, 0)) + n
        save_history(data)


def _record(section: str, key: str, value: dict) -> None:
    with _LOCK:
        data = load_history()
        data.setdefault(section, {})[key] = value
        save_history(data)


def _record_run(row: dict) -> None:
    with _LOCK:
        data = load_history()
        data.setdefault("runs", []).append(row)
        save_history(data)


# ------------------------------------------------------------------ 작은 도구
def clamp_limit(limit, kind: str) -> int:
    """화면에서 넣은 값 → 안전 상한 안으로 자릅니다."""
    try:
        n = int(limit)
    except Exception:
        n = DEFAULT_LIMITS.get(kind, 5)
    cap = SAFE_CAPS.get(kind, 5)
    return max(1, min(n, cap))


def remaining_today(kind: str) -> int:
    return max(0, DAILY_CAPS.get(kind, 10) - daily_used(kind))


def _pause(reason: str = "", rng: random.Random | None = None, sleep=None) -> float:
    rng = rng or random
    sec = round(rng.uniform(*DELAY_RANGE), 1)
    logs.log(f"⏳ {sec}초 쉬는 중{f' ({reason})' if reason else ''} — 사람처럼 천천히 합니다.")
    (sleep or time.sleep)(sec)
    return sec


def _fetch_text(url: str, timeout: int = 25) -> str:
    """로그인 없이 읽을 수 있는 공개 페이지(글 목록·RSS)를 가져옵니다."""
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
    for enc in ("utf-8", "cp949", "euc-kr"):
        try:
            return raw.decode(enc)
        except Exception:
            continue
    return raw.decode("utf-8", errors="replace")


def my_recent_posts(blog_id: str, limit: int = 12) -> list[dict]:
    """내 블로그 최근 글 목록(RSS). 로그인 없이 읽으므로 실패해도 안전합니다."""
    limit = max(1, min(int(limit or 12), 30))
    try:
        xml = _fetch_text(RSS_URL.format(blog_id=blog_id))
    except Exception as e:
        logs.log(f"⚠️ 블로그 RSS를 읽지 못했습니다({blog_id}): {e}", level="warn")
        return []
    out, seen = [], set()
    for block in re.findall(r"<item>(.*?)</item>", xml, re.S):
        m_link = re.search(r"<link>(.*?)</link>", block, re.S)
        m_title = re.search(r"<title>(.*?)</title>", block, re.S)
        link = (m_link.group(1) if m_link else "").replace("<![CDATA[", "").replace("]]>", "").strip()
        title = (m_title.group(1) if m_title else "").replace("<![CDATA[", "").replace("]]>", "").strip()
        link = link.split("?")[0]
        m = re.search(r"blog\.naver\.com/([A-Za-z0-9_.\-]+)/(\d+)", link)
        if not m or m.group(2) in seen:
            continue
        seen.add(m.group(2))
        out.append({"blog_id": m.group(1), "log_no": m.group(2), "title": _strip_tags(title),
                    "url": POST_VIEW.format(blog_id=m.group(1), log_no=m.group(2))})
        if len(out) >= limit:
            break
    return out


def _strip_tags(text_value: str) -> str:
    return re.sub(r"<[^>]+>", "", text_value or "").strip()


def _norm_text(text_value: str, limit: int = 1500) -> str:
    """본문을 AI에게 넘길 수 있게 다듬습니다(보이지 않는 문자·빈 줄 정리)."""
    t = (text_value or "").replace("\u200b", "").replace("\ufeff", "")
    t = re.sub(r"[ \t]+\n", "\n", t)
    t = re.sub(r"\n{2,}", "\n", t)
    return t.strip()[:limit]


def _clean_comment(text_value: str, max_len: int = 120) -> str:
    """AI가 준 댓글을 화면에 붙일 수 있는 한 줄로 다듬습니다."""
    text_value = (text_value or "").strip()
    text_value = re.sub(r"```.*?```", " ", text_value, flags=re.S)
    text_value = re.sub(r"https?://\S+", "", text_value)
    text_value = text_value.strip().strip('"').strip("'").strip("“”‘’")
    text_value = re.sub(r"[\r\n\t]+", " ", text_value)
    text_value = re.sub(r"\s{2,}", " ", text_value).strip()
    if len(text_value) > max_len:
        cut = text_value[:max_len]
        for mark in (". ", "! ", "? ", "다.", "요.", "죠."):
            idx = cut.rfind(mark)
            if idx >= max_len * 0.5:
                return cut[:idx + len(mark)].strip()
        return cut.rstrip() + "…"
    return text_value


def looks_like_promo(text_value: str) -> bool:
    low = (text_value or "").replace(" ", "").lower()
    return any(mark.replace(" ", "").lower() in low for mark in PROMO_MARKS)


def _with_promo_guard(build, retries: int = 1) -> str:
    """AI 댓글이 홍보 문구를 담으면 한 번 더 요청하고, 그래도 안 되면 포기합니다."""
    text_value = ""
    for _ in range(retries + 1):
        text_value = build()
        if text_value and not looks_like_promo(text_value):
            return text_value
        logs.log("🙅 홍보 문구가 섞인 댓글이라 다시 씁니다.", level="warn")
    return ""


# ------------------------------------------------------------------ 브라우저 공통
def _is_login_url(url: str) -> bool:
    return "nidlogin" in (url or "") or "nid.naver.com" in (url or "")


def _check_login(page) -> None:
    if _is_login_url(page.url):
        raise browser.NotLoggedIn("네이버 로그인이 필요합니다. 위쪽 [네이버 로그인 / 다시 로그인]을 먼저 눌러 주세요.")


def _assert_logged_in(ctx, page=None) -> None:
    """세션 쿠키로 로그인 여부를 먼저 확인합니다(로그아웃이면 바로 안내)."""
    if browser.naver_cookies_logged_in(ctx):
        return
    if page is not None and _is_login_url(page.url):
        pass
    raise browser.NotLoggedIn("네이버 로그인이 필요합니다. 위쪽 [네이버 로그인 / 다시 로그인]을 먼저 눌러 주세요.")


def _blocked(page) -> bool:
    try:
        body = page.inner_text("body")[:3000]
    except Exception:
        return False
    marks = ["자동화된 요청", "비정상적인 접근", "접속이 제한", "일시적으로 제한"]
    return any(m in body for m in marks)


def _open(page, url: str, wait: int = 1500) -> None:
    browser.goto(page, url)
    page.wait_for_timeout(wait)
    _check_login(page)


COMMENT_JS = r"""
() => {
  const rows = [];
  document.querySelectorAll('li.u_cbox_comment').forEach(li => {
    const cls = String(li.className || '');
    const m = cls.match(/__comment_(\d+)/);
    const replyArea = li.parentElement ? li.parentElement.closest('div.u_cbox_reply_area') : null;
    let parentNo = '';
    if (replyArea) {
      const p = replyArea.closest('li.u_cbox_comment');
      const pm = p ? String(p.className || '').match(/__comment_(\d+)/) : null;
      parentNo = pm ? pm[1] : '';
    }
    const nameEl = (li.querySelector(':scope > div.u_cbox_comment_box') || li).querySelector('a.u_cbox_name');
    const textEl = (li.querySelector(':scope > div.u_cbox_comment_box') || li).querySelector('span.u_cbox_contents');
    const dateEl = (li.querySelector(':scope > div.u_cbox_comment_box') || li).querySelector('span.u_cbox_date');
    const own = li.querySelector(':scope > div.u_cbox_comment_box');
    const ownerEl = own ? own.querySelector('span.u_cbox_txt_editor') : null;
    const plain = li.innerText || '';
    rows.push({
      no: m ? m[1] : '',
      parentNo: parentNo,
      author: nameEl ? nameEl.innerText.trim() : '',
      text: textEl ? textEl.innerText.trim() : '',
      date: dateEl ? dateEl.innerText.trim() : '',
      isReply: !!replyArea,
      owner: !!ownerEl,
      secret: plain.indexOf('비밀 댓글') >= 0 || plain.indexOf('비밀댓글') >= 0,
      deleted: plain.indexOf('삭제된 댓글') >= 0 || plain.indexOf('작성자에 의해') >= 0,
      secretFlag: cls.indexOf('secret') >= 0,
    });
  });
  return rows;
}
"""

POST_META_JS = r"""
() => {
  const title = (document.title || '').replace(/\s*:\s*네이버 블로그\s*$/, '').trim();
  const sels = ['div.se-main-container', '#postViewArea', 'div.post-view', 'div#post-body'];
  let body = '';
  for (const s of sels) {
    const el = document.querySelector(s);
    if (el && (el.innerText || '').trim().length > 40) { body = el.innerText.trim(); break; }
  }
  if (!body) body = (document.body ? document.body.innerText : '').slice(0, 2000);
  return { title: title, body: body.slice(0, 2000) };
}
"""

FEED_JS = r"""
() => {
  const rows = [];
  document.querySelectorAll('li').forEach(li => {
    const h = li.querySelector('h5 a');
    if (!h) return;
    const links = Array.from(li.querySelectorAll('a'));
    const blogA = links.find(a => /^https:\/\/blog\.naver\.com\/[A-Za-z0-9_.\-]+\/?$/.test(a.href || ''));
    const preview = links
        .filter(a => (a.innerText || '').trim().length > 60)
        .sort((a, b) => b.innerText.length - a.innerText.length)[0];
    const txt = li.innerText || '';
    const dm = txt.match(/\d{4}\.\d{2}\.\d{2}\. \d{2}:\d{2}/);
    if (rows.some(r => r.url === h.href)) return;
    rows.push({
      title: (h.innerText || '').trim(),
      url: h.href,
      blog: blogA ? (blogA.href || '').replace(/\/+$/, '').split('/').pop() : '',
      author: blogA ? (blogA.innerText || '').trim() : '',
      date: dm ? dm[0] : '',
      snippet: preview ? (preview.innerText || '').trim() : '',
    });
  });
  return rows;
}
"""

SEARCH_JS = r"""
() => {
  const rows = [];
  document.querySelectorAll('a').forEach(a => {
    const m = (a.href || '').match(/^https:\/\/blog\.naver\.com\/([A-Za-z0-9_.\-]+)\/(\d+)$/);
    if (!m) return;
    const item = a.closest('li, div.item, div.search_list_item, div.detail_box') || a.parentElement;
    const txt = item ? (item.innerText || '') : '';
    if (rows.some(r => r.blog === m[1] && r.log_no === m[2])) return;
    rows.push({ blog: m[1], log_no: m[2], url: a.href,
                title: (a.innerText || '').trim().slice(0, 80),
                block: txt.slice(0, 300) });
  });
  return rows;
}
"""


def _expand_comments(page, log_no: str = "") -> bool:
    """댓글 영역을 엽니다(이미 열려 있으면 그대로)."""
    try:
        if page.locator("div.u_cbox_write_area:visible").count() > 0:
            return True
    except Exception:
        pass
    selectors = []
    if log_no:
        selectors.append(f"a#Comi{log_no}")
    selectors += ["a.btn_comment:visible", "a.btn_write_comment:visible", "a:has-text('댓글 쓰기'):visible"]
    for sel in selectors:
        try:
            loc = page.locator(sel).first
            if loc.count() == 0:
                continue
            loc.scroll_into_view_if_needed(timeout=3000)
            loc.click(timeout=4000)
        except Exception as e:
            logs.log(f"댓글 영역 열기 '{sel}' 실패: {str(e)[:100]}", level="warn")
            continue
        for _ in range(20):
            page.wait_for_timeout(300)
            try:
                if (page.locator("div.u_cbox_write_area:visible").count() > 0
                        or page.locator("ul.u_cbox_list").count() > 0
                        or "첫 댓글" in page.inner_text("body")[:6000]
                        or "댓글을 작성할 수 없" in page.inner_text("body")[:6000]):
                    return True
            except Exception:
                continue
    return False


def _read_comments(page) -> list[dict]:
    try:
        rows = page.evaluate(COMMENT_JS) or []
    except Exception as e:
        logs.log(f"댓글 목록을 읽지 못했습니다: {str(e)[:120]}", level="warn")
        return []
    return [r for r in rows if isinstance(r, dict)]


def _comment_problem(page) -> str:
    """댓글을 달 수 없는 글인지 확인합니다(비밀글·댓글 닫힘 등)."""
    try:
        body = page.inner_text("body")[:8000]
    except Exception:
        return ""
    for mark in ("댓글을 작성할 수 없", "댓글쓰기가 제한", "댓글이 허용되지 않", "댓글 작성이 제한"):
        if mark in body:
            return mark
    return ""


def _visible_write_count(page) -> int:
    try:
        return page.locator("div.u_cbox_text:visible").count()
    except Exception:
        return 0


def _pick_write_location(page, li=None, before: int = 0):
    """입력칸을 고릅니다.

    답글이면 반드시 그 댓글 안쪽 입력칸만 씁니다. 바깥(글 전체) 입력칸으로 새지 않게
    답글칸을 못 찾았을 때는 None 을 돌려주고, 부르는 쪽에서 실패로 처리합니다.
    """
    if li is not None:
        try:
            inner = li.locator("div.u_cbox_text:visible")
            return inner.last if inner.count() > 0 else None
        except Exception:
            return None
    try:
        allw = page.locator("div.u_cbox_text:visible")
        n = allw.count()
        if n == 0:
            return None
        if n > before:               # 새로 생긴 입력칸 = 답글칸
            return allw.nth(n - 1)
        return allw.last
    except Exception:
        return None


def _click_upload(page, li=None) -> bool:
    scopes = [li, page] if li is not None else [page]
    candidates = ["a.u_cbox_btn_upload:visible", "button.u_cbox_btn_upload:visible",
                  "a.u_cbox_btn_register:visible", "button:has-text('등록'):visible",
                  "a:has-text('등록'):visible"]
    for scope in scopes:
        if scope is None:
            continue
        for cand in candidates:
            try:
                loc = scope.locator(cand).last
                if loc.count() == 0 or not loc.is_visible(timeout=800):
                    continue
                loc.click(timeout=4000)
                return True
            except Exception:
                continue
    return False


def _write_comment(page, text: str, li=None, log_no: str = "") -> dict:
    """댓글(또는 답글)을 실제로 등록하고, 화면에 나타났는지 확인합니다."""
    if not text.strip():
        raise SocialError("달 댓글 문구가 비어 있습니다.")
    before = _visible_write_count(page)
    if li is not None:
        clicked = False
        try:
            btn = li.locator("a.u_cbox_btn_reply:visible").last
            if btn.count() > 0:
                btn.scroll_into_view_if_needed(timeout=3000)
                btn.click(timeout=4000)
                clicked = True
                page.wait_for_timeout(900)
        except Exception as e:
            logs.log(f"답글 버튼을 누르지 못했습니다: {str(e)[:100]}", level="warn")
        if not clicked:
            raise SocialError("이 댓글의 [답글] 버튼을 찾지 못했습니다.")
    else:
        _expand_comments(page, log_no)

    box = _pick_write_location(page, li=li, before=before)
    if box is None:
        browser.dump_controls(page)
        browser.shot(page, "블로그소통_입력칸없음")
        raise SocialError("댓글 입력칸을 찾지 못했습니다(로그인 상태·화면 구조 확인 필요).")
    try:
        guide = page.locator("div.u_cbox_guide:visible").first
        if guide.count() > 0 and "로그인" in (guide.inner_text() or ""):
            raise browser.NotLoggedIn("네이버 로그인이 필요합니다. [네이버 로그인 / 다시 로그인]을 먼저 눌러 주세요.")
    except browser.NotLoggedIn:
        raise
    except Exception:
        pass
    box.click(timeout=4000)
    page.wait_for_timeout(250)
    try:
        page.keyboard.insert_text(text)
    except Exception:
        box.fill(text)
    page.wait_for_timeout(400)

    if not _click_upload(page, li=li):
        browser.dump_controls(page)
        browser.shot(page, "블로그소통_등록버튼없음")
        raise SocialError("[등록] 버튼을 찾지 못했습니다(화면 구조 확인 필요).")

    mark = text[:16]
    deadline = time.time() + 15
    while time.time() < deadline:
        page.wait_for_timeout(500)
        try:
            shown = page.evaluate(
                """(t) => Array.from(document.querySelectorAll('span.u_cbox_contents'))
                          .some(e => (e.innerText || '').includes(t))""",
                mark,
            )
        except Exception:
            shown = False
        if shown:
            return {"ok": True}
    browser.shot(page, "블로그소통_등록확인실패")
    raise SocialError("등록을 눌렀지만 화면에 댓글이 보이지 않습니다(확인 필요).")


def _read_post_meta(page) -> dict:
    try:
        return page.evaluate(POST_META_JS) or {}
    except Exception:
        return {}


def _like_post(page) -> str:
    """글 공감을 누릅니다. 이미 눌렀으면 'already'."""
    try:
        btn = page.locator("a.u_likeit_button:visible").first
        if btn.count() == 0:
            return "missing"
        cls = (btn.get_attribute("class") or "")
        if " off" not in cls and "off" not in cls.split():
            return "already"
        btn.scroll_into_view_if_needed(timeout=3000)
        btn.click(timeout=4000)
        page.wait_for_timeout(1200)
        cls2 = (btn.get_attribute("class") or "")
        return "ok" if "on" in cls2.split() else "unverified"
    except Exception as e:
        logs.log(f"공감 클릭 실패: {str(e)[:100]}", level="warn")
        return "failed"


def _blog_id(cfg: dict) -> str:
    return str((cfg.get("naver") or {}).get("blog_id") or "").strip()


def _empty_result(kind: str, dry_run: bool) -> dict:
    return {"ok": True, "kind": kind, "dry_run": bool(dry_run), "started": datetime.now().isoformat(timespec="seconds"),
            "targets": [], "posted": 0, "liked": 0, "skipped": [], "errors": [], "note": ""}


def _finish(res: dict, ok: bool = True, note: str = "") -> dict:
    res["ok"] = ok
    res["ended"] = datetime.now().isoformat(timespec="seconds")
    res["note"] = note or res.get("note", "")
    try:
        _record_run({"kind": res.get("kind"), "at": res["started"], "dry_run": res["dry_run"],
                     "posted": res.get("posted", 0), "targets": len(res.get("targets", [])),
                     "errors": len(res.get("errors", []))})
    except Exception:
        pass
    return res


# ------------------------------------------------------------------ ① 내 글 댓글 → AI 대댓글
def reply_my_comments(limit=10, max_posts=12, dry_run=True, blog_id="", ai=None) -> dict:
    cfg = config.load_config()
    blog_id = (blog_id or _blog_id(cfg)).strip()
    if not blog_id:
        raise ValueError("네이버 블로그 아이디가 설정에 없습니다. [설정]에서 확인해 주세요.")
    want = clamp_limit(limit, "reply_my")
    posts_limit = max(1, min(int(max_posts or 12), 20))
    res = _empty_result("reply_my", dry_run)
    res.update({"blog": blog_id, "limit": want, "posts_plan": posts_limit,
                "posts_checked": 0, "comments_seen": 0})
    budget = min(want, remaining_today("reply_my"))
    if budget <= 0:
        return _finish(res, True, "오늘 대댓글 상한을 이미 채웠습니다.")

    posts = my_recent_posts(blog_id, posts_limit)
    if not posts:
        return _finish(res, False, "최근 글 목록을 읽지 못했습니다(RSS 응답 확인 필요).")

    history = load_history()
    done_keys = set((history.get("replied") or {}).keys())
    failures = 0
    posted = 0
    try:
        with browser.session("네이버 블로그 소통(내 글 댓글)", headless=True) as ctx:
            page = browser.first_page(ctx)
            _assert_logged_in(ctx, page)
            for post in posts:
                if posted >= budget:
                    break
                if failures >= MAX_CONSECUTIVE_FAILURES:
                    res["errors"].append("연속 실패가 많아 여기서 멈췄습니다.")
                    break
                try:
                    _open(page, post["url"], wait=1800)
                    if _blocked(page):
                        raise SocialError("네이버가 자동 접속을 막았습니다(잠시 뒤 다시 시도).")
                    if not _expand_comments(page, post["log_no"]):
                        res["skipped"].append({"post": post["title"], "reason": "댓글 영역을 열지 못함"})
                        continue
                    res["posts_checked"] += 1
                    meta = _read_post_meta(page)
                    post_title = _strip_tags(meta.get("title") or post["title"]) or post["title"]
                    post_excerpt = _norm_text(meta.get("body"), 1200)
                    rows = _read_comments(page)
                    res["comments_seen"] += len(rows)
                    tops = [r for r in rows if not r.get("isReply")]
                    replies = {}
                    for r in rows:
                        if r.get("isReply") and r.get("parentNo"):
                            replies.setdefault(r["parentNo"], []).append(r)
                    for c in tops:
                        if posted >= budget:
                            break
                        no = c.get("no") or ""
                        key = f"{post['blog_id']}:{post['log_no']}:{no}"
                        if not no:
                            continue
                        if c.get("deleted") or c.get("secret") or c.get("secretFlag"):
                            res["skipped"].append({"post": post["title"], "comment_no": no,
                                                   "reason": "비밀·삭제 댓글"})
                            continue
                        if c.get("owner"):
                            continue                      # 내가 쓴 댓글
                        if key in done_keys:
                            res["skipped"].append({"post": post["title"], "comment_no": no,
                                                   "reason": "이미 답글 기록 있음"})
                            continue
                        answered = any(x.get("owner") for x in replies.get(no, []))
                        if answered:
                            res["skipped"].append({"post": post["title"], "comment_no": no,
                                                   "reason": "이미 대댓글 있음"})
                            continue
                        build = lambda c=c: _clean_comment(
                            (ai or ai_writer.generate_comment_reply)(
                                post_title=post_title, post_excerpt=post_excerpt,
                                comment_text=c.get("text", ""), commenter=c.get("author", "")), 120)
                        reply = _with_promo_guard(build)
                        if not reply:
                            res["skipped"].append({"post": post["title"], "comment_no": no,
                                                   "reason": "AI 문구 생성 실패"})
                            continue
                        target = {"post": post["title"], "post_url": post["url"], "comment_no": no,
                                  "author": c.get("author", ""), "comment": c.get("text", ""),
                                  "reply": reply, "posted": False}
                        res["targets"].append(target)
                        if dry_run:
                            continue
                        try:
                            _write_comment(page, reply, li=_find_comment_li(page, no))
                        except SocialError as e:
                            failures += 1
                            target["error"] = str(e)
                            res["errors"].append(f"{post['title']}: {e}")
                            continue
                        failures = 0
                        target["posted"] = True
                        posted += 1
                        res["posted"] = posted
                        _record("replied", key, {"at": datetime.now().isoformat(timespec="seconds"),
                                                 "post": post["title"], "post_url": post["url"],
                                                 "comment_no": no, "author": c.get("author", ""),
                                                 "comment": (c.get("text") or "")[:200], "reply": reply})
                        _bump("reply_my")
                        logs.log(f"💬 대댓글 등록: {c.get('author', '')} · {reply[:40]}")
                        _pause("다음 댓글까지")
                except browser.NotLoggedIn:
                    raise
                except Exception as e:
                    failures += 1
                    res["errors"].append(f"{post['title']}: {str(e)[:160]}")
                    logs.log(f"⚠️ '{post['title']}' 처리 실패: {str(e)[:160]}", level="warn")
    except browser.NotLoggedIn:
        raise
    return _finish(res, not res["errors"] or bool(res["targets"]) or bool(res["skipped"]))


def _find_comment_li(page, comment_no: str):
    """댓글 번호로 그 댓글(li)을 찾습니다."""
    if not comment_no:
        return None
    try:
        loc = page.locator(f"li.u_cbox_comment[class*='__comment_{comment_no}']").first
        if loc.count() > 0:
            return loc
    except Exception:
        pass
    logs.log(f"댓글 {comment_no} 요소를 찾지 못했습니다.", level="warn")
    return None


# ------------------------------------------------------------------ ② 이웃 새글 → 공감 + 댓글
def _parse_feed_date(text_value: str):
    m = re.search(r"(\d{4})\.(\d{2})\.(\d{2})\.\s*(\d{2}):(\d{2})", text_value or "")
    if not m:
        return None
    try:
        return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4)), int(m.group(5)))
    except Exception:
        return None


def comment_neighbor_posts(limit=5, dry_run=True, blog_id="", max_items=30, max_age_days=2, ai=None) -> dict:
    cfg = config.load_config()
    blog_id = (blog_id or _blog_id(cfg)).strip()
    if not blog_id:
        raise ValueError("네이버 블로그 아이디가 설정에 없습니다. [설정]에서 확인해 주세요.")
    want = clamp_limit(limit, "neighbor_comment")
    res = _empty_result("neighbor_comment", dry_run)
    res.update({"blog": blog_id, "limit": want, "feed_seen": 0})
    budget = min(want, remaining_today("neighbor_comment"))
    if budget <= 0:
        return _finish(res, True, "오늘 이웃 댓글 상한을 이미 채웠습니다.")

    history = load_history()
    done = set((history.get("commented") or {}).keys())
    failures = 0
    posted = 0
    oldest = datetime.now() - timedelta(days=max(1, int(max_age_days or 2)))
    try:
        with browser.session("네이버 블로그 소통(이웃 새글)", headless=True) as ctx:
            page = browser.first_page(ctx)
            _assert_logged_in(ctx, page)
            _open(page, BUDDY_POSTS.format(blog_id=blog_id), wait=2500)
            if _blocked(page):
                return _finish(res, False, "네이버가 자동 접속을 막았습니다(잠시 뒤 다시 시도).")
            feed = page.evaluate(FEED_JS) or []
            res["feed_seen"] = len(feed)
            candidates = []
            for row in feed[:max(1, min(int(max_items or 30), 60))]:
                url = (row.get("url") or "").split("?")[0]
                if not url:
                    continue
                if url in done:
                    continue
                if (row.get("blog") or "") == blog_id:
                    continue                       # 내 글은 ①에서 처리
                when = _parse_feed_date(row.get("date") or "")
                if when is not None and when < oldest:
                    continue
                candidates.append({"url": url, "blog": row.get("blog", ""), "author": row.get("author", ""),
                                   "title": row.get("title", ""), "snippet": (row.get("snippet") or "")[:600]})
            res["candidates"] = len(candidates)
            for item in candidates:
                if posted >= budget:
                    break
                if failures >= MAX_CONSECUTIVE_FAILURES:
                    res["errors"].append("연속 실패가 많아 여기서 멈췄습니다.")
                    break
                try:
                    _open(page, item["url"], wait=1800)
                    if _blocked(page):
                        raise SocialError("네이버가 자동 접속을 막았습니다.")
                    meta = _read_post_meta(page)
                    title = _strip_tags(meta.get("title") or item["title"])
                    excerpt = _norm_text(meta.get("body") or item["snippet"], 1500)
                    if len(excerpt) < 30:
                        res["skipped"].append({"post": title, "url": item["url"], "reason": "본문을 읽지 못함"})
                        continue
                    build = lambda t=title, x=excerpt, a=item["author"]: _clean_comment(
                        (ai or ai_writer.generate_neighbor_comment)(post_title=t, post_excerpt=x, author=a), 100)
                    comment = _with_promo_guard(build)
                    if not comment:
                        res["skipped"].append({"post": title, "url": item["url"], "reason": "AI 문구 생성 실패"})
                        continue
                    target = {"post": title, "post_url": item["url"], "blog": item["blog"],
                              "author": item["author"], "comment": comment, "liked": False, "posted": False}
                    res["targets"].append(target)
                    if dry_run:
                        continue
                    problem = _comment_problem(page)
                    if problem:
                        target["error"] = f"댓글을 달 수 없는 글({problem})"
                        res["skipped"].append({"post": title, "url": item["url"], "reason": problem})
                        continue
                    liked = _like_post(page)
                    target["liked"] = liked in ("ok", "already")
                    if liked == "ok":
                        res["liked"] += 1
                    page.wait_for_timeout(random.randint(1200, 2600))
                    _write_comment(page, comment, li=None)
                    target["posted"] = True
                    posted += 1
                    res["posted"] = posted
                    _record("commented", item["url"], {"at": datetime.now().isoformat(timespec="seconds"),
                                                       "post": title, "blog": item["blog"],
                                                       "comment": comment, "liked": target["liked"]})
                    if target["liked"]:
                        _record("liked", item["url"], {"at": datetime.now().isoformat(timespec="seconds")})
                    _bump("neighbor_comment")
                    logs.log(f"💬 이웃 글에 댓글 등록: {item['blog']} · {comment[:40]}")
                    failures = 0
                    _pause("다음 이웃 글까지")
                except browser.NotLoggedIn:
                    raise
                except Exception as e:
                    failures += 1
                    res["errors"].append(f"{item.get('title','')}: {str(e)[:160]}")
                    logs.log(f"⚠️ 이웃 글 처리 실패: {str(e)[:160]}", level="warn")
    except browser.NotLoggedIn:
        raise
    return _finish(res, not res["errors"] or bool(res["targets"]) or bool(res["skipped"]))


# ------------------------------------------------------------------ ③ 키워드 이웃하기
def _search_bloggers(page, keywords, want: int) -> list[dict]:
    found, seen = [], set()
    for kw in keywords:
        if len(found) >= want:
            break
        url = BLOG_SEARCH.format(keyword=urllib.parse.quote(kw))
        try:
            _open(page, url, wait=2000)
        except browser.NotLoggedIn:
            raise
        except Exception as e:
            logs.log(f"키워드 '{kw}' 검색 실패: {str(e)[:100]}", level="warn")
            continue
        try:
            rows = page.evaluate(SEARCH_JS) or []
        except Exception:
            rows = []
        for r in rows:
            blog = r.get("blog") or ""
            if not blog or blog in seen:
                continue
            seen.add(blog)
            found.append({"blog": blog, "title": (r.get("title") or "")[:80],
                          "post_url": r.get("url") or "", "keyword": kw})
            if len(found) >= want:
                break
        page.wait_for_timeout(random.randint(800, 1600))
    return found


def add_neighbors(keywords=None, limit=5, dry_run=True, mutual=False, greeting="", blog_id="", ai=None,
                  max_results=20) -> dict:
    cfg = config.load_config()
    blog_id = (blog_id or _blog_id(cfg)).strip()
    if not blog_id:
        raise ValueError("네이버 블로그 아이디가 설정에 없습니다. [설정]에서 확인해 주세요.")
    want = clamp_limit(limit, "add_neighbor")
    kws = [k.strip() for k in (keywords or []) if str(k).strip()] or DEFAULT_KEYWORDS
    res = _empty_result("add_neighbor", dry_run)
    res.update({"blog": blog_id, "limit": want, "keywords": kws, "mutual": bool(mutual)})
    budget = min(want, remaining_today("add_neighbor"))
    if budget <= 0:
        return _finish(res, True, "오늘 이웃 신청 상한을 이미 채웠습니다.")

    history = load_history()
    done = set((history.get("neighbors") or {}).keys())
    failures = 0
    added = 0
    try:
        with browser.session("네이버 블로그 소통(키워드 이웃하기)", headless=True) as ctx:
            page = browser.first_page(ctx)
            _assert_logged_in(ctx, page)
            candidates = _search_bloggers(page, kws, max(1, min(int(max_results or 20), 40)))
            res["candidates"] = len(candidates)
            for item in candidates:
                if added >= budget:
                    break
                if failures >= MAX_CONSECUTIVE_FAILURES:
                    res["errors"].append("연속 실패가 많아 여기서 멈췄습니다.")
                    break
                if item["blog"] in done or item["blog"] == blog_id:
                    continue
                try:
                    _open(page, BUDDY_ADD.format(blog_id=item["blog"]), wait=2000)
                    if _blocked(page):
                        raise SocialError("네이버가 자동 접속을 막았습니다.")
                    body = page.inner_text("body")[:4000]
                    already = any(m in body for m in ("이미 이웃", "이미 서로이웃", "이웃입니다"))
                    greeting_text = greeting
                    if not greeting_text:
                        greeting_text = (ai or ai_writer.generate_neighbor_greeting)(
                            blog=item["blog"], title=item.get("title", ""), mutual=mutual)
                    greeting_text = _clean_comment(greeting_text or "안녕하세요! 같은 지역에서 활동 중이라 인사드립니다. 좋은 글 잘 보고 있어요.", 120)
                    target = {"blog": item["blog"], "title": item.get("title", ""),
                              "keyword": item.get("keyword", ""), "mutual": bool(mutual),
                              "greeting": greeting_text, "already": already, "added": False}
                    if already:
                        target["error"] = "이미 이웃"
                        res["skipped"].append({"blog": item["blog"], "reason": "이미 이웃"})
                        _record("neighbors", item["blog"], {"at": datetime.now().isoformat(timespec="seconds"),
                                                            "status": "already"})
                        continue
                    res["targets"].append(target)
                    if dry_run:
                        continue
                    ok, why = _submit_buddy_add(page, mutual, greeting_text)
                    verified = not why.startswith("UNVERIFIED")
                    if not ok:
                        failures += 1
                        target["error"] = why
                        res["errors"].append(f"{item['blog']}: {why}")
                        continue
                    failures = 0
                    target["added"] = True
                    target["verified"] = verified
                    if verified:
                        added += 1
                        res["posted"] = added
                    else:
                        res.setdefault("unverified", 0)
                        res["unverified"] += 1
                        target["error"] = "신청은 눌렀지만 완료 문구를 못 봤습니다(브라우저에서 한 번 확인)"
                    _record("neighbors", item["blog"], {"at": datetime.now().isoformat(timespec="seconds"),
                                                        "status": ("mutual" if mutual else "neighbor") if verified else "unverified",
                                                        "greeting": greeting_text})
                    _bump("add_neighbor")
                    logs.log(f"🤝 이웃 신청: {item['blog']} ({'서로이웃' if mutual else '이웃'})")
                    _pause("다음 블로거까지")
                except browser.NotLoggedIn:
                    raise
                except Exception as e:
                    failures += 1
                    res["errors"].append(f"{item.get('blog','')}: {str(e)[:160]}")
                    logs.log(f"⚠️ 이웃 신청 실패({item.get('blog','')}): {str(e)[:160]}", level="warn")
    except browser.NotLoggedIn:
        raise
    return _finish(res, not res["errors"] or bool(res["targets"]) or bool(res["skipped"]))


def _submit_buddy_add(page, mutual: bool, greeting: str) -> tuple[bool, str]:
    """이웃/서로이웃 신청 폼을 채우고 확인을 누릅니다. (화면 구조는 후보 셀렉터로 시도)"""
    page.wait_for_timeout(600)
    try:
        radios = page.locator("input[type='radio']")
        n = radios.count()
        idx = 0
        for i in range(min(n, 6)):
            try:
                label = radios.nth(i).evaluate(
                    "e => (e.closest('label')?.innerText || e.parentElement?.innerText || '')")
            except Exception:
                label = ""
            if mutual and "서로" in (label or ""):
                idx = i
                break
            if (not mutual) and "이웃" in (label or "") and "서로" not in (label or ""):
                idx = i
                break
        if n > idx:
            radios.nth(idx).check(force=True)
            page.wait_for_timeout(300)
    except Exception as e:
        logs.log(f"이웃 종류 선택은 건너뜁니다: {str(e)[:100]}", level="warn")

    for sel in ["textarea:visible", "input[name*='msg']:visible", "input[type='text']:visible"]:
        try:
            box = page.locator(sel).first
            if box.count() == 0 or not box.is_visible(timeout=800):
                continue
            box.click(timeout=3000)
            page.keyboard.insert_text(greeting[:200])
            break
        except Exception:
            continue

    clicked = False
    for sel in ["button:has-text('확인'):visible", "a:has-text('확인'):visible",
                "button:has-text('신청'):visible", "a:has-text('신청'):visible",
                "input[type='submit']:visible"]:
        try:
            btn = page.locator(sel).last
            if btn.count() == 0 or not btn.is_visible(timeout=800):
                continue
            btn.click(timeout=4000)
            clicked = True
            break
        except Exception:
            continue
    if not clicked:
        browser.dump_controls(page)
        browser.shot(page, "블로그소통_이웃신청_확인없음")
        return False, "[확인] 버튼을 찾지 못했습니다(화면 구조 확인 필요)"
    page.wait_for_timeout(1800)
    try:
        body = page.inner_text("body")[:4000]
    except Exception:
        body = ""
    if any(m in body for m in ("신청이 완료", "이웃이 되었", "완료되었습니다", "신청했습니다")):
        return True, ""
    if any(m in body for m in ("이미 신청", "신청할 수 없", "제한")):
        return False, "이미 신청했거나 신청할 수 없는 블로거"
    browser.shot(page, "블로그소통_이웃신청_확인")
    return True, "UNVERIFIED"     # 신청은 눌렀지만 완료 문구가 없어 '확인 필요'로 남깁니다


# ------------------------------------------------------------------ 한 번에
def run_all(reply=10, neighbor=5, add=3, dry_run=True, keywords=None, mutual=False, greeting="",
            blog_id="") -> dict:
    out = {"ok": True, "dry_run": bool(dry_run), "steps": [], "at": datetime.now().isoformat(timespec="seconds")}
    for name, fn, kw in (
        ("reply_my", reply_my_comments, {"limit": reply, "dry_run": dry_run, "blog_id": blog_id}),
        ("neighbor_comment", comment_neighbor_posts, {"limit": neighbor, "dry_run": dry_run, "blog_id": blog_id}),
        ("add_neighbor", add_neighbors, {"keywords": keywords, "limit": add, "mutual": mutual,
                                         "greeting": greeting, "dry_run": dry_run, "blog_id": blog_id}),
    ):
        try:
            res = fn(**kw)
            out["steps"].append({"kind": name, "ok": res.get("ok"), "posted": res.get("posted", 0),
                                 "liked": res.get("liked", 0),
                                 "targets": len(res.get("targets", [])),
                                 "targets_detail": res.get("targets", []),
                                 "skipped": res.get("skipped", []),
                                 "errors": res.get("errors", []),
                                 "note": res.get("note", "")})
            _ = kw
        except browser.NotLoggedIn as e:
            out["ok"] = False
            out["steps"].append({"kind": name, "ok": False, "error": str(e)})
            break
        except Exception as e:
            out["ok"] = False
            out["steps"].append({"kind": name, "ok": False, "error": str(e)[:200]})
    out["posted"] = sum(s.get("posted", 0) for s in out["steps"])
    return out


# ------------------------------------------------------------------ 화면용 요약
def status(days: int = 7) -> dict:
    data = load_history()
    today = _today()
    counts = (data.get("counters") or {}).get(today) or {}
    runs = (data.get("runs") or [])[-5:][::-1]
    replied = data.get("replied") or {}
    commented = data.get("commented") or {}
    neighbors = data.get("neighbors") or {}
    recent = []
    for key, row in list(replied.items())[-8:][::-1]:
        recent.append({"kind": "대댓글", "at": row.get("at", ""), "who": row.get("author", ""),
                       "text": row.get("reply", ""), "post": row.get("post", "")})
    for key, row in list(commented.items())[-8:][::-1]:
        recent.append({"kind": "이웃 댓글", "at": row.get("at", ""), "who": row.get("blog", ""),
                       "text": row.get("comment", ""), "post": row.get("post", "")})
    for key, row in list(neighbors.items())[-8:][::-1]:
        recent.append({"kind": "이웃 신청", "at": row.get("at", ""), "who": key,
                       "text": row.get("greeting", ""), "post": row.get("status", "")})
    recent.sort(key=lambda r: r.get("at", ""), reverse=True)
    return {
        "total": {"replied": len(replied), "commented": len(commented), "neighbors": len(neighbors)},
        "today": {k: int(counts.get(k, 0)) for k in ("reply_my", "neighbor_comment", "add_neighbor")},
        "caps": {"safe": SAFE_CAPS, "daily": DAILY_CAPS, "defaults": DEFAULT_LIMITS,
                 "delay": list(DELAY_RANGE)},
        "history_path": history_path(),
        "recent": recent[:12],
        "runs": runs,
    }
