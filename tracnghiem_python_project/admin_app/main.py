"""Local staff desktop entry point; never starts a web management portal."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')
    parser = argparse.ArgumentParser(description='Ứng dụng quản trị/giáo viên Tkinter local, dùng chung MySQL với web học viên.')
    parser.add_argument('--migrate', action='store_true', help='Chạy migration bổ sung trước khi mở; không nhập lại seed')
    args = parser.parse_args()
    if args.migrate:
        from database.migrate_learning import migrate
        from mysql.connector import Error
        try:
            migrate()
        except Error:
            print('Chưa cập nhật được database. Kiểm tra MySQL và DB_*.', file=sys.stderr)
            return 1
    import tkinter as tk
    from admin_app.ui.desktop import DesktopApp
    root = tk.Tk()
    DesktopApp(root)
    root.mainloop()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
