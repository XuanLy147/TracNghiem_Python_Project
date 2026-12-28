"""Short browser sessions so reloading the student web does not sign anyone out.

Only a hash is stored: reading the table does not let anybody sign in as a student.
"""
from hashlib import sha256
import re
import secrets
import time

from shared.school import transaction

LIFETIME_SECONDS = 4 * 3600


def _digest(token):
    return sha256(token.encode("ascii")).hexdigest()


def create(student_id):
    token, now = secrets.token_urlsafe(32), time.time()
    with transaction() as cursor:
        cursor.execute("DELETE FROM student_sessions WHERE expires_at<=%s", (now,))
        cursor.execute("INSERT INTO student_sessions(token_hash,student_id,expires_at) VALUES(%s,%s,%s)", (_digest(token), student_id, now + LIFETIME_SECONDS))
    return token


def restore(token):
    if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
        return None
    with transaction() as cursor:
        cursor.execute("SELECT s.student_id,s.username,s.full_name FROM student_sessions b JOIN students s ON s.student_id=b.student_id WHERE b.token_hash=%s AND b.expires_at>%s", (_digest(token), time.time()))
        return cursor.fetchone()


def revoke(token):
    with transaction() as cursor:
        cursor.execute("DELETE FROM student_sessions WHERE token_hash=%s", (_digest(token),))


def revoke_all(cursor, student_id):
    cursor.execute("DELETE FROM student_sessions WHERE student_id=%s", (student_id,))
