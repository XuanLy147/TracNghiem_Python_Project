"""Add curriculum, assignments and durable sessions after the school foundation."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from database.migrate_school import migrate as migrate_school
from database.migrate_web import migrate as migrate_web
from shared.db import connect


def migrate():
    migrate_web()
    migrate_school()
    schema = (Path(__file__).parent / "learning_schema.sql").read_text(encoding="utf-8")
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
    migrate()
    print("Đã sẵn sàng chương trình, ngân hàng đã duyệt, giao bài và lưu tiến độ.")
