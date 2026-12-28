"""Create school tables; never seed accounts, promote users or rewrite history.

MySQL DDL commits implicitly: a failed run can leave earlier tables created.
The statements are rerunnable so the operator can correct the cause and retry.
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from shared.db import connect


def migrate():
    schema = (Path(__file__).parent / "school_schema.sql").read_text(encoding="utf-8")
    statements = "\n".join(line for line in schema.splitlines() if not line.lstrip().startswith("--"))
    connection = connect()
    try:
        cursor = connection.cursor()
        try:
            for statement in statements.split(";"):
                if statement.strip():
                    cursor.execute(statement)
            connection.commit()
        finally:
            cursor.close()
    finally:
        connection.close()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    migrate()
    print("Đã sẵn sàng dữ liệu giáo viên, năm học, lớp và phân công. Tài khoản/bài làm cũ được giữ nguyên.")
