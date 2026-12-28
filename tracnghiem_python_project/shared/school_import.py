"""Preview-first, atomic XLSX student enrollment. Never echo uploaded passwords."""
from io import BytesIO
import re
from unicodedata import normalize
from zipfile import BadZipFile, ZipFile

from openpyxl import load_workbook
from mysql.connector import IntegrityError
from shared import school
from shared.passwords import hash_password


def _parse(data):
    if not isinstance(data, bytes) or not 0 < len(data) <= 5_000_000:
        raise ValueError("Chọn tệp .xlsx không quá 5 MB.")
    try:
        with ZipFile(BytesIO(data)) as archive:
            if sum(item.file_size for item in archive.infolist()) > 20_000_000:
                raise ValueError("Nội dung giải nén của tệp quá lớn.")
        workbook = load_workbook(BytesIO(data), read_only=True, data_only=False, keep_links=False)
    except (BadZipFile, KeyError, OSError) as exc:
        raise ValueError("Tệp chưa đọc được. Dùng định dạng .xlsx theo mẫu.") from exc
    try:
        rows = workbook.active.iter_rows()
        first = next(rows, None)
        headers = [str(cell.value or "").strip() for cell in first] if first else []
        if headers != ["username", "full_name", "password"]:
            raise ValueError("Ba cột cần đúng thứ tự: username, full_name, password.")
        result, seen = [], set()
        for index, cells in enumerate(rows, 2):
            if index > 1001:
                raise ValueError("Tệp có quá nhiều dòng trống hoặc vùng định dạng. Chỉ giữ vùng dữ liệu cần nhập (tối đa 100 học sinh).")
            if all(cell.value is None for cell in cells):
                continue
            if len(result) >= 100:
                raise ValueError("Mỗi lần nhập tối đa 100 học sinh.")
            values = [("" if c.value is None else str(c.value)) for c in cells]
            values = (values + [""] * 3)[:3]
            username, full_name, password = values[0].strip(), values[1].strip(), values[2]
            errors = []
            if any(cell.data_type == "f" for cell in cells):
                errors.append("Không dùng công thức trong dữ liệu nhập.")
            if not re.fullmatch(r"[A-Za-z0-9_.-]{4,50}", username):
                errors.append("Tên đăng nhập cần 4–50 ký tự chữ không dấu, số, chấm, gạch dưới/ngang.")
            if not 2 <= len(full_name) <= 100:
                errors.append("Họ tên cần 2–100 ký tự.")
            if username.casefold() in seen:
                errors.append("Tên đăng nhập bị lặp trong tệp.")
            seen.add(username.casefold())
            result.append({"row": index, "username": username, "full_name": full_name, "password": password, "errors": errors})
        if not result:
            raise ValueError("Tệp chưa có học sinh.")
        return result
    finally:
        workbook.close()


def _prepare(cursor, actor, class_id, data):
    school._live(cursor, actor, school.Role.ADMIN)
    school._id(class_id)
    cursor.execute("SELECT school_year_id FROM school_classes WHERE class_id=%s FOR UPDATE", (class_id,))
    classroom = cursor.fetchone()
    if classroom is None:
        raise ValueError("Lớp không tồn tại.")
    rows = _parse(data)
    for row in rows:
        cursor.execute("SELECT student_id,full_name FROM students WHERE username=%s FOR UPDATE", (row["username"],))
        student = cursor.fetchone()
        row["student_id"] = student["student_id"] if student else None
        row["action"] = "Xếp tài khoản hiện có" if student else "Tạo tài khoản và xếp lớp"
        if student:
            if normalize("NFC", student["full_name"]).casefold() != normalize("NFC", row["full_name"]).casefold():
                row["errors"].append("Tên đăng nhập đã có nhưng họ tên không khớp; kiểm tra đúng học sinh.")
            cursor.execute("SELECT class_id FROM class_enrollments WHERE student_id=%s AND school_year_id=%s FOR UPDATE", (student["student_id"], classroom["school_year_id"]))
            enrollment = cursor.fetchone()
            if enrollment:
                if enrollment["class_id"] != class_id:
                    row["errors"].append("Đã thuộc lớp khác trong năm học này.")
                else:
                    row["action"] = "Đã ở lớp này"
        elif len(row["password"]) < 6 or len(row["password"].encode("utf-8")) > 72:
            row["errors"].append("Tài khoản mới cần mật khẩu ít nhất 6 ký tự, tối đa 72 byte UTF-8.")
    return classroom["school_year_id"], rows


def preview_import(actor, class_id, data):
    school._roles(actor, school.Role.ADMIN)
    with school.transaction() as cursor:
        _, rows = _prepare(cursor, actor, class_id, data)
        return [{key: row[key] for key in ("row", "username", "full_name", "action", "errors")} for row in rows]


def import_students(actor, class_id, data):
    """Revalidate under locks and commit the entire file or no rows at all."""
    school._roles(actor, school.Role.ADMIN)
    try:
        with school.transaction() as cursor:
            year_id, rows = _prepare(cursor, actor, class_id, data)
            if any(row["errors"] for row in rows):
                raise ValueError("Tệp còn dòng lỗi. Sửa tệp và xem trước lại; chưa có học sinh nào được nhập.")
            created = enrolled = 0
            for row in rows:
                student_id = row["student_id"]
                if student_id is None:
                    cursor.execute("INSERT INTO students(username,password_hash,full_name) VALUES(%s,%s,%s)", (row["username"], hash_password(row["password"]), row["full_name"]))
                    student_id = cursor.lastrowid
                    created += 1
                if row["action"] != "Đã ở lớp này":
                    cursor.execute("INSERT INTO class_enrollments(student_id,class_id,school_year_id) VALUES(%s,%s,%s)", (student_id, class_id, year_id))
                    enrolled += 1
            return {"created": created, "enrolled": enrolled, "unchanged": len(rows) - enrolled}
    except IntegrityError as exc:
        if exc.errno == 1062:
            raise school.SchoolConflict("Dữ liệu vừa thay đổi hoặc tên đăng nhập bị trùng. Vui lòng xem trước lại; chưa nhập tệp.") from exc
        raise
