"""Add curriculum, assignments and durable sessions after the school foundation."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from database.migrate_school import migrate as migrate_school
from database.migrate_web import migrate as migrate_web
from shared.db import connect


def _upgrade_column(cursor, table, column, wanted, definition):
    """Widen a column created by an earlier version; skipped once it already matches."""
    cursor.execute("SELECT COLUMN_TYPE FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name=%s AND column_name=%s", (table, column))
    current = cursor.fetchone()[0]
    if (current.decode() if isinstance(current, bytes) else current).lower() != wanted.lower():
        cursor.execute(f"ALTER TABLE {table} MODIFY {column} {definition}")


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
            _upgrade_column(cursor, "school_questions", "options_json", "longtext", "LONGTEXT NOT NULL")
            _upgrade_column(cursor, "school_assignments", "difficulty", "enum('EASY','MEDIUM','HARD','MIXED')", "ENUM('EASY','MEDIUM','HARD','MIXED') NOT NULL")
            connection.commit()
        finally:
            cursor.close()
    finally:
        connection.close()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    migrate()
    print("Đã sẵn sàng chương trình, ngân hàng đã duyệt, giao bài và lưu tiến độ.")
