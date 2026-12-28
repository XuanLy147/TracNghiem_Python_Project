"""MySQL connections shared by the web and desktop applications."""
import logging
import os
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


def fetch_data(query, params=None):
    connection = get_connection()
    if connection is None:
        return []
    cursor = None
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(query, params or ())
        return cursor.fetchall()
    except Error:
        logger.error("Không thể đọc dữ liệu MySQL.")
        return []
    finally:
        if cursor is not None:
            cursor.close()
        connection.close()


def execute_query(query, params=None):
    connection = get_connection()
    if connection is None:
        return False
    cursor = None
    try:
        cursor = connection.cursor()
        cursor.execute(query, params or ())
        connection.commit()
        return True
    except Error:
        connection.rollback()
        logger.error("Không thể cập nhật dữ liệu MySQL.")
        return False
    finally:
        if cursor is not None:
            cursor.close()
        connection.close()


if __name__ == "__main__":
    connection = get_connection()
    print("Kết nối thành công." if connection else "Không thể kết nối MySQL. Kiểm tra cấu hình DB_*.")
    if connection:
        connection.close()
