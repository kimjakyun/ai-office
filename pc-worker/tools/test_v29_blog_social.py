"""v2.9 블로그 소통 수정 테스트 — 브라우저·네이버 로그인 없이 도는 부분.

가짜 페이지(FakePage)로 실제 함수 흐름을 돌립니다.
1) 로그인이 풀렸을 때: '네이버 로그인이 만료되어…' 문장을 반환·기록하고 즉시 멈추는지
2) 이웃 글 댓글: iframe 안의 입력칸을 찾아 등록까지 가는지(12-09·12-10 실패 지점)
3) 댓글 영역이 없을 때: 실패 이유가 comment_box_missing 으로 남고,
   '연속 실패' 안내는 errors 가 아니라 stopped 로 따로 남는지(errors 4 → 3 + stopped)
4) 이웃 신청 [다음]→[확인] 두 단계 폼을 따라가는지(예전: [확인] 못 찾음)
5) 실패 이유 코드 · runs 이력 기록

실행: python tools/test_v29_blog_social.py
"""
import json
import os
import sys
from datetime import datetime
from types import SimpleNamespace

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)

from modules import browser, naver_blog_social as nb  # noqa: E402

# 이력 파일은 임시 폴더로(테스트가 진짜 이력을 건드리지 않게)
import tempfile  # noqa: E402
TMPDIR = tempfile.mkdtemp(prefix="v29_social_")
nb.history_path = lambda: os.path.join(TMPDIR, "blog_social_history.json")

ok = 0


def check(name, cond, detail=""):
    global ok
    if not cond:
        raise AssertionError(f"{name} 실패 {detail}")
    ok += 1
    print("✔", name)


# ---------------------------------------------------------------- 가짜 페이지
class FakeLocator:
    def __init__(self, page, sel):
        self.page = page
        self.sel = sel

    @property
    def first(self):
        return self

    @property
    def last(self):
        return self

    def nth(self, i):
        return self

    def count(self):
        return self.page.count(self.sel)

    def is_visible(self, timeout=0):
        return self.count() > 0

    def scroll_into_view_if_needed(self, timeout=0):
        pass

    def click(self, timeout=0):
        self.page.click(self.sel)

    def check(self, force=False):
        self.page.checked = True

    def fill(self, text):
        self.page.typed.append(text)

    def get_attribute(self, name):
        return ""

    def inner_text(self):
        return ""

    def evaluate(self, js, arg=None):
        return self.page.evaluate(js, arg)


class FakePage:
    """필요한 셀렉터만 '있는 것처럼' 흉내 내는 페이지."""

    def __init__(self, **kw):
        self.url = "https://blog.naver.com/free4253"
        self.frames = [self]
        self.main_frame = self
        self.body = "이웃 새글 목록"
        self.kw = kw
        self.typed = []
        self.clicks = []
        self.checked = False
        self.next_clicked = False
        self.confirm_clicked = False
        self.mouse = SimpleNamespace(wheel=lambda *a, **k: None)
        self.keyboard = SimpleNamespace(insert_text=lambda t: self.typed.append(t))
        self.login_page = kw.get("login_page", False)
        self.comments_open = kw.get("comments_open", False)
        self.has_widget = kw.get("has_widget", True)
        self.show_text = kw.get("show_text", True)
        self.li_found = kw.get("li_found", True)

    # --- Playwright 흉내
    def locator(self, sel):
        return FakeLocator(self, sel)

    def count(self, sel):
        if "div.u_cbox_write_area" in sel or sel == "div.u_cbox_comment_box":
            return 1 if (self.has_widget and self.comments_open) else 0
        if "ul.u_cbox_list" in sel:
            return 1 if (self.has_widget and self.comments_open) else 0
        if "u_cbox_text" in sel and "btn" not in sel:
            return 1 if (self.has_widget and self.comments_open) else 0
        if "u_cbox_btn_upload" in sel or "u_cbox_btn_register" in sel:
            return 1 if (self.has_widget and self.comments_open) else 0
        if "btn_comment" in sel:
            return 0 if self.comments_open else 1
        if "u_cbox_btn_reply" in sel:
            return 1
        if "u_likeit_button" in sel:
            return 0
        if "__comment_" in sel:
            return 1 if self.li_found else 0
        if sel.startswith("input[type='radio']"):
            return 2
        if "button_next" in sel or "_buddyAddNext" in sel:
            return 0 if self.next_clicked else 1
        if "다음" in sel:
            return 0 if self.next_clicked else 1
        if "확인" in sel or "신청" in sel:
            return 1 if (self.next_clicked and self.kw.get("confirm_present", True)) else 0
        if sel == "textarea" or "input[type='text']" in sel:
            return 1
        return 0

    def click(self, sel):
        self.clicks.append(sel)
        if "btn_comment" in sel:
            self.comments_open = True
        if "button_next" in sel or "_buddyAddNext" in sel or "다음" in sel:
            self.next_clicked = True
        if "확인" in sel or "신청" in sel:
            self.confirm_clicked = True
            self.body = "이웃 신청이 완료되었습니다."

    def evaluate(self, js, arg=None):
        js = js or ""
        if "parentNo" in js:                       # COMMENT_JS
            if not self.has_widget:
                return []
            return [{"no": "912014981145296934", "parentNo": "", "author": "이웃님",
                     "text": "글 잘 봤어요", "date": "2026.12.10. 06:00", "isReply": False,
                     "owner": False, "secret": False, "deleted": False, "secretFlag": False}]
        if "se-main-container" in js:              # POST_META_JS
            return {"title": self.kw.get("title", "이웃 글 제목"),
                    "body": "겨울 난방기 청소 이야기입니다. 열교환기 먼지와 냄새, 필터 관리 방법을 정리했습니다."}
        if "h5 a" in js:                           # FEED_JS
            return self.kw.get("feed", [])
        if "u_cbox_contents" in js:                # 등록 확인
            return bool(self.show_text)
        if "closest('label')" in js:               # 라디오 라벨
            return "이웃" if self._radio_i == 0 else "서로이웃"
        return []

    def inner_text(self, sel="body"):
        return self.body + ("\n아이디\n비밀번호" if self.login_page else "")

    def wait_for_timeout(self, ms):
        pass

    def goto(self, url, **kw):
        self.url = "https://nid.naver.com/nidlogin.login?mode=form" if self.login_page else url


class FakeCtx:
    def __init__(self, page):
        self.pages = [page]


from contextlib import contextmanager  # noqa: E402


def fake_session(page, logged_cookies=True):
    @contextmanager
    def _s(owner, headless=False, timeout=180):
        yield FakeCtx(page)
    return _s, logged_cookies


# 공통 패치(브라우저·AI·잠금)
browser.shot = lambda page, name: ""
browser.dump_controls = lambda page, scope=None, limit=30: []
nb.ai_writer.generate_neighbor_comment = lambda **kw: "겨울 난방기 관리 팁 잘 봤습니다. 필터 청소 순서가 도움이 됐어요."
nb.ai_writer.generate_neighbor_greeting = lambda **kw: "대전에서 에어컨청소 하는 이웃입니다."
nb._pause = lambda reason="", rng=None, sleep=None: 0.0
nb.DELAY_RANGE = (0.0, 0.0)


def run_neighbor(page, cookies=True, **kw):
    sess, _ = fake_session(page, cookies)
    browser.session = sess
    browser.naver_cookies_logged_in = lambda ctx: cookies
    return nb.comment_neighbor_posts(limit=3, dry_run=False, blog_id="free4253", max_age_days=7)


# ---------------------------------------------------------------- 1) 로그인 만료
p = FakePage(login_page=True)
res = run_neighbor(p, cookies=False)
check("로그인 만료 → login_required", res.get("login_required") is True, res)
check("로그인 만료 문장", nb.LOGIN_REQUIRED_MESSAGE in (res.get("note") or ""), res.get("note"))
check("로그인 만료면 posted 0·targets 0", res.get("posted") == 0 and res.get("targets") == [], res)
runs = nb.load_history().get("runs") or []
check("runs 에 로그인 만료 기록", runs and runs[-1].get("login_required") is True, runs[-1:] if runs else None)

# ---------------------------------------------------------------- 2) 이웃 댓글 등록(iframe 포함)
today = datetime.now().strftime("%Y.%m.%d. %H:%M")
feed = [{"title": "이웃 글 제목", "url": "https://blog.naver.com/neighbor1/223344556677",
         "blog": "neighbor1", "author": "이웃1", "date": today, "snippet": "겨울 난방기 청소"}]
p = FakePage(feed=feed, comments_open=False, has_widget=True)
res = run_neighbor(p)
check("이웃 댓글 등록 성공", res.get("posted") == 1 and not res.get("errors"), res)
check("등록 기록 남음", "https://blog.naver.com/neighbor1/223344556677" in (nb.load_history().get("commented") or {}))
check("글번호로 댓글 영역 열기 시도", any("btn_comment" in c for c in p.clicks), p.clicks)
check("등록 버튼 눌림", any("upload" in c or "등록" in c for c in p.clicks), p.clicks)

# ---------------------------------------------------------------- 3) 댓글 영역 없음 → 이유·중단
feed3 = [{"title": f"이웃 글 {i}", "url": f"https://blog.naver.com/neighbor{i}/22334455667{i}",
          "blog": f"neighbor{i}", "author": f"이웃{i}", "date": today, "snippet": "본문"}
         for i in range(1, 5)]
p = FakePage(feed=feed3, comments_open=False, has_widget=False)
res = run_neighbor(p)
check("댓글 영역 없음 → posted 0", res.get("posted") == 0, res)
check("실패 3건만 errors(중단 안내 제외)", len(res.get("errors") or []) == 3, res.get("errors"))
check("중단은 stopped 로 따로", "연속 실패" in (res.get("stopped") or ""), res.get("stopped"))
check("이유 코드 comment_box_missing", (res.get("reasons") or {}).get("comment_box_missing") == 3, res.get("reasons"))
check("failed 상세 남음", len(res.get("failed") or []) == 3 and res["failed"][0]["reason"], res.get("failed"))
runs = nb.load_history().get("runs") or []
check("runs 에 이유·샘플 기록", runs[-1].get("reasons", {}).get("comment_box_missing") == 3
      and runs[-1].get("error_samples"), runs[-1])

# ---------------------------------------------------------------- 4) iframe 안 입력칸
main = FakePage(comments_open=True, has_widget=False)
frame = FakePage(comments_open=True, has_widget=True)
main.frames = [main, frame]
main.main_frame = main
check("_comment_scope 가 iframe 을 찾음", nb._comment_scope(main) is frame, nb._comment_scope(main))
box = nb._pick_write_location(main, before=0)
check("iframe 안 댓글 입력칸 선택", box is not None and box.page is frame, box)
check("_expand_comments 도 iframe 인정", nb._expand_comments(main) is True)

# ---------------------------------------------------------------- 5) 이웃 신청 두 단계
p = FakePage(next_clicked=False, confirm_present=True)
ok_add, why = nb._submit_buddy_add(p, mutual=False, greeting="안녕하세요")
check("이웃 신청 [다음]→[확인]", ok_add and why == "", (ok_add, why))
check("다음 버튼 눌림", p.next_clicked is True, p.clicks)
check("확인 버튼 눌림", p.confirm_clicked is True, p.clicks)
check("인사말 입력됨", p.typed and "안녕하세요" in p.typed[0], p.typed)

p = FakePage(next_clicked=True)      # 이미 다음이 없고 확인도 없는 화면
p.kw["confirm_present"] = False
ok_add, why = nb._submit_buddy_add(p, mutual=False, greeting="안녕")
check("확인 버튼 없으면 실패+사유", ok_add is False and "[확인]" in why, why)

# ---------------------------------------------------------------- 6) 이유 코드·문구
check("이유: 로그인", nb._reason_of(browser.NotLoggedIn("네이버 로그인이 필요합니다")) == "login_expired")
check("이유: 차단", nb._reason_of(nb.SocialError("네이버가 자동 접속을 막았습니다.")) == "blocked")
check("이유: 댓글 비허용", nb._reason_of(nb.SocialError("댓글을 달 수 없는 글(댓글쓰기가 제한)")) == "comment_disabled")
check("이유: 입력칸", nb._reason_of(nb.SocialError("댓글 입력칸을 찾지 못했습니다")) == "comment_box_missing")
check("이유: 등록 버튼", nb._reason_of(nb.SocialError("[등록] 버튼을 찾지 못했습니다")) == "upload_button_missing")
check("이유: 확인 실패", nb._reason_of(nb.SocialError("등록을 눌렀지만 화면에 댓글이 보이지 않습니다")) == "verify_failed")
check("이유 이름표", nb.REASON_LABELS["comment_box_missing"] == "댓글 입력칸을 못 찾음")

print(f"\nV29_BLOG_SOCIAL_TEST_OK ({ok} checks)")
