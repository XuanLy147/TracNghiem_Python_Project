"""Add nullable submission metadata without replacing existing tables or data."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from shared.db import connect


def migrate():
    connection = connect()
    cursor = connection.cursor()
    try:
        cursor.execute("SHOW COLUMNS FROM quiz_attempts")
        columns = {row[0] for row in cursor.fetchall()}
        if "request_token" not in columns:
            cursor.execute("ALTER TABLE quiz_attempts ADD COLUMN request_token CHAR(32) NULL")
        if "result_snapshot" not in columns:
            cursor.execute("ALTER TABLE quiz_attempts ADD COLUMN result_snapshot LONGTEXT NULL")
        cursor.execute("SHOW INDEX FROM quiz_attempts")
        indexes = {row[2] for row in cursor.fetchall()}
        if "uq_quiz_request_token" not in indexes:
            cursor.execute("ALTER TABLE quiz_attempts ADD UNIQUE KEY uq_quiz_request_token (request_token)")
        connection.commit()
    finally:
        cursor.close()
        connection.close()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    migrate()
    print("Schema web đã sẵn sàng; dữ liệu hiện có được giữ nguyên.")
