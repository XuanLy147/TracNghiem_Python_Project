"""Regression coverage for answers, deadline boundaries and submission retries."""
from pathlib import Path
from contextlib import closing
import sqlite3
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

WEB_ROOT = Path(__file__).resolve().parents[1] / "web_app"
sys.path.insert(0, str(WEB_ROOT))
from exam.engine import create_attempt, freeze_attempt, remaining_seconds, save_result
from exam.questions import DEMO_QUESTIONS
from repository import Error
from streamlit.testing.v1 import AppTest


class SeedTests(unittest.TestCase):
    def test_corrected_sample_answers(self):
        lines = (Path(__file__).resolve().parents[1] / "database" / "tracnghiem_python2.sql").read_text(encoding="utf-8").splitlines()
        # cosA = (36 + 49 - 25) / (2 * 6 * 7) = 5/7, option B.
        cosine = next(line for line in lines if "Tính cosA?" in line)
        self.assertIn("'5/7'", cosine)
        self.assertTrue(cosine.rstrip().endswith("'B'),"), cosine)
        digit = next(line for line in lines if "số 345" in line)
        self.assertIn("Chữ số hàng chục của số 345 là?", digit)
        self.assertTrue(digit.rstrip().endswith("'B'),"), digit)


class ExamEngineTests(unittest.TestCase):
    def test_deadline_and_frozen_retry(self):
        attempt = create_attempt(DEMO_QUESTIONS[:3], 60, now=100)
        attempt["answers"] = [1, 0, None]
        self.assertEqual(remaining_seconds(attempt, now=100), 60)
        self.assertEqual(remaining_seconds(attempt, now=159.1), 1)
        self.assertEqual(remaining_seconds(attempt, now=160), 0)
        result = freeze_attempt(attempt, "manual", now=161)
        self.assertEqual((result["reason"], result["correct"], result["unanswered"]), ("timeout", 1, 1))
        self.assertEqual(result["elapsed_seconds"], 60)
        attempt["answers"][0] = 0
        self.assertIs(freeze_attempt(attempt, "manual", now=180), result)
        self.assertEqual(result["details"][0]["choice"], 1)

    def test_save_is_durable_and_idempotent(self):
        result = freeze_attempt(create_attempt(DEMO_QUESTIONS[:2], 60, now=100), "manual", now=120)
        with TemporaryDirectory() as directory:
            db = Path(directory) / "results.sqlite3"
            saved = save_result(result, db)
            altered = {**result, "score": 10}
            self.assertEqual(save_result(altered, db), saved)
            with closing(sqlite3.connect(db)) as connection:
                self.assertEqual(connection.execute("SELECT COUNT(*) FROM demo_results").fetchone()[0], 1)

    def test_all_sample_questions_are_distinct_and_valid(self):
        self.assertEqual(len(DEMO_QUESTIONS), 40)
        self.assertEqual(len({q["text"] + q["code"] for q in DEMO_QUESTIONS}), 40)
        create_attempt(DEMO_QUESTIONS, 60)


class ExamScreenTests(unittest.TestCase):
    def app(self):
        for name, options in [("auth.navigation", {"return_value": None}),
                              ("repository.save_submission", {"side_effect": lambda result, student_id: result})]:
            patcher = patch(name, **options)
            patcher.start()
            self.addCleanup(patcher.stop)
        app = AppTest.from_file(str(WEB_ROOT / "pages" / "Lam_Bai_Thi.py"), default_timeout=10)
        app.session_state["student"] = {"student_id": 101, "username": "student", "full_name": "Học viên"}
        app.session_state["exam_attempt"] = create_attempt(DEMO_QUESTIONS, 2700,
            context={"student_id": 101, "subject_id": 1, "subject_name": "Python", "difficulty": "MEDIUM"})
        app.session_state["exam_current"] = 0
        app.run()
        self.assertFalse(app.exception)
        return app

    def button(self, app, label):
        return next(button for button in app.button if button.label == label)

    def test_answers_survive_navigation_and_submission_uses_them(self):
        app = self.app()
        app.radio[0].set_value(1).run()
        self.button(app, "Câu tiếp").click().run()
        app.radio[0].set_value(0).run()
        self.button(app, "Câu trước").click().run()
        self.assertEqual(app.radio[0].value, 1)
        self.assertEqual(app.session_state["exam_attempt"]["answers"][:2], [1, 0])
        self.button(app, "Nộp bài").click().run()
        self.assertTrue(any("Còn 38 câu" in item.value for item in app.warning))
        app.button(key="confirm_submit").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["exam_attempt"]["status"], "submitted")
        self.assertEqual(app.session_state["exam_attempt"]["result"]["correct"], 1)

    def test_expiry_rejects_late_answer_and_retries_failed_save(self):
        app = self.app()
        attempt = app.session_state["exam_attempt"]
        attempt["deadline"] = time.time() - 1
        app.session_state["exam_attempt"] = attempt
        with patch("repository.save_submission", side_effect=Error("locked")):
            app.radio[0].set_value(1).run()
        self.assertFalse(app.exception)
        result = app.session_state["exam_attempt"]["result"]
        self.assertEqual(result["reason"], "timeout")
        self.assertIsNone(result["details"][0]["choice"])
        self.assertEqual(len(app.radio), 0)
        self.button(app, "Thử lưu lại").click().run()
        self.assertEqual(app.session_state["exam_attempt"]["status"], "submitted")
        self.assertEqual(app.session_state["exam_attempt"]["result"]["id"], result["id"])


if __name__ == "__main__":
    unittest.main()
