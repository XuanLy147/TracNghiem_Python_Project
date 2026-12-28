"""Real MySQL integration tests in an isolated, generated test database.

Set RUN_MYSQL_TESTS=1 to enable. No tables or rows in the configured application
database are touched; the temporary database is created and removed by this test.
"""
from contextlib import closing
from pathlib import Path
import os
import re
import subprocess
import sys
import unittest
from unittest.mock import patch
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "web_app"))
sys.path.insert(0, str(ROOT))
from shared.db import DB_CONFIG, connect
from database.migrate_web import migrate
from database.migrate_school import migrate as migrate_school
from database.migrate_learning import migrate as migrate_learning
import learning_repository as learning
import repository
from shared import login_guard, school, student_sessions
from shared.passwords import hash_password
from exam.engine import create_attempt, freeze_attempt
from repository import AccountExists, Error, authenticate, attempt_result, history, load_questions, question_count, register_student, save_submission


@unittest.skipUnless(os.getenv("RUN_MYSQL_TESTS") == "1", "Set RUN_MYSQL_TESTS=1 for isolated MySQL integration tests")
class MySQLWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import mysql.connector
        cls.database_name = "tracnghiem_test_" + uuid4().hex[:16]
        config = {k: v for k, v in DB_CONFIG.items() if k != "database"}
        cls.server_config = config
        with closing(mysql.connector.connect(**config)) as connection, closing(connection.cursor()) as cursor:
            cursor.execute(f"CREATE DATABASE `{cls.database_name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
        cls.config_patch = patch.dict(DB_CONFIG, {"database": cls.database_name})
        cls.config_patch.start()
        try:
            schema = (ROOT / "database" / "tracnghiem_python2.sql").read_text(encoding="utf-8")
            schema = re.sub(r"--[^\n]*", "", schema)
            with closing(connect()) as connection, closing(connection.cursor()) as cursor:
                for statement in schema.split(";"):
                    if statement.strip().startswith("CREATE TABLE"):
                        cursor.execute(statement)
                connection.commit()
            migrate()
            migrate()
            migrate_school()
            migrate_school()
            migrate_learning()
            migrate_learning()
        except Exception:
            cls.tearDownClass()
            raise

    @classmethod
    def tearDownClass(cls):
        import mysql.connector
        cls.config_patch.stop()
        if not re.fullmatch(r"tracnghiem_test_[0-9a-f]{16}", cls.database_name):
            raise RuntimeError("Refusing to remove a database outside the generated test namespace")
        with closing(mysql.connector.connect(**cls.server_config)) as connection, closing(connection.cursor()) as cursor:
            cursor.execute(f"DROP DATABASE `{cls.database_name}`")

    def register(self):
        username = "test_" + uuid4().hex[:12]
        student_id = register_student(username, "Password123!", "Học viên kiểm thử")
        return student_id, username

    def bank(self):
        with closing(connect()) as connection, closing(connection.cursor()) as cursor:
            cursor.execute("INSERT INTO subjects(subject_name) VALUES(%s)", ("Môn kiểm thử " + uuid4().hex[:8],))
            subject_id = cursor.lastrowid
            cursor.executemany("""INSERT INTO questions (subject_id,difficulty_level,question_content,option_a,option_b,option_c,option_d,correct_option)
                VALUES(%s,'EASY',%s,'Một','Hai','Ba','Bốn','B')""", [(subject_id, f"Câu hỏi {i}") for i in range(3)])
            connection.commit()
        return subject_id

    def submission(self, student_id, subject_id):
        questions = load_questions(subject_id, "EASY", 3)
        attempt = create_attempt(questions, 60, now=100,
            context={"student_id": student_id, "subject_id": subject_id, "subject_name": "Môn kiểm thử", "difficulty": "EASY"})
        attempt["answers"] = [questions[0]["correct"], None, (questions[2]["correct"] + 1) % 4]
        return freeze_attempt(attempt, "manual", now=120)

    def test_registration_login_duplicates_and_password_hash(self):
        student_id, username = self.register()
        self.assertEqual(authenticate(username, "Password123!")["student_id"], student_id)
        self.assertIsNone(authenticate(username, "wrong"))
        self.assertIsNone(authenticate("' OR 1=1 --", "anything"))
        with self.assertRaises(AccountExists):
            register_student(username, "Password123!", "Tên khác")
        with closing(connect()) as connection, closing(connection.cursor()) as cursor:
            cursor.execute("SELECT password_hash FROM students WHERE student_id=%s", (student_id,))
            self.assertTrue(cursor.fetchone()[0].startswith("$2b$"))

    def test_legacy_plaintext_password_is_upgraded(self):
        username = "old_" + uuid4().hex[:10]
        with closing(connect()) as connection, closing(connection.cursor()) as cursor:
            cursor.execute("INSERT INTO students(username,password_hash,full_name) VALUES(%s,'123','Học viên cũ')", (username,))
            connection.commit()
        self.assertIsNotNone(authenticate(username, "123"))
        self.assertIsNotNone(authenticate(username, "123"))
        with closing(connect()) as connection, closing(connection.cursor()) as cursor:
            cursor.execute("SELECT password_hash FROM students WHERE username=%s", (username,))
            self.assertTrue(cursor.fetchone()[0].startswith("$2b$"))

    def test_submission_history_snapshot_access_and_idempotency(self):
        student_id, _ = self.register()
        another_student, _ = self.register()
        subject_id = self.bank()
        self.assertEqual(question_count(subject_id, "EASY"), 3)
        with self.assertRaises(ValueError):
            load_questions(subject_id, "EASY", 4)
        result = self.submission(student_id, subject_id)
        saved = save_submission(result, student_id)
        retry = save_submission({**result, "score": 10}, student_id)
        self.assertEqual(retry["attempt_id"], saved["attempt_id"])
        self.assertEqual(retry["score"], result["score"])
        self.assertEqual(len(history(student_id)), 1)
        self.assertEqual(history(another_student), [])
        self.assertIsNone(attempt_result(another_student, saved["attempt_id"]))
        with self.assertRaises(ValueError):
            save_submission(result, another_student)
        with closing(connect()) as connection, closing(connection.cursor()) as cursor:
            cursor.execute("SELECT student_choice,is_correct FROM attempt_details WHERE attempt_id=%s ORDER BY detail_id", (saved["attempt_id"],))
            details = cursor.fetchall()
            self.assertEqual(details[0], ("B", 1))
            self.assertEqual(details[1], ("UNANSWERED", 0))
            self.assertEqual(len(details), 3)
            cursor.execute("UPDATE questions SET question_content='Nội dung mới' WHERE subject_id=%s", (subject_id,))
            connection.commit()
        snapshot = attempt_result(student_id, saved["attempt_id"])
        self.assertEqual(snapshot["details"][0]["text"], result["details"][0]["text"])

    def test_failed_detail_insert_rolls_back_whole_attempt(self):
        student_id, _ = self.register()
        result = self.submission(student_id, self.bank())
        result["details"][0]["question_id"] = -999999
        with self.assertRaises(Error):
            save_submission(result, student_id)
        self.assertEqual(history(student_id), [])

    def school_admin(self):
        username = "admin_" + uuid4().hex[:12]
        with closing(connect()) as connection, closing(connection.cursor()) as cursor:
            cursor.execute("INSERT INTO admins(username,password_hash) VALUES(%s,%s)",
                           (username, hash_password("Admin123!")))
            connection.commit()
        return school.authenticate_account("admin", username, "Admin123!")

    def teacher(self, admin):
        username = "teacher_" + uuid4().hex[:10]
        identifier = school.create_teacher(admin, username, "Teacher123!", "Giáo viên kiểm thử")
        teacher = school.authenticate_account("teacher", username, "Teacher123!")
        self.assertEqual(teacher.account_id, identifier)
        self.assertFalse(hasattr(teacher, "password_hash"))
        return teacher

    def test_school_teacher_class_scope_and_student_scope(self):
        admin = self.school_admin()
        teacher, another_teacher = self.teacher(admin), self.teacher(admin)
        year = school.create_school_year(admin, 2026)
        self.assertEqual(school.create_school_year(admin, 2026), year)
        class_a = school.create_class(admin, year, 6, "6A_" + uuid4().hex[:8])
        class_b = school.create_class(admin, year, 10, "10A_" + uuid4().hex[:8])
        subject = self.bank()
        student_id, username = self.register()
        student = school.authenticate_account("student", username, "Password123!")
        enrollment = school.enroll_student(admin, class_a, student_id)
        self.assertEqual(school.enroll_student(admin, class_a, student_id), enrollment)
        with self.assertRaises(school.AccessDenied):
            school.class_roster(teacher, class_a)
        school.assign_teacher(admin, class_a, subject, teacher.account_id)
        school.assign_teacher(admin, class_a, subject, teacher.account_id)
        school.assign_teacher(admin, class_b, subject, another_teacher.account_id)
        self.assertEqual([row["class_id"] for row in school.classes_for(teacher)], [class_a])
        self.assertEqual([row["class_id"] for row in school.classes_for(student)], [class_a])
        self.assertEqual([row["student_id"] for row in school.class_roster(teacher, class_a)], [student_id])
        self.assertEqual(len(school.teaching_for(teacher, class_a)), 1)
        self.assertEqual(school.teaching_for(teacher, class_b), [])
        for actor in (teacher, another_teacher, student):
            with self.assertRaises(school.AccessDenied):
                school.create_school_year(actor, 2029)
        with self.assertRaises(school.AccessDenied):
            school.class_roster(teacher, class_b)
        with self.assertRaises(school.AccessDenied):
            school.class_roster(student, class_a)

    def test_school_new_year_keeps_old_enrollment_and_attempt(self):
        admin = self.school_admin()
        year = school.create_school_year(admin, 2030)
        next_year = school.create_school_year(admin, 2031)
        first = school.create_class(admin, year, 6, "6A_" + uuid4().hex[:8])
        other = school.create_class(admin, year, 6, "6B_" + uuid4().hex[:8])
        following = school.create_class(admin, next_year, 7, "7A_" + uuid4().hex[:8])
        student_id, username = self.register()
        school.enroll_student(admin, first, student_id)
        with self.assertRaises(school.SchoolConflict):
            school.enroll_student(admin, other, student_id)
        saved = save_submission(self.submission(student_id, self.bank()), student_id)
        school.enroll_student(admin, following, student_id)
        student = school.authenticate_account("student", username, "Password123!")
        self.assertEqual([row["class_id"] for row in school.classes_for(student)], [following, first])
        self.assertEqual(history(student_id)[0]["attempt_id"], saved["attempt_id"])
        self.assertEqual(attempt_result(student_id, saved["attempt_id"])["score"], saved["score"])
        # The composite foreign key blocks a class from being paired with another year.
        with self.assertRaises(Error):
            with school.transaction() as cursor:
                cursor.execute("INSERT INTO class_enrollments(student_id,class_id,school_year_id) VALUES(%s,%s,%s)",
                               (student_id, first, next_year))

    def test_school_disabled_teacher_and_role_namespaces(self):
        admin = self.school_admin()
        teacher = self.teacher(admin)
        self.assertIsNone(school.authenticate_account("admin", teacher.username, "Teacher123!"))
        self.assertIsNone(school.authenticate_account("teacher", teacher.username, "wrong"))
        self.assertIsNone(school.authenticate_account("teacher", "' OR 1=1 --", "Teacher123!"))
        school.set_teacher_active(admin, teacher.account_id, False)
        self.assertIsNone(school.authenticate_account("teacher", teacher.username, "Teacher123!"))
        with self.assertRaises(school.AccessDenied):
            school.classes_for(teacher)
        school.set_teacher_active(admin, teacher.account_id, True)
        self.assertIsNotNone(school.authenticate_account("teacher", teacher.username, "Teacher123!"))
        with self.assertRaises(school.SchoolConflict):
            school.create_teacher(admin, teacher.username, "Teacher123!", "Giáo viên khác")
        self.assertTrue(any(row["teacher_id"] == teacher.account_id for row in school.teachers(admin)))

    def test_school_invalid_references_do_not_create_partial_rows(self):
        admin = self.school_admin()
        teacher = self.teacher(admin)
        year = school.create_school_year(admin, 2040)
        class_name = "12A_" + uuid4().hex[:8]
        classroom = school.create_class(admin, year, 12, class_name)
        with self.assertRaises(school.SchoolConflict):
            school.create_class(admin, year, 12, class_name)
        with self.assertRaises(ValueError):
            school.create_class(admin, 2_147_483_647, 12, "MissingYear")
        with self.assertRaises(ValueError):
            school.assign_teacher(admin, classroom, 2_147_483_647, teacher.account_id)
        self.assertEqual(school.teaching_for(admin, classroom), [])
        with self.assertRaises(ValueError):
            school.enroll_student(admin, classroom, 2_147_483_647)
        self.assertEqual(school.class_roster(admin, classroom), [])
        # Core table constraints also apply to callers outside the service.
        with self.assertRaises(Error):
            with school.transaction() as cursor:
                cursor.execute("INSERT INTO school_classes(school_year_id,grade,class_name) VALUES(%s,5,'InvalidGrade')", (year,))

    def learning_fixture(self, release="after_close", max_attempts=1, score_policy="best"):
        admin = self.school_admin()
        teacher = self.teacher(admin)
        year = school.create_school_year(admin, 2050)
        classroom = school.create_class(admin, year, 6, "6A_" + uuid4().hex[:8])
        subject = self.bank()
        school.assign_teacher(admin, classroom, subject, teacher.account_id)
        student_id, username = self.register()
        school.enroll_student(admin, classroom, student_id)
        topic = learning.create_topic(teacher, subject, 6, "Chương kiểm thử", "Chủ đề " + uuid4().hex[:6])
        questions = [learning.create_question(teacher, topic, f"Câu kiểm thử {i}", ["Một", "Hai", "Ba", "Bốn"], 1, "EASY", "Đáp án được duyệt là Hai.") for i in range(2)]
        for qid in questions:
            learning.approve_question(teacher, qid, 1)
        with patch("learning_repository.time.time", return_value=1000):
            assignment = learning.publish_assignment(teacher, "Bài kiểm thử", [classroom], questions, 900, 2000, 120,
                                                      max_attempts, score_policy, release, True)
        return admin, teacher, student_id, subject, classroom, topic, questions, assignment

    def correct_answers(self, run_id):
        import json
        with closing(connect()) as connection, closing(connection.cursor()) as cursor:
            cursor.execute("SELECT payload FROM exam_sessions WHERE run_id=%s", (run_id,))
            return [q["correct"] for q in json.loads(cursor.fetchone()[0])["questions"]]

    def test_desktop_student_crud_password_preservation_and_role_guard(self):
        from admin_app.services import DesktopService
        admin = self.school_admin()
        desktop = DesktopService(admin)
        teacher = DesktopService(self.teacher(admin))
        name = 'local_' + uuid4().hex[:12]
        sid = desktop.save_student(None, name, 'Học sinh local', 'Password123!')
        desktop.save_student(sid, name, 'Tên đã sửa', '')
        self.assertEqual(authenticate(name, 'Password123!')['student_id'], sid)
        self.assertEqual(desktop.students(name)[0]['full_name'], 'Tên đã sửa')
        with self.assertRaises(school.AccessDenied):
            teacher.students(name)
        with self.assertRaises(school.AccessDenied):
            teacher.save_student(sid, name, 'Không được sửa', '')
        year = school.create_school_year(admin, 2051)
        classroom = school.create_class(admin, year, 6, 'Local_' + uuid4().hex[:8])
        school.enroll_student(admin, classroom, sid)
        with self.assertRaisesRegex(ValueError, 'bảo toàn lịch sử'):
            desktop.delete_student(sid)
        self.assertIsNotNone(authenticate(name, 'Password123!'))
        # Legacy quiz_attempts has ON DELETE CASCADE: the local service must
        # explicitly preserve that history even without any school enrollment.
        legacy_sid, legacy_name = self.register()
        legacy_subject = self.bank()
        save_submission(self.submission(legacy_sid, legacy_subject), legacy_sid)
        with self.assertRaisesRegex(ValueError, 'bảo toàn lịch sử'):
            desktop.delete_student(legacy_sid)
        self.assertEqual(len(history(legacy_sid)), 1)

    def test_desktop_legacy_excel_is_atomic_and_teacher_cannot_import(self):
        from admin_app.services import DesktopService
        from io import BytesIO
        from openpyxl import Workbook
        admin = self.school_admin()
        desktop = DesktopService(admin)
        subject = self.bank()
        headers = ['subject_id','difficulty_level','question_content','option_a','option_b','option_c','option_d','correct_option']
        def workbook(rows):
            book = Workbook()
            book.active.append(headers)
            for row in rows:
                book.active.append(row)
            stream = BytesIO()
            book.save(stream)
            book.close()
            return stream.getvalue()
        valid = [subject, 'EASY', 'Câu Excel local', 'Một', 'Hai', 'Ba', 'Bốn', 'B']
        invalid_fk = [2_147_483_647, *valid[1:]]
        before = len(desktop.legacy_questions(subject))
        with self.assertRaisesRegex(ValueError, 'Dòng 3: không có môn học mã 2147483647'):
            desktop.import_legacy(workbook([valid, invalid_fk]))
        self.assertEqual(len(desktop.legacy_questions(subject)), before)
        with self.assertRaises(school.AccessDenied):
            DesktopService(self.teacher(admin)).import_legacy(workbook([valid]))
        self.assertEqual(desktop.import_legacy(workbook([valid]))['created'], 1)
        self.assertEqual(len(desktop.legacy_questions(subject)), before+1)
        with self.assertRaises(ValueError):
            desktop.import_legacy(workbook([[subject,'EASY','=1+1',*valid[3:]]]))

    def test_desktop_publish_student_web_submit_local_report_share_database(self):
        from admin_app.services import DesktopService
        admin, teacher, student_id, subject, classroom, topic, questions, _ = self.learning_fixture()
        desktop = DesktopService(teacher)
        desktop.ready()
        with patch('learning_repository.time.time', return_value=1000):
            assignment = desktop.publish('Local → web', [classroom], questions, '1970-01-01 07:15', '1970-01-01 07:33', '2', '1', 'best', 'immediate', False)
            run = learning.start_assignment(student_id, assignment)
            learning.save_answer(student_id, run['id'], 0, self.correct_answers(run['id'])[0])
            learning.submit_run(student_id, run['id'])
            report, help_rows, feedback = desktop.report(assignment)
            self.assertEqual(report['students'][0]['score'], 5.0)
            self.assertEqual(report['students'][0]['status'], 'Đã nộp')
            self.assertEqual(help_rows, [])
        school.unassign_teacher(admin, classroom, subject, teacher.account_id)
        with self.assertRaises(school.AccessDenied):
            desktop.report(assignment)

    def test_learning_assignment_e2e_snapshot_release_and_scope(self):
        admin, teacher, student_id, _, classroom, topic, questions, assignment = self.learning_fixture()
        stranger, _ = self.register()
        with patch("learning_repository.time.time", return_value=1000):
            with self.assertRaises(school.AccessDenied):
                learning.start_assignment(stranger, assignment)
            run = learning.start_assignment(student_id, assignment)
            self.assertEqual(learning.start_assignment(student_id, assignment)["id"], run["id"])
            self.assertNotIn("correct", run["questions"][0])
            self.assertNotIn("explanation", run["questions"][0])
            correct = self.correct_answers(run["id"])
            learning.save_answer(student_id, run["id"], 0, correct[0], current=1)
            restored = learning.get_run(student_id, run["id"])
            self.assertEqual(restored["answers"], [correct[0], None])
            self.assertEqual(restored["current"], 1)
            with self.assertRaises(school.AccessDenied):
                learning.get_run(stranger, run["id"])
            submitted = learning.submit_run(student_id, run["id"])
            self.assertIsNone(submitted["result"])
            self.assertEqual(submitted["questions"], [])
            self.assertIsNone(learning.submit_run(student_id, run["id"])["result"])
            report = learning.assignment_report(teacher, assignment)
            self.assertEqual(report["students"][0]["score"], 5.0)
            self.assertEqual(report["students"][0]["completed_count"], 1)
            learning.update_question(teacher, questions[0], 1, "Nội dung đã thay", ["A", "B", "C", "D"], 0, "EASY", "Lời giải thay đổi")
            with self.assertRaises(school.SchoolConflict):
                learning.approve_question(teacher, questions[0], 1)
        with patch("learning_repository.time.time", return_value=2001):
            result = learning.get_run(student_id, run["id"])["result"]
            self.assertEqual(result["score"], 5.0)
            self.assertEqual(result["details"][0]["text"], "Câu kiểm thử 0")
            self.assertEqual(len(learning.student_assignments(student_id)), 1)
            self.assertEqual(learning.student_assignments(stranger), [])
        school.unassign_teacher(admin, classroom, report["assignment"].get("subject_id", learning.staff_result(teacher, assignment, run["id"])["subject_id"]), teacher.account_id)
        with self.assertRaises(school.AccessDenied):
            learning.assignment_report(teacher, assignment)

    def test_learning_late_answer_worker_idempotency_and_practice_history(self):
        with patch("learning_repository.time.time", return_value=1121):
            learning.expire_due_sessions()  # Runs left over from other tests.
        _, _, student_id, subject, _, _, _, assignment = self.learning_fixture(release="immediate")
        with patch("learning_repository.time.time", return_value=1000):
            run = learning.start_assignment(student_id, assignment)
            correct = self.correct_answers(run["id"])
            learning.save_answer(student_id, run["id"], 0, correct[0])
        with patch("learning_repository.time.time", return_value=1121):
            late = learning.save_answer(student_id, run["id"], 1, correct[1])
            self.assertEqual(late["result"]["score"], 5.0)
            self.assertEqual(late["result"]["reason"], "timeout")
            self.assertEqual(learning.expire_due_sessions(), 0)
        with patch("learning_repository.time.time", return_value=1200):
            practice = learning.start_practice(student_id, subject, "EASY", 2, 60)
            correct = self.correct_answers(practice["id"])
            learning.save_answer(student_id, practice["id"], 0, correct[0])
            self.assertEqual(learning.resume_practice(student_id)["id"], practice["id"])
        with patch("learning_repository.time.time", return_value=1261):
            self.assertEqual(learning.expire_due_sessions(), 1)
            self.assertEqual(learning.expire_due_sessions(), 0)
            self.assertEqual(learning.get_run(student_id, practice["id"])["result"]["score"], 5.0)
            self.assertEqual(len(history(student_id)), 1)
            self.assertEqual(learning.submit_run(student_id, practice["id"])["result"]["attempt_id"], history(student_id)[0]["attempt_id"])

    def test_learning_attempt_limits_policies_and_concurrent_resume(self):
        from concurrent.futures import ThreadPoolExecutor
        _, teacher, student_id, _, _, _, _, assignment = self.learning_fixture(release="immediate", max_attempts=2, score_policy="latest")
        with patch("learning_repository.time.time", return_value=1000):
            with ThreadPoolExecutor(max_workers=2) as pool:
                runs = list(pool.map(lambda _: learning.start_assignment(student_id, assignment), range(2)))
            self.assertEqual(runs[0]["id"], runs[1]["id"])
            first = runs[0]
            correct = self.correct_answers(first["id"])
            with ThreadPoolExecutor(max_workers=2) as pool:
                list(pool.map(lambda index: learning.save_answer(student_id, first["id"], index, correct[index]), range(2)))
            self.assertEqual(learning.submit_run(student_id, first["id"])["score"], 10)
            second = learning.start_assignment(student_id, assignment)
            self.assertNotEqual(second["id"], first["id"])
            self.assertEqual(learning.submit_run(student_id, second["id"])["score"], 0)
            with self.assertRaises(ValueError):
                learning.start_assignment(student_id, assignment)
            report = learning.assignment_report(teacher, assignment)["students"][0]
            self.assertEqual(report["score"], 0)
            self.assertEqual(report["completed_count"], 2)

    def test_immediate_release_hides_answers_until_attempts_are_used(self):
        _, _, student_id, _, _, topic, _, assignment = self.learning_fixture(release="immediate", max_attempts=2)
        with patch("learning_repository.time.time", return_value=1000):
            first = learning.start_assignment(student_id, assignment)
            submitted = learning.submit_run(student_id, first["id"])
            self.assertIsNone(submitted["result"])
            self.assertEqual(submitted["score"], 0)
            self.assertEqual(submitted["attempts_left"], 1)
            self.assertEqual(learning.study_items(student_id), [])
            with self.assertRaises(school.AccessDenied):
                learning.start_topic_practice(student_id, topic)
            second = learning.start_assignment(student_id, assignment)
            self.assertIsNone(learning.get_run(student_id, first["id"])["result"])
            learning.submit_run(student_id, second["id"])
            self.assertIsNotNone(learning.get_run(student_id, first["id"])["result"])
            self.assertEqual(len(learning.study_items(student_id)), 4)

    def test_unused_attempts_release_answers_after_close(self):
        _, _, student_id, _, _, _, _, assignment = self.learning_fixture(release="immediate", max_attempts=2)
        with patch("learning_repository.time.time", return_value=1000):
            run = learning.start_assignment(student_id, assignment)
            learning.submit_run(student_id, run["id"])
        with patch("learning_repository.time.time", return_value=2000):
            self.assertIsNotNone(learning.get_run(student_id, run["id"])["result"])

    def test_after_close_never_exposes_score_early(self):
        _, _, student_id, _, _, _, _, assignment = self.learning_fixture(max_attempts=1)
        with patch("learning_repository.time.time", return_value=1000):
            run = learning.start_assignment(student_id, assignment)
            self.assertIsNone(learning.submit_run(student_id, run["id"])["score"])

    def test_topic_practice_excludes_questions_of_open_assignments(self):
        _, teacher, student_id, _, classroom, topic, seen, first = self.learning_fixture(release="immediate")
        with patch("learning_repository.time.time", return_value=1000):
            secret = learning.create_question(teacher, topic, "Câu bí mật", ["1", "2", "3", "4"], 0, "EASY", "Lời giải")
            learning.approve_question(teacher, secret, 1)
            learning.publish_assignment(teacher, "Đang thi", [classroom], [secret, seen[0]], 900, 3000, 120)
            learning.submit_run(student_id, learning.start_assignment(student_id, first)["id"])
            practice = learning.start_topic_practice(student_id, topic)
            # seen[0] is allowed: this student has already been shown its answer.
            self.assertEqual({q["text"] for q in practice["questions"]}, {"Câu kiểm thử 0", "Câu kiểm thử 1"})

    def test_topic_practice_excludes_a_revised_question_that_is_in_an_open_assignment(self):
        _, teacher, student_id, _, classroom, topic, seen, first = self.learning_fixture(release="immediate")
        with patch("learning_repository.time.time", return_value=1000):
            learning.submit_run(student_id, learning.start_assignment(student_id, first)["id"])
            learning.update_question(teacher, seen[0], 1, "Bản mới chưa ai xem", ["1", "2", "3", "4"], 0, "EASY", "Lời giải")
            learning.approve_question(teacher, seen[0], 2)
            learning.publish_assignment(teacher, "Đang thi", [classroom], [seen[0]], 900, 3000, 120)
            practice = learning.start_topic_practice(student_id, topic)
            self.assertEqual({q["text"] for q in practice["questions"]}, {"Câu kiểm thử 1"})

    def test_self_practice_excludes_copied_questions_of_open_assignments(self):
        _, teacher, student_id, subject, classroom, topic, _, _ = self.learning_fixture()
        with patch("learning_repository.time.time", return_value=1000):
            copied = learning.create_question(teacher, topic, "  câu HỎI 0 ", ["Một", "Hai", "Ba", "Bốn"], 1, "EASY", "Lời giải")
            learning.approve_question(teacher, copied, 1)
            learning.publish_assignment(teacher, "Từ câu cũ", [classroom], [copied], 900, 3000, 120)
            with self.assertRaises(ValueError):
                learning.start_practice(student_id, subject, "EASY", 3, 60)
            self.assertEqual(learning.practice_question_count(subject, "EASY"), 2)
            run = learning.start_practice(student_id, subject, "EASY", 2, 60)
            self.assertNotIn("Câu hỏi 0", {q["text"] for q in run["questions"]})
        with patch("learning_repository.time.time", return_value=3001):
            self.assertEqual(learning.practice_question_count(subject, "EASY"), 3)

    def two_attempts(self, policy, release="immediate"):
        """First attempt fully correct, second left blank."""
        _, teacher, student_id, _, _, _, _, assignment = self.learning_fixture(release=release, max_attempts=2, score_policy=policy)
        first = learning.start_assignment(student_id, assignment)
        for index, answer in enumerate(self.correct_answers(first["id"])):
            learning.save_answer(student_id, first["id"], index, answer)
        learning.submit_run(student_id, first["id"])
        second = learning.start_assignment(student_id, assignment)
        learning.submit_run(student_id, second["id"])
        return teacher, student_id, assignment, first["id"], second["id"]

    def test_student_sees_same_official_score_as_teacher(self):
        with patch("learning_repository.time.time", return_value=1000):
            for policy, score, chosen in (("best", 10, 0), ("latest", 0, 1)):
                teacher, student_id, assignment, *runs = self.two_attempts(policy)
                seen = learning.assignment_attempts(student_id, assignment)
                self.assertEqual(seen["score_policy"], policy)
                self.assertEqual(seen["official_score"], score)
                self.assertEqual(seen["official_run_id"], runs[chosen])
                self.assertEqual([a["score"] for a in seen["attempts"]], [10, 0])
                self.assertEqual([a["number"] for a in seen["attempts"]], [1, 2])
                self.assertEqual(learning.assignment_report(teacher, assignment)["students"][0]["score"], score)

    def test_attempt_list_hides_scores_before_release_and_from_strangers(self):
        stranger, _ = self.register()
        with patch("learning_repository.time.time", return_value=1000):
            _, student_id, assignment, *_ = self.two_attempts("best", release="after_close")
            seen = learning.assignment_attempts(student_id, assignment)
            self.assertEqual([a["score"] for a in seen["attempts"]], [None, None])
            self.assertIsNone(seen["official_score"])
            self.assertIsNone(seen["official_run_id"])
            with self.assertRaises(school.AccessDenied):
                learning.assignment_attempts(stranger, assignment)
        with patch("learning_repository.time.time", return_value=2000):
            self.assertEqual(learning.assignment_attempts(student_id, assignment)["official_score"], 10)

    def execute(self, query, parameters=()):
        with closing(connect()) as connection, closing(connection.cursor()) as cursor:
            cursor.execute(query, parameters)
            connection.commit()

    def test_deleted_question_does_not_block_automatic_submission(self):
        subject = self.bank()
        with patch("learning_repository.time.time", return_value=5000):
            learning.expire_due_sessions()  # Runs left over from other tests.
            students = [self.register()[0] for _ in range(2)]
            runs = [learning.start_practice(s, subject, "EASY", 3, 60) for s in students]
        self.execute("DELETE FROM questions WHERE subject_id=%s AND question_content='Câu hỏi 0'", (subject,))
        with patch("learning_repository.time.time", return_value=5061):
            self.assertEqual(learning.expire_due_sessions(), 2)
            for student, run in zip(students, runs):
                self.assertEqual(learning.get_run(student, run["id"])["result"]["total"], 3)
                self.assertEqual(len(history(student)), 1)

    def test_deleted_subject_still_lets_student_submit_practice(self):
        subject, (student, _) = self.bank(), self.register()
        with patch("learning_repository.time.time", return_value=5000):
            run = learning.start_practice(student, subject, "EASY", 3, 60)
            learning.save_answer(student, run["id"], 0, self.correct_answers(run["id"])[0])
            self.execute("DELETE FROM subjects WHERE subject_id=%s", (subject,))
            self.assertEqual(learning.submit_run(student, run["id"])["result"]["score"], 3.33)
            self.assertEqual(learning.get_run(student, run["id"])["result"]["correct"], 1)
        self.assertEqual(history(student), [])

    def test_one_broken_run_does_not_stop_the_worker(self):
        subject = self.bank()
        with patch("learning_repository.time.time", return_value=5000):
            learning.expire_due_sessions()
            students = [self.register()[0] for _ in range(2)]
            broken, healthy = [learning.start_practice(s, subject, "EASY", 3, 60)["id"] for s in students]
        finish = learning._finish
        def sometimes(cursor, row, now):
            if row["run_id"] == broken:
                raise ValueError("broken payload")
            return finish(cursor, row, now)
        with patch("learning_repository.time.time", return_value=5061):
            with patch("learning_repository._finish", side_effect=sometimes), self.assertLogs("shared.learning_repository", "ERROR") as logs:
                self.assertEqual(learning.expire_due_sessions(), 1)
            self.assertIn(broken, logs.output[0])
            self.assertEqual(learning.get_run(students[1], healthy)["status"], "submitted")
            self.assertEqual(learning.expire_due_sessions(), 1)

    def test_staff_change_and_reset_password(self):
        admin = self.school_admin()
        teacher, other = self.teacher(admin), self.teacher(admin)
        with self.assertRaisesRegex(ValueError, "hiện tại không đúng"):
            school.change_own_password(teacher, "wrong", "NewPass123")
        with self.assertRaisesRegex(ValueError, "cần khác"):
            school.change_own_password(teacher, "Teacher123!", "Teacher123!")
        with self.assertRaises(ValueError):
            school.change_own_password(teacher, "Teacher123!", "123")
        self.assertIsNotNone(school.authenticate_account("teacher", teacher.username, "Teacher123!"))
        school.change_own_password(teacher, "Teacher123!", "NewPass123")
        self.assertIsNone(school.authenticate_account("teacher", teacher.username, "Teacher123!"))
        self.assertIsNotNone(school.authenticate_account("teacher", teacher.username, "NewPass123"))
        school.change_own_password(admin, "Admin123!", "NewAdmin123")
        self.assertIsNotNone(school.authenticate_account("admin", admin.username, "NewAdmin123"))
        with self.assertRaises(school.AccessDenied):
            school.reset_teacher_password(teacher, other.account_id, "Hijack123")
        with self.assertRaises(LookupError):
            school.reset_teacher_password(admin, 2_147_483_647, "Reset1234")
        school.reset_teacher_password(admin, other.account_id, "Reset1234")
        self.assertIsNotNone(school.authenticate_account("teacher", other.username, "Reset1234"))
        self.assertIsNone(school.authenticate_account("teacher", other.username, "Teacher123!"))

    def test_student_changes_own_password(self):
        student_id, username = self.register()
        with self.assertRaisesRegex(ValueError, "hiện tại không đúng"):
            repository.change_student_password(student_id, "wrong", "NewPass123")
        with self.assertRaisesRegex(ValueError, "cần khác"):
            repository.change_student_password(student_id, "Password123!", "Password123!")
        self.assertIsNotNone(authenticate(username, "Password123!"))
        repository.change_student_password(student_id, "Password123!", "NewPass123")
        self.assertIsNone(authenticate(username, "Password123!"))
        self.assertIsNotNone(authenticate(username, "NewPass123"))

    def test_repeated_wrong_passwords_lock_only_that_account_for_a_while(self):
        (_, username), (_, neighbour) = self.register(), self.register()
        admin = self.school_admin()
        accounts = [(lambda p: authenticate(username, p), "Password123!"),
                    (lambda p: school.authenticate_account("admin", admin.username.upper(), p), "Admin123!"),
                    (lambda p: authenticate("ghost_" + username, p), None)]
        for attempt, right in accounts:
            with patch("shared.login_guard.time.time", return_value=7000):
                for _ in range(login_guard.MAX_FAILURES):
                    self.assertIsNone(attempt("wrong"))
                with self.assertRaisesRegex(login_guard.LoginLocked, "Thử lại sau"):
                    attempt(right or "wrong")
                self.assertIsNotNone(authenticate(neighbour, "Password123!"))
            with patch("shared.login_guard.time.time", return_value=7000 + login_guard.LOCK_SECONDS + 1):
                if right:
                    self.assertIsNotNone(attempt(right))
                else:
                    self.assertIsNone(attempt("wrong"))

    def test_successful_login_and_quiet_time_reset_the_failure_count(self):
        _, username = self.register()
        with patch("shared.login_guard.time.time", return_value=8000):
            for _ in range(2):
                for _ in range(login_guard.MAX_FAILURES - 1):
                    self.assertIsNone(authenticate(username, "wrong"))
                self.assertIsNotNone(authenticate(username, "Password123!"))
            for _ in range(login_guard.MAX_FAILURES - 1):
                authenticate(username, "wrong")
        with patch("shared.login_guard.time.time", return_value=8000 + login_guard.WINDOW_SECONDS + 1):
            self.assertIsNone(authenticate(username, "wrong"))
            self.assertIsNotNone(authenticate(username, "Password123!"))

    def test_password_reset_unlocks_the_account(self):
        from admin_app.services import DesktopService
        admin = self.school_admin()
        teacher = self.teacher(admin)
        student_id, username = self.register()
        with patch("shared.login_guard.time.time", return_value=9000):
            for _ in range(login_guard.MAX_FAILURES):
                authenticate(username, "wrong")
                school.authenticate_account("teacher", teacher.username, "wrong")
            DesktopService(admin).save_student(student_id, username, "Học viên kiểm thử", "Reset1234")
            school.reset_teacher_password(admin, teacher.account_id, "Reset1234")
            self.assertIsNotNone(authenticate(username, "Reset1234"))
            self.assertIsNotNone(school.authenticate_account("teacher", teacher.username, "Reset1234"))

    def test_long_emoji_options_are_stored_without_truncation(self):
        _, teacher, _, _, _, topic, _, _ = self.learning_fixture()
        options = [chr(0x1F600 + i) * 4990 for i in range(4)]
        learning.create_question(teacher, topic, "Câu có lựa chọn dài", options, 0, "EASY", "Lời giải")
        self.assertEqual(learning.bank_questions(teacher, topic)[0]["options"], options)

    def test_migration_widens_an_old_options_column(self):
        self.execute("ALTER TABLE school_questions MODIFY options_json TEXT NOT NULL")
        migrate_learning()
        with closing(connect()) as connection, closing(connection.cursor()) as cursor:
            cursor.execute("SELECT DATA_TYPE,IS_NULLABLE FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name='school_questions' AND column_name='options_json'")
            self.assertEqual(cursor.fetchone(), ("longtext", "NO"))

    def test_connection_rejects_values_that_do_not_fit(self):
        with self.assertRaises(Error):
            self.execute("INSERT INTO subjects(subject_name) VALUES(%s)", ("x" * 101,))

    def excel(self, *rows, headers=("subject_id", "difficulty_level", "question_content", "option_a", "option_b", "option_c", "option_d", "correct_option")):
        from io import BytesIO
        from openpyxl import Workbook
        book, stream = Workbook(), BytesIO()
        for row in ([headers] if headers else []) + list(rows):
            book.active.append(list(row))
        book.save(stream)
        return stream.getvalue()

    def test_practice_import_reads_numbers_and_skips_duplicates(self):
        from admin_app.services import DesktopService
        desktop, subject = DesktopService(self.school_admin()), self.bank()
        rows = [(subject, "easy", "5 - 5 = ?", 0, 1, 2.5, " 10 ", "a"), (subject, "EASY", "Câu hỏi 0", "Một", "Hai", "Ba", "Bốn", "B")]
        result = desktop.import_legacy(self.excel(*rows, rows[0]))
        self.assertEqual((result["created"], result["skipped"], sum(result["subjects"].values())), (1, 2, 1))
        saved = desktop.legacy_questions(subject)[0]
        self.assertEqual([saved["option_" + k] for k in "abcd"], ["0", "1", "2.5", "10"])
        self.assertEqual((saved["difficulty_level"], saved["correct_option"]), ("EASY", "A"))
        again = desktop.import_legacy(self.excel(*rows))
        self.assertEqual((again["created"], again["skipped"], again["subjects"]), (0, 2, {}))

    def test_practice_import_names_the_row_and_the_problem(self):
        from datetime import datetime
        from admin_app.services import DesktopService
        desktop, subject = DesktopService(self.school_admin()), self.bank()
        good = [subject, "EASY", "Câu mới", "1", "2", "3", "4", "A"]
        def row(index, value):
            return [*good[:index], value, *good[index + 1:]]
        for changed, message in ((row(5, None), "Dòng 3: ô option_c đang trống"), (row(0, 999999), "Dòng 3: không có môn học mã 999999"),
                                 (row(0, "Toán"), "Dòng 3: subject_id"), (row(1, "VERY HARD"), "Dòng 3: difficulty_level"),
                                 (row(3, datetime(2026, 1, 2)), "Dòng 3: ô option_a.*Text"), (row(3, True), "Dòng 3: ô option_a.*Text"),
                                 (row(4, "1"), "Dòng 3: Bốn lựa chọn cần khác nhau"), (row(7, "E"), "Dòng 3: đáp án đúng"),
                                 (row(2, "=1+1"), "Dòng 3: .*công thức"), (good[:4], "Dòng 3: ô option_b đang trống")):
            with self.subTest(message), self.assertRaisesRegex(ValueError, message):
                desktop.import_legacy(self.excel(good, changed))
        with self.assertRaisesRegex(ValueError, "Tệp chưa có dữ liệu"):
            desktop.import_legacy(self.excel(headers=None))
        with self.assertRaisesRegex(ValueError, "Tệp chưa có câu hỏi"):
            desktop.import_legacy(self.excel())
        self.assertEqual(len(desktop.legacy_questions(subject)), 3)

    def test_options_must_differ_and_are_saved_trimmed(self):
        from admin_app.services import DesktopService
        admin, teacher, _, subject, _, topic, _, _ = self.learning_fixture()
        desktop = DesktopService(admin)
        with self.assertRaisesRegex(ValueError, "Bốn lựa chọn cần khác nhau"):
            learning.create_question(teacher, topic, "Trùng", ["1", " 1 ", "2", "3"], 0, "EASY", "Lời giải")
        learning.create_question(teacher, topic, "Phân biệt hoa thường", ["A", "a", "B", "b"], 0, "EASY", "Lời giải")
        desktop.save_legacy_question(subject, None, "Có khoảng trắng", [" x ", "y", "z ", "t"], 0, "EASY")
        self.assertEqual([desktop.legacy_questions(subject)[0]["option_" + k] for k in "abcd"], ["x", "y", "z", "t"])

    def other_class(self, admin, grade=6, start_year=2050):
        return school.create_class(admin, school.create_school_year(admin, start_year), grade, "6B_" + uuid4().hex[:8])

    def test_unenroll_only_without_class_work(self):
        admin, teacher, student_id, _, classroom, _, _, assignment = self.learning_fixture()
        idle, _ = self.register()
        school.enroll_student(admin, classroom, idle)
        with self.assertRaises(school.AccessDenied):
            school.unenroll_student(teacher, classroom, idle)
        school.unenroll_student(admin, classroom, idle)
        self.assertEqual([s["student_id"] for s in school.class_roster(admin, classroom)], [student_id])
        with self.assertRaises(LookupError):
            school.unenroll_student(admin, classroom, idle)
        with patch("learning_repository.time.time", return_value=1000):
            learning.submit_run(student_id, learning.start_assignment(student_id, assignment)["id"])
        with self.assertRaisesRegex(school.SchoolConflict, "đã có bài làm"):
            school.unenroll_student(admin, classroom, student_id)
        self.assertEqual(len(school.class_roster(admin, classroom)), 1)

    def test_transfer_keeps_scores_in_the_old_class_report(self):
        admin, teacher, student_id, _, classroom, _, _, assignment = self.learning_fixture()
        target, wrong_year = self.other_class(admin), self.other_class(admin, start_year=2052)
        with patch("learning_repository.time.time", return_value=1000), patch("shared.school.time.time", return_value=1000):
            run = learning.start_assignment(student_id, assignment)
            with self.assertRaisesRegex(school.SchoolConflict, "đang làm"):
                school.transfer_student(admin, student_id, classroom, target)
            learning.submit_run(student_id, run["id"])
            with self.assertRaises(school.AccessDenied):
                school.transfer_student(teacher, student_id, classroom, target)
            for bad in (wrong_year, classroom, 2_147_483_647):
                with self.assertRaises((ValueError, LookupError)):
                    school.transfer_student(admin, student_id, classroom, bad)
            school.transfer_student(admin, student_id, classroom, target)
            self.assertEqual([s["student_id"] for s in school.class_roster(admin, target)], [student_id])
            self.assertEqual(school.class_roster(admin, classroom), [])
            self.assertEqual(learning.student_assignments(student_id), [])
            [pupil] = learning.assignment_report(teacher, assignment)["students"]
            self.assertEqual((pupil["student_id"], pupil["class_name"], pupil["score"], pupil["status"]), (student_id, "Đã chuyển lớp", 0, "Đã nộp"))

    def test_extend_assignment_only_later_and_before_it_closes(self):
        admin, teacher, student_id, _, _, _, _, assignment = self.learning_fixture()
        with patch("learning_repository.time.time", return_value=1950):
            run = learning.start_assignment(student_id, assignment)
            for wrong in (2000, 1960, float("nan"), "3000"):
                with self.assertRaises(ValueError):
                    learning.extend_assignment(teacher, assignment, wrong)
            with self.assertRaises(school.AccessDenied):
                learning.extend_assignment(self.teacher(admin), assignment, 3000)
            learning.extend_assignment(teacher, assignment, 3000)
            self.assertEqual(learning.staff_assignments(teacher)[0]["closes_at"], 3000)
            self.assertEqual(learning.get_run(student_id, run["id"])["deadline"], 2000)
        with patch("learning_repository.time.time", return_value=3000), self.assertRaisesRegex(ValueError, "đã đóng"):
            learning.extend_assignment(teacher, assignment, 4000)

    def test_close_early_submits_saved_answers_and_blocks_new_attempts(self):
        admin, teacher, student_id, _, classroom, _, _, assignment = self.learning_fixture(max_attempts=2)
        late, _ = self.register()
        school.enroll_student(admin, classroom, late)
        with patch("learning_repository.time.time", return_value=800), self.assertRaisesRegex(ValueError, "chưa mở"):
            learning.close_assignment(teacher, assignment)
        with patch("learning_repository.time.time", return_value=1000):
            run = learning.start_assignment(student_id, assignment)
            learning.save_answer(student_id, run["id"], 0, self.correct_answers(run["id"])[0])
            with self.assertRaises(school.AccessDenied):
                learning.close_assignment(self.teacher(admin), assignment)
            self.assertEqual(learning.close_assignment(teacher, assignment), 1)
            self.assertEqual(learning.get_run(student_id, run["id"])["result"]["score"], 5.0)
            for student in (student_id, late):
                with self.assertRaises(ValueError):
                    learning.start_assignment(student, assignment)
            with self.assertRaisesRegex(ValueError, "đã đóng"):
                learning.close_assignment(teacher, assignment)

    def test_worker_finishes_runs_of_an_assignment_closed_by_an_interrupted_action(self):
        _, _, student_id, _, _, _, _, assignment = self.learning_fixture()
        with patch("learning_repository.time.time", return_value=1000):
            learning.expire_due_sessions()
            run = learning.start_assignment(student_id, assignment)
            self.execute("UPDATE school_assignments SET closes_at=1000 WHERE assignment_id=%s", (assignment,))
            self.assertEqual(learning.expire_due_sessions(), 1)
            self.assertEqual(learning.get_run(student_id, run["id"])["status"], "submitted")

    def test_cancel_assignment_only_before_anyone_starts(self):
        admin, teacher, student_id, _, classroom, _, questions, assignment = self.learning_fixture()
        with patch("learning_repository.time.time", return_value=1000):
            unused = learning.publish_assignment(teacher, "Giao nhầm", [classroom], questions, 900, 2000, 120)
            with self.assertRaises(school.AccessDenied):
                learning.cancel_assignment(self.teacher(admin), unused)
            learning.cancel_assignment(teacher, unused)
            self.assertEqual([a["assignment_id"] for a in learning.student_assignments(student_id)], [assignment])
            learning.start_assignment(student_id, assignment)
            with self.assertRaisesRegex(school.SchoolConflict, "đã có học sinh làm"):
                learning.cancel_assignment(teacher, assignment)
            self.assertEqual(len(learning.staff_assignments(teacher)), 1)

    def test_delete_topic_questions_and_topics(self):
        admin, teacher, student_id, _, _, topic, questions, assignment = self.learning_fixture()
        with self.assertRaises(school.SchoolConflict):
            learning.delete_topic(teacher, topic)
        with self.assertRaises(school.AccessDenied):
            learning.delete_question(self.teacher(admin), questions[0], 1)
        with self.assertRaises(school.SchoolConflict):
            learning.delete_question(teacher, questions[0], 9)
        learning.delete_question(teacher, questions[0], 1)
        learning.delete_question(admin, questions[1], 1)
        learning.delete_topic(teacher, topic)
        with patch("learning_repository.time.time", return_value=1000):
            self.assertEqual(len(learning.start_assignment(student_id, assignment)["questions"]), 2)

    def test_delete_class_and_subject_only_when_unused(self):
        admin, teacher, student_id, subject, classroom, topic, _, _ = self.learning_fixture()
        for busy in (lambda: school.delete_class(admin, classroom), lambda: school.delete_subject(admin, subject)):
            with self.assertRaises(school.SchoolConflict):
                busy()
        empty_class, empty_subject = self.other_class(admin), school.create_subject(admin, "Môn nhầm " + uuid4().hex[:8])
        with self.assertRaises(school.AccessDenied):
            school.delete_class(teacher, empty_class)
        with self.assertRaises(school.AccessDenied):
            school.delete_subject(teacher, empty_subject)
        school.delete_class(admin, empty_class)
        school.delete_subject(admin, empty_subject)
        self.assertNotIn(empty_class, [c["class_id"] for c in school.classes_for(admin)])
        self.assertNotIn(empty_subject, [s["subject_id"] for s in school.allowed_subjects(admin)])
        # quiz_attempts and questions cascade in the schema: history must survive a refused delete.
        pupil, _ = self.register()
        used = self.bank()
        save_submission(self.submission(pupil, used), pupil)
        with self.assertRaises(school.SchoolConflict):
            school.delete_subject(admin, used)
        self.assertEqual((len(history(pupil)), question_count(used, "EASY")), (1, 3))

    def test_delete_practice_question_keeps_answered_ones(self):
        from admin_app.services import DesktopService
        admin, subject, (student_id, _) = self.school_admin(), self.bank(), self.register()
        desktop = DesktopService(admin)
        desktop.save_legacy_question(subject, None, "Chưa ai làm", ["1", "2", "3", "4"], 0, "HARD")
        save_submission(self.submission(student_id, subject), student_id)
        rows = desktop.legacy_questions(subject)
        with self.assertRaises(school.AccessDenied):
            DesktopService(self.teacher(admin)).delete_legacy_question(rows[0]["question_id"])
        desktop.delete_legacy_question(rows[0]["question_id"])
        with self.assertRaises(school.SchoolConflict):
            desktop.delete_legacy_question(rows[1]["question_id"])
        self.assertEqual(len(desktop.legacy_questions(subject)), 3)

    def test_assignment_mixes_topics_and_levels_of_one_subject_and_grade(self):
        from admin_app.services import DesktopService
        admin, teacher, student_id, subject, classroom, topic, questions, single = self.learning_fixture()
        second = learning.create_topic(teacher, subject, 6, "Chương hai", "Chủ đề khó")
        hard = learning.create_question(teacher, second, "Câu\nkhó", ["1", "2", "3", "4"], 0, "HARD", "Lời giải")
        learning.approve_question(teacher, hard, 1)
        desktop = DesktopService(teacher)
        topics = learning.topics(teacher, subject, 6)
        found, classes = desktop.publish_options(subject, 6, topics, None)
        self.assertEqual({q["question_id"] for q in found}, {*questions, hard})
        self.assertIn(f"#{hard} · Khó · Chủ đề khó · Câu khó", [q["label"] for q in found])
        self.assertEqual([c["class_id"] for c in classes], [classroom])
        self.assertEqual([q["question_id"] for q in desktop.publish_options(subject, 6, topics, "HARD")[0]], [hard])
        with self.assertRaisesRegex(ValueError, "Chọn ít nhất một chủ đề"):
            desktop.publish_options(subject, 6, [], None)
        with patch("learning_repository.time.time", return_value=1000):
            mixed = learning.publish_assignment(teacher, "Đề trộn", [classroom], [questions[0], hard], 900, 2000, 120)
            self.assertEqual(learning.start_assignment(student_id, mixed)["difficulty"], "MIXED")
            self.assertEqual(learning.start_assignment(student_id, single)["difficulty"], "EASY")
            school.assign_teacher(admin, self.other_class(admin, grade=7), subject, teacher.account_id)
            seventh = learning.create_question(teacher, learning.create_topic(teacher, subject, 7, "C", "T"), "Lớp 7", ["1", "2", "3", "4"], 0, "EASY", "Lời giải")
            learning.approve_question(teacher, seventh, 1)
            with self.assertRaisesRegex(ValueError, "cùng môn và khối"):
                learning.publish_assignment(teacher, "Sai khối", [classroom], [questions[0], seventh], 900, 2000, 120)

    def test_migration_adds_the_mixed_level_to_an_old_table(self):
        self.execute("UPDATE school_assignments SET difficulty='HARD' WHERE difficulty NOT IN ('EASY','MEDIUM')")
        self.execute("ALTER TABLE school_assignments MODIFY difficulty ENUM('EASY','MEDIUM','HARD') NOT NULL")
        migrate_learning()
        with closing(connect()) as connection, closing(connection.cursor()) as cursor:
            cursor.execute("SELECT COLUMN_TYPE FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name='school_assignments' AND column_name='difficulty'")
            self.assertIn("'MIXED'", str(cursor.fetchone()[0]))

    def test_assignment_states_and_home_work(self):
        _, teacher, student_id, subject, classroom, _, questions, _ = self.learning_fixture()
        def give(title, opens, closes, now=1000):
            with patch("learning_repository.time.time", return_value=now):
                return learning.publish_assignment(teacher, title, [classroom], questions, opens, closes, 120)
        give("Trễ", 100, 950, now=200), give("Sắp mở", 1500, 2500), give("Hạn gần", 900, 1200)
        done, active = give("Xong", 900, 1900), give("Dở", 900, 1800)
        with patch("learning_repository.time.time", return_value=1000):
            learning.submit_run(student_id, learning.start_assignment(student_id, done)["id"])
            learning.start_assignment(student_id, active)
            rows = [(r["title"], r["state"]) for r in learning.student_assignments(student_id)]
            self.assertEqual(rows, [("Dở", "active"), ("Hạn gần", "todo"), ("Bài kiểm thử", "todo"), ("Sắp mở", "upcoming"), ("Xong", "done"), ("Trễ", "missed")])
            work = learning.home_work(student_id)
            self.assertFalse(work["active_practice"])
            self.assertEqual([r["title"] for r in work["active"]], ["Dở"])
            self.assertEqual([r["title"] for r in work["todo"]], ["Hạn gần", "Bài kiểm thử"])
            learning.start_practice(student_id, subject, "EASY", 1, 60)
            self.assertTrue(learning.home_work(student_id)["active_practice"])
        with patch("learning_repository.time.time", return_value=1061):
            self.assertFalse(learning.home_work(student_id)["active_practice"])

    def test_study_list_shows_a_repeated_question_once(self):
        _, _, student_id, subject, _, _, _, _ = self.learning_fixture()
        runs = []
        for now in (3000, 3100, 3200):
            with patch("learning_repository.time.time", return_value=now):
                run = learning.start_practice(student_id, subject, "EASY", 3, 60)
                learning.submit_run(student_id, run["id"])
                runs.append(run["id"])
        with patch("learning_repository.time.time", return_value=3300):
            items = learning.study_items(student_id)
            self.assertEqual(len(items), 9)
            review = learning.study_groups(items, "review")
            self.assertEqual([(i["run_id"], i["times"]) for i in review], [(runs[2], 3)] * 3)
            learning.set_study_mark(student_id, runs[2], 0, "understood", True)
            learning.set_study_mark(student_id, runs[0], 1, "bookmarked", True)
            items = learning.study_items(student_id)
            self.assertEqual(len(learning.study_groups(items, "review")), 2)
            self.assertEqual([(i["run_id"], i["times"]) for i in learning.study_groups(items, "saved")], [(runs[0], 1)])
            self.assertEqual(learning.study_groups(items, "help"), [])

    def test_browser_session_restores_only_its_student_until_revoked(self):
        from hashlib import sha256
        student_id, username = self.register()
        with patch("shared.student_sessions.time.time", return_value=10_000):
            token, other = student_sessions.create(student_id), student_sessions.create(student_id)
            self.assertEqual(student_sessions.restore(token), {"student_id": student_id, "username": username, "full_name": "Học viên kiểm thử"})
            for bad in (None, "", "x", token + "x", token[:-1], "' OR 1=1 --", 5):
                self.assertIsNone(student_sessions.restore(bad))
            with closing(connect()) as connection, closing(connection.cursor()) as cursor:
                cursor.execute("SELECT token_hash FROM student_sessions WHERE student_id=%s", (student_id,))
                stored = {row[0] for row in cursor.fetchall()}
            self.assertEqual(stored, {sha256(t.encode()).hexdigest() for t in (token, other)})
            student_sessions.revoke(token)
            self.assertIsNone(student_sessions.restore(token))
            self.assertIsNotNone(student_sessions.restore(other))
        with patch("shared.student_sessions.time.time", return_value=10_000 + student_sessions.LIFETIME_SECONDS):
            self.assertIsNone(student_sessions.restore(other))

    def test_password_changes_end_every_browser_session(self):
        from admin_app.services import DesktopService
        student_id, username = self.register()
        token = student_sessions.create(student_id)
        repository.change_student_password(student_id, "Password123!", "NewPass123")
        self.assertIsNone(student_sessions.restore(token))
        token = student_sessions.create(student_id)
        desktop = DesktopService(self.school_admin())
        desktop.save_student(student_id, username, "Đổi tên thôi", "")
        self.assertIsNotNone(student_sessions.restore(token))
        desktop.save_student(student_id, username, "Đổi tên thôi", "Reset1234")
        self.assertIsNone(student_sessions.restore(token))

    def test_command_scripts_print_vietnamese_to_a_redirected_output(self):
        from shared.db import DB_CONFIG
        root = Path(__file__).resolve().parents[1]
        environment = {**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0", "DB_NAME": DB_CONFIG["database"], "PYTHONPATH": str(root)}
        for command in (["database/migrate_web.py"], ["database/migrate_school.py"], ["database/migrate_learning.py"], ["shared/db.py"], ["manage_school.py", "--help"]):
            result = subprocess.run([sys.executable, "-B", *command], cwd=root, env=environment, capture_output=True, encoding="utf-8")
            self.assertEqual(result.returncode, 0, (command, result.stderr[-300:]))
            self.assertRegex(result.stdout, "[ạảấầậắếềệốồộớờứừựđĐ]")

    def test_flashcards_never_show_a_question_of_an_open_assignment(self):
        _, teacher, _, subject, classroom, topic, _, _ = self.learning_fixture()
        copied = learning.create_question(teacher, topic, "câu  HỎI 1", ["1", "2", "3", "4"], 0, "EASY", "Lời giải")
        learning.approve_question(teacher, copied, 1)
        with patch("learning_repository.time.time", return_value=1000):
            learning.publish_assignment(teacher, "Đang mở", [classroom], [copied], 900, 5000, 120)
            cards = learning.flashcards(subject, "EASY", 20)
        self.assertEqual({c["text"] for c in cards}, {"Câu hỏi 0", "Câu hỏi 2"})
        self.assertEqual({c["options"][c["correct"]] for c in cards}, {"Hai"})
        with patch("learning_repository.time.time", return_value=5001):
            self.assertEqual(len(learning.flashcards(subject, "EASY", 20)), 3)
            self.assertEqual(len(learning.flashcards(subject, "EASY", 2)), 2)
            self.assertEqual(learning.flashcards(subject, "HARD", 20), [])

    def test_old_scores_out_of_one_hundred_are_shown_out_of_ten(self):
        student_id, _ = self.register()
        subject = self.bank()
        for total, correct, score in ((20, 17, 85), (20, 1, 5), (10, 10, 10), (4, 1, 25)):
            self.execute("INSERT INTO quiz_attempts(student_id,subject_id,difficulty_level,total_questions,correct_answers,score,completed_at) "
                         f"VALUES({student_id},{subject},'EASY',{total},{correct},{score},NOW())")
        self.assertEqual([float(r["score"]) for r in reversed(history(student_id))], [8.5, 0.5, 10, 2.5])

    def test_admin_renames_a_subject_without_touching_its_questions(self):
        admin = self.school_admin()
        subject, other = self.bank(), self.bank()
        name = "Tên mới " + uuid4().hex[:8]
        school.rename_subject(admin, subject, f"  {name} ")
        school.rename_subject(admin, subject, name)
        names = {s["subject_id"]: s["subject_name"] for s in repository.subjects()}
        self.assertEqual(names[subject], name)
        self.assertEqual(question_count(subject, "EASY"), 3)
        with self.assertRaisesRegex(school.SchoolConflict, "đã tồn tại"):
            school.rename_subject(admin, other, name)
        for bad in ("  ", "x" * 101):
            with self.assertRaisesRegex(ValueError, "1 đến 100"):
                school.rename_subject(admin, subject, bad)
        with self.assertRaisesRegex(LookupError, "môn học"):
            school.rename_subject(admin, 2_000_000_000, "Không có môn này")
        with self.assertRaises(school.AccessDenied):
            school.rename_subject(self.teacher(admin), subject, "Giáo viên đổi")

    def test_admin_reads_the_practice_history_of_one_student(self):
        from admin_app.services import DesktopService
        from shared.reports import result_text
        admin = self.school_admin()
        desktop, (student_id, _), (other, _), subject = DesktopService(admin), self.register(), self.register(), self.bank()
        saved = save_submission(self.submission(student_id, subject), student_id)
        self.execute("INSERT INTO quiz_attempts(student_id,subject_id,difficulty_level,total_questions,correct_answers,score,completed_at) VALUES(%s,%s,'HARD',20,17,85,'2026-06-01 08:00:00')", (student_id, subject))
        rows = desktop.practice_history(student_id)
        self.assertEqual([(r["level"], r["right"], r["points"]) for r in rows], [("Khó", "17/20", "8,5"), ("Dễ", "1/3", "3,33")])
        self.assertEqual(rows[0]["date"], "01/06/2026 08:00")
        self.assertIn("Câu 1.", result_text(desktop.practice_result(student_id, saved["attempt_id"])))
        with self.assertRaisesRegex(ValueError, "Bài cũ"):
            desktop.practice_result(student_id, rows[0]["attempt_id"])
        with self.assertRaises(LookupError):
            desktop.practice_result(other, saved["attempt_id"])
        self.assertEqual(desktop.practice_history(other), [])
        teacher = DesktopService(self.teacher(admin))
        for call in (lambda: teacher.practice_history(student_id), lambda: teacher.practice_result(student_id, saved["attempt_id"])):
            with self.assertRaises(school.AccessDenied):
                call()

    def test_learning_draft_and_cross_grade_scope(self):
        admin, teacher, _, subject, classroom, topic, _, _ = self.learning_fixture()
        draft = learning.create_question(teacher, topic, "Chưa duyệt", ["A", "B", "C", "D"], 0, "EASY", "Lời giải")
        with patch("learning_repository.time.time", return_value=1000), self.assertRaises(ValueError):
            learning.publish_assignment(teacher, "Đề", [classroom], [draft], 900, 2000, 120)
        with self.assertRaises(school.AccessDenied):
            learning.create_topic(teacher, subject, 12, "Chương", "Sai phạm vi")
        another = self.teacher(admin)
        with self.assertRaises(school.AccessDenied):
            learning.bank_questions(another, topic)

    def test_excel_preview_is_redacted_and_import_is_atomic(self):
        from io import BytesIO
        from openpyxl import Workbook
        from shared import school_import
        admin, _, student_id, _, classroom, _, _, _ = self.learning_fixture()
        def upload(rows):
            workbook = Workbook()
            workbook.active.append(["username", "full_name", "password"])
            for row in rows:
                workbook.active.append(row)
            stream = BytesIO()
            workbook.save(stream)
            return stream.getvalue()
        username = "import_" + uuid4().hex[:10]
        valid = [username, "Học sinh nhập thử", "Import123!"]
        bad = upload([valid, ["invalid name", "Tên", "short"]])
        preview = school_import.preview_import(admin, classroom, bad)
        self.assertNotIn("password", preview[0])
        self.assertTrue(preview[1]["errors"])
        with self.assertRaises(ValueError):
            school_import.import_students(admin, classroom, bad)
        self.assertIsNone(authenticate(username, "Import123!"))
        good = upload([valid])
        self.assertEqual(school_import.import_students(admin, classroom, good)["created"], 1)
        self.assertIsNotNone(authenticate(username, "Import123!"))
        self.assertEqual(school_import.import_students(admin, classroom, good)["unchanged"], 1)
        self.assertTrue(school_import.preview_import(admin, classroom, upload([[username, "Một người khác", ""]]))[0]["errors"])
        formula = upload([["formula_" + uuid4().hex[:6], "=1+2", "Import123!"]])
        self.assertTrue(school_import.preview_import(admin, classroom, formula)[0]["errors"])

    def test_study_marks_help_and_topic_practice_are_scoped(self):
        _, teacher, student_id, _, _, topic, _, assignment = self.learning_fixture(release="immediate")
        stranger, _ = self.register()
        with patch("learning_repository.time.time", return_value=1000):
            run = learning.start_assignment(student_id, assignment)
            with self.assertRaises(school.AccessDenied):
                learning.set_study_mark(student_id, run["id"], 0, "bookmarked", True)
            learning.submit_run(student_id, run["id"])
            learning.set_study_mark(student_id, run["id"], 0, "needs_help", True)
            self.assertEqual(len(learning.help_requests(teacher, assignment)), 1)
            learning.set_study_mark(student_id, run["id"], 0, "understood", True)
            self.assertEqual(learning.help_requests(teacher, assignment), [])
            items = learning.study_items(student_id)
            self.assertEqual(len(items), 2)
            self.assertTrue(items[0]["understood"])
            self.assertEqual(learning.topic_progress(student_id)[0]["correct"], 0)
            with self.assertRaises(school.AccessDenied):
                learning.start_topic_practice(stranger, topic)
            practice = learning.start_topic_practice(student_id, topic)
            self.assertTrue(practice["practice_mode"])
            self.assertTrue(practice["ai_enabled"])
            correct = self.correct_answers(practice["id"])
            for i, answer in enumerate(correct):
                learning.save_answer(student_id, practice["id"], i, answer)
            self.assertEqual(learning.submit_run(student_id, practice["id"])["result"]["score"], 10)
            self.assertEqual(learning.topic_progress(student_id)[0]["correct"], 2)
            self.assertEqual(history(student_id), [])  # Curated IDs never enter legacy question FKs.

    def test_ai_release_cache_quota_and_feedback_ownership(self):
        import ai_tutor
        import json
        _, teacher, student_id, _, _, _, _, assignment = self.learning_fixture()
        stranger, _ = self.register()
        config = {"AI_TUTOR_ENABLED": "1", "OPENAI_API_KEY": "unused-test-key", "OPENAI_MODEL": "unit-test-model", "AI_DAILY_REQUEST_LIMIT": "1"}
        with patch.dict(os.environ, config), patch("ai_tutor._request_openai", return_value=("Lời giải mô phỏng", 42)) as provider:
            with patch("learning_repository.time.time", return_value=1000):
                run = learning.start_assignment(student_id, assignment)
                learning.submit_run(student_id, run["id"])
                with self.assertRaises(school.AccessDenied):
                    ai_tutor.explain(student_id, run["id"], 0)
                provider.assert_not_called()
            with patch("learning_repository.time.time", return_value=2001):
                first = ai_tutor.explain(student_id, run["id"], 0)
                cached = ai_tutor.explain(student_id, run["id"], 0)
                self.assertTrue(cached["cached"])
                self.assertEqual(cached["request_id"], first["request_id"])
                self.assertEqual(provider.call_count, 1)
                context = provider.call_args.args[1]
                self.assertNotIn("student_id", context)
                self.assertNotIn("run_id", context)
                self.assertNotIn("full_name", context)
                self.assertEqual(context["grade"], 6)
                with self.assertRaises(ai_tutor.AIUnavailable):
                    ai_tutor.explain(student_id, run["id"], 1)
                with self.assertRaises(school.AccessDenied):
                    ai_tutor.report_answer(stranger, first["request_id"], "Không thuộc tài khoản")
                ai_tutor.report_answer(student_id, first["request_id"], "Cần kiểm tra bước thứ hai")
                self.assertEqual(len(ai_tutor.feedback_for_assignment(teacher, assignment)), 1)
                provider.assert_called_once()

    def test_ai_failed_request_and_crash_reservations_recover(self):
        import ai_tutor
        _, _, student_id, _, _, _, _, assignment = self.learning_fixture(release="immediate")
        config = {"AI_TUTOR_ENABLED": "1", "OPENAI_API_KEY": "unused-test-key", "OPENAI_MODEL": "unit-test-model", "AI_DAILY_REQUEST_LIMIT": "3"}
        with patch.dict(os.environ, config), patch("learning_repository.time.time", return_value=1000):
            run = learning.start_assignment(student_id, assignment)
            learning.submit_run(student_id, run["id"])
            with patch("ai_tutor._request_openai", side_effect=RuntimeError("private-api-secret")):
                with self.assertRaises(ai_tutor.AIUnavailable) as raised:
                    ai_tutor.explain(student_id, run["id"], 0)
                self.assertNotIn("private-api-secret", str(raised.exception))
            with patch("ai_tutor._request_openai", side_effect=SystemExit):
                with self.assertRaises(SystemExit):
                    ai_tutor.explain(student_id, run["id"], 0)
        with patch.dict(os.environ, config), patch("learning_repository.time.time", return_value=1181), patch("ai_tutor._request_openai", return_value=("Đã phục hồi", 10)):
            self.assertEqual(ai_tutor.explain(student_id, run["id"], 0)["answer"], "Đã phục hồi")
            with closing(connect()) as connection, closing(connection.cursor()) as cursor:
                cursor.execute("SELECT reserved_tokens FROM school_ai_usage")
                self.assertTrue(all(row[0] == 0 for row in cursor.fetchall()))

    def test_ai_hint_only_during_owned_curated_practice(self):
        import ai_tutor
        _, _, student_id, _, _, topic, _, assignment = self.learning_fixture(release="immediate")
        config = {"AI_TUTOR_ENABLED": "1", "OPENAI_API_KEY": "unused-test-key", "OPENAI_MODEL": "unit-test-model"}
        with patch.dict(os.environ, config), patch("learning_repository.time.time", return_value=1000), patch("ai_tutor._request_openai", return_value=("Gợi ý mô phỏng", 10)) as provider:
            formal = learning.start_assignment(student_id, assignment)
            with self.assertRaises(school.AccessDenied):
                ai_tutor.explain(student_id, formal["id"], 0, mode="hint")
            provider.assert_not_called()
            learning.submit_run(student_id, formal["id"])
            practice = learning.start_topic_practice(student_id, topic)
            self.assertEqual(ai_tutor.explain(student_id, practice["id"], 0, mode="hint")["answer"], "Gợi ý mô phỏng")
            with self.assertRaises(school.AccessDenied):
                ai_tutor.explain(student_id, practice["id"], 0, mode="explain")
