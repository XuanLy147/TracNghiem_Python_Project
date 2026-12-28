"""Authenticated local management CLI for the school foundation.

No password command-line flags: passwords are read with getpass, never echoed.
Run database/migrate_school.py once before using these commands.
"""
import argparse
from getpass import getpass
import json
import sys

from mysql.connector import Error
from shared import school


def parser():
    root = argparse.ArgumentParser(description="Quản lý nền tảng THCS–THPT (một trường/database).")
    root.add_argument("--role", choices=[role.value for role in school.Role], default="admin")
    root.add_argument("--username", required=True, help="Tài khoản đăng nhập theo vai trò đã chọn")
    commands = root.add_subparsers(dest="command", required=True)
    teacher = commands.add_parser("create-teacher", help="Tạo giáo viên; chỉ quản trị")
    teacher.add_argument("--teacher-username", required=True)
    teacher.add_argument("--name", required=True)
    year = commands.add_parser("create-year", help="Tạo năm học; chỉ quản trị")
    year.add_argument("--start-year", required=True, type=int)
    classroom = commands.add_parser("create-class", help="Tạo lớp; chỉ quản trị")
    classroom.add_argument("--year-id", required=True, type=int)
    classroom.add_argument("--grade", required=True, type=int, choices=range(6, 13))
    classroom.add_argument("--name", required=True)
    enrollment = commands.add_parser("enroll", help="Xếp học sinh vào lớp; chỉ quản trị")
    enrollment.add_argument("--class-id", required=True, type=int)
    enrollment.add_argument("--student-id", required=True, type=int)
    assignment = commands.add_parser("assign", help="Phân công giáo viên theo lớp/môn; chỉ quản trị")
    assignment.add_argument("--class-id", required=True, type=int)
    assignment.add_argument("--subject-id", required=True, type=int)
    assignment.add_argument("--teacher-id", required=True, type=int)
    for command in ("disable-teacher", "enable-teacher"):
        action = commands.add_parser(command, help="Đổi trạng thái giáo viên; chỉ quản trị")
        action.add_argument("--teacher-id", required=True, type=int)
    for command in ("classes", "years", "teachers"):
        commands.add_parser(command)
    for command in ("roster", "teaching"):
        action = commands.add_parser(command)
        action.add_argument("--class-id", required=True, type=int)
    return root


def execute(actor, args):
    if args.command not in ("classes", "roster", "teaching") and actor.role is not school.Role.ADMIN:
        raise school.AccessDenied("Thao tác này chỉ dành cho quản trị.")
    if args.command == "create-teacher":
        password = getpass("Mật khẩu giáo viên mới: ")
        if password != getpass("Nhập lại mật khẩu giáo viên mới: "):
            raise ValueError("Hai mật khẩu không khớp.")
        return {"teacher_id": school.create_teacher(actor, args.teacher_username, password, args.name)}
    if args.command == "create-year":
        return {"school_year_id": school.create_school_year(actor, args.start_year)}
    if args.command == "create-class":
        return {"class_id": school.create_class(actor, args.year_id, args.grade, args.name)}
    if args.command == "enroll":
        return {"enrollment_id": school.enroll_student(actor, args.class_id, args.student_id)}
    if args.command == "assign":
        school.assign_teacher(actor, args.class_id, args.subject_id, args.teacher_id)
        return {"assigned": True}
    if args.command in ("disable-teacher", "enable-teacher"):
        school.set_teacher_active(actor, args.teacher_id, args.command == "enable-teacher")
        return {"updated": True}
    if args.command == "classes":
        return school.classes_for(actor)
    if args.command == "years":
        return school.school_years(actor)
    if args.command == "teachers":
        return school.teachers(actor)
    if args.command == "roster":
        return school.class_roster(actor, args.class_id)
    return school.teaching_for(actor, args.class_id)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = parser().parse_args(argv)
    try:
        actor = school.authenticate_account(args.role, args.username, getpass("Mật khẩu đăng nhập: "))
        if actor is None:
            print("Sai tài khoản/mật khẩu hoặc tài khoản đang bị khóa.", file=sys.stderr)
            return 2
        print(json.dumps(execute(actor, args), ensure_ascii=False, indent=2))
        return 0
    except Error:
        print("Chưa thực hiện được thao tác. Kiểm tra kết nối DB, migration và thử lại.", file=sys.stderr)
        return 1
    except (ValueError, LookupError, school.AccessDenied) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except (EOFError, KeyboardInterrupt):
        print("Đã hủy thao tác.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
