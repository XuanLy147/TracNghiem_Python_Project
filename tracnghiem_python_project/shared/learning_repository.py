"""Scoped curriculum, immutable assignments and durable server-owned attempts."""
from collections import Counter
from copy import deepcopy
import json
import logging
import math
import random
import re
import time

from mysql.connector import DataError, IntegrityError
from shared.exam_engine import create_attempt, freeze_attempt
from shared import repository as legacy
from shared import school

Error = legacy.Error
AccessDenied = school.AccessDenied
Role = school.Role
logger = logging.getLogger(__name__)


def schema_ready():
    with legacy.transaction() as (_, cursor):
        cursor.execute("SELECT COUNT(*) AS total FROM information_schema.tables WHERE table_schema=DATABASE() AND table_name IN ('curriculum_topics','school_questions','school_assignments','assignment_classes','exam_sessions','study_marks','ai_usage_daily','school_ai_usage','ai_explanations','login_failures','student_sessions')")
        return cursor.fetchone()["total"] == 11


def _text(value, label, maximum, minimum=1):
    if not isinstance(value, str) or not minimum <= len(value.strip()) <= maximum:
        raise ValueError(f"{label} cần từ {minimum} đến {maximum} ký tự.")
    return value.strip()


def _student(cursor, student_id):
    school._id(student_id)
    cursor.execute("SELECT student_id FROM students WHERE student_id=%s FOR UPDATE", (student_id,))
    if cursor.fetchone() is None:
        raise AccessDenied("Tài khoản học sinh không còn tồn tại.")


def _staff(cursor, actor):
    school._live(cursor, actor, Role.ADMIN, Role.TEACHER)


def _subject_scope(cursor, actor, subject_id, grade=None):
    school._id(subject_id)
    if grade is not None and (type(grade) is not int or not 6 <= grade <= 12):
        raise ValueError("Khối lớp cần từ 6 đến 12.")
    if actor.role is Role.TEACHER:
        query = "SELECT t.subject_id FROM teaching_assignments t JOIN school_classes c ON c.class_id=t.class_id WHERE t.teacher_id=%s AND t.subject_id=%s"
        params = [actor.account_id, subject_id]
        if grade is not None:
            query += " AND c.grade=%s"
            params.append(grade)
        cursor.execute(query + " LIMIT 1 FOR UPDATE", tuple(params))
    else:
        cursor.execute("SELECT subject_id FROM subjects WHERE subject_id=%s", (subject_id,))
    if cursor.fetchone() is None:
        raise AccessDenied("Môn hoặc khối lớp không thuộc phạm vi giảng dạy.")


def create_topic(actor, subject_id, grade, chapter, topic):
    chapter, topic = _text(chapter, "Tên chương", 100), _text(topic, "Tên chủ đề", 100)
    with legacy.transaction() as (_, cursor):
        _staff(cursor, actor)
        _subject_scope(cursor, actor, subject_id, grade)
        cursor.execute("INSERT INTO curriculum_topics(subject_id,grade,chapter_name,topic_name) VALUES(%s,%s,%s,%s) "
                       "ON DUPLICATE KEY UPDATE topic_name=topic_name", (subject_id, grade, chapter, topic))
        cursor.execute("SELECT topic_id FROM curriculum_topics WHERE subject_id=%s AND grade=%s AND chapter_name=%s AND topic_name=%s", (subject_id, grade, chapter, topic))
        return cursor.fetchone()["topic_id"]


def topics(actor, subject_id, grade):
    with legacy.transaction() as (_, cursor):
        _staff(cursor, actor)
        _subject_scope(cursor, actor, subject_id, grade)
        cursor.execute("SELECT * FROM curriculum_topics WHERE subject_id=%s AND grade=%s ORDER BY chapter_name,topic_name,topic_id", (subject_id, grade))
        return cursor.fetchall()


def _topic(cursor, actor, topic_id):
    school._id(topic_id)
    cursor.execute("SELECT * FROM curriculum_topics WHERE topic_id=%s", (topic_id,))
    row = cursor.fetchone()
    if row is None:
        raise ValueError("Chủ đề không tồn tại.")
    _subject_scope(cursor, actor, row["subject_id"], row["grade"])
    return row


def _question_values(text, options, correct, difficulty, explanation, source):
    text = _text(text, "Nội dung câu hỏi", 10000)
    if not isinstance(options, (list, tuple)) or len(options) != 4:
        raise ValueError("Cần đúng bốn đáp án.")
    options = [_text(option, "Đáp án", 5000) for option in options]
    if len(set(options)) != 4:
        raise ValueError("Bốn lựa chọn cần khác nhau.")
    if type(correct) is not int or correct not in range(4) or difficulty not in legacy.DIFFICULTIES:
        raise ValueError("Đáp án đúng hoặc mức độ không hợp lệ.")
    return text, json.dumps(options, ensure_ascii=False), correct, difficulty, _text(explanation, "Lời giải", 10000), _text(source, "Nguồn", 500, 0)


def create_question(actor, topic_id, text, options, correct, difficulty, explanation, source=""):
    values = _question_values(text, options, correct, difficulty, explanation, source)
    with legacy.transaction() as (_, cursor):
        _staff(cursor, actor)
        _topic(cursor, actor, topic_id)
        cursor.execute("INSERT INTO school_questions(question_text,options_json,correct_index,difficulty,explanation,source_reference,topic_id,author_teacher_id) VALUES(%s,%s,%s,%s,%s,%s,%s,%s)",
                       (*values, topic_id, actor.account_id if actor.role is Role.TEACHER else None))
        return cursor.lastrowid


def bank_questions(actor, topic_id):
    with legacy.transaction() as (_, cursor):
        _staff(cursor, actor)
        _topic(cursor, actor, topic_id)
        cursor.execute("SELECT * FROM school_questions WHERE topic_id=%s ORDER BY question_id DESC", (topic_id,))
        rows = cursor.fetchall()
        for row in rows:
            row["options"] = json.loads(row.pop("options_json"))
        return rows


def legacy_questions_for_topic(actor, topic_id):
    with legacy.transaction() as (_, cursor):
        _staff(cursor, actor)
        topic = _topic(cursor, actor, topic_id)
        cursor.execute("SELECT question_id,question_content,difficulty_level,option_a,option_b,option_c,option_d,correct_option FROM questions WHERE subject_id=%s ORDER BY question_id DESC LIMIT 200", (topic["subject_id"],))
        return cursor.fetchall()


def update_question(actor, question_id, expected_revision, text, options, correct, difficulty, explanation, source=""):
    values = _question_values(text, options, correct, difficulty, explanation, source)
    school._id(question_id)
    school._id(expected_revision)
    with legacy.transaction() as (_, cursor):
        _staff(cursor, actor)
        cursor.execute("SELECT * FROM school_questions WHERE question_id=%s FOR UPDATE", (question_id,))
        row = cursor.fetchone()
        if row is None:
            raise ValueError("Câu hỏi không tồn tại.")
        _topic(cursor, actor, row["topic_id"])
        if actor.role is Role.TEACHER and row["author_teacher_id"] != actor.account_id:
            raise AccessDenied("Chỉ người soạn hoặc quản trị được sửa câu hỏi.")
        if row["revision"] != expected_revision:
            raise school.SchoolConflict("Câu hỏi đã được sửa ở nơi khác. Vui lòng tải lại.")
        cursor.execute("UPDATE school_questions SET question_text=%s,options_json=%s,correct_index=%s,difficulty=%s,explanation=%s,source_reference=%s,state='draft',approved_teacher_id=NULL,revision=revision+1 WHERE question_id=%s", (*values, question_id))


def delete_question(actor, question_id, expected_revision):
    """Assignments keep their own snapshot, so removing a bank question never changes an exam."""
    school._id(question_id)
    school._id(expected_revision)
    with legacy.transaction() as (_, cursor):
        _staff(cursor, actor)
        cursor.execute("SELECT * FROM school_questions WHERE question_id=%s FOR UPDATE", (question_id,))
        row = cursor.fetchone()
        if row is None:
            raise ValueError("Câu hỏi không tồn tại.")
        _topic(cursor, actor, row["topic_id"])
        if actor.role is Role.TEACHER and row["author_teacher_id"] != actor.account_id:
            raise AccessDenied("Chỉ người soạn hoặc quản trị được xóa câu hỏi.")
        if row["revision"] != expected_revision:
            raise school.SchoolConflict("Câu hỏi đã được sửa ở nơi khác. Vui lòng tải lại.")
        cursor.execute("DELETE FROM school_questions WHERE question_id=%s", (question_id,))


def delete_topic(actor, topic_id):
    school._id(topic_id)
    with legacy.transaction() as (_, cursor):
        _staff(cursor, actor)
        cursor.execute("SELECT topic_id FROM curriculum_topics WHERE topic_id=%s FOR UPDATE", (topic_id,))
        cursor.fetchone()
        _topic(cursor, actor, topic_id)
        cursor.execute("SELECT question_id FROM school_questions WHERE topic_id=%s LIMIT 1", (topic_id,))
        if cursor.fetchone() is not None:
            raise school.SchoolConflict("Chưa xóa được vì chủ đề còn câu hỏi.")
        cursor.execute("DELETE FROM curriculum_topics WHERE topic_id=%s", (topic_id,))


def approve_question(actor, question_id, expected_revision):
    school._id(question_id)
    school._id(expected_revision)
    with legacy.transaction() as (_, cursor):
        _staff(cursor, actor)
        cursor.execute("SELECT * FROM school_questions WHERE question_id=%s FOR UPDATE", (question_id,))
        row = cursor.fetchone()
        if row is None:
            raise ValueError("Câu hỏi không tồn tại.")
        _topic(cursor, actor, row["topic_id"])
        if row["revision"] != expected_revision:
            raise school.SchoolConflict("Câu hỏi đã thay đổi. Vui lòng tải lại trước khi duyệt.")
        cursor.execute("UPDATE school_questions SET state='approved',approved_teacher_id=%s WHERE question_id=%s", (actor.account_id if actor.role is Role.TEACHER else None, question_id))


def publish_assignment(actor, title, class_ids, question_ids, opens_at, closes_at, duration_seconds, max_attempts=1,
                       score_policy="best", release_policy="after_close", ai_enabled=False):
    title = _text(title, "Tên bài", 150)
    if not isinstance(class_ids, (list, tuple)) or not 1 <= len(class_ids) <= 50 or len(set(class_ids)) != len(class_ids):
        raise ValueError("Chọn từ 1 đến 50 lớp khác nhau.")
    if not isinstance(question_ids, (list, tuple)) or not 1 <= len(question_ids) <= 100 or len(set(question_ids)) != len(question_ids):
        raise ValueError("Chọn từ 1 đến 100 câu hỏi khác nhau.")
    for value in (*class_ids, *question_ids):
        school._id(value)
    if any(type(v) not in (int, float) or not math.isfinite(v) for v in (opens_at, closes_at)) or closes_at <= max(opens_at, time.time()):
        raise ValueError("Giờ đóng bài cần sau giờ mở và sau thời điểm hiện tại.")
    if type(duration_seconds) is not int or not 60 <= duration_seconds <= 10800 or type(max_attempts) is not int or not 1 <= max_attempts <= 10:
        raise ValueError("Thời lượng từ 1–180 phút và số lượt từ 1–10.")
    if score_policy not in ("best", "latest") or release_policy not in ("immediate", "after_close") or type(ai_enabled) is not bool:
        raise ValueError("Quy định chấm điểm hoặc công bố không hợp lệ.")
    with legacy.transaction() as (_, cursor):
        _staff(cursor, actor)
        marks = ",".join(["%s"] * len(question_ids))
        cursor.execute(f"SELECT q.*,t.subject_id,t.grade,t.chapter_name,t.topic_name FROM school_questions q JOIN curriculum_topics t ON t.topic_id=q.topic_id WHERE q.question_id IN ({marks}) FOR UPDATE", tuple(question_ids))
        rows = {row["question_id"]: row for row in cursor.fetchall()}
        if len(rows) != len(question_ids) or any(row["state"] != "approved" for row in rows.values()):
            raise ValueError("Chỉ được giao câu hỏi đã duyệt và còn tồn tại.")
        first = rows[question_ids[0]]
        if any((r["subject_id"], r["grade"]) != (first["subject_id"], first["grade"]) for r in rows.values()):
            raise ValueError("Các câu hỏi trong một bài cần cùng môn và khối.")
        _subject_scope(cursor, actor, first["subject_id"], first["grade"])
        year = None
        for class_id in class_ids:
            cursor.execute("SELECT grade,school_year_id FROM school_classes WHERE class_id=%s FOR UPDATE", (class_id,))
            classroom = cursor.fetchone()
            if classroom is None or classroom["grade"] != first["grade"] or (year is not None and year != classroom["school_year_id"]):
                raise ValueError("Chọn các lớp cùng khối, cùng năm học và phù hợp câu hỏi.")
            year = classroom["school_year_id"]
            if actor.role is Role.TEACHER:
                cursor.execute("SELECT class_id FROM teaching_assignments WHERE class_id=%s AND subject_id=%s AND teacher_id=%s FOR UPDATE", (class_id, first["subject_id"], actor.account_id))
                if cursor.fetchone() is None:
                    raise AccessDenied("Bạn chưa được phân công môn này tại một trong các lớp đã chọn.")
        questions = [{"question_id": q["question_id"], "text": q["question_text"], "options": json.loads(q["options_json"]),
                      "correct": q["correct_index"], "explanation": q["explanation"], "source_reference": q["source_reference"],
                      "topic_id": q["topic_id"], "topic_name": q["topic_name"], "chapter_name": q["chapter_name"],
                      "grade": q["grade"], "revision": q["revision"], "code": ""} for q in (rows[i] for i in question_ids)]
        cursor.execute("""INSERT INTO school_assignments(title,subject_id,grade,difficulty,questions_snapshot,opens_at,closes_at,duration_seconds,max_attempts,score_policy,release_policy,ai_enabled,creator_teacher_id,creator_admin_id)
            VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""", (title, first["subject_id"], first["grade"], first["difficulty"] if len({r["difficulty"] for r in rows.values()}) == 1 else "MIXED",
            json.dumps(questions, ensure_ascii=False), opens_at, closes_at, duration_seconds, max_attempts, score_policy, release_policy, ai_enabled,
            actor.account_id if actor.role is Role.TEACHER else None, actor.account_id if actor.role is Role.ADMIN else None))
        assignment_id = cursor.lastrowid
        cursor.executemany("INSERT INTO assignment_classes(assignment_id,class_id) VALUES(%s,%s)", [(assignment_id, i) for i in class_ids])
        return assignment_id


def _student_assignment(cursor, student_id, assignment_id, lock=False):
    school._id(assignment_id)
    if lock:
        cursor.execute("SELECT assignment_id FROM school_assignments WHERE assignment_id=%s LOCK IN SHARE MODE", (assignment_id,))
        cursor.fetchone()
    cursor.execute("SELECT a.*,s.subject_name FROM school_assignments a JOIN subjects s ON s.subject_id=a.subject_id WHERE a.assignment_id=%s AND EXISTS(SELECT 1 FROM assignment_classes ac JOIN class_enrollments e ON e.class_id=ac.class_id WHERE ac.assignment_id=a.assignment_id AND e.student_id=%s)", (assignment_id, student_id))
    row = cursor.fetchone()
    if row is None:
        raise AccessDenied("Bài không tồn tại hoặc không được giao cho lớp của bạn.")
    return row


def _staff_assignment(cursor, actor, assignment_id):
    school._id(assignment_id)
    cursor.execute("SELECT a.*,s.subject_name FROM school_assignments a JOIN subjects s ON s.subject_id=a.subject_id WHERE assignment_id=%s", (assignment_id,))
    row = cursor.fetchone()
    if row is None or (actor.role is Role.TEACHER and row["creator_teacher_id"] != actor.account_id):
        raise AccessDenied("Bài không tồn tại hoặc không thuộc phạm vi quản lý.")
    if actor.role is Role.TEACHER:
        cursor.execute("SELECT ac.class_id FROM assignment_classes ac WHERE ac.assignment_id=%s AND NOT EXISTS(SELECT 1 FROM teaching_assignments t WHERE t.class_id=ac.class_id AND t.subject_id=%s AND t.teacher_id=%s)", (assignment_id, row["subject_id"], actor.account_id))
        if cursor.fetchone() is not None:
            raise AccessDenied("Phân công giảng dạy đã thay đổi. Bạn không còn đủ quyền với bài này.")
    return row


def staff_assignments(actor):
    with legacy.transaction() as (_, cursor):
        _staff(cursor, actor)
        scope = " WHERE a.creator_teacher_id=%s AND NOT EXISTS(SELECT 1 FROM assignment_classes ac WHERE ac.assignment_id=a.assignment_id AND NOT EXISTS(SELECT 1 FROM teaching_assignments t WHERE t.class_id=ac.class_id AND t.subject_id=a.subject_id AND t.teacher_id=%s))" if actor.role is Role.TEACHER else ""
        cursor.execute("SELECT a.assignment_id,a.title,a.grade,a.opens_at,a.closes_at,a.max_attempts,a.score_policy,s.subject_name FROM school_assignments a JOIN subjects s ON s.subject_id=a.subject_id" + scope + " ORDER BY a.assignment_id DESC", (actor.account_id, actor.account_id) if actor.role is Role.TEACHER else ())
        return cursor.fetchall()


def _locked_assignment(cursor, actor, assignment_id):
    school._id(assignment_id)
    cursor.execute("SELECT assignment_id FROM school_assignments WHERE assignment_id=%s FOR UPDATE", (assignment_id,))
    cursor.fetchone()
    return _staff_assignment(cursor, actor, assignment_id)


def extend_assignment(actor, assignment_id, closes_at):
    """Later closing time only. Attempts already running keep the deadline they started with."""
    if type(closes_at) not in (int, float) or not math.isfinite(closes_at):
        raise ValueError("Giờ đóng bài mới không hợp lệ.")
    with legacy.transaction() as (_, cursor):
        _staff(cursor, actor)
        assignment = _locked_assignment(cursor, actor, assignment_id)
        if time.time() >= assignment["closes_at"]:
            raise ValueError("Bài đã đóng nên không gia hạn được. Hãy giao bài mới.")
        if closes_at <= assignment["closes_at"]:
            raise ValueError("Giờ đóng mới cần muộn hơn giờ đóng hiện tại.")
        cursor.execute("UPDATE school_assignments SET closes_at=%s WHERE assignment_id=%s", (closes_at, assignment_id))


def close_assignment(actor, assignment_id):
    """Close now and submit whatever each student has saved; returns how many runs were submitted."""
    with legacy.transaction() as (_, cursor):
        _staff(cursor, actor)
        assignment = _locked_assignment(cursor, actor, assignment_id)
        now = time.time()
        if now >= assignment["closes_at"]:
            raise ValueError("Bài đã đóng.")
        if now <= assignment["opens_at"]:
            raise ValueError("Bài chưa mở. Dùng Hủy bài giao nếu không cần nữa.")
        cursor.execute("UPDATE school_assignments SET closes_at=%s WHERE assignment_id=%s", (now, assignment_id))
    # Runs are submitted only after the assignment lock is released: students lock themselves first.
    with legacy.transaction() as (_, cursor):
        cursor.execute("SELECT student_id,run_id FROM exam_sessions WHERE assignment_id=%s AND status='active'", (assignment_id,))
        due = cursor.fetchall()
    return _submit_due(due)


def cancel_assignment(actor, assignment_id):
    with legacy.transaction() as (_, cursor):
        _staff(cursor, actor)
        _locked_assignment(cursor, actor, assignment_id)
        cursor.execute("SELECT run_id FROM exam_sessions WHERE assignment_id=%s LIMIT 1 LOCK IN SHARE MODE", (assignment_id,))
        if cursor.fetchone() is not None:
            raise school.SchoolConflict("Không hủy được vì đã có học sinh làm bài. Dùng Đóng sớm để kết thúc bài.")
        cursor.execute("DELETE FROM assignment_classes WHERE assignment_id=%s", (assignment_id,))
        cursor.execute("DELETE FROM school_assignments WHERE assignment_id=%s", (assignment_id,))


def _finish(cursor, row, now):
    if row["status"] == "submitted":
        return row
    attempt = json.loads(row["payload"])
    result = freeze_attempt(attempt, "timeout" if now >= attempt["deadline"] else "manual", now=now)
    if row["assignment_id"] is None and not attempt.get("curated_practice"):
        result = legacy.save_submission_in_transaction(cursor, result, row["student_id"], allow_missing=True)
    else:
        result["assignment_id"] = row["assignment_id"]
        result["assignment_title"] = attempt["assignment_title"]
    attempt.update(status="submitted", result=result)
    row.update(status="submitted", payload=json.dumps(attempt, ensure_ascii=False), result_snapshot=json.dumps(result, ensure_ascii=False), score=result["score"], submitted_at=result["completed_at"])
    cursor.execute("UPDATE exam_sessions SET status='submitted',payload=%s,result_snapshot=%s,score=%s,submitted_at=%s WHERE run_id=%s", (row["payload"], row["result_snapshot"], row["score"], row["submitted_at"], row["run_id"]))
    return row


def _settle_student(cursor, student_id, now):
    cursor.execute("SELECT * FROM exam_sessions WHERE student_id=%s AND status='active' AND deadline<=%s FOR UPDATE", (student_id, now))
    for row in cursor.fetchall():
        _finish(cursor, row, now)


def _is_released(assignment, completed_count, now):
    """Answers open at closing time, or once this student has no attempt left to exploit them."""
    return now >= assignment["closes_at"] or (assignment["release_policy"] == "immediate" and completed_count >= assignment["max_attempts"])


def _public_run(cursor, row, now):
    attempt = json.loads(row["payload"])
    assignment = _student_assignment(cursor, row["student_id"], row["assignment_id"]) if row["assignment_id"] is not None else None
    submitted, completed = row["status"] == "submitted", 0
    if assignment is not None:
        cursor.execute("SELECT COUNT(*) AS total FROM exam_sessions WHERE student_id=%s AND assignment_id=%s AND status='submitted'", (row["student_id"], row["assignment_id"]))
        completed = cursor.fetchone()["total"]
    released = assignment is None or _is_released(assignment, completed, now)
    score_visible = submitted and (released or assignment["release_policy"] == "immediate")
    return {"id": row["run_id"], "assignment_id": row["assignment_id"], "status": row["status"],
            "title": attempt.get("assignment_title", "Bài tự luyện"), "subject_name": attempt["subject_name"], "difficulty": attempt["difficulty"],
            "questions": [{"text": q["text"], "options": q["options"], "code": q.get("code", "")} for q in attempt["questions"]] if row["status"] == "active" else [],
            "answers": attempt["answers"] if row["status"] == "active" else [], "current": attempt.get("current", 0),
            "started_at": attempt["started_at"], "deadline": attempt["deadline"], "release_at": assignment["closes_at"] if assignment else None,
            "ai_enabled": bool(assignment["ai_enabled"] if assignment else attempt.get("ai_enabled", False)),
            "practice_mode": bool(attempt.get("curated_practice")),
            "attempts_left": max(0, assignment["max_attempts"] - completed) if assignment else 0,
            "score": float(row["score"]) if score_visible else None,
            "result": json.loads(row["result_snapshot"]) if submitted and released else None}


def _insert_run(cursor, student_id, assignment_id, questions, duration, context, now, closes_at=None):
    attempt = create_attempt(questions, duration, now=now, context={**context, "student_id": student_id})
    if closes_at is not None:
        attempt["deadline"] = min(attempt["deadline"], closes_at)
    attempt["current"] = 0
    encoded = json.dumps(attempt, ensure_ascii=False)
    cursor.execute("INSERT INTO exam_sessions(run_id,student_id,assignment_id,payload,deadline,started_at) VALUES(%s,%s,%s,%s,%s,%s)",
                   (attempt["id"], student_id, assignment_id, encoded, attempt["deadline"], now))
    return {"run_id": attempt["id"], "student_id": student_id, "assignment_id": assignment_id, "payload": encoded, "status": "active", "result_snapshot": None}


def start_assignment(student_id, assignment_id):
    with legacy.transaction() as (_, cursor):
        _student(cursor, student_id)
        # Shared lock: an extension or early close either happens before this start or sees its run.
        assignment = _student_assignment(cursor, student_id, assignment_id, lock=True)
        now = time.time()
        _settle_student(cursor, student_id, now)
        cursor.execute("SELECT * FROM exam_sessions WHERE student_id=%s AND assignment_id=%s AND status='active' FOR UPDATE", (student_id, assignment_id))
        active = cursor.fetchone()
        if active is not None:
            return _public_run(cursor, active, now)
        if not assignment["opens_at"] <= now < assignment["closes_at"]:
            raise ValueError("Bài chưa mở hoặc đã hết hạn làm bài.")
        cursor.execute("SELECT COUNT(*) AS total FROM exam_sessions WHERE student_id=%s AND assignment_id=%s", (student_id, assignment_id))
        if cursor.fetchone()["total"] >= assignment["max_attempts"]:
            raise ValueError("Bạn đã dùng hết số lượt làm bài.")
        questions = deepcopy(json.loads(assignment["questions_snapshot"]))
        for q in questions:
            order = list(range(4))
            random.SystemRandom().shuffle(order)
            q["original_correct_label"] = chr(65 + q["correct"])
            q["original_labels_in_display_order"] = [chr(65 + i) for i in order]
            q["options"] = [q["options"][i] for i in order]
            q["correct"] = order.index(q["correct"])
        row = _insert_run(cursor, student_id, assignment_id, questions, assignment["duration_seconds"],
                          {"subject_id": assignment["subject_id"], "subject_name": assignment["subject_name"], "difficulty": assignment["difficulty"], "assignment_title": assignment["title"]}, now, assignment["closes_at"])
        return _public_run(cursor, row, now)


def _live_questions(cursor, subject_id, now):
    """IDs and normalized texts used by any assignment of the subject that has not closed yet."""
    cursor.execute("SELECT questions_snapshot FROM school_assignments WHERE subject_id=%s AND closes_at>%s", (subject_id, now))
    questions = [q for row in cursor.fetchall() for q in json.loads(row["questions_snapshot"])]
    return {q["question_id"] for q in questions}, {legacy.normalized(q["text"]) for q in questions}


def flashcards(subject_id, difficulty, count):
    """Up to count practice questions with answers; never one from an assignment that is still open."""
    with legacy.transaction() as (_, cursor):
        _, live = _live_questions(cursor, subject_id, time.time())
    available = practice_question_count(subject_id, difficulty)
    return legacy.load_questions(subject_id, difficulty, min(count, available), exclude_texts=live) if available else []


def practice_question_count(subject_id, difficulty):
    with legacy.transaction() as (_, cursor):
        _, live = _live_questions(cursor, subject_id, time.time())
        cursor.execute("SELECT question_content FROM questions WHERE subject_id=%s AND difficulty_level=%s", (subject_id, difficulty))
        return sum(legacy.normalized(row["question_content"]) not in live for row in cursor.fetchall())


def start_practice(student_id, subject_id, difficulty, count, duration_seconds):
    if type(duration_seconds) is not int or not 60 <= duration_seconds <= 10800:
        raise ValueError("Thời lượng chưa hợp lệ.")
    with legacy.transaction() as (_, cursor):
        _student(cursor, student_id)
        now = time.time()
        _settle_student(cursor, student_id, now)
        cursor.execute("SELECT * FROM exam_sessions WHERE student_id=%s AND assignment_id IS NULL AND status='active' FOR UPDATE", (student_id,))
        row = cursor.fetchone()
        if row is not None:
            return _public_run(cursor, row, now)
        _, live = _live_questions(cursor, subject_id, now)
        questions = legacy.load_questions(subject_id, difficulty, count, exclude_texts=live)
        cursor.execute("SELECT subject_name FROM subjects WHERE subject_id=%s", (subject_id,))
        subject = cursor.fetchone()
        if subject is None:
            raise ValueError("Môn học không còn tồn tại.")
        now = time.time()
        row = _insert_run(cursor, student_id, None, questions, duration_seconds,
                          {"subject_id": subject_id, "subject_name": subject["subject_name"], "difficulty": difficulty}, now)
        return _public_run(cursor, row, now)


def resume_practice(student_id):
    with legacy.transaction() as (_, cursor):
        _student(cursor, student_id)
        # A timed-out active practice is returned as its submitted result once.
        cursor.execute("SELECT * FROM exam_sessions WHERE student_id=%s AND assignment_id IS NULL AND status='active' ORDER BY session_id DESC LIMIT 1 FOR UPDATE", (student_id,))
        row = cursor.fetchone()
        if row is None:
            return None
        now = time.time()
        if now >= json.loads(row["payload"])["deadline"]:
            row = _finish(cursor, row, now)
        return _public_run(cursor, row, now)


def _owned_run(cursor, student_id, run_id):
    if not isinstance(run_id, str) or not re.fullmatch(r"[0-9a-f]{32}", run_id):
        raise ValueError("Mã bài làm không hợp lệ.")
    cursor.execute("SELECT * FROM exam_sessions WHERE run_id=%s AND student_id=%s FOR UPDATE", (run_id, student_id))
    row = cursor.fetchone()
    if row is None:
        raise AccessDenied("Bài làm không tồn tại hoặc không thuộc tài khoản của bạn.")
    if row["assignment_id"] is not None:
        _student_assignment(cursor, student_id, row["assignment_id"])
    return row


def get_run(student_id, run_id):
    with legacy.transaction() as (_, cursor):
        _student(cursor, student_id)
        row = _owned_run(cursor, student_id, run_id)
        now = time.time()
        if row["status"] == "active" and now >= json.loads(row["payload"])["deadline"]:
            row = _finish(cursor, row, now)
        return _public_run(cursor, row, now)


def save_answer(student_id, run_id, index, answer, current=None):
    if type(index) is not int or (answer is not None and (type(answer) is not int or answer not in range(4))):
        raise ValueError("Lựa chọn không hợp lệ.")
    with legacy.transaction() as (_, cursor):
        _student(cursor, student_id)
        row = _owned_run(cursor, student_id, run_id)
        now = time.time()
        attempt = json.loads(row["payload"])
        if not 0 <= index < len(attempt["questions"]):
            raise ValueError("Số câu hỏi không hợp lệ.")
        if row["status"] == "active" and now < attempt["deadline"]:
            attempt["answers"][index] = answer
            if current is not None:
                if type(current) is not int or not 0 <= current < len(attempt["questions"]):
                    raise ValueError("Số câu hỏi không hợp lệ.")
                attempt["current"] = current
            row["payload"] = json.dumps(attempt, ensure_ascii=False)
            cursor.execute("UPDATE exam_sessions SET payload=%s WHERE run_id=%s", (row["payload"], run_id))
        elif row["status"] == "active":
            row = _finish(cursor, row, now)
        return _public_run(cursor, row, now)


def set_current(student_id, run_id, current):
    with legacy.transaction() as (_, cursor):
        _student(cursor, student_id)
        row = _owned_run(cursor, student_id, run_id)
        attempt = json.loads(row["payload"])
        if type(current) is not int or not 0 <= current < len(attempt["questions"]):
            raise ValueError("Số câu hỏi không hợp lệ.")
        now = time.time()
        if row["status"] == "active" and now < attempt["deadline"]:
            attempt["current"] = current
            row["payload"] = json.dumps(attempt, ensure_ascii=False)
            cursor.execute("UPDATE exam_sessions SET payload=%s WHERE run_id=%s", (row["payload"], run_id))
        elif row["status"] == "active":
            row = _finish(cursor, row, now)
        return _public_run(cursor, row, now)


def submit_run(student_id, run_id):
    with legacy.transaction() as (_, cursor):
        _student(cursor, student_id)
        row = _owned_run(cursor, student_id, run_id)
        now = time.time()
        return _public_run(cursor, _finish(cursor, row, now), now)


def _assignment_state(row, now):
    if row["last_run_status"] == "active":
        return "active"
    if now < row["opens_at"]:
        return "upcoming"
    if row["completed_count"]:
        return "done"
    return "todo" if now < row["closes_at"] else "missed"


def home_work(student_id):
    """What is waiting for this student, most urgent first."""
    rows = student_assignments(student_id)
    with legacy.transaction() as (_, cursor):
        cursor.execute("SELECT 1 FROM exam_sessions WHERE student_id=%s AND assignment_id IS NULL AND status='active' LIMIT 1", (student_id,))
        practice = cursor.fetchone() is not None
    return {"active_practice": practice, **{state: [r for r in rows if r["state"] == state] for state in ("active", "todo")}}


def student_assignments(student_id):
    """Work to do first by closing time, then finished and missed work from the newest."""
    with legacy.transaction() as (_, cursor):
        _student(cursor, student_id)
        now = time.time()
        _settle_student(cursor, student_id, now)
        cursor.execute("""SELECT a.assignment_id,a.title,a.grade,a.opens_at,a.closes_at,a.duration_seconds,a.max_attempts,a.release_policy,s.subject_name,
            (SELECT COUNT(*) FROM exam_sessions r WHERE r.student_id=%s AND r.assignment_id=a.assignment_id AND r.status='submitted') AS completed_count,
            (SELECT r.run_id FROM exam_sessions r WHERE r.student_id=%s AND r.assignment_id=a.assignment_id ORDER BY r.session_id DESC LIMIT 1) AS last_run_id,
            (SELECT r.status FROM exam_sessions r WHERE r.student_id=%s AND r.assignment_id=a.assignment_id ORDER BY r.session_id DESC LIMIT 1) AS last_run_status
            FROM school_assignments a JOIN subjects s ON s.subject_id=a.subject_id WHERE EXISTS(SELECT 1 FROM assignment_classes ac JOIN class_enrollments e ON e.class_id=ac.class_id WHERE ac.assignment_id=a.assignment_id AND e.student_id=%s)
            ORDER BY a.closes_at DESC,a.assignment_id DESC""", (student_id,) * 4)
        rows = cursor.fetchall()
    for row in rows:
        row["state"] = _assignment_state(row, now)
    order = {"active": 0, "todo": 1, "upcoming": 2, "done": 3, "missed": 4}
    return sorted(rows, key=lambda r: (order[r["state"]], r["closes_at"] if order[r["state"]] < 3 else -r["closes_at"]))


def _official(completed, policy):
    """The one attempt that counts, from submitted rows in start order; ties go to the earlier attempt."""
    if not completed:
        return None
    return max(completed, key=lambda r: r["score"]) if policy == "best" else completed[-1]


def assignment_attempts(student_id, assignment_id):
    with legacy.transaction() as (_, cursor):
        _student(cursor, student_id)
        now = time.time()
        assignment = _student_assignment(cursor, student_id, assignment_id)
        _settle_student(cursor, student_id, now)
        cursor.execute("SELECT run_id,status,score,submitted_at FROM exam_sessions WHERE student_id=%s AND assignment_id=%s ORDER BY session_id", (student_id, assignment_id))
        rows = cursor.fetchall()
        completed = [r for r in rows if r["status"] == "submitted"]
        visible = assignment["release_policy"] == "immediate" or _is_released(assignment, len(completed), now)
        official = _official(completed, assignment["score_policy"]) if visible else None
        return {"score_policy": assignment["score_policy"], "official_run_id": official["run_id"] if official else None,
                "official_score": float(official["score"]) if official else None,
                "attempts": [{**r, "number": number, "score": float(r["score"]) if visible and r["status"] == "submitted" else None}
                             for number, r in enumerate(rows, 1)]}


def assignment_report(actor, assignment_id):
    with legacy.transaction() as (_, cursor):
        _staff(cursor, actor)
        assignment = _staff_assignment(cursor, actor, assignment_id)
        cursor.execute("SELECT DISTINCT r.student_id FROM exam_sessions r WHERE r.assignment_id=%s AND r.status='active' AND r.deadline<=%s", (assignment_id, time.time()))
        for item in cursor.fetchall():
            _student(cursor, item["student_id"])
            _settle_student(cursor, item["student_id"], time.time())
        cursor.execute("SELECT s.student_id,s.username,s.full_name,c.class_name FROM assignment_classes ac JOIN class_enrollments e ON e.class_id=ac.class_id JOIN students s ON s.student_id=e.student_id JOIN school_classes c ON c.class_id=ac.class_id WHERE ac.assignment_id=%s ORDER BY c.class_name,s.full_name,s.student_id", (assignment_id,))
        roster = cursor.fetchall()
        cursor.execute("SELECT student_id,run_id,status,score,submitted_at FROM exam_sessions WHERE assignment_id=%s ORDER BY session_id", (assignment_id,))
        runs = cursor.fetchall()
        moved = {r["student_id"] for r in runs} - {pupil["student_id"] for pupil in roster}
        if moved:
            cursor.execute("SELECT student_id,username,full_name,'Đã chuyển lớp' AS class_name FROM students WHERE student_id IN (" + ",".join(["%s"] * len(moved)) + ") ORDER BY full_name,student_id", tuple(moved))
            roster += cursor.fetchall()
        for pupil in roster:
            owned = [r for r in runs if r["student_id"] == pupil["student_id"]]
            completed = [r for r in owned if r["status"] == "submitted"]
            selected = _official(completed, assignment["score_policy"])
            pupil.update(status="Đang làm" if any(r["status"] == "active" for r in owned) else "Đã nộp" if completed else "Chưa làm",
                         completed_count=len(completed), score=float(selected["score"]) if selected else None, run_id=selected["run_id"] if selected else None)
        return {"assignment": {k: assignment[k] for k in ("assignment_id", "title", "subject_name", "grade", "opens_at", "closes_at", "score_policy", "max_attempts")}, "students": roster}


def staff_result(actor, assignment_id, run_id):
    with legacy.transaction() as (_, cursor):
        _staff(cursor, actor)
        _staff_assignment(cursor, actor, assignment_id)
        cursor.execute("SELECT result_snapshot FROM exam_sessions WHERE assignment_id=%s AND run_id=%s AND status='submitted'", (assignment_id, run_id))
        row = cursor.fetchone()
        if row is None:
            raise AccessDenied("Bài làm không thuộc bài được chọn hoặc chưa nộp.")
        return json.loads(row["result_snapshot"])


def expire_due_sessions(limit=100):
    """Bounded worker pass; no browser/session is needed to enforce a deadline."""
    if type(limit) is not int or not 1 <= limit <= 1000:
        raise ValueError("Giới hạn xử lý không hợp lệ.")
    with legacy.transaction() as (_, cursor):
        now = time.time()
        # The second condition finishes an early close that was interrupted before submitting every run.
        cursor.execute("SELECT r.student_id,r.run_id FROM exam_sessions r LEFT JOIN school_assignments a ON a.assignment_id=r.assignment_id WHERE r.status='active' AND (r.deadline<=%s OR a.closes_at<=%s) ORDER BY r.deadline LIMIT %s", (now, now, limit))
        due = cursor.fetchall()
    return _submit_due(due)


def _submit_due(due):
    """One transaction per run, student locked first."""
    processed = 0
    for item in due:
        finished = False
        try:
            with legacy.transaction() as (_, cursor):
                _student(cursor, item["student_id"])
                cursor.execute("SELECT * FROM exam_sessions WHERE run_id=%s AND student_id=%s FOR UPDATE", (item["run_id"], item["student_id"]))
                row = cursor.fetchone()
                if row and row["status"] == "active":
                    _finish(cursor, row, time.time())
                    finished = True
        except (IntegrityError, DataError, ValueError, KeyError, TypeError, AccessDenied) as exc:
            # One unreadable run must not hold back everyone else's; lost connections still propagate.
            logger.error("Chưa tự nộp được bài %s (%s).", item["run_id"], type(exc).__name__)
            continue
        processed += finished
    return processed


def _released_results(cursor, student_id, now):
    cursor.execute("SELECT r.*,a.release_policy,a.closes_at,a.max_attempts,a.ai_enabled FROM exam_sessions r LEFT JOIN school_assignments a ON a.assignment_id=r.assignment_id WHERE r.student_id=%s AND r.status='submitted' ORDER BY r.session_id DESC", (student_id,))
    rows, released = cursor.fetchall(), []
    completed = Counter(row["assignment_id"] for row in rows)
    for row in rows:
        if row["assignment_id"] is not None:
            if not _is_released(row, completed[row["assignment_id"]], now):
                continue
            # Enrollment is checked again instead of treating a cached run as a grant.
            try:
                _student_assignment(cursor, student_id, row["assignment_id"])
            except AccessDenied:
                continue
        row["result"] = json.loads(row["result_snapshot"])
        released.append(row)
    return released


def set_study_mark(student_id, run_id, index, flag, enabled):
    if flag not in ("bookmarked", "needs_help", "understood") or type(enabled) is not bool or type(index) is not int:
        raise ValueError("Đánh dấu không hợp lệ.")
    with legacy.transaction() as (_, cursor):
        _student(cursor, student_id)
        row = _owned_run(cursor, student_id, run_id)
        public = _public_run(cursor, row, time.time())
        if public["result"] is None or not 0 <= index < len(public["result"]["details"]):
            raise AccessDenied("Chỉ đánh dấu câu hỏi sau khi bài và lời giải được công bố.")
        cursor.execute("INSERT IGNORE INTO study_marks(run_id,student_id,question_index) VALUES(%s,%s,%s)", (run_id, student_id, index))
        extra = ",understood=FALSE" if flag == "needs_help" and enabled else ",needs_help=FALSE" if flag == "understood" and enabled else ""
        cursor.execute(f"UPDATE study_marks SET {flag}=%s{extra} WHERE run_id=%s AND student_id=%s AND question_index=%s", (enabled, run_id, student_id, index))


def study_items(student_id):
    with legacy.transaction() as (_, cursor):
        _student(cursor, student_id)
        _settle_student(cursor, student_id, time.time())
        released = _released_results(cursor, student_id, time.time())
        cursor.execute("SELECT * FROM study_marks WHERE student_id=%s", (student_id,))
        marks = {(row["run_id"], row["question_index"]): row for row in cursor.fetchall()}
        items = []
        for row in released:
            for index, item in enumerate(row["result"]["details"]):
                mark = marks.get((row["run_id"], index), {})
                if item["choice"] != item["correct"] or mark.get("bookmarked") or mark.get("needs_help"):
                    items.append({"run_id": row["run_id"], "index": index, "title": row["result"].get("assignment_title", "Tự luyện"),
                                  "subject_name": row["result"]["subject_name"], "question": item,
                                  **{key: bool(mark.get(key)) for key in ("bookmarked", "needs_help", "understood")}})
        return items


def study_groups(items, mode):
    """One entry per question from study_items (newest first), pointing at the newest matching run.

    review hides a question once its newest copy is understood; saved and help look at the marked copies.
    """
    flag = {"saved": "bookmarked", "help": "needs_help"}.get(mode)
    groups = {}
    for item in items:
        if flag is None or item[flag]:
            key = (item["question"].get("topic_id"), item["question"]["question_id"])
            groups.setdefault(key, {**item, "times": 0})["times"] += 1
    return [group for group in groups.values() if flag or not group["understood"]]


def topic_progress(student_id):
    with legacy.transaction() as (_, cursor):
        _student(cursor, student_id)
        released = _released_results(cursor, student_id, time.time())
        topics = {}
        for row in released:
            for item in row["result"]["details"]:
                if "topic_id" not in item:
                    continue
                topic = topics.setdefault(item["topic_id"], {"topic_id": item["topic_id"], "topic_name": item["topic_name"],
                    "chapter_name": item["chapter_name"], "subject_name": row["result"]["subject_name"], "grade": item["grade"], "answered": 0, "correct": 0})
                topic["answered"] += 1
                topic["correct"] += item["choice"] == item["correct"]
        return sorted(topics.values(), key=lambda t: (t["correct"] / t["answered"], t["subject_name"], t["topic_name"]))


def start_topic_practice(student_id, topic_id):
    school._id(topic_id)
    with legacy.transaction() as (_, cursor):
        _student(cursor, student_id)
        now = time.time()
        released = _released_results(cursor, student_id, now)
        sources = [row for row in released if any(item.get("topic_id") == topic_id for item in row["result"]["details"])]
        if not sources:
            raise AccessDenied("Chỉ luyện chủ đề từ những bài bạn đã làm và được công bố.")
        _settle_student(cursor, student_id, now)
        cursor.execute("SELECT * FROM exam_sessions WHERE student_id=%s AND assignment_id IS NULL AND status='active' FOR UPDATE", (student_id,))
        active = cursor.fetchone()
        if active:
            raise ValueError("Bạn còn một bài tự luyện chưa nộp. Tiếp tục hoặc nộp bài đó trước.")
        cursor.execute("SELECT q.*,t.grade,t.subject_id,t.topic_name,t.chapter_name,s.subject_name FROM school_questions q JOIN curriculum_topics t ON t.topic_id=q.topic_id JOIN subjects s ON s.subject_id=t.subject_id WHERE q.topic_id=%s AND q.state='approved'", (topic_id,))
        rows = cursor.fetchall()
        if not rows:
            raise ValueError("Chủ đề này chưa còn câu hỏi đã duyệt để luyện thêm.")
        # A question still being tested stays out, unless this student has been shown that very version.
        def version(text, options):
            return legacy.normalized(text), tuple(sorted(options))
        shown = {version(item["text"], item["options"]) for result in released for item in result["result"]["details"]}
        live_ids, live_texts = _live_questions(cursor, rows[0]["subject_id"], now)
        rows = [q for q in rows if version(q["question_text"], json.loads(q["options_json"])) in shown
                or (q["question_id"] not in live_ids and legacy.normalized(q["question_text"]) not in live_texts)]
        if not rows:
            raise ValueError("Chủ đề này đang được dùng trong bài kiểm tra. Hãy luyện lại sau khi bài đóng.")
        rows = random.SystemRandom().sample(rows, min(5, len(rows)))
        questions = []
        for q in rows:
            order = list(range(4))
            random.SystemRandom().shuffle(order)
            options = json.loads(q["options_json"])
            questions.append({"question_id": q["question_id"], "text": q["question_text"], "options": [options[i] for i in order],
                "correct": order.index(q["correct_index"]), "explanation": q["explanation"], "source_reference": q["source_reference"],
                "original_correct_label": chr(65 + q["correct_index"]), "original_labels_in_display_order": [chr(65 + i) for i in order],
                "topic_id": topic_id, "topic_name": q["topic_name"], "chapter_name": q["chapter_name"], "grade": q["grade"], "revision": q["revision"]})
        first = rows[0]
        row = _insert_run(cursor, student_id, None, questions, 15 * 60,
            {"subject_id": first["subject_id"], "subject_name": first["subject_name"], "difficulty": "MIXED", "curated_practice": True,
             "assignment_title": "Ôn tập · " + first["topic_name"], "ai_enabled": any(bool(r["ai_enabled"]) for r in sources)}, now)
        return _public_run(cursor, row, now)


def help_requests(actor, assignment_id):
    with legacy.transaction() as (_, cursor):
        _staff(cursor, actor)
        _staff_assignment(cursor, actor, assignment_id)
        cursor.execute("SELECT m.question_index,r.result_snapshot,s.full_name FROM study_marks m JOIN exam_sessions r ON r.run_id=m.run_id AND r.student_id=m.student_id JOIN students s ON s.student_id=r.student_id WHERE r.assignment_id=%s AND m.needs_help=1 ORDER BY s.full_name,m.question_index", (assignment_id,))
        return [{"full_name": row["full_name"], "question": json.loads(row["result_snapshot"])["details"][row["question_index"]]["text"]} for row in cursor.fetchall()]
