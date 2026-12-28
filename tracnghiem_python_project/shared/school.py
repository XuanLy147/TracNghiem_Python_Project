"""School foundation with server-side account and class-scope checks.

One school per database. Accounts must come from authenticate_account(), never
from role/id fields supplied by a browser. Every operation checks live accounts;
the student web flow continues to use its existing authentication and repository.
"""
from contextlib import contextmanager
from dataclasses import dataclass
from enum import Enum
import re
import time

from mysql.connector import IntegrityError
from shared import login_guard
from shared.db import connect
from shared.passwords import hash_password, replacement_hash, verify_password


class Role(str, Enum):
    STUDENT = "student"
    TEACHER = "teacher"
    ADMIN = "admin"


@dataclass(frozen=True)
class Account:
    role: Role
    account_id: int
    username: str
    full_name: str


class AccessDenied(PermissionError):
    pass


class SchoolConflict(ValueError):
    pass


# Identifiers are a fixed allowlist, never interpolated from request input.
_ACCOUNTS = {
    Role.STUDENT: ("students", "student_id", "full_name"),
    Role.TEACHER: ("teachers", "teacher_id", "full_name"),
    Role.ADMIN: ("admins", "admin_id", "username"),
}


@contextmanager
def transaction():
    connection = connect()
    try:
        cursor = connection.cursor(dictionary=True)
        try:
            yield cursor
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            cursor.close()
    finally:
        connection.close()


def _id(value):
    if type(value) is not int or not 1 <= value <= 2_147_483_647:
        raise ValueError("Mã dữ liệu không hợp lệ.")
    return value


def _roles(actor, *roles):
    if not isinstance(actor, Account) or not isinstance(actor.role, Role) or actor.role not in roles:
        raise AccessDenied("Tài khoản không có quyền thực hiện thao tác này.")
    _id(actor.account_id)


def _live(cursor, actor, *roles):
    _roles(actor, *roles)
    table, identifier, _ = _ACCOUNTS[actor.role]
    active = " AND is_active=1" if actor.role is Role.TEACHER else ""
    cursor.execute(f"SELECT {identifier} FROM {table} WHERE {identifier}=%s{active} FOR UPDATE", (actor.account_id,))
    if cursor.fetchone() is None:
        raise AccessDenied("Tài khoản không còn hoạt động. Vui lòng đăng nhập lại.")


def authenticate_account(role, username, password):
    """Authenticate in an explicit role namespace; never auto-promote a student."""
    role = Role(role)
    table, identifier, full_name = _ACCOUNTS[role]
    active = " AND is_active=1" if role is Role.TEACHER else ""
    with transaction() as cursor:
        login_guard.check(cursor, role.value, username)
        cursor.execute(f"SELECT {identifier} AS account_id,username,{full_name} AS full_name,password_hash "
                       f"FROM {table} WHERE username=%s{active} FOR UPDATE", (username.strip(),))
        row = cursor.fetchone()
        valid, upgrade = verify_password(password, row["password_hash"]) if row else (False, False)
        if not valid:
            login_guard.record_failure(cursor, role.value, username)
            return None
        login_guard.clear(cursor, role.value, username)
        if upgrade:
            cursor.execute(f"UPDATE {table} SET password_hash=%s WHERE {identifier}=%s",
                           (hash_password(password, minimum_length=0), row["account_id"]))
        return Account(role, row["account_id"], row["username"], row["full_name"])


def change_own_password(actor, current, new):
    _roles(actor, Role.ADMIN, Role.TEACHER)
    table, identifier, _ = _ACCOUNTS[actor.role]
    with transaction() as cursor:
        _live(cursor, actor, Role.ADMIN, Role.TEACHER)
        cursor.execute(f"SELECT username,password_hash FROM {table} WHERE {identifier}=%s", (actor.account_id,))
        row = cursor.fetchone()
        cursor.execute(f"UPDATE {table} SET password_hash=%s WHERE {identifier}=%s", (replacement_hash(current, new, row["password_hash"]), actor.account_id))
        login_guard.clear(cursor, actor.role.value, row["username"])


def reset_teacher_password(actor, teacher_id, new):
    _roles(actor, Role.ADMIN)
    _id(teacher_id)
    encoded = hash_password(new)
    with transaction() as cursor:
        _live(cursor, actor, Role.ADMIN)
        cursor.execute("SELECT username FROM teachers WHERE teacher_id=%s FOR UPDATE", (teacher_id,))
        row = cursor.fetchone()
        if row is None:
            raise LookupError("Không tìm thấy giáo viên.")
        cursor.execute("UPDATE teachers SET password_hash=%s WHERE teacher_id=%s", (encoded, teacher_id))
        login_guard.clear(cursor, Role.TEACHER.value, row["username"])


def create_teacher(actor, username, password, full_name):
    _roles(actor, Role.ADMIN)
    username, full_name = username.strip(), full_name.strip()
    if not re.fullmatch(r"[A-Za-z0-9_.-]{4,50}", username):
        raise ValueError("Tên đăng nhập gồm 4–50 ký tự: chữ không dấu, số, dấu chấm, gạch dưới hoặc gạch ngang.")
    if not 2 <= len(full_name) <= 100:
        raise ValueError("Họ tên cần từ 2 đến 100 ký tự.")
    encoded = hash_password(password)
    try:
        with transaction() as cursor:
            _live(cursor, actor, Role.ADMIN)
            cursor.execute("INSERT INTO teachers(username,password_hash,full_name) VALUES(%s,%s,%s)",
                           (username, encoded, full_name))
            return cursor.lastrowid
    except IntegrityError as exc:
        if exc.errno == 1062:
            raise SchoolConflict("Tên đăng nhập giáo viên đã tồn tại.") from exc
        raise


def set_teacher_active(actor, teacher_id, active):
    _roles(actor, Role.ADMIN)
    _id(teacher_id)
    if type(active) is not bool:
        raise ValueError("Trạng thái tài khoản không hợp lệ.")
    with transaction() as cursor:
        _live(cursor, actor, Role.ADMIN)
        cursor.execute("SELECT teacher_id FROM teachers WHERE teacher_id=%s FOR UPDATE", (teacher_id,))
        if cursor.fetchone() is None:
            raise LookupError("Không tìm thấy giáo viên.")
        cursor.execute("UPDATE teachers SET is_active=%s WHERE teacher_id=%s", (active, teacher_id))


def create_school_year(actor, start_year):
    _roles(actor, Role.ADMIN)
    if type(start_year) is not int or not 1900 <= start_year <= 9998:
        raise ValueError("Năm bắt đầu cần là số từ 1900 đến 9998.")
    with transaction() as cursor:
        _live(cursor, actor, Role.ADMIN)
        cursor.execute("INSERT INTO school_years(start_year) VALUES(%s) ON DUPLICATE KEY UPDATE start_year=start_year", (start_year,))
        cursor.execute("SELECT school_year_id FROM school_years WHERE start_year=%s", (start_year,))
        return cursor.fetchone()["school_year_id"]


def create_class(actor, school_year_id, grade, class_name):
    _roles(actor, Role.ADMIN)
    _id(school_year_id)
    if type(grade) is not int or not 6 <= grade <= 12:
        raise ValueError("Khối lớp cần từ 6 đến 12.")
    class_name = class_name.strip()
    if not 1 <= len(class_name) <= 30 or any(ord(char) < 32 for char in class_name):
        raise ValueError("Tên lớp cần từ 1 đến 30 ký tự, không chứa ký tự điều khiển.")
    try:
        with transaction() as cursor:
            _live(cursor, actor, Role.ADMIN)
            cursor.execute("INSERT INTO school_classes(school_year_id,grade,class_name) VALUES(%s,%s,%s)",
                           (school_year_id, grade, class_name))
            return cursor.lastrowid
    except IntegrityError as exc:
        if exc.errno == 1062:
            raise SchoolConflict("Tên lớp đã tồn tại trong năm học này.") from exc
        if exc.errno == 1452:
            raise ValueError("Năm học không tồn tại.") from exc
        raise


def enroll_student(actor, class_id, student_id):
    """Idempotent same-class enrollment; another class in that year is a conflict."""
    _roles(actor, Role.ADMIN)
    _id(class_id)
    _id(student_id)
    try:
        with transaction() as cursor:
            _live(cursor, actor, Role.ADMIN)
            cursor.execute("SELECT school_year_id FROM school_classes WHERE class_id=%s FOR UPDATE", (class_id,))
            classroom = cursor.fetchone()
            if classroom is None:
                raise LookupError("Không tìm thấy lớp.")
            year_id = classroom["school_year_id"]
            cursor.execute("SELECT enrollment_id,class_id FROM class_enrollments WHERE student_id=%s AND school_year_id=%s FOR UPDATE",
                           (student_id, year_id))
            enrolled = cursor.fetchone()
            if enrolled is not None:
                if enrolled["class_id"] != class_id:
                    raise SchoolConflict("Học sinh đã thuộc lớp khác trong năm học này.")
                return enrolled["enrollment_id"]
            cursor.execute("INSERT INTO class_enrollments(student_id,class_id,school_year_id) VALUES(%s,%s,%s)",
                           (student_id, class_id, year_id))
            return cursor.lastrowid
    except IntegrityError as exc:
        if exc.errno == 1062:
            raise SchoolConflict("Học sinh đã được xếp lớp trong năm học này. Vui lòng tải lại danh sách.") from exc
        if exc.errno == 1452:
            raise ValueError("Học sinh không tồn tại.") from exc
        raise


def _enrollment(cursor, class_id, student_id):
    """Lock the student before anything about their runs, like every exam operation does."""
    cursor.execute("SELECT student_id FROM students WHERE student_id=%s FOR UPDATE", (student_id,))
    cursor.fetchone()
    cursor.execute("SELECT enrollment_id,school_year_id FROM class_enrollments WHERE class_id=%s AND student_id=%s FOR UPDATE", (class_id, student_id))
    row = cursor.fetchone()
    if row is None:
        raise LookupError("Học sinh không còn trong lớp này. Tải lại danh sách.")
    return row


def unenroll_student(actor, class_id, student_id):
    """Undo a mistaken enrollment; once there is class work the student must be transferred instead."""
    _roles(actor, Role.ADMIN)
    _id(class_id)
    _id(student_id)
    with transaction() as cursor:
        _live(cursor, actor, Role.ADMIN)
        enrolled = _enrollment(cursor, class_id, student_id)
        cursor.execute("SELECT 1 FROM exam_sessions r JOIN assignment_classes ac ON ac.assignment_id=r.assignment_id WHERE r.student_id=%s AND ac.class_id=%s LIMIT 1", (student_id, class_id))
        if cursor.fetchone() is not None:
            raise SchoolConflict("Học sinh đã có bài làm trong lớp này nên không gỡ được. Dùng Chuyển lớp để giữ điểm.")
        cursor.execute("DELETE FROM class_enrollments WHERE enrollment_id=%s", (enrolled["enrollment_id"],))


def transfer_student(actor, student_id, from_class_id, to_class_id):
    """Move within one school year; submitted work stays in the old class report."""
    _roles(actor, Role.ADMIN)
    for value in (student_id, from_class_id, to_class_id):
        _id(value)
    if from_class_id == to_class_id:
        raise ValueError("Chọn lớp khác với lớp hiện tại.")
    with transaction() as cursor:
        _live(cursor, actor, Role.ADMIN)
        enrolled = _enrollment(cursor, from_class_id, student_id)
        cursor.execute("SELECT school_year_id FROM school_classes WHERE class_id=%s FOR UPDATE", (to_class_id,))
        target = cursor.fetchone()
        if target is None or target["school_year_id"] != enrolled["school_year_id"]:
            raise ValueError("Chỉ chuyển được sang lớp đang có trong cùng năm học.")
        cursor.execute("SELECT 1 FROM exam_sessions WHERE student_id=%s AND assignment_id IS NOT NULL AND status='active' AND deadline>%s LIMIT 1", (student_id, time.time()))
        if cursor.fetchone() is not None:
            raise SchoolConflict("Học sinh đang làm bài được giao. Chờ nộp bài rồi chuyển lớp.")
        cursor.execute("UPDATE class_enrollments SET class_id=%s WHERE enrollment_id=%s", (to_class_id, enrolled["enrollment_id"]))


def _delete_unused(actor, table, identifier, value, checks, missing):
    """Table and column names are literals from this module. Children are counted here because
    several legacy foreign keys cascade and would silently erase questions and results."""
    _roles(actor, Role.ADMIN)
    _id(value)
    try:
        with transaction() as cursor:
            _live(cursor, actor, Role.ADMIN)
            cursor.execute(f"SELECT {identifier} FROM {table} WHERE {identifier}=%s FOR UPDATE", (value,))
            if cursor.fetchone() is None:
                raise LookupError(missing)
            found = []
            for label, query in checks:
                cursor.execute(query + " LIMIT 1", (value,))
                if cursor.fetchone() is not None:
                    found.append(label)
            if found:
                raise SchoolConflict("Chưa xóa được vì còn " + ", ".join(found) + ".")
            cursor.execute(f"DELETE FROM {table} WHERE {identifier}=%s", (value,))
    except IntegrityError as exc:
        if exc.errno == 1451:
            raise SchoolConflict("Chưa xóa được vì dữ liệu vừa được dùng ở nơi khác. Tải lại danh sách.") from exc
        raise


def delete_class(actor, class_id):
    _delete_unused(actor, "school_classes", "class_id", class_id, (
        ("học sinh", "SELECT 1 FROM class_enrollments WHERE class_id=%s"),
        ("phân công giảng dạy", "SELECT 1 FROM teaching_assignments WHERE class_id=%s"),
        ("bài đã giao", "SELECT 1 FROM assignment_classes WHERE class_id=%s")), "Không tìm thấy lớp.")


def delete_subject(actor, subject_id):
    _delete_unused(actor, "subjects", "subject_id", subject_id, (
        ("câu hỏi tự luyện", "SELECT 1 FROM questions WHERE subject_id=%s"),
        ("chủ đề", "SELECT 1 FROM curriculum_topics WHERE subject_id=%s"),
        ("phân công giảng dạy", "SELECT 1 FROM teaching_assignments WHERE subject_id=%s"),
        ("bài đã giao", "SELECT 1 FROM school_assignments WHERE subject_id=%s"),
        ("kết quả tự luyện", "SELECT 1 FROM quiz_attempts WHERE subject_id=%s")), "Không tìm thấy môn học.")


def assign_teacher(actor, class_id, subject_id, teacher_id):
    _roles(actor, Role.ADMIN)
    for value in (class_id, subject_id, teacher_id):
        _id(value)
    try:
        with transaction() as cursor:
            _live(cursor, actor, Role.ADMIN)
            cursor.execute("SELECT teacher_id FROM teachers WHERE teacher_id=%s AND is_active=1 FOR UPDATE", (teacher_id,))
            if cursor.fetchone() is None:
                raise ValueError("Giáo viên không tồn tại hoặc đang bị khóa.")
            cursor.execute("INSERT INTO teaching_assignments(class_id,subject_id,teacher_id) VALUES(%s,%s,%s) "
                           "ON DUPLICATE KEY UPDATE teacher_id=teacher_id", (class_id, subject_id, teacher_id))
    except IntegrityError as exc:
        if exc.errno == 1452:
            raise ValueError("Lớp hoặc môn học không tồn tại.") from exc
        raise


_CLASS_FIELDS = "c.class_id,c.class_name,c.grade,c.school_year_id,y.start_year,(SELECT COUNT(*) FROM class_enrollments ce WHERE ce.class_id=c.class_id) AS student_count"


def school_years(actor):
    _roles(actor, Role.ADMIN)
    with transaction() as cursor:
        _live(cursor, actor, Role.ADMIN)
        cursor.execute("SELECT school_year_id,start_year FROM school_years ORDER BY start_year DESC")
        return cursor.fetchall()


def teachers(actor):
    _roles(actor, Role.ADMIN)
    with transaction() as cursor:
        _live(cursor, actor, Role.ADMIN)
        cursor.execute("SELECT teacher_id,username,full_name,is_active FROM teachers ORDER BY full_name,teacher_id")
        return cursor.fetchall()


def classes_for(actor):
    _roles(actor, Role.ADMIN, Role.TEACHER, Role.STUDENT)
    with transaction() as cursor:
        _live(cursor, actor, Role.ADMIN, Role.TEACHER, Role.STUDENT)
        clause, parameters = "", ()
        if actor.role is Role.TEACHER:
            clause = "WHERE EXISTS(SELECT 1 FROM teaching_assignments t WHERE t.class_id=c.class_id AND t.teacher_id=%s)"
            parameters = (actor.account_id,)
        elif actor.role is Role.STUDENT:
            clause = "WHERE EXISTS(SELECT 1 FROM class_enrollments e WHERE e.class_id=c.class_id AND e.student_id=%s)"
            parameters = (actor.account_id,)
        cursor.execute(f"SELECT {_CLASS_FIELDS} FROM school_classes c JOIN school_years y ON y.school_year_id=c.school_year_id "
                       f"{clause} ORDER BY y.start_year DESC,c.grade,c.class_name,c.class_id", parameters)
        return cursor.fetchall()


def class_roster(actor, class_id):
    _roles(actor, Role.ADMIN, Role.TEACHER)
    _id(class_id)
    with transaction() as cursor:
        _live(cursor, actor, Role.ADMIN, Role.TEACHER)
        cursor.execute("SELECT class_id FROM school_classes WHERE class_id=%s", (class_id,))
        if cursor.fetchone() is None:
            raise AccessDenied("Lớp không tồn tại hoặc không thuộc phạm vi được phân công.")
        if actor.role is Role.TEACHER:
            cursor.execute("SELECT class_id FROM teaching_assignments WHERE class_id=%s AND teacher_id=%s LIMIT 1 FOR UPDATE",
                           (class_id, actor.account_id))
            if cursor.fetchone() is None:
                raise AccessDenied("Lớp không tồn tại hoặc không thuộc phạm vi được phân công.")
        cursor.execute("SELECT s.student_id,s.username,s.full_name FROM class_enrollments e "
                       "JOIN students s ON s.student_id=e.student_id WHERE e.class_id=%s ORDER BY s.full_name,s.student_id", (class_id,))
        return cursor.fetchall()


def teaching_for(actor, class_id):
    """Teachers see their own subject assignments, admins see every assignment."""
    _roles(actor, Role.ADMIN, Role.TEACHER)
    _id(class_id)
    with transaction() as cursor:
        _live(cursor, actor, Role.ADMIN, Role.TEACHER)
        scope = " AND t.teacher_id=%s" if actor.role is Role.TEACHER else ""
        parameters = (class_id, actor.account_id) if actor.role is Role.TEACHER else (class_id,)
        cursor.execute("SELECT t.class_id,t.subject_id,s.subject_name,t.teacher_id,p.full_name FROM teaching_assignments t "
                       "JOIN subjects s ON s.subject_id=t.subject_id JOIN teachers p ON p.teacher_id=t.teacher_id "
                       f"WHERE t.class_id=%s{scope} ORDER BY s.subject_name,p.full_name,t.teacher_id", parameters)
        return cursor.fetchall()


def validate_account(actor):
    with transaction() as cursor:
        _live(cursor, actor, Role.ADMIN, Role.TEACHER, Role.STUDENT)
    return actor


def allowed_subjects(actor):
    _roles(actor, Role.ADMIN, Role.TEACHER)
    with transaction() as cursor:
        _live(cursor, actor, Role.ADMIN, Role.TEACHER)
        clause = " WHERE EXISTS(SELECT 1 FROM teaching_assignments t WHERE t.subject_id=s.subject_id AND t.teacher_id=%s)" if actor.role is Role.TEACHER else ""
        cursor.execute("SELECT s.subject_id,s.subject_name FROM subjects s" + clause + " ORDER BY s.subject_name",
                       (actor.account_id,) if actor.role is Role.TEACHER else ())
        return cursor.fetchall()


def find_students(actor, term):
    _roles(actor, Role.ADMIN)
    term = term.strip()
    if len(term) < 2:
        return []
    with transaction() as cursor:
        _live(cursor, actor, Role.ADMIN)
        cursor.execute("SELECT student_id,username,full_name FROM students WHERE LOCATE(%s,username)>0 OR LOCATE(%s,full_name)>0 ORDER BY full_name,student_id LIMIT 100", (term[:100], term[:100]))
        return cursor.fetchall()


def unassign_teacher(actor, class_id, subject_id, teacher_id):
    _roles(actor, Role.ADMIN)
    for value in (class_id, subject_id, teacher_id):
        _id(value)
    with transaction() as cursor:
        _live(cursor, actor, Role.ADMIN)
        cursor.execute("DELETE FROM teaching_assignments WHERE class_id=%s AND subject_id=%s AND teacher_id=%s", (class_id, subject_id, teacher_id))


def create_subject(actor, name):
    return _save_subject(actor, None, name)


def rename_subject(actor, subject_id, name):
    """Questions, assignments and results follow the ID; submitted papers keep the name they were taken under."""
    _id(subject_id)
    _save_subject(actor, subject_id, name)


def _save_subject(actor, subject_id, name):
    _roles(actor, Role.ADMIN)
    name = name.strip()
    if not 1 <= len(name) <= 100:
        raise ValueError("Tên môn cần từ 1 đến 100 ký tự.")
    try:
        with transaction() as cursor:
            _live(cursor, actor, Role.ADMIN)
            if subject_id is None:
                cursor.execute("INSERT INTO subjects(subject_name) VALUES(%s)", (name,))
                return cursor.lastrowid
            cursor.execute("SELECT subject_id FROM subjects WHERE subject_id=%s FOR UPDATE", (subject_id,))
            if cursor.fetchone() is None:
                raise LookupError("Không tìm thấy môn học.")
            cursor.execute("UPDATE subjects SET subject_name=%s WHERE subject_id=%s", (name, subject_id))
    except IntegrityError as exc:
        if exc.errno == 1062:
            raise SchoolConflict("Môn học đã tồn tại.") from exc
        raise


def grades_for_subject(actor, subject_id):
    _roles(actor, Role.ADMIN, Role.TEACHER)
    _id(subject_id)
    with transaction() as cursor:
        _live(cursor, actor, Role.ADMIN, Role.TEACHER)
        if actor.role is Role.ADMIN:
            return list(range(6, 13))
        cursor.execute("SELECT DISTINCT c.grade FROM teaching_assignments t JOIN school_classes c ON c.class_id=t.class_id WHERE t.teacher_id=%s AND t.subject_id=%s ORDER BY c.grade", (actor.account_id, subject_id))
        return [row["grade"] for row in cursor.fetchall()]
