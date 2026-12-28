"""Behavior checks for auth form feedback and credential cleanup."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

WEB_ROOT = Path(__file__).resolve().parents[1] / "web_app"
sys.path.insert(0, str(WEB_ROOT))
from repository import Error
from shared.login_guard import LoginLocked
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

    STUDENT = {"student_id": 42, "username": "student42", "full_name": "Học sinh"}

    def html(self, app):
        return " ".join(element.proto.body for element in app.get("html"))

    def test_reload_restores_the_student_from_the_cookie(self):
        page = str(WEB_ROOT / "pages" / "Doi_Mat_Khau.py")
        with patch("auth.cookie_token", return_value="tok"), patch("shared.student_sessions.restore", return_value=self.STUDENT) as restore:
            app = AppTest.from_file(page, default_timeout=10).run()
            self.assertFalse(app.exception)
            restore.assert_called_once_with("tok")
            self.assertEqual(app.session_state.student, self.STUDENT)
            self.assertFalse(app.warning)
        with patch("auth.cookie_token", return_value="old"), patch("shared.student_sessions.restore", return_value=None):
            app = AppTest.from_file(page, default_timeout=10).run()
        self.assertFalse(app.exception)
        self.assertIn("Vui lòng đăng nhập", app.warning[0].value)

    def test_login_sets_the_cookie_and_logout_revokes_it(self):
        with patch("repository.authenticate", return_value=self.STUDENT), patch("auth.cookie_token", return_value=None), \
             patch("shared.student_sessions.create", return_value="new-token"), patch("home_ui.history", return_value=[]), \
             patch("home_ui.subjects", return_value=[{}]), patch("home_ui.student_work", return_value=None), patch("streamlit.switch_page"):
            app = self.app()
            app.text_input(key="login_username").set_value("student42")
            app.text_input(key="login_password").set_value("Secret123!")
            app.button[0].click().run()
            self.assertFalse(app.exception)
            self.assertIn("tn_session=new-token", self.html(app))
            self.assertIn("SameSite=Strict", self.html(app))
            # Even if the old cookie is still readable and the database is down, logout must stick.
            with patch("auth.cookie_token", return_value="new-token"), patch("shared.student_sessions.revoke", side_effect=Error("down")) as revoke, \
                 patch("shared.student_sessions.restore", return_value=self.STUDENT) as restore:
                app.button(key="home_sign_out").click().run()
                app.run()
                revoke.assert_called_with("new-token")
                restore.assert_not_called()
        self.assertFalse(app.exception)
        self.assertNotIn("student", app.session_state)
        self.assertIn("tn_session=;", self.html(app))
        self.assertTrue(app.text_input(key="login_username"))

    def test_locked_login_explains_the_wait(self):
        with patch("repository.authenticate", side_effect=LoginLocked("Bạn đã nhập sai quá nhiều lần. Thử lại sau 2 phút.")):
            app = self.app()
            app.text_input(key="login_username").set_value("student_new")
            app.text_input(key="login_password").set_value("Secret123!")
            app.button[0].click().run()
        self.assertFalse(app.exception)
        self.assertIn("Thử lại sau 2 phút", app.error[0].value)

    def password_page(self, current, new, confirm):
        app = AppTest.from_file(str(WEB_ROOT / "pages" / "Doi_Mat_Khau.py"), default_timeout=10)
        app.session_state.student = {"student_id": 42, "username": "student42", "full_name": "Học sinh"}
        app.run()
        self.assertFalse(app.exception)
        for key, value in (("password_current", current), ("password_new", new), ("password_confirm", confirm)):
            app.text_input(key=key).set_value(value)
        next(b for b in app.button if b.label == "Lưu mật khẩu mới").click().run()
        self.assertFalse(app.exception)
        return app

    def test_student_changes_password_on_web(self):
        # sign_in starts a fresh browser session; never write one to a configured database.
        with patch("repository.change_student_password") as change, patch("shared.student_sessions.create", return_value="fresh"):
            app = self.password_page("Cu123456", "Moi12345", "khac")
            change.assert_not_called()
            self.assertIn("chưa khớp", app.error[0].value)
            app = self.password_page("Cu123456", "Moi12345", "Moi12345")
            change.assert_called_once_with(42, "Cu123456", "Moi12345")
            self.assertTrue(app.success)
            self.assertIn("tn_session=fresh", self.html(app))
        with patch("repository.change_student_password", side_effect=ValueError("Mật khẩu hiện tại không đúng.")):
            self.assertIn("không đúng", self.password_page("x", "Moi12345", "Moi12345").error[0].value)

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
