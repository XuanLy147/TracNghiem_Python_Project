"""Flashcards inside the shared student layout."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

WEB = Path(__file__).resolve().parents[1] / "web_app"
sys.path.insert(0, str(WEB))
import repository  # noqa: F401  Makes the project packages importable.
from streamlit.testing.v1 import AppTest

CARDS = [dict(question_id=i, text=f"Câu {i}: 2*3*4 <b>x</b>", options=["Một", "Hai", "Ba", "Bốn"], correct=1) for i in range(2)]


class FlashcardTests(unittest.TestCase):
    def setUp(self):
        patch("streamlit.page_link").start()
        self.addCleanup(patch.stopall)

    def app(self, logged=True):
        app = AppTest.from_file(str(WEB / "pages/On_Tap_Flashcard.py"), default_timeout=10)
        if logged:
            app.session_state.student = {"student_id": 42, "username": "learner", "full_name": "Học viên"}
        return app

    def body(self, app):
        return " ".join(element.proto.body for element in app.get("html"))

    def test_guest_is_asked_to_sign_in(self):
        with patch("auth.cookie_token", return_value=None), patch("learning_repository.flashcards") as cards:
            app = self.app(logged=False).run()
        self.assertFalse(app.exception)
        cards.assert_not_called()
        self.assertIn("đăng nhập", app.warning[0].value)

    def test_flip_and_move_through_the_deck(self):
        with patch("learning_repository.schema_ready", return_value=True), patch("repository.subjects", return_value=[dict(subject_id=3, subject_name="Toán")]), \
             patch("learning_repository.flashcards", return_value=CARDS) as cards:
            app = self.app().run()
            app.button(key="card_start").click().run()
            self.assertFalse(app.exception)
            cards.assert_called_once_with(3, "EASY", 20)
            self.assertIn("Câu 0: 2*3*4 &lt;b&gt;x&lt;/b&gt;", self.body(app))
            self.assertNotIn("Đáp án đúng", self.body(app))
            self.assertTrue(app.button(key="card_previous").disabled)
            app.button(key="card_flip").click().run()
            self.assertIn("Đáp án đúng", self.body(app))
            app.button(key="card_next").click().run()
            self.assertIn("Câu 1:", self.body(app))
            self.assertNotIn("Đáp án đúng", self.body(app))
            self.assertTrue(app.button(key="card_next").disabled)
            app.button(key="card_exit").click().run()
            self.assertTrue(app.button(key="card_start"))
            self.assertFalse(app.exception)

    def test_empty_bank_is_explained(self):
        with patch("learning_repository.schema_ready", return_value=True), patch("repository.subjects", return_value=[dict(subject_id=3, subject_name="Toán")]), \
             patch("learning_repository.flashcards", return_value=[]):
            app = self.app().run()
            app.button(key="card_start").click().run()
        self.assertFalse(app.exception)
        self.assertIn("chưa có câu", app.info[0].value)


if __name__ == "__main__":
    unittest.main()
