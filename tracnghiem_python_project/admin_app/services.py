"""Local desktop operations; no Streamlit, HTTP server or browser dependency."""
from collections import Counter
from datetime import datetime, timedelta, timezone
from io import BytesIO
import json
import re

from mysql.connector import IntegrityError
from openpyxl import Workbook
from shared import school, school_import, learning_repository as learning, repository, ai_tutor
from shared import login_guard, student_sessions
from shared.passwords import hash_password

VN = timezone(timedelta(hours=7))


def login(role, username, password):
    if role not in ('admin', 'teacher'):
        raise school.AccessDenied('Ứng dụng local dành cho quản trị và giáo viên.')
    if not username.strip() or not password:
        raise ValueError('Vui lòng nhập tên đăng nhập và mật khẩu.')
    return school.authenticate_account(role, username, password)


def local_time(text):
    try:
        return datetime.strptime(text.strip(), '%Y-%m-%d %H:%M').replace(tzinfo=VN).timestamp()
    except (ValueError, AttributeError) as exc:
        raise ValueError('Nhập ngày giờ theo YYYY-MM-DD HH:MM, giờ Việt Nam. Ví dụ: 2026-11-01 08:00.') from exc


def whole_number(text, message):
    try:
        return int(str(text).strip())
    except ValueError as exc:
        raise ValueError(message) from exc


_QUESTION_COLUMNS = 'subject_id,difficulty_level,question_content,option_a,option_b,option_c,option_d,correct_option'


def _practice_rows(cells_by_row):
    """[(sheet row number, column values)] from the practice-question sheet; every error names its row."""
    required = _QUESTION_COLUMNS.split(',')
    headers = [str(c.value).strip().lower() if c.value is not None else '' for c in next(cells_by_row, ())]
    if not any(headers):
        raise ValueError('Tệp chưa có dữ liệu.')
    if any(name not in headers for name in required):
        raise ValueError('Thiếu cột: ' + ', '.join(name for name in required if name not in headers))
    rows = []
    for number, cells in enumerate(cells_by_row, 2):
        if number > 1001:
            raise ValueError('Tệp có quá nhiều dòng, kể cả dòng trống.')
        if not any(c.value is not None for c in cells):
            continue
        if len(rows) >= 100:
            raise ValueError('Mỗi lần nhập tối đa 100 câu.')
        if any(c.data_type == 'f' for c in cells):
            raise ValueError(f'Dòng {number}: không dùng công thức Excel.')
        values = {}
        for name in required:
            position = headers.index(name)
            value = cells[position].value if position < len(cells) else None
            if value is None or not str(value).strip():
                raise ValueError(f'Dòng {number}: ô {name} đang trống.')
            if type(value) not in (str, int, float):
                raise ValueError(f'Dòng {number}: ô {name} đang là ngày giờ hoặc đúng/sai. Định dạng ô thành Text rồi nhập lại nội dung.')
            values[name] = str(value).strip()
        subject_id = whole_number(values['subject_id'], f'Dòng {number}: subject_id cần là mã số của môn học.')
        difficulty, label = values['difficulty_level'].upper(), values['correct_option'].upper()
        if difficulty not in repository.DIFFICULTIES:
            raise ValueError(f'Dòng {number}: difficulty_level cần là EASY, MEDIUM hoặc HARD.')
        if label not in ('A', 'B', 'C', 'D'):
            raise ValueError(f'Dòng {number}: đáp án đúng cần A/B/C/D.')
        options = [values['option_' + key] for key in 'abcd']
        try:
            learning._question_values(values['question_content'], options, 'ABCD'.index(label), difficulty, 'Tự luyện', '')
        except ValueError as exc:
            raise ValueError(f'Dòng {number}: {exc}') from exc
        rows.append((number, (subject_id, difficulty, values['question_content'], *options, label)))
    if not rows:
        raise ValueError('Tệp chưa có câu hỏi.')
    return rows


def student_template():
    workbook = Workbook()
    workbook.active.append(['username', 'full_name', 'password'])
    output = BytesIO()
    workbook.save(output)
    workbook.close()
    return output.getvalue()


class DesktopService:
    def __init__(self, actor):
        school._roles(actor, school.Role.ADMIN, school.Role.TEACHER)
        self.actor = actor

    @property
    def admin(self):
        return self.actor.role is school.Role.ADMIN

    def ready(self):
        school.validate_account(self.actor)
        if not learning.schema_ready():
            raise ValueError('Chưa có schema học tập. Cấu hình DB_* rồi chạy python database/migrate_learning.py trước khi đăng nhập.')

    def class_data(self):
        rows = school.classes_for(self.actor)
        years = school.school_years(self.actor) if self.admin else list({r['school_year_id']: r for r in rows}.values())
        return rows, years

    def roster_data(self, class_id):
        # Backend checks the current class grant, including after revocation.
        roster = school.class_roster(self.actor, class_id)
        teaching = school.teaching_for(self.actor, class_id)
        teachers = school.teachers(self.actor) if self.admin else []
        subjects = school.allowed_subjects(self.actor) if self.admin else []
        return roster, teaching, teachers, subjects

    def scope(self):
        subjects = school.allowed_subjects(self.actor)
        return [(s, school.grades_for_subject(self.actor, s['subject_id'])) for s in subjects]

    def publish_options(self, subject_id, grade, topics, difficulty):
        """Approved questions of the chosen topics (difficulty None = every level) and the classes that may receive them."""
        if not topics:
            raise ValueError('Chọn ít nhất một chủ đề.')
        questions = [dict(q, label=f"#{q['question_id']} · {repository.DIFFICULTIES[q['difficulty']]} · {topic['topic_name']} · {' '.join(q['question_text'].split())}")
                     for topic in topics for q in learning.bank_questions(self.actor, topic['topic_id'])
                     if q['state'] == 'approved' and difficulty in (None, q['difficulty'])]
        classes = [c for c in school.classes_for(self.actor) if c['grade'] == grade]
        if not self.admin:
            classes = [c for c in classes if any(t['subject_id'] == subject_id for t in school.teaching_for(self.actor, c['class_id']))]
        if not questions or not classes:
            raise ValueError('Cần câu hỏi đã duyệt và lớp phù hợp được phân công.')
        return questions, classes

    def publish(self, title, classes, questions, opens, closes, minutes, attempts, score, release, ai):
        try:
            minutes, attempts = int(minutes), int(attempts)
        except (TypeError, ValueError) as exc:
            raise ValueError('Thời lượng và số lượt phải là số nguyên.') from exc
        return learning.publish_assignment(self.actor, title, classes, questions, local_time(opens), local_time(closes),
                                           minutes * 60, attempts, score, release, bool(ai))

    def report(self, assignment_id):
        return (learning.assignment_report(self.actor, assignment_id), learning.help_requests(self.actor, assignment_id),
                ai_tutor.feedback_for_assignment(self.actor, assignment_id))

    def students(self, term=''):
        with school.transaction() as cursor:
            school._live(cursor, self.actor, school.Role.ADMIN)
            cursor.execute('SELECT student_id,username,full_name FROM students WHERE LOCATE(%s,username)>0 OR LOCATE(%s,full_name)>0 ORDER BY full_name,student_id LIMIT 500', (term.strip()[:100], term.strip()[:100]))
            return cursor.fetchall()

    def _require_admin(self):
        with school.transaction() as cursor:
            school._live(cursor, self.actor, school.Role.ADMIN)

    def practice_history(self, student_id):
        """Finished practice exams, newest first; class work is in each assignment's report."""
        self._require_admin()
        return [dict(row, level=repository.DIFFICULTIES.get(row['difficulty_level'], row['difficulty_level']),
                     right=f"{row['correct_answers']}/{row['total_questions']}", points=f"{float(row['score']):.4g}".replace('.', ','), date=row['completed_at'].strftime('%d/%m/%Y %H:%M'))
                for row in repository.history(student_id)]

    def practice_result(self, student_id, attempt_id):
        self._require_admin()
        result = repository.attempt_result(student_id, attempt_id)
        if result is None:
            raise LookupError('Bài làm không còn tồn tại. Tải lại danh sách.')
        if result.get('legacy'):
            raise ValueError('Bài cũ chỉ lưu điểm, không lưu từng câu trả lời.')
        return result

    def save_student(self, student_id, username, full_name, password):
        school._roles(self.actor, school.Role.ADMIN)
        username, full_name = username.strip(), full_name.strip()
        if not re.fullmatch(r'[A-Za-z0-9_.-]{4,50}', username) or not 2 <= len(full_name) <= 100:
            raise ValueError('Tên đăng nhập cần 4–50 ký tự chữ không dấu/số/._-; họ tên cần 2–100 ký tự.')
        if student_id is not None:
            school._id(student_id)
        encoded = hash_password(password) if password or student_id is None else None
        try:
            with school.transaction() as cursor:
                school._live(cursor, self.actor, school.Role.ADMIN)
                if student_id is None:
                    cursor.execute('INSERT INTO students(username,full_name,password_hash) VALUES(%s,%s,%s)', (username, full_name, encoded))
                    return cursor.lastrowid
                cursor.execute('SELECT student_id FROM students WHERE student_id=%s FOR UPDATE', (student_id,))
                if cursor.fetchone() is None:
                    raise ValueError('Học sinh không còn tồn tại. Tải lại danh sách.')
                cursor.execute('UPDATE students SET username=%s,full_name=%s' + (',password_hash=%s' if encoded else '') + ' WHERE student_id=%s',
                               (username, full_name, encoded, student_id) if encoded else (username, full_name, student_id))
                if encoded:
                    login_guard.clear(cursor, 'student', username)
                    student_sessions.revoke_all(cursor, student_id)
                return student_id
        except IntegrityError as exc:
            if exc.errno == 1062:
                raise ValueError('Tên đăng nhập đã tồn tại.') from exc
            raise

    def delete_student(self, student_id):
        school._id(student_id)
        try:
            with school.transaction() as cursor:
                school._live(cursor, self.actor, school.Role.ADMIN)
                cursor.execute('SELECT student_id FROM students WHERE student_id=%s FOR UPDATE', (student_id,))
                if cursor.fetchone() is None:
                    raise ValueError('Học sinh không còn tồn tại. Tải lại danh sách.')
                cursor.execute('SELECT EXISTS(SELECT 1 FROM quiz_attempts WHERE student_id=%s) OR EXISTS(SELECT 1 FROM exam_sessions WHERE student_id=%s) OR EXISTS(SELECT 1 FROM class_enrollments WHERE student_id=%s) AS linked', (student_id, student_id, student_id))
                if cursor.fetchone()['linked']:
                    raise ValueError('Không thể xóa học sinh đã có ghi danh hoặc bài làm. Giữ tài khoản để bảo toàn lịch sử.')
                cursor.execute('DELETE FROM students WHERE student_id=%s', (student_id,))
        except IntegrityError as exc:
            if exc.errno == 1451:
                raise ValueError('Không thể xóa học sinh đã có ghi danh hoặc bài làm. Giữ tài khoản để bảo toàn lịch sử.') from exc
            raise

    def legacy_questions(self, subject_id):
        with school.transaction() as cursor:
            school._live(cursor, self.actor, school.Role.ADMIN)
            school._id(subject_id)
            cursor.execute('SELECT * FROM questions WHERE subject_id=%s ORDER BY question_id DESC LIMIT 500', (subject_id,))
            return cursor.fetchall()

    def save_legacy_question(self, subject_id, question_id, text, options, correct, difficulty):
        school._id(subject_id)
        text, encoded, correct, difficulty, _, _ = learning._question_values(text, options, correct, difficulty, 'Tự luyện', '')
        options = json.loads(encoded)
        with school.transaction() as cursor:
            school._live(cursor, self.actor, school.Role.ADMIN)
            values = (text, *options, chr(65 + correct), difficulty, subject_id)
            if question_id is None:
                cursor.execute('INSERT INTO questions(question_content,option_a,option_b,option_c,option_d,correct_option,difficulty_level,subject_id) VALUES(%s,%s,%s,%s,%s,%s,%s,%s)', values)
            else:
                school._id(question_id)
                cursor.execute('UPDATE questions SET question_content=%s,option_a=%s,option_b=%s,option_c=%s,option_d=%s,correct_option=%s,difficulty_level=%s WHERE subject_id=%s AND question_id=%s', (*values, question_id))

    def delete_legacy_question(self, question_id):
        school._delete_unused(self.actor, 'questions', 'question_id', question_id, (
            ('bài làm đã dùng câu này', 'SELECT 1 FROM attempt_details WHERE question_id=%s'),), 'Câu hỏi không còn tồn tại.')

    def import_legacy(self, data):
        # Same original column contract; bounded parser and one atomic transaction.
        from openpyxl import load_workbook
        from zipfile import ZipFile, BadZipFile
        if len(data) > 5 * 1024 * 1024:
            raise ValueError('Tệp tối đa 5 MB.')
        try:
            with ZipFile(BytesIO(data)) as archive:
                if sum(item.file_size for item in archive.infolist()) > 20 * 1024 * 1024:
                    raise ValueError('Nội dung giải nén vượt 20 MB.')
            workbook = load_workbook(BytesIO(data), read_only=True, data_only=False, keep_links=False)
        except (BadZipFile, KeyError, OSError) as exc:
            raise ValueError('Chọn tệp .xlsx hợp lệ.') from exc
        try:
            rows = _practice_rows(workbook.active.iter_rows(values_only=False))
        finally:
            workbook.close()
        with school.transaction() as cursor:
            school._live(cursor, self.actor, school.Role.ADMIN)
            cursor.execute('SELECT subject_id,subject_name FROM subjects FOR UPDATE')
            names = {row['subject_id']: row['subject_name'] for row in cursor.fetchall()}
            for number, values in rows:
                if values[0] not in names:
                    raise ValueError(f'Dòng {number}: không có môn học mã {values[0]}.')
            cursor.execute(f'SELECT {_QUESTION_COLUMNS} FROM questions WHERE subject_id IN (' + ','.join(['%s'] * len(rows)) + ')', tuple(values[0] for _, values in rows))
            # Same subject, level, text and options; the marked answer is not part of the identity.
            known = {tuple(row.values())[:7] for row in cursor.fetchall()}
            created, per_subject = [], Counter()
            for _, values in rows:
                if values[:7] not in known:
                    known.add(values[:7])
                    created.append(values)
                    per_subject[names[values[0]]] += 1
            if created:
                cursor.executemany(f'INSERT INTO questions({_QUESTION_COLUMNS}) VALUES(%s,%s,%s,%s,%s,%s,%s,%s)', created)
        return {'created': len(created), 'skipped': len(rows) - len(created), 'subjects': dict(per_subject)}
