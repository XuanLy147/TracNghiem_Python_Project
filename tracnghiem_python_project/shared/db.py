"""MySQL connections shared by the web and desktop applications."""
import logging
import os
import sys
import mysql.connector
from mysql.connector import Error

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "127.0.0.1"),
    "port": int(os.getenv("DB_PORT", "3306")),
    "database": os.getenv("DB_NAME", "tracnghiem_python"),
    "user": os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASSWORD", ""),
    "connection_timeout": 5,
    "charset": "utf8mb4",
    # XAMPP is lax by default and silently cuts values that do not fit their column.
    "sql_mode": "STRICT_TRANS_TABLES,NO_ENGINE_SUBSTITUTION",
}
logger = logging.getLogger(__name__)


def connect():
    """Strict API for web callers: a database failure must not look like no data."""
    return mysql.connector.connect(**DB_CONFIG)


def get_connection():
    """Keep the desktop application's existing None-on-failure contract."""
    try:
        return connect()
    except Error:
        logger.error("Không thể kết nối MySQL.")
        return None


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    connection = get_connection()
    print("Kết nối thành công." if connection else "Không thể kết nối MySQL. Kiểm tra cấu hình DB_*.")
    if connection:
        connection.close()
