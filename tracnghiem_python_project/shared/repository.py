"""Parameterized, transactional MySQL operations for student workflows."""
from contextlib import contextmanager
from datetime import datetime
import json
from pathlib import Path
import random
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mysql.connector import Error, IntegrityError
from shared.db import connect
from shared import login_guard, student_sessions
from shared.passwords import hash_password, replacement_hash, verify_password

DIFFICULTIES = {"EASY": "Dễ", "MEDIUM": "Trung bình", "HARD": "Khó"}


class AccountExists(ValueError):
    pass


@contextmanager
def transaction():
    connection = connect()
    cursor = connection.cursor(dictionary=True)
    try:
        yield connection, cursor
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


def register_student(username, password, full_name):
    username, full_name = username.strip(), full_name.strip()
    if not re.fullmatch(r"[A-Za-z0-9_.-]{4,50}", username):
        raise ValueError("Tên đăng nhập gồm 4–50 ký tự: chữ không dấu, số, dấu chấm, gạch dưới hoặc gạch ngang.")
    if not 2 <= len(full_name) <= 100:
        raise ValueError("Họ tên cần từ 2 đến 100 ký tự.")
    password_hash = hash_password(password)
    try:
        with transaction() as (_, cursor):
            cursor.execute("INSERT INTO students (username,password_hash,full_name) VALUES (%s,%s,%s)",
                           (username, password_hash, full_name))
            return cursor.lastrowid
    except IntegrityError as exc:
        if exc.errno == 1062:
            raise AccountExists("Tên đăng nhập đã tồn tại. Vui lòng chọn tên khác.") from exc
        raise


def authenticate(username, password):
    with transaction() as (_, cursor):
        login_guard.check(cursor, "student", username)
        cursor.execute("SELECT student_id,username,full_name,password_hash FROM students WHERE username=%s", (username.strip(),))
        student = cursor.fetchone()
        valid, upgrade = verify_password(password, student["password_hash"]) if student else (False, False)
        if not valid:
            login_guard.record_failure(cursor, "student", username)
            return None
        login_guard.clear(cursor, "student", username)
        if upgrade:
            encoded = hash_password(password, minimum_length=0)
            cursor.execute("UPDATE students SET password_hash=%s WHERE student_id=%s AND password_hash=%s",
                           (encoded, student["student_id"], student["password_hash"]))
        return {key: student[key] for key in ("student_id", "username", "full_name")}


def change_student_password(student_id, current, new):
    with transaction() as (_, cursor):
        cursor.execute("SELECT username,password_hash FROM students WHERE student_id=%s FOR UPDATE", (student_id,))
        student = cursor.fetchone()
        if student is None:
            raise ValueError("Tài khoản không còn tồn tại.")
        cursor.execute("UPDATE students SET password_hash=%s WHERE student_id=%s", (replacement_hash(current, new, student["password_hash"]), student_id))
        login_guard.clear(cursor, "student", student["username"])
        student_sessions.revoke_all(cursor, student_id)


def subjects():
    with transaction() as (_, cursor):
        cursor.execute("SELECT subject_id,subject_name FROM subjects ORDER BY subject_name")
        return cursor.fetchall()


def question_count(subject_id, difficulty):
    with transaction() as (_, cursor):
        cursor.execute("SELECT COUNT(*) AS total FROM questions WHERE subject_id=%s AND difficulty_level=%s", (subject_id, difficulty))
        return cursor.fetchone()["total"]


def normalized(text):
    """Compare question text across banks regardless of case and spacing."""
    return " ".join(str(text).split()).casefold()


def load_questions(subject_id, difficulty, count, exclude_texts=frozenset()):
    if difficulty not in DIFFICULTIES or type(count) is not int or not 1 <= count <= 100:
        raise ValueError("Cấu hình đề thi không hợp lệ.")
    with transaction() as (_, cursor):
        cursor.execute("SELECT question_id,question_content FROM questions WHERE subject_id=%s AND difficulty_level=%s", (subject_id, difficulty))
        available = [row["question_id"] for row in cursor.fetchall() if normalized(row["question_content"]) not in exclude_texts]
        if len(available) < count:
            raise ValueError("Ngân hàng câu hỏi vừa thay đổi hoặc không đủ câu. Vui lòng chọn lại số câu.")
        chosen = random.SystemRandom().sample(available, count)
        cursor.execute("SELECT * FROM questions WHERE question_id IN (" + ",".join(["%s"] * count) + ")", tuple(chosen))
        found = {row["question_id"]: row for row in cursor.fetchall()}
    rows = [found[i] for i in chosen if i in found]
    if len(rows) != count:
        raise ValueError("Ngân hàng câu hỏi vừa thay đổi hoặc không đủ câu. Vui lòng chọn lại số câu.")
    result = []
    for row in rows:
        keys = list("ABCD")
        random.SystemRandom().shuffle(keys)
        result.append({"question_id": row["question_id"], "text": row["question_content"],
                       "options": [row[f"option_{key.lower()}"] for key in keys],
                       "option_keys": keys, "correct": keys.index(row["correct_option"]), "code": ""})
    return result


def save_submission(result, student_id):
    with transaction() as (_, cursor):
        return save_submission_in_transaction(cursor, result, student_id)


def save_submission_in_transaction(cursor, result, student_id, allow_missing=False):
    """Also used when a durable practice session and its result commit together.

    allow_missing keeps a finished exam submittable after an admin removed part of
    its subject: the snapshot has everything, only links to deleted rows are skipped.
    """
    if result.get("student_id") != student_id or result.get("demo", True):
        raise ValueError("Bài làm không thuộc tài khoản đang đăng nhập.")
    cursor.execute("SELECT student_id FROM students WHERE student_id=%s FOR UPDATE", (student_id,))
    if cursor.fetchone() is None:
        raise ValueError("Tài khoản không còn tồn tại.")
    cursor.execute("SELECT attempt_id,student_id,result_snapshot FROM quiz_attempts WHERE request_token=%s", (result["id"],))
    existing = cursor.fetchone()
    if existing:
        if existing["student_id"] != student_id:
            raise ValueError("Mã bài làm không hợp lệ.")
        return {**json.loads(existing["result_snapshot"]), "attempt_id": existing["attempt_id"]}
    details = result["details"]
    if allow_missing:
        cursor.execute("SELECT subject_id FROM subjects WHERE subject_id=%s LOCK IN SHARE MODE", (result["subject_id"],))
        if cursor.fetchone() is None:
            return result
        cursor.execute("SELECT question_id FROM questions WHERE question_id IN (" + ",".join(["%s"] * len(details)) + ") LOCK IN SHARE MODE",
                       tuple(detail["question_id"] for detail in details))
        existing_ids = {row["question_id"] for row in cursor.fetchall()}
        details = [detail for detail in details if detail["question_id"] in existing_ids]
    cursor.execute("""INSERT INTO quiz_attempts
        (student_id,subject_id,difficulty_level,total_questions,correct_answers,score,started_at,completed_at,request_token,result_snapshot)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (student_id, result["subject_id"], result["difficulty"], result["total"], result["correct"], result["score"],
         datetime.fromtimestamp(result["started_at"]), datetime.fromtimestamp(result["completed_at"]),
         result["id"], json.dumps(result, ensure_ascii=False)))
    attempt_id = cursor.lastrowid
    cursor.executemany("INSERT INTO attempt_details (attempt_id,question_id,student_choice,is_correct) VALUES (%s,%s,%s,%s)",
        [(attempt_id, detail["question_id"], detail["option_keys"][detail["choice"]] if detail["choice"] is not None else "UNANSWERED", detail["is_correct"])
         for detail in details])
    return {**result, "attempt_id": attempt_id}


def history(student_id):
    """Scores out of ten; the first version of the web stored percentages."""
    with transaction() as (_, cursor):
        cursor.execute("""SELECT q.attempt_id,s.subject_name,q.difficulty_level,q.total_questions,q.correct_answers,
            IF(q.score>10.1*q.correct_answers/q.total_questions,q.score/10,q.score) AS score,q.completed_at
            FROM quiz_attempts q JOIN subjects s ON s.subject_id=q.subject_id
            WHERE q.student_id=%s AND q.completed_at IS NOT NULL ORDER BY q.completed_at DESC,q.attempt_id DESC""", (student_id,))
        return cursor.fetchall()


def attempt_result(student_id, attempt_id):
    with transaction() as (_, cursor):
        cursor.execute("SELECT result_snapshot FROM quiz_attempts WHERE attempt_id=%s AND student_id=%s AND completed_at IS NOT NULL", (attempt_id, student_id))
        row = cursor.fetchone()
        if row is None:
            return None
        return json.loads(row["result_snapshot"]) if row["result_snapshot"] else {"legacy": True}
