"""naver_blog.py 사진 자리 배치·셀렉터 회귀 테스트.

실행: python tools/test_blog_draft.py
(실제 네이버 로그인 없이 도는 단위 테스트입니다. 화면 조작은 하지 않습니다.)
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from modules import naver_blog as nb  # noqa: E402


SAMPLE = """한 집에서 스탠드 2in1 한 대와 벽걸이 두 대를 세척한 현장이다.

[사진 1]

거실 바닥에 보양 매트를 깔고 분해했다.

[사진 2~3]

그릴 홈에 먼지가 눌어붙었다.

[사진 10~12]

프리필터에 곰팡이가 박혔다.

[사진 13]

마무리 문단.
"""


class SplitTest(unittest.TestCase):
    def test_range_expands(self):
        self.assertEqual(nb._mark_numbers("10~12"), [10, 11, 12])
        self.assertEqual(nb._mark_numbers("2~3"), [2, 3])
        self.assertEqual(nb._mark_numbers("4,6"), [4, 6])
        self.assertEqual(nb._mark_numbers("1"), [1])
        self.assertEqual(nb._mark_numbers(""), [])

    def test_segments_keep_text(self):
        segs = nb._split_segments(SAMPLE)
        texts = [v for k, v in segs if k == "text"]
        photos = []
        for k, v in segs:
            if k == "photo":
                photos += v
        self.assertEqual(photos, [1, 2, 3, 10, 11, 12, 13])
        joined = "\n".join(texts)
        for line in ("한 집에서", "거실 바닥", "그릴 홈", "프리필터", "마무리 문단"):
            self.assertIn(line, joined)
        # 사진 표시 줄은 본문 글에서 빠져야 합니다(사진이 그 자리에 들어감).
        self.assertNotIn("[사진", joined)

    def test_no_marker_is_single_text(self):
        segs = nb._split_segments("사진 표시가 없는 본문입니다.\n두 번째 줄.")
        self.assertEqual([k for k, _ in segs], ["text"])

    def test_marker_variants(self):
        for line in ("[사진 1]", "[ 사진 2~3 ]", "[사진 4,5]", "[사진 10~12]"):
            self.assertIsNotNone(nb.MARK_RE.match(line), line)
        for line in ("사진 1", "[사진]", "[그림 1]"):
            self.assertIsNone(nb.MARK_RE.match(line), line)


class SelectorTest(unittest.TestCase):
    def test_draft_button_has_real_class_first(self):
        # 실측: <button class="save_btn__FuUyN">저장</button>
        self.assertEqual(nb.SELECTORS["draft_button"][0], "button.save_btn__FuUyN")

    def test_no_regex_inside_has_text(self):
        # Playwright 의 :has-text() 는 문자열만 받습니다(정규식은 :text-matches).
        for key, cands in nb.SELECTORS.items():
            for cand in cands:
                if ":has-text(" in cand:
                    self.assertNotIn("/", cand, f"{key}: {cand}")

    def test_photo_style_dialog_selector(self):
        self.assertIn("button:has-text('개별사진')", nb.SELECTORS["photo_individual"])



class PopupTest(unittest.TestCase):
    def test_cancel_first(self):
        # 되돌리기 어려운 선택을 피하려고 '취소'를 먼저 누릅니다.
        self.assertEqual(nb.POPUP_CLOSE_TEXTS[0], "취소")

    def test_has_dismiss_and_clear(self):
        self.assertTrue(callable(nb._dismiss_popups))
        self.assertTrue(callable(nb._clear_body))


if __name__ == "__main__":
    unittest.main(verbosity=2)
