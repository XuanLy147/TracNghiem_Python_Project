"""Home data/state/navigation checks; no application database writes."""
from datetime import datetime
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

WEB = Path(__file__).resolve().parents[1] / "web_app"
sys.path.insert(0, str(WEB))
from home_ui import recent_results
from repository import Error
from streamlit.testing.v1 import AppTest


def row(name="Toán học", score=8.5):
    return dict(subject_name=name, score=score, completed_at=datetime(2026, 10, 30),
                difficulty_level="MEDIUM", total_questions=20)


class HomeTests(unittest.TestCase):
    def home(self):
        app = AppTest.from_file(str(WEB / "app.py"), default_timeout=10)
        app.session_state.student = {"student_id": 42, "full_name": "Học viên", "username": "learner42"}
        return app

    def test_recent_results_escape_text_and_show_only_latest_three(self):
        html = recent_results([row('<script>bad()</script>'), row(), row(), row("Fourth")])
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("Fourth", html)
        self.assertEqual(html.count('<th scope="row">'), 3)
        self.assertIn("Trung bình · 20 câu", html)
        self.assertIn("30/10/2026", html)
        self.assertIn("8,5 / 10", html)

    def test_home_uses_signed_in_student_and_empty_state_has_no_sample_rows(self):
        with patch("home_ui.history", return_value=[]) as history, patch("home_ui.subjects", return_value=[{}]), patch("streamlit.page_link"):
            app = self.home().run()
        self.assertFalse(app.exception)
        history.assert_called_once_with(42)
        body = " ".join(element.proto.body for element in app.get("html"))
        self.assertIn("Bạn chưa hoàn thành", body)
        self.assertIn("Chưa có", body)
        self.assertNotIn("Toán học", body)

    def test_failed_query_does_not_show_false_zero_statistics(self):
        with patch("home_ui.history", side_effect=Error("private mysql details")), patch("streamlit.page_link"):
            app = self.home().run()
        self.assertFalse(app.exception)
        self.assertIn("Vui lòng thử lại", app.error[0].value)
        self.assertNotIn("mysql", app.error[0].value)
        body = " ".join(element.proto.body for element in app.get("html"))
        self.assertNotIn('class="home-stat"', body)
        self.assertTrue(app.button(key="home_retry"))

    def test_start_routes_to_existing_exam_setup_and_logout_clears_session(self):
        with patch("home_ui.history", return_value=[row()]), patch("home_ui.subjects", return_value=[{}]), patch("streamlit.page_link"), patch("streamlit.switch_page") as switch:
            app = self.home().run()
            app.button(key="home_start").click().run()
            switch.assert_called_with("pages/Lam_Bai_Thi.py")
            app.button(key="home_sign_out").click().run()
            self.assertNotIn("student", app.session_state)
            switch.assert_called_with("app.py")


if __name__ == "__main__":
    unittest.main()
