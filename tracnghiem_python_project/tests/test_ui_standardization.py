"""Automated tests for unified UI layout, navigation active states and design components."""
from datetime import datetime
from pathlib import Path
import sys
import unittest
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "web_app"))

from streamlit.testing.v1 import AppTest
from home_ui import home_navigation, recent_results, score_text
from school_ui import school_layout, heading, stamp, recovery_navigation
from history_ui import history_layout, answer_markup, summary_markup
from admin_app.ui.desktop import staff_destinations
from shared import school


class UIStandardizationTests(unittest.TestCase):
    def setUp(self):
        self.student = {"student_id": 42, "full_name": "Nguyễn Văn A", "username": "student_a"}
        self.links = patch("streamlit.page_link").start()
        self.addCleanup(patch.stopall)

    def test_home_navigation_active_indices(self):
        """Verify that all active tabs inject the correct CSS active selector."""
        for active_name, expected_idx in [
            ("home", 1),
            ("exam", 2),
            ("history", 3),
            ("assignments", 4),
            ("study", 5),
            ("unknown_fallback", 1),
        ]:
            script = f"""
import streamlit as st
from home_ui import home_navigation
student = {self.student}
home_navigation(student, active="{active_name}")
"""
            app = AppTest.from_string(script).run()
            self.assertFalse(app.exception)
            html_content = " ".join(element.proto.body for element in app.get("html"))
            self.assertIn(f":nth-child({expected_idx}) a", html_content)
            self.assertIn("Hệ thống", html_content)
            self.assertIn("Nguyễn Văn A", html_content)

    def test_school_layout_forwards_active_tab(self):
        """Verify school_layout integrates cleanly with home_navigation."""
        script = f"""
import streamlit as st
from school_ui import school_layout
student = {self.student}
with school_layout(student, active="assignments"):
    st.write("Content here")
"""
        app = AppTest.from_string(script).run()
        self.assertFalse(app.exception)
        html_content = " ".join(element.proto.body for element in app.get("html"))
        # assignments is index 4
        self.assertIn(":nth-child(4) a", html_content)
        self.assertTrue(any(w.value == "Content here" for w in app.markdown))

    def test_history_layout_sets_history_active_tab(self):
        """Verify history_layout highlights history tab (index 3)."""
        script = f"""
import streamlit as st
from history_ui import history_layout
student = {self.student}
with history_layout(student):
    st.write("History Content")
"""
        app = AppTest.from_string(script).run()
        self.assertFalse(app.exception)
        html_content = " ".join(element.proto.body for element in app.get("html"))
        self.assertIn(":nth-child(3) a", html_content)
        self.assertTrue(any(w.value == "History Content" for w in app.markdown))

    def test_practice_setup_in_school_shell(self):
        """Verify render_practice renders inside the unified school layout with active exam tab."""
        script = f"""
from learning_ui import render_practice
student = {self.student}
render_practice(student)
"""
        with patch("learning_repository.resume_practice", return_value=None), \
             patch("repository.subjects", return_value=[{"subject_id": 1, "subject_name": "Toán"}]), \
             patch("learning_repository.practice_question_count", return_value=20):
            app = AppTest.from_string(script).run()
            self.assertFalse(app.exception)
            html_content = " ".join(element.proto.body for element in app.get("html"))
            # Exam tab is index 2
            self.assertIn(":nth-child(2) a", html_content)
            self.assertIn("Làm bài thi tự luyện", html_content)
            self.assertTrue(any(b.label == "Bắt đầu bài thi" for b in app.button))
            self.assertTrue(any(b.label == "Đăng xuất" for b in app.button))

    def test_score_text_formatting(self):
        self.assertEqual(score_text(10), "10,0 / 10")
        self.assertEqual(score_text(8.5), "8,5 / 10")
        self.assertEqual(score_text(0), "0,0 / 10")
        self.assertEqual(score_text(6.67), "6,67 / 10")

    def test_desktop_theme_styling(self):
        import tkinter as tk
        from admin_app.ui.widgets import theme
        root = tk.Tk()
        root.withdraw()
        try:
            theme(root)
            import tkinter.ttk as ttk
            style = ttk.Style(root)
            # Verify Treeview configuration
            rowheight = style.lookup('Treeview', 'rowheight')
            self.assertEqual(int(rowheight), 38)
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
