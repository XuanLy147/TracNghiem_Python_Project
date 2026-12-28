"""Slow down password guessing per account name, whether or not the account exists."""
import time

MAX_FAILURES = 10
WINDOW_SECONDS = 300
LOCK_SECONDS = 120


class LoginLocked(ValueError):
    pass


def _key(username):
    return username.strip().lower()[:50]


def check(cursor, role, username):
    cursor.execute("SELECT locked_until FROM login_failures WHERE role=%s AND username=%s", (role, _key(username)))
    row = cursor.fetchone()
    if row and row["locked_until"] > time.time():
        raise LoginLocked(f"Bạn đã nhập sai quá nhiều lần. Thử lại sau {LOCK_SECONDS // 60} phút.")


def record_failure(cursor, role, username):
    """The caller must return normally afterwards: raising would roll this count back."""
    key, now = (role, _key(username)), time.time()
    cursor.execute("INSERT IGNORE INTO login_failures(role,username,failures,window_start,locked_until) VALUES(%s,%s,0,%s,0)", (*key, now))
    cursor.execute("SELECT failures,window_start FROM login_failures WHERE role=%s AND username=%s FOR UPDATE", key)
    row = cursor.fetchone()
    fresh = now - row["window_start"] > WINDOW_SECONDS
    failures = 1 if fresh else row["failures"] + 1
    locked = failures >= MAX_FAILURES
    cursor.execute("UPDATE login_failures SET failures=%s,window_start=%s,locked_until=%s WHERE role=%s AND username=%s",
                   (0 if locked else failures, now if fresh or locked else row["window_start"], now + LOCK_SECONDS if locked else 0, *key))


def clear(cursor, role, username):
    cursor.execute("DELETE FROM login_failures WHERE role=%s AND username=%s", (role, _key(username)))
