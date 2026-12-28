"""Reject invalid principals/input before touching the database."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from shared import school
import manage_school


class SchoolValidationTests(unittest.TestCase):
    def setUp(self):
        self.admin = school.Account(school.Role.ADMIN, 1, "admin", "Admin")
        self.teacher = school.Account(school.Role.TEACHER, 2, "teacher", "Giáo viên")
        self.student = school.Account(school.Role.STUDENT, 3, "student", "Học sinh")
        self.database = patch("shared.school.connect", side_effect=AssertionError("Must not query DB"))
        self.database.start()
        self.addCleanup(self.database.stop)

    def test_non_admin_cannot_write_school_data(self):
        actions = [lambda actor: school.create_teacher(actor, "teach01", "Password!", "Giáo viên"),
                   lambda actor: school.create_school_year(actor, 2026),
                   lambda actor: school.create_class(actor, 1, 6, "6A1"),
                   lambda actor: school.enroll_student(actor, 1, 3),
                   lambda actor: school.assign_teacher(actor, 1, 1, 2),
                   lambda actor: school.set_teacher_active(actor, 2, False),
                   school.teachers, school.school_years]
        for actor in (self.teacher, self.student, None, {"role": "admin", "account_id": 1}):
            for action in actions:
                with self.subTest(actor=actor, action=action), self.assertRaises(school.AccessDenied):
                    action(actor)

    def test_student_cannot_read_other_students_roster(self):
        with self.assertRaises(school.AccessDenied):
            school.class_roster(self.student, 1)
        with self.assertRaises(school.AccessDenied):
            school.teaching_for(self.student, 1)

    def test_grade_year_and_identifiers_are_strict(self):
        for grade in (True, "6", 5, 13, None):
            with self.subTest(grade=grade), self.assertRaises(ValueError):
                school.create_class(self.admin, 1, grade, "6A1")
        for year in (True, "2026", 1899, 9999):
            with self.subTest(year=year), self.assertRaises(ValueError):
                school.create_school_year(self.admin, year)
        for identifier in (True, "1", 0, -1, 2_147_483_648):
            with self.subTest(identifier=identifier), self.assertRaises(ValueError):
                school.enroll_student(self.admin, identifier, 3)
        for name in ("", " " * 10, "A" * 31, "6A\n1"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                school.create_class(self.admin, 1, 6, name)

    def test_invalid_role_and_untyped_principal_are_rejected(self):
        with self.assertRaises(ValueError):
            school.authenticate_account("superuser", "admin", "secret")
        with self.assertRaises(school.AccessDenied):
            school.classes_for(school.Account("admin", 1, "admin", "Admin"))

    def test_cli_does_not_expose_password_flags_or_print_credentials(self):
        with patch("manage_school.getpass", return_value="example-secret"), \
             patch("manage_school.school.authenticate_account", return_value=None) as authenticate, \
             patch("sys.stderr") as stderr:
            self.assertEqual(manage_school.main(["--username", "unknown", "classes"]), 2)
        authenticate.assert_called_once_with("admin", "unknown", "example-secret")
        self.assertNotIn("example-secret", " ".join(str(call) for call in stderr.write.call_args_list))
        with patch("manage_school.getpass") as password:
            args = manage_school.parser().parse_args(["--role", "teacher", "--username", "teach01", "create-year", "--start-year", "2026"])
            with self.assertRaises(school.AccessDenied):
                manage_school.execute(self.teacher, args)
            password.assert_not_called()
