"""Owned deep links, saved answers, filters and legacy/error behavior."""
from copy import deepcopy
from datetime import datetime
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

WEB = Path(__file__).resolve().parents[1] / "web_app"
sys.path.insert(0, str(WEB))
from history_ui import answer_markup, parse_attempt_id
from repository import Error
from streamlit.testing.v1 import AppTest


def saved_result():
    details = [dict(text="Giá trị của 2x + 3 khi x = 4 là bao nhiêu?", options=["8", "10", "11", "12"],
                    choice=choice, correct=2, is_correct=choice == 2, code="") for choice in (1, 2, None)]
    return dict(subject_name="Toán học", difficulty="MEDIUM", total=3, correct=1, score=3.33,
                completed_at=datetime(2026, 10, 30).timestamp(), details=details)


def records():
    return [dict(attempt_id=i, subject_name=subject, difficulty_level=level, total_questions=20,
                 correct_answers=17, score=8.5, completed_at=datetime(2026, 10, 30))
            for i, subject, level in [(103, "Toán học", "MEDIUM"), (102, "Vật lý", "EASY"), (101, "Toán học", "HARD")]]


class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.links = patch("streamlit.page_link").start()
        self.addCleanup(patch.stopall)

    def app(self, detail=False, logged=True, value="103"):
        name = "Chi_Tiet_Bai_Lam.py" if detail else "Lich_Su_Lam_Bai.py"
        app = AppTest.from_file(str(WEB / "pages" / name), default_timeout=10)
        if logged:
            app.session_state.student = dict(student_id=42, full_name="Học viên", username="learner42")
        if detail and value is not None:
            app.query_params["bai"] = value
        return app

    def test_deep_link_id_is_bounded_and_invalid_id_never_queries(self):
        for value in (None, "", "0", "-1", "1 OR 1=1", "1.5", "01", "2147483648", "9" * 100):
            self.assertIsNone(parse_attempt_id(value))
        self.assertEqual(parse_attempt_id("103"), 103)
        with patch("history_ui.attempt_result") as query:
            app = self.app(detail=True, value="bad").run()
        self.assertFalse(app.exception)
        query.assert_not_called()
        self.assertTrue(app.info)

    def test_guest_cannot_query_results(self):
        with patch("history_ui.attempt_result") as query:
            app = self.app(detail=True, logged=False).run()
        query.assert_not_called()
        self.assertTrue(app.warning)

    def test_detail_queries_current_owner_and_denies_unavailable_record(self):
        with patch("history_ui.attempt_result", return_value=None) as query:
            app = self.app(detail=True).run()
        self.assertFalse(app.exception)
        query.assert_called_once_with(42, 103)
        self.assertIn("không thuộc tài khoản", app.warning[0].value)
        self.assertFalse(app.expander)

    def test_saved_answer_order_escaping_and_unanswered_are_explicit(self):
        item = deepcopy(saved_result()["details"][0])
        item["options"] = ["Last in the bank", "<script>bad()</script>", "Saved correct", "Other"]
        item["text"] = "<img src=x onerror=bad()>"
        html = answer_markup(item)
        self.assertNotIn("<script>", html)
        self.assertNotIn("<img", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertLess(html.index("Last in the bank"), html.index("Saved correct"))
        self.assertIn("Bạn chọn · Sai", html)
        self.assertIn("Đáp án đúng", html)
        item["choice"] = None
        html = answer_markup(item)
        self.assertIn("Bạn chưa trả lời", html)
        self.assertNotIn("Bạn chọn", html)
        self.assertNotIn('review-answer wrong', html)

    def test_question_filter_keeps_original_question_numbers(self):
        with patch("history_ui.attempt_result", return_value=saved_result()):
            app = self.app(detail=True).run()
            self.assertFalse(app.exception)
            self.assertEqual(len(app.expander), 3)
            app.selectbox(key="review_filter_103").set_value("unanswered").run()
            self.assertFalse(app.exception)
            self.assertEqual(len(app.expander), 1)
            self.assertIn("Câu 3", app.expander[0].label)
            app.selectbox(key="review_filter_103").set_value("correct").run()
            self.assertIn("Câu 2", app.expander[0].label)

    def test_index_filters_and_links_preserve_owned_attempt_ids(self):
        with patch("history_ui.history", return_value=records()) as query:
            app = self.app().run()
            query.assert_called_with(42)
            app.selectbox(key="history_subject").set_value("Toán học").run()
            self.links.reset_mock()
            app.selectbox(key="history_difficulty").set_value("HARD").run()
        self.assertFalse(app.exception)
        detail_calls = [call for call in self.links.call_args_list if call.args[0] == "pages/Chi_Tiet_Bai_Lam.py"]
        self.assertEqual([call.kwargs["query_params"] for call in detail_calls], [{"bai": "101"}])
        self.assertEqual(app.session_state.history_filter_values, ("Toán học", "HARD"))

    def test_index_shows_twenty_records_and_resets_the_page_on_filter(self):
        rows = [dict(records()[0], attempt_id=i, subject_name="Toán học" if i % 2 else "Vật lý") for i in range(145, 100, -1)]
        with patch("history_ui.history", return_value=rows):
            app = self.app().run()
            def shown():
                return [c.kwargs["query_params"]["bai"] for c in self.links.call_args_list if c.args[0] == "pages/Chi_Tiet_Bai_Lam.py"]
            self.assertEqual(len(shown()), 20)
            self.links.reset_mock()
            app.button(key="history_page_next").click().run()
            self.assertEqual((len(shown()), shown()[0]), (20, "125"))
            self.links.reset_mock()
            app.selectbox(key="history_subject").set_value("Toán học").run()
            self.assertFalse(app.exception)
            self.assertEqual(shown()[0], "145")

    def test_legacy_keeps_aggregate_without_inventing_answers(self):
        with patch("history_ui.attempt_result", return_value={"legacy": True}), patch("history_ui.history", return_value=records()):
            app = self.app(detail=True).run()
        self.assertFalse(app.exception)
        self.assertIn("Bài cũ", app.info[0].value)
        self.assertFalse(app.expander)
        body = " ".join(element.proto.body for element in app.get("html"))
        self.assertIn("8,5 / 10", body)
        self.assertNotIn("Đáp án đúng", body)

    def test_query_errors_offer_retry_without_internal_details(self):
        with patch("history_ui.attempt_result", side_effect=Error("private db address")):
            app = self.app(detail=True).run()
        self.assertFalse(app.exception)
        self.assertIn("Vui lòng thử lại", app.error[0].value)
        self.assertNotIn("private", app.error[0].value)
        self.assertTrue(app.button(key="review_retry"))
        with patch("history_ui.history", return_value=[]):
            app = self.app().run()
        self.assertFalse(app.exception)
        self.assertIn("chưa hoàn thành", app.info[0].value)
        self.assertFalse(app.selectbox)


if __name__ == "__main__":
    unittest.main()
