"""Framework-independent deadline, scoring and idempotent demo storage."""
from copy import deepcopy
from contextlib import closing
import json
import math
from pathlib import Path
import sqlite3
import time
from uuid import uuid4

RESULTS_DB = Path(__file__).resolve().parents[1] / ".runtime" / "demo_exam_results.sqlite3"


def create_attempt(questions, duration_seconds, now=None, context=None):
    if not questions or duration_seconds <= 0:
        raise ValueError("An exam needs questions and a positive duration.")
    for q in questions:
        if len(q["options"]) != 4 or q["correct"] not in range(4):
            raise ValueError("Each question needs four options and one correct index.")
    now = time.time() if now is None else now
    return {**(context or {}), "id": uuid4().hex, "questions": deepcopy(questions), "answers": [None] * len(questions),
            "started_at": now, "deadline": now + duration_seconds, "status": "active"}


def remaining_seconds(attempt, now=None):
    return max(0, math.ceil(attempt["deadline"] - (time.time() if now is None else now)))


def freeze_attempt(attempt, reason, now=None):
    """Freeze once so save retries cannot rescore a submission."""
    if attempt["status"] != "active":
        return attempt["result"]
    now = time.time() if now is None else now
    if now >= attempt["deadline"]:
        reason = "timeout"
    details = [{**deepcopy(q), "choice": a, "is_correct": a == q["correct"]}
               for q, a in zip(attempt["questions"], attempt["answers"])]
    correct = sum(d["is_correct"] for d in details)
    total = len(details)
    context = {key: attempt[key] for key in ("student_id", "subject_id", "subject_name", "difficulty") if key in attempt}
    result = {**context, "id": attempt["id"], "total": total, "correct": correct, "score": round(correct / total * 10, 2),
              "unanswered": sum(a is None for a in attempt["answers"]), "demo": "student_id" not in context, "details": details,
              "elapsed_seconds": max(0, int(min(now, attempt["deadline"]) - attempt["started_at"])),
              "started_at": attempt["started_at"], "completed_at": min(now, attempt["deadline"]), "reason": reason}
    attempt.update(status="pending", result=result)
    return result


def save_result(result, db_path=None):
    """One immutable, committed result per id; local sample data only."""
    path = Path(db_path) if db_path is not None else RESULTS_DB
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=5)) as connection, connection:
        connection.execute("CREATE TABLE IF NOT EXISTS demo_results (attempt_id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
        connection.execute("INSERT OR IGNORE INTO demo_results VALUES (?, ?)",
                           (result["id"], json.dumps(result, ensure_ascii=False)))
        saved = connection.execute("SELECT payload FROM demo_results WHERE attempt_id = ?", (result["id"],)).fetchone()
    return json.loads(saved[0])
