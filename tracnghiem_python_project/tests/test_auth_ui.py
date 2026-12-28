"""Behavior checks for auth form feedback and credential cleanup."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

WEB_ROOT = Path(__file__).resolve().parents[1] / "web_app"
sys.path.insert(0, str(WEB_ROOT))
from repository import Error
from streamlit.testing.v1 import AppTest


class AuthFormTests(unittest.TestCase):
    def setUp(self):
        # Route resolution is exercised in the browser; these tests isolate forms.
        route_patch = patch("streamlit.page_link")
        route_patch.start()
        self.addCleanup(route_patch.stop)

    def app(self, registration=False):
        path = WEB_ROOT / "pages" / "Dang_Ki.py" if registration else WEB_ROOT / "app.py"
        app = AppTest.from_file(str(path), default_timeout=10).run()
        self.assertFalse(app.exception)
        return app

    def fill_registration(self, app, confirmation="Secret123!"):
        for key, value in {"register_full_name": "Học viên mới", "register_username": "student_new",
                           "register_password": "Secret123!", "register_confirmation": confirmation}.items():
            app.text_input(key=key).set_value(value)

    def test_failed_login_keeps_username_and_hides_service_details(self):
        with patch("repository.authenticate", side_effect=Error("private connection details")):
            app = self.app()
            app.text_input(key="login_username").set_value("student_new")
            app.text_input(key="login_password").set_value("Secret123!")
            app.button[0].click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.text_input(key="login_username").value, "student_new")
        self.assertIn("Vui lòng thử lại", app.error[0].value)
        self.assertNotIn("private", app.error[0].value)
        self.assertNotIn("student", app.session_state)

    def test_password_mismatch_never_inserts_an_account(self):
        with patch("repository.register_student") as register:
            app = self.app(registration=True)
            self.fill_registration(app, confirmation="different")
            app.button[0].click().run()
            register.assert_not_called()
        self.assertIn("chưa khớp", app.error[0].value)
        self.assertEqual(app.text_input(key="register_username").value, "student_new")

    def test_success_clears_secrets_and_cannot_resubmit_the_same_form(self):
        with patch("repository.register_student", return_value=101) as register:
            app = self.app(registration=True)
            self.fill_registration(app)
            app.button[0].click().run()
            self.assertFalse(app.exception)
            register.assert_called_once_with("student_new", "Secret123!", "Học viên mới")
            self.assertTrue(app.session_state["registration_complete"])
            self.assertNotIn("register_password", app.session_state)
            self.assertNotIn("register_confirmation", app.session_state)
            self.assertTrue(app.success)
            self.assertTrue(any(b.label == "Đến trang đăng nhập" for b in app.button))

    def test_oversized_unicode_password_gets_readable_feedback(self):
        with patch("repository.register_student") as register:
            app = self.app(registration=True)
            password = "ấ" * 30
            self.fill_registration(app, confirmation=password)
            app.text_input(key="register_password").set_value(password)
            app.button[0].click().run()
            register.assert_not_called()
        self.assertIn("quá dài", app.error[0].value)
        self.assertNotIn("UTF", app.error[0].value)
