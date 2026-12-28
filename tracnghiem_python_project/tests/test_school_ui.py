"""Role-aware portal behavior and safe export/provider contracts."""
import json
from pathlib import Path
import sys
import time
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "web_app"))
from streamlit.testing.v1 import AppTest
from shared import school
import ai_tutor
from shared.reports import csv_report
from repository import Error


class SchoolUITests(unittest.TestCase):
    def setUp(self):
        self.teacher = school.Account(school.Role.TEACHER, 2, "teacher", "Giáo viên")
        self.admin = school.Account(school.Role.ADMIN, 1, "admin", "Quản trị")
        self.links = patch("streamlit.page_link")
        self.links.start()
        self.addCleanup(self.links.stop)







    def test_csv_neutralizes_formulas_and_preserves_missing_scores(self):
        payload = csv_report([dict(class_name="6A", username="student", full_name="=HYPERLINK(1)", status="Chưa làm", completed_count=0, score=None)]).decode("utf-8-sig")
        self.assertIn("'=HYPERLINK", payload)
        self.assertNotIn("None", payload)

    def test_openai_adapter_uses_stateless_bounded_request_and_no_identifiers(self):
        client = MagicMock()
        client.__enter__.return_value = client
        client.responses.create.return_value = SimpleNamespace(status="completed", output_text="Lời giải", usage=SimpleNamespace(total_tokens=20))
        module = SimpleNamespace(OpenAI=MagicMock(return_value=client))
        result = {"subject_name": "Toán", "student_id": 999, "full_name": "Không gửi tên này", "details": [dict(text="Hai cộng ba?", options=["3", "4", "5", "6"], correct=2, choice=1, explanation="2+3=5", grade=6)]}
        context = ai_tutor.build_context(result, 0)
        with patch.dict(sys.modules, {"openai": module}), patch.dict("os.environ", {"OPENAI_API_KEY": "fake-not-used"}):
            self.assertEqual(ai_tutor._request_openai("test-model", context, 600), ("Lời giải", 20))
        kwargs = client.responses.create.call_args.kwargs
        self.assertFalse(kwargs["store"])
        self.assertEqual(kwargs["max_output_tokens"], 600)
        self.assertNotIn("student_id", kwargs["input"])
        self.assertNotIn("Không gửi tên này", kwargs["input"])
        self.assertEqual(json.loads(kwargs["input"])["correct_label"], "C")

    def student_page(self):
        app = AppTest.from_file(str(ROOT / "web_app/pages/Bai_Duoc_Giao.py"), default_timeout=10)
        app.session_state.student = {"student_id": 42, "username": "student42", "full_name": "Học sinh"}
        return app

    def assignment_row(self):
        return dict(assignment_id=10, title="Bài của lớp", grade=6, subject_name="Toán", opens_at=time.time() - 100,
                    closes_at=time.time() + 2000, duration_seconds=1200, max_attempts=1, completed_count=0,
                    release_policy="after_close", last_run_id="a" * 32, state="todo")

    def attempts(self, *scores):
        rows = [dict(run_id=chr(97 + i) * 32, number=i + 1, status="submitted", submitted_at=1000, score=s) for i, s in enumerate(scores)]
        best = max((r for r in rows if r["score"] is not None), key=lambda r: r["score"], default={"run_id": None, "score": None})
        return dict(score_policy="best", official_run_id=best["run_id"], official_score=best["score"], attempts=rows)

    def test_student_opens_official_attempt_first_and_can_switch(self):
        def get_run(student_id, run_id):
            return dict(id=run_id, status="submitted", result=None, score=10 if run_id[0] == "a" else 0, release_at=time.time() + 2000)
        row = {**self.assignment_row(), "completed_count": 2, "max_attempts": 3, "release_policy": "immediate", "last_run_id": "b" * 32}
        with patch("learning_repository.schema_ready", return_value=True), patch("learning_repository.student_assignments", return_value=[row]), \
             patch("learning_repository.get_run", side_effect=get_run), patch("learning_repository.assignment_attempts", return_value=self.attempts(10, 0)):
            app = self.student_page().run()
            self.assertFalse(app.exception)
            self.assertTrue(any("Điểm chính thức: 10,0 / 10" in m.value and "cao nhất" in m.value for m in app.markdown))
            self.assertTrue(any("10,0 / 10" in i.value for i in app.info))
            picker = next(s for s in app.selectbox if s.label == "Xem lượt")
            self.assertEqual(picker.value, "a" * 32)
            picker.set_value("b" * 32).run()
            self.assertTrue(any("0,0 / 10" in i.value and "10,0" not in i.value for i in app.info))

    def test_active_assignment_focuses_exam_and_saves_only_selected_answer(self):
        run = dict(id="a" * 32, assignment_id=10, status="active", title="Bài của lớp", subject_name="Toán", difficulty="EASY",
                   questions=[dict(text="Hai cộng ba?", options=["3", "4", "5", "6"])], answers=[None], current=0,
                   started_at=time.time(), deadline=time.time() + 1200, release_at=time.time() + 2000, ai_enabled=False, practice_mode=False, result=None, score=None, attempts_left=1)
        def save(student_id, run_id, index, answer):
            run["answers"][index] = answer
            return run
        with patch("learning_repository.schema_ready", return_value=True), patch("learning_repository.student_assignments", return_value=[self.assignment_row()]), \
             patch("learning_repository.get_run", return_value=run), patch("learning_repository.save_answer", side_effect=save) as save_answer:
            app = self.student_page().run()
            self.assertFalse(app.exception)
            self.assertEqual([h.value for h in app.title], [])
            body = " ".join(element.proto.body for element in app.get("html"))
            self.assertIn('class="exam-heading"', body)
            self.assertNotIn('class="school-heading"', body)
            app.radio[0].set_value(2).run()
            save_answer.assert_called_once_with(42, "a" * 32, 0, 2)
            self.assertEqual(app.radio[0].value, 2)
            jump = app.button(key="durable_desktop_" + "a" * 32 + "_0")
            self.assertEqual((jump.label, jump.icon), ("1", ""))
            self.assertIn("đã trả lời, đang xem", jump.help)

    def test_exam_and_review_show_markdown_characters_literally(self):
        run = dict(id="a" * 32, assignment_id=10, status="active", title="Bài của lớp", subject_name="Toán", difficulty="EASY",
                   questions=[dict(text="Tính 2*3*4 và <b>", options=["8*pi*2", "4", "5", "6"])], answers=[None], current=0,
                   started_at=time.time(), deadline=time.time() + 1200, release_at=time.time() + 2000, ai_enabled=False,
                   practice_mode=False, result=None, score=None, attempts_left=1)
        with patch("learning_repository.schema_ready", return_value=True), patch("learning_repository.student_assignments", return_value=[self.assignment_row()]), \
             patch("learning_repository.get_run", return_value=run):
            app = self.student_page().run()
        self.assertFalse(app.exception)
        self.assertIn("Tính 2*3*4 và &lt;b&gt;", " ".join(element.proto.body for element in app.get("html")))
        self.assertEqual(app.radio[0].options[0], r"A 8\*pi\*2")
        body = " ".join(element.proto.body for element in app.get("html"))
        self.assertIn('class="legend"', body)
        detail = dict(text="Hai", options=["1", "2", "3", "4"], choice=None, correct=1, explanation="Vì 2*3*4\n= 24", source_reference="Sách *A*")
        result = dict(subject_name="Toán", score=0, correct=0, total=1, unanswered=1, details=[detail])
        app = AppTest.from_string("from learning_ui import result_answers\nresult_answers(" + repr(result) + ", 'x')").run()
        self.assertFalse(app.exception)
        self.assertIn("Vì 2*3*4\n= 24", " ".join(element.proto.body for element in app.get("html")))
        self.assertTrue(any(r"Sách \*A\*" in c.value for c in app.caption))

    def test_unreleased_submission_exposes_no_score_or_correct_answer(self):
        run = dict(id="a" * 32, assignment_id=10, status="submitted", title="Bài của lớp", questions=[], answers=[],
                   result=None, release_at=time.time() + 2000, ai_enabled=False, practice_mode=False, score=None, attempts_left=0)
        row = self.assignment_row()
        row["completed_count"] = 1
        with patch("learning_repository.schema_ready", return_value=True), patch("learning_repository.student_assignments", return_value=[row]), \
             patch("learning_repository.get_run", return_value=run), patch("learning_repository.assignment_attempts", return_value=self.attempts(None)):
            app = self.student_page().run()
        self.assertFalse(app.exception)
        self.assertTrue(any("công bố" in i.value for i in app.info))
        self.assertFalse(app.expander)
        body = " ".join(element.proto.body for element in app.get("html"))
        self.assertNotIn('class="school-score"', body)

    def test_immediate_submission_with_attempts_left_shows_only_score(self):
        run = dict(id="a" * 32, assignment_id=10, status="submitted", title="Bài của lớp", questions=[], answers=[],
                   result=None, release_at=time.time() + 2000, ai_enabled=False, practice_mode=False, score=6.67, attempts_left=1)
        row = {**self.assignment_row(), "completed_count": 1, "max_attempts": 2, "release_policy": "immediate"}
        with patch("learning_repository.schema_ready", return_value=True), patch("learning_repository.student_assignments", return_value=[row]), \
             patch("learning_repository.get_run", return_value=run), patch("learning_repository.assignment_attempts", return_value=self.attempts(6.67)):
            app = self.student_page().run()
        self.assertFalse(app.exception)
        self.assertTrue(any("Bạn được 6,67 / 10" in i.value and "hết lượt" in i.value for i in app.info))
        self.assertFalse(app.expander)

    def test_student_not_ready_and_denied_study_have_recovery_controls(self):
        with patch("learning_repository.schema_ready", return_value=False), patch("streamlit.switch_page") as switch:
            app = self.student_page().run()
            app.button(key="recovery_sign_out").click().run()
        self.assertNotIn("student", app.session_state)
        switch.assert_called_with("app.py")
        with patch("learning_repository.get_run", side_effect=school.AccessDenied("denied")):
            app = AppTest.from_file(str(ROOT / "web_app/pages/On_Tap.py"), default_timeout=10)
            app.session_state.student = {"student_id": 42, "username": "student", "full_name": "Học sinh"}
            app.query_params["run"] = "a" * 32
            app.run()
        self.assertFalse(app.exception)
        self.assertTrue(app.button(key="recovery_clear_run"))
        self.assertTrue(app.button(key="recovery_sign_out"))

    def test_assignment_picker_starts_with_the_state(self):
        rows = [{**self.assignment_row(), "assignment_id": i, "state": state, "last_run_id": None} for i, state in enumerate(("active", "todo", "upcoming", "done", "missed"), 1)]
        with patch("learning_repository.schema_ready", return_value=True), patch("learning_repository.student_assignments", return_value=rows):
            app = self.student_page().run()
        self.assertFalse(app.exception)
        self.assertEqual([o.split(" · ")[0] for o in app.selectbox[0].options], ["Đang làm", "Chưa làm", "Sắp mở", "Đã nộp", "Đã quá hạn"])

    def test_study_book_shows_twenty_at_a_time_and_returns_to_page_one(self):
        def item(i):
            question = dict(text=f"Câu {i}", options=["1", "2", "3", "4"], choice=None, correct=0, question_id=i)
            return dict(run_id="a" * 32, index=i, title="Tự luyện", subject_name="Toán", question=question, bookmarked=i < 25, needs_help=False, understood=False)
        with patch("learning_repository.schema_ready", return_value=True), patch("learning_repository.study_items", return_value=[item(i) for i in range(45)]):
            app = AppTest.from_file(str(ROOT / "web_app/pages/On_Tap.py"), default_timeout=10)
            app.session_state.student = {"student_id": 42, "username": "student", "full_name": "Học sinh"}
            app.run()
            self.assertFalse(app.exception)
            self.assertEqual(len(app.expander), 20)
            self.assertTrue(any("Trang 1 / 3" in c.value for c in app.caption))
            app.button(key="study_page_next").click().run()
            app.button(key="study_page_next").click().run()
            self.assertEqual([e.label for e in app.expander][0], "Câu 40")
            self.assertEqual(len(app.expander), 5)
            self.assertTrue(app.button(key="study_page_next").disabled)
            app.radio[0].set_value("Đã lưu").run()
            self.assertTrue(any("Trang 1 / 2" in c.value for c in app.caption))
            self.assertEqual(app.expander[0].label, "Câu 0")

    def ai_panel(self, mode):
        run = dict(id="a" * 32, ai_enabled=True)
        script = f"from learning_ui import ai_controls\nai_controls(42, {run!r}, 0, 'x', mode={mode!r})"
        app = AppTest.from_string(script)
        app.session_state["x_ai_0"] = {"answer": "Gợi ý", "request_id": "r"}
        return app.run()

    def test_ai_feedback_is_only_offered_for_released_explanations(self):
        with patch("ai_tutor.configured", return_value=True), patch("ai_tutor.report_answer") as report:
            app = self.ai_panel("hint")
            self.assertFalse(app.exception)
            self.assertFalse([b for b in app.button if b.label == "Gửi phản ánh"])
            for error, message in ((ValueError("Nội dung phản ánh cần từ 1 đến 1000 ký tự."), "1000 ký tự"), (Error("private"), "Chưa gửi được phản ánh")):
                report.side_effect = error
                app = self.ai_panel("explain")
                next(b for b in app.button if b.label == "Gửi phản ánh").click().run()
                self.assertFalse(app.exception)
                shown = " ".join(e.value for e in [*app.warning, *app.error])
                self.assertIn(message, shown)
                self.assertNotIn("private", shown)
                self.assertFalse(app.success)

    def test_first_start_asks_for_nothing_and_sends_no_statistics(self):
        import tomllib
        for folder in (ROOT, ROOT.parent):
            config = tomllib.loads((folder / ".streamlit" / "config.toml").read_text(encoding="utf-8"))
            self.assertIs(config["server"]["showEmailPrompt"], False)
            self.assertIs(config["browser"]["gatherUsageStats"], False)
            self.assertNotIn("headless", config["server"])

    def test_durable_timer_retains_five_minute_warning(self):
        for remaining, warning in ((290, True), (600, False)):
            script = "import time\nfrom learning_ui import _countdown\n_countdown(42, {'id':'a'*32, 'deadline':time.time()+" + str(remaining) + "})"
            app = AppTest.from_string(script).run()
            self.assertFalse(app.exception)
            html = " ".join(element.proto.body for element in app.get("html"))
            self.assertEqual('class="timer timer-warning"' in html, warning)

    def test_resumed_practice_keeps_result_destination_after_submit_rerun(self):
        run = {"id": "b" * 32, "assignment_id": None, "status": "active"}
        script = "from learning_ui import render_practice\nrender_practice({'student_id':42,'full_name':'Học sinh kiểm thử'})"
        with patch("learning_repository.resume_practice", return_value=run) as resume, patch("repository.subjects", return_value=[]), \
             patch("learning_repository.get_run", return_value=run), patch("learning_ui.render_run", return_value=run):
            app = AppTest.from_string(script).run()
            self.assertFalse(app.exception)
            run["status"] = "submitted"
            app.run()
            self.assertFalse(app.exception)
            self.assertEqual(resume.call_count, 1)
            body = " ".join(element.proto.body for element in app.get("html"))
            self.assertIn("Kết quả tự luyện", body)
            self.assertIn(":nth-child(2) a", body)
            # Opening "Làm bài thi" from the menu has no run in the URL and must offer a new exam.
            resume.return_value = None
            app.query_params.clear()
            app.run()
        self.assertFalse(app.exception)
        body = " ".join(element.proto.body for element in app.get("html"))
        self.assertIn("Làm bài thi tự luyện", body)
        self.assertNotIn("Kết quả tự luyện", body)

    def test_retired_staff_route_has_no_login_or_management_actions(self):
        with patch("shared.school.authenticate_account") as authenticate:
            app = AppTest.from_file(str(ROOT / "web_app/pages/Nha_Truong.py")).run()
        self.assertFalse(app.exception)
        self.assertFalse(app.text_input)
        self.assertFalse(app.button)
        authenticate.assert_not_called()
        self.assertTrue(any("desktop" in item.value for item in app.info))

    def test_old_staff_session_does_not_redirect_student_app(self):
        app = AppTest.from_file(str(ROOT / "web_app/app.py"))
        app.session_state.staff_account = self.admin
        with patch("streamlit.switch_page") as switch:
            app.run()
        self.assertFalse(app.exception)
        self.assertNotIn("staff_account", app.session_state)
        self.assertEqual(app.title, [])
        switch.assert_not_called()
        self.assertTrue(app.text_input(key="login_username"))
