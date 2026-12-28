"""Start the web app and deadline worker together; never seed or promote users."""
import argparse
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "web_app"))
from database.migrate_learning import migrate
from learning_repository import Error, schema_ready


def main():
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')
    parser = argparse.ArgumentParser(description="Chạy web học viên cùng tiến trình tự nộp bài hết giờ.")
    parser.add_argument("--port", type=int, default=8501)
    parser.add_argument("--migrate", action="store_true", help="Tạo/cập nhật schema bổ sung trước khi chạy; không nhập lại seed")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Cổng cần từ 1 đến 65535.")
    try:
        if args.migrate:
            migrate()
        if not schema_ready():
            print("Chưa có schema học tập. Chạy lại với --migrate sau khi cấu hình DB_*.", file=sys.stderr)
            return 1
    except Error:
        print("Chưa kết nối hoặc cập nhật được database. Kiểm tra DB_* và máy chủ MySQL.", file=sys.stderr)
        return 1
    worker = web = None
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    try:
        worker = subprocess.Popen([sys.executable, "-B", str(ROOT / "web_app/deadline_worker.py")], cwd=ROOT, creationflags=flags)
        web = subprocess.Popen([sys.executable, "-B", "-m", "streamlit", "run", str(ROOT / "web_app/app.py"),
                                "--server.address=127.0.0.1", f"--server.port={args.port}"], cwd=ROOT, creationflags=flags)
        while web.poll() is None:
            if worker.poll() is not None:
                print("Tiến trình tự nộp đã dừng. Đang dừng web; kiểm tra database rồi khởi động lại.", file=sys.stderr)
                return 1
            time.sleep(1)
        return web.returncode
    except KeyboardInterrupt:
        return 0
    finally:
        for process in (web, worker):
            if process and process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


if __name__ == "__main__":
    raise SystemExit(main())
