"""pc-worker 블로그 이웃 소통 모듈 단위 테스트 (네이버 접속 없이).

검사하는 것
- 1회 실행 상한·하루 상한이 코드에서 강제되는지
- 이미 답글을 단 댓글·이미 처리한 글·이미 이웃인 블로거를 건너뛰는지
- 미리보기(dry_run)에서 실제로 달지 않고 대상 목록만 만드는지
- 실제 등록 경로에서 입력칸·등록 버튼·확인 검사가 도는지(가짜 브라우저로)
- AI 댓글 문구 다듬기·홍보 문구 차단
- AI 프롬프트에 '뻔한 인사 금지·홍보 금지'가 들어가는지

실행: python tools/test_blog_social.py
"""
import os
import sys
import tempfile
import types
import unittest

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)

from modules import ai_writer, naver_blog_social as soc  # noqa: E402


# ------------------------------------------------------------------ 가짜 브라우저
class FakeBox:
    def __init__(self, page):
        self.page = page

    def count(self):
        return 1

    def is_visible(self, timeout=None):
        return True

    def click(self, timeout=None):
        self.page.clicks.append("box")

    def fill(self, text):
        self.page.typed.append(text)


class FakeBtn:
    def __init__(self, page, name):
        self.page = page
        self.name = name

    def count(self):
        return 1

    def is_visible(self, timeout=None):
        return True

    def click(self, timeout=None):
        self.page.clicks.append(self.name)
        if self.name == "upload":
            self.page.posted_text = "".join(self.page.typed)


class FakeSet:
    def __init__(self, page, name, items):
        self.page = page
        self.name = name
        self.items = items

    def count(self):
        return len(self.items)

    def nth(self, i):
        return self.items[i]

    @property
    def last(self):
        return self.items[-1] if self.items else FakeBtn(self.page, "none")

    @property
    def first(self):
        return self.items[0] if self.items else FakeBtn(self.page, "none")

    def is_visible(self, timeout=None):
        return bool(self.items)


class FakeKeyboard:
    def __init__(self, page):
        self.page = page

    def insert_text(self, text):
        self.page.typed.append(text)


class FakePage:
    """_write_comment 가 쓰는 최소 기능만 흉내 냅니다."""

    def __init__(self):
        self.url = "https://blog.naver.com/free4253/224496821921"
        self.clicks = []
        self.typed = []
        self.posted_text = ""
        self.keyboard = FakeKeyboard(self)

    def wait_for_timeout(self, ms):
        return None

    def inner_text(self, sel):
        return ""

    def locator(self, sel):
        if "u_cbox_text" in sel:
            return FakeSet(self, "box", [FakeBox(self)])
        if "u_cbox_btn_upload" in sel:
            return FakeSet(self, "upload", [FakeBtn(self, "upload")])
        return FakeSet(self, "other", [])

    def evaluate(self, js, arg=None):
        if "u_cbox_contents" in js:
            return bool(self.posted_text) and (arg or "") in self.posted_text
        return {}


class FeedPage(FakePage):
    """이웃 새글 목록 페이지(피드 JS 결과를 돌려줌)."""

    def __init__(self, feed):
        super().__init__()
        self.feed = feed

    def evaluate(self, js, arg=None):
        if "h5" in js:
            return self.feed
        return super().evaluate(js, arg)


# ------------------------------------------------------------------ 테스트 기반
class SocialTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="social_test_")
        self.hist = os.path.join(self.tmp, "blog_social_history.json")
        self._orig = (soc.history_path, soc.browser.session, soc.my_recent_posts,
                      soc._read_comments, soc._read_post_meta, soc._expand_comments,
                      soc._write_comment, soc._like_post, soc._comment_problem,
                      soc._search_bloggers, soc._pause, soc.DAILY_CAPS,
                      soc.browser.first_page, soc.browser.goto)
        soc.history_path = lambda: self.hist
        soc.DAILY_CAPS = dict(soc.DAILY_CAPS)
        soc._pause = lambda *a, **k: 0.0                    # 테스트에서는 기다리지 않습니다
        soc._expand_comments = lambda page, log_no="": True
        soc._comment_problem = lambda page: ""
        soc._read_comments = lambda page: []
        soc._read_post_meta = lambda page: {"title": "테스트 글", "body": "겨울 난방기 분해세척 현장 기록입니다. " * 5}
        soc.my_recent_posts = lambda blog_id, limit=12: [
            {"blog_id": "free4253", "log_no": "111", "title": "테스트 글", "url": "u111"},
        ]
        self.writes = []
        soc._write_comment = lambda page, text, li=None, log_no="": self.writes.append(text) or {"ok": True}
        soc._like_post = lambda page: "ok"
        self.page = FakePage()
        self.session_opened = []
        page_holder = self

        class _Ctx:
            def __enter__(self_inner):
                page_holder.session_opened.append(1)
                return types.SimpleNamespace(pages=[page_holder.page])

            def __exit__(self_inner, *a):
                return False

        soc.browser.session = lambda *a, **k: _Ctx()
        soc.browser.goto = lambda page, url, wait="domcontentloaded", timeout=30000: page
        soc.browser.naver_cookies_logged_in = lambda ctx: True

    def tearDown(self):
        (soc.history_path, soc.browser.session, soc.my_recent_posts,
         soc._read_comments, soc._read_post_meta, soc._expand_comments,
         soc._write_comment, soc._like_post, soc._comment_problem,
         soc._search_bloggers, soc._pause, soc.DAILY_CAPS,
         soc.browser.first_page, soc.browser.goto) = self._orig

    # 도우미 -----------------------------------------------------------
    def comment_row(self, no, text, author="손님", owner=False, secret=False):
        return {"no": no, "parentNo": "", "author": author, "text": text, "date": "2026.12.08. 10:00",
                "isReply": False, "owner": owner, "secret": secret, "deleted": False, "secretFlag": False}

    def reply_row(self, no, parent, text, owner=True):
        return {"no": no, "parentNo": parent, "author": "반짝반짝 홈케어", "text": text,
                "date": "2026.12.08. 11:00", "isReply": True, "owner": owner, "secret": False,
                "deleted": False, "secretFlag": False}


# ------------------------------------------------------------------ ① 내 글 대댓글
class ReplyMyCommentsTest(SocialTestBase):
    def test_clamps_limit_to_safe_max(self):
        self.assertEqual(soc.clamp_limit(99, "reply_my"), soc.SAFE_CAPS["reply_my"])
        self.assertEqual(soc.clamp_limit(0, "neighbor_comment"), 1)
        self.assertEqual(soc.clamp_limit("이상한값", "add_neighbor"), soc.DEFAULT_LIMITS["add_neighbor"])

    def test_dry_run_makes_text_without_posting(self):
        soc._read_comments = lambda page: [self.comment_row("555", "비수기 할인 꿀팁이네요! 저도 맡겨야겠어요")]
        out = soc.reply_my_comments(limit=5, dry_run=True, blog_id="free4253",
                                    ai=lambda **k: "넵, 지금 의뢰하시면 비수기 가격으로 진행합니다.")
        self.assertTrue(out["ok"])
        self.assertTrue(out["dry_run"])
        self.assertEqual(len(out["targets"]), 1)
        self.assertFalse(out["targets"][0]["posted"])
        self.assertEqual(self.writes, [])           # 실제로 달지 않음
        self.assertEqual(out["posted"], 0)
        self.assertIn("비수기", out["targets"][0]["reply"])

    def test_skips_answered_owner_and_secret(self):
        soc._read_comments = lambda page: [
            self.comment_row("1", "이미 답글 단 댓글"),
            self.reply_row("11", "1", "네 감사합니다"),
            self.comment_row("2", "내가 쓴 댓글", owner=True),
            self.comment_row("3", "", secret=True),
            self.comment_row("4", "새 댓글입니다"),
        ]
        out = soc.reply_my_comments(limit=5, dry_run=True, blog_id="free4253", ai=lambda **k: "고맙습니다, 다음에 또 들러 주세요.")
        targets = [t["comment_no"] for t in out["targets"]]
        self.assertEqual(targets, ["4"])
        reasons = " ".join(s.get("reason", "") for s in out["skipped"])
        self.assertIn("대댓글", reasons)
        self.assertIn("비밀", reasons)

    def test_posts_and_records_history(self):
        soc._read_comments = lambda page: [self.comment_row("777", "곰팡이 냄새 때문에 문의드려요")]
        out = soc.reply_my_comments(limit=3, dry_run=False, blog_id="free4253",
                                    ai=lambda **k: "냄새는 실내기 내부 세척으로 대부분 잡힙니다. 확인해서 알려드릴게요.")
        self.assertEqual(out["posted"], 1)
        self.assertEqual(len(self.writes), 1)
        hist = soc.load_history()
        self.assertIn("free4253:111:777", hist["replied"])
        self.assertEqual(hist["counters"][soc._today()]["reply_my"], 1)

    def test_same_comment_not_replied_twice(self):
        soc._read_comments = lambda page: [self.comment_row("888", "또 문의드려요")]
        soc.reply_my_comments(limit=3, dry_run=False, blog_id="free4253", ai=lambda **k: "확인했습니다.")
        soc._read_comments = lambda page: [self.comment_row("888", "또 문의드려요")]
        out = soc.reply_my_comments(limit=3, dry_run=False, blog_id="free4253", ai=lambda **k: "확인했습니다.")
        self.assertEqual(out["posted"], 0)
        self.assertEqual(len(self.writes), 1)

    def test_daily_cap_blocks(self):
        soc.DAILY_CAPS["reply_my"] = 1
        soc._bump("reply_my")
        out = soc.reply_my_comments(limit=5, dry_run=False, blog_id="free4253", ai=lambda **k: "안녕하세요")
        self.assertEqual(out["posted"], 0)
        self.assertIn("상한", out["note"])

    def test_logged_out_stops_before_doing_anything(self):
        # v2.9: 로그인이 풀렸으면 예외를 던지는 대신 '바로 안내 문장'을 담은 결과를 돌려주고
        #       runs 이력에 login_required 로 남깁니다(화면·로그가 같은 말을 보게).
        soc.browser.naver_cookies_logged_in = lambda ctx: False
        soc._read_comments = lambda page: [self.comment_row("1", "안녕하세요")]
        out = soc.reply_my_comments(limit=3, dry_run=False, blog_id="free4253", ai=lambda **k: "네 안녕하세요")
        self.assertTrue(out.get("login_required"))
        self.assertIn("네이버 로그인이 만료되어", out.get("note") or "")
        self.assertEqual(self.writes, [])
        self.assertTrue((soc.load_history().get("runs") or [])[-1].get("login_required"))

    def test_promo_text_is_dropped(self):
        soc._read_comments = lambda page: [self.comment_row("999", "청소 문의요")]
        out = soc.reply_my_comments(limit=3, dry_run=True, blog_id="free4253",
                                    ai=lambda **k: "반짝반짝홈케어 010-3430-6000으로 연락 주세요")
        self.assertEqual(out["targets"], [])
        self.assertTrue(any("AI 문구" in s.get("reason", "") for s in out["skipped"]))


# ------------------------------------------------------------------ ② 이웃 새글 댓글
class NeighborCommentTest(SocialTestBase):
    def _feed(self):
        today = soc.datetime.now().strftime("%Y.%m.%d. %H:%M")
        old = (soc.datetime.now() - soc.timedelta(days=10)).strftime("%Y.%m.%d. %H:%M")
        return [
            {"title": "대구 맛집 다녀왔어요", "url": "https://blog.naver.com/ef9471/1",
             "blog": "ef9471", "author": "은비쓰", "date": today, "snippet": "룸식당 후기"},
            {"title": "내 글", "url": "https://blog.naver.com/free4253/9", "blog": "free4253",
             "author": "나", "date": today, "snippet": "내 글"},
            {"title": "오래된 글", "url": "https://blog.naver.com/old1/2", "blog": "old1",
             "author": "옛날", "date": old, "snippet": "옛날 글"},
        ]

    def test_filters_self_and_old_posts(self):
        self.page = FeedPage(self._feed())
        out = soc.comment_neighbor_posts(limit=3, dry_run=True, blog_id="free4253",
                                         ai=lambda **k: "룸이라 조용히 먹기 좋았겠네요. 코스 구성도 알차 보여요.")
        self.assertEqual([t["blog"] for t in out["targets"]], ["ef9471"])
        self.assertEqual(self.writes, [])

    def test_posts_comment_and_like(self):
        self.page = FeedPage(self._feed())
        out = soc.comment_neighbor_posts(limit=2, dry_run=False, blog_id="free4253",
                                         ai=lambda **k: "룸이라 조용히 먹기 좋았겠네요. 다음엔 저도 가볼게요.")
        self.assertEqual(out["posted"], 1)
        self.assertEqual(out["liked"], 1)
        hist = soc.load_history()
        self.assertIn("https://blog.naver.com/ef9471/1", hist["commented"])

    def test_already_commented_skipped(self):
        self.page = FeedPage(self._feed())
        soc._record("commented", "https://blog.naver.com/ef9471/1", {"at": "2026-12-08T10:00:00"})
        out = soc.comment_neighbor_posts(limit=2, dry_run=False, blog_id="free4253",
                                         ai=lambda **k: "좋은 곳이네요")
        self.assertEqual(out["posted"], 0)


# ------------------------------------------------------------------ ③ 키워드 이웃하기
class AddNeighborTest(SocialTestBase):
    def test_dry_run_lists_targets_only(self):
        soc._search_bloggers = lambda page, kws, want: [
            {"blog": "wasilk75", "title": "대전 에어컨청소", "keyword": "대전"},
            {"blog": "free4253", "title": "내 블로그", "keyword": "대전"},
        ]
        out = soc.add_neighbors(keywords=["대전"], limit=3, dry_run=True, blog_id="free4253",
                                ai=lambda **k: "대전에서 에어컨청소 하는 이웃입니다. 잘 부탁드립니다.")
        self.assertEqual([t["blog"] for t in out["targets"]], ["wasilk75"])
        hist = soc.load_history()
        self.assertEqual(hist["neighbors"], {})

    def test_records_after_submit(self):
        soc._search_bloggers = lambda page, kws, want: [{"blog": "wowterry", "title": "스탠드 청소", "keyword": "대전"}]
        orig_submit = soc._submit_buddy_add
        soc._submit_buddy_add = lambda page, mutual, greeting: (True, "")
        try:
            out = soc.add_neighbors(limit=2, dry_run=False, blog_id="free4253",
                                    ai=lambda **k: "대전에서 활동하는 사장님입니다. 인사드립니다.")
        finally:
            soc._submit_buddy_add = orig_submit
        self.assertEqual(out["posted"], 1)
        self.assertIn("wowterry", soc.load_history()["neighbors"])

    def test_keywords_default_when_empty(self):
        out = soc.add_neighbors(keywords=[], limit=1, dry_run=True, blog_id="free4253",
                                ai=lambda **k: "인사드립니다.")
        self.assertEqual(out["keywords"], soc.DEFAULT_KEYWORDS)


# ------------------------------------------------------------------ 등록 동작(가짜 페이지)
class WriteCommentTest(unittest.TestCase):
    def test_write_finds_box_upload_and_verifies(self):
        page = FakePage()
        res = soc._write_comment(page, "수성못 근처라 산책하기 좋겠네요")
        self.assertTrue(res["ok"])
        self.assertEqual(page.typed[-1], "수성못 근처라 산책하기 좋겠네요")
        self.assertIn("upload", page.clicks)

    def test_missing_box_raises(self):
        class Empty(FakePage):
            def locator(self_inner, sel):
                return FakeSet(self_inner, "none", [])

        with self.assertRaises(soc.SocialError):
            soc._write_comment(Empty(), "안녕하세요")

    def test_reply_does_not_fall_back_to_post_comment_box(self):
        """답글칸을 못 찾으면 글 전체 댓글칸에 쓰지 않고 실패로 끝나야 합니다."""
        page = FakePage()

        class NoReplyBox:
            """답글 버튼은 있는데 입력칸은 안 열리는 상황."""

            def locator(self, sel):
                if "u_cbox_btn_reply" in sel:
                    return FakeSet(page, "reply", [FakeBtn(page, "reply")])
                return FakeSet(page, "none", [])

        with self.assertRaises(soc.SocialError):
            soc._write_comment(page, "답글입니다", li=NoReplyBox())
        self.assertEqual(page.typed, [])


# ------------------------------------------------------------------ AI 글 다듬기
class AiTextTest(unittest.TestCase):
    def test_short_social_trims_and_strips_urls(self):
        raw = '  "링크 https://naver.me/x 참고하세요. 다음에 또 들러 주세요."  '
        out = ai_writer._short_social(raw, 100)
        self.assertNotIn("http", out)
        self.assertTrue(out.startswith("링크"))

    def test_short_social_cuts_long_text(self):
        out = ai_writer._short_social("가" * 300, 60)
        self.assertLessEqual(len(out), 61)

    def test_prompts_carry_rules(self):
        seen = {}
        orig = ai_writer.call_llm

        def fake(prompt, system="", temperature=0.7):
            seen["prompt"] = prompt
            seen["system"] = system
            return "그 메뉴 가격이 꽤 합리적으로 보이네요"

        ai_writer.call_llm = fake
        try:
            text = ai_writer.generate_neighbor_comment("대구 룸식당 후기", "코스 69,000원, 전 좌석 룸", "은비쓰")
            self.assertIn("뻔한 인사", seen["prompt"])
            self.assertIn("홍보", seen["prompt"])
            self.assertIn("홍보", seen["system"])
            self.assertTrue(text)
            ai_writer.generate_comment_reply("글", "본문", "곰팡이 냄새 문의요", "손님")
            self.assertIn("질문이면", seen["prompt"])
        finally:
            ai_writer.call_llm = orig


# ------------------------------------------------------------------ 이력·상태
class StatusTest(SocialTestBase):
    def test_status_shape(self):
        soc._record("replied", "free4253:1:2", {"at": "2026-12-08T10:00:00", "author": "손님",
                                               "reply": "감사합니다", "post": "글"})
        st = soc.status()
        self.assertEqual(st["total"]["replied"], 1)
        self.assertIn("caps", st)
        self.assertEqual(st["recent"][0]["kind"], "대댓글")
        self.assertTrue(os.path.exists(self.hist))

    def test_history_trimmed_runs(self):
        for i in range(120):
            soc._record_run({"kind": "reply_my", "at": "2026-12-08T10:00:00", "posted": 0})
        self.assertLessEqual(len(soc.load_history()["runs"]), 80)


if __name__ == "__main__":
    unittest.main(verbosity=2)
