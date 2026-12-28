"""Owned attempt index and dedicated, read-only saved-answer review."""
from contextlib import contextmanager
from datetime import datetime
from html import escape
from pathlib import Path
import re

import streamlit as st
from home_ui import home_navigation, score_text
from paging import page_controls, paged
from repository import DIFFICULTIES, Error, attempt_result, history


@contextmanager
def history_layout(student):
    folder = Path(__file__).parent
    st.html(folder / "home.css")
    st.html(folder / "history.css")
    with st.container(key="history_shell"):
        with st.container(key="home_shell"):
            rail, main = st.columns([272, 1264], gap=None)
            with rail:
                home_navigation(student, active="history")
            with main:
                with st.container(key="home_main"):
                    yield


def parse_attempt_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[1-9][0-9]{0,9}", value):
        return None
    number = int(value)
    return number if number <= 2_147_483_647 else None


def answer_state(item):
    return "unanswered" if item["choice"] is None else "correct" if item["choice"] == item["correct"] else "wrong"


def filter_history(rows, subject, difficulty):
    return [row for row in rows if (subject is None or row["subject_name"] == subject)
            and (difficulty is None or row["difficulty_level"] == difficulty)]


def answer_markup(item):
    """Render saved option order, never the current editable question bank."""
    rows = []
    for index, option in enumerate(item["options"]):
        correct, chosen = index == item["correct"], index == item["choice"]
        kind = "correct" if correct else "wrong" if chosen else "neutral"
        label = "Bạn chọn · Đáp án đúng" if chosen and correct else "Đáp án đúng" if correct else "Bạn chọn · Sai" if chosen else ""
        mark = '<span class="review-answer-status"><i class="review-mark ' + kind + '" aria-hidden="true"></i>' + label + '</span>' if label else ''
        rows.append('<li class="review-answer ' + kind + '"><span class="review-letter">' + chr(65 + index) +
                    '.</span><span class="review-option">' + escape(str(option)) + '</span>' + mark + '</li>')
    unanswered = '<p class="review-unanswered">Bạn chưa trả lời câu này.</p>' if item["choice"] is None else ''
    return ('<div class="review-question"><p>' + escape(str(item["text"])) + '</p></div>' + unanswered +
            '<ul class="review-answers" aria-label="Các lựa chọn và kết quả">' + ''.join(rows) + '</ul>')


def summary_markup(row, counts=None):
    completed = row["completed_at"]
    date = completed.strftime("%d/%m/%Y") if completed else "Chưa có"
    if counts is None:
        states = '<span>' + str(row["correct_answers"]) + ' / ' + str(row["total_questions"]) + ' câu đúng</span>'
    else:
        states = ''.join('<span class="review-count ' + kind + '"><i class="review-mark ' + kind +
                         '" aria-hidden="true"></i>' + str(counts[kind]) + ' ' + label + '</span>'
                         for kind, label in (("correct", "đúng"), ("wrong", "sai"), ("unanswered", "chưa trả lời")))
    return ('<section class="review-summary" aria-label="Kết quả bài làm"><div class="review-summary-copy">'
            '<h2>Bài #' + str(row["attempt_id"]) + ' · ' + escape(row["subject_name"]) + '</h2>'
            '<p><span>' + escape(DIFFICULTIES.get(row["difficulty_level"], row["difficulty_level"])) + ' · ' +
            str(row["total_questions"]) + ' câu</span><span class="review-meta-separator" aria-hidden="true"></span><span>' + date + '</span></p>'
            '<div class="review-counts">' + states + '</div></div><div class="review-summary-score">'
            '<span>Điểm số</span><strong>' + score_text(row["score"]) + '</strong></div></section>')


def render_history(student):
    with history_layout(student):
        st.html('<header class="history-index-heading"><h1>Lịch sử làm bài</h1>'
                '<p>Xem lại kết quả và đối chiếu đáp án.</p></header>')
        try:
            rows = history(student["student_id"])
        except Error:
            st.error("Chưa tải được lịch sử. Vui lòng thử lại.")
            if st.button("Thử lại", key="history_retry"):
                st.rerun()
            return
        if not rows:
            st.info("Bạn chưa hoàn thành bài tự luyện nào. Bắt đầu một bài để theo dõi kết quả tại đây.")
            st.page_link("pages/Lam_Bai_Thi.py", label="Làm bài thi", icon=":material/quiz:")
            return
        subject_options = [None, *sorted({row["subject_name"] for row in rows})]
        level_options = [None, *[level for level in DIFFICULTIES if any(row["difficulty_level"] == level for row in rows)]]
        saved = st.session_state.get("history_filter_values", (None, None))
        with st.container(key="history_filters"):
            subject_col, level_col = st.columns(2)
            with subject_col:
                subject = st.selectbox("Môn học", subject_options, index=subject_options.index(saved[0]) if saved[0] in subject_options else 0,
                                       format_func=lambda value: value or "Tất cả môn học", key="history_subject")
            with level_col:
                difficulty = st.selectbox("Mức độ", level_options, index=level_options.index(saved[1]) if saved[1] in level_options else 0,
                                          format_func=lambda value: DIFFICULTIES.get(value, "Tất cả mức độ"), key="history_difficulty")
        st.session_state.history_filter_values = (subject, difficulty)
        filtered = filter_history(rows, subject, difficulty)
        st.caption(f"{len(filtered)} / {len(rows)} bài đã hoàn thành")
        if not filtered:
            st.info("Không có bài làm khớp bộ lọc. Thử chọn môn học hoặc mức độ khác.")
            return
        with st.container(key="history_list"):
            for row in paged(filtered, "history_page", (subject, difficulty)):
                with st.container(key=f"history_record_{row['attempt_id']}"):
                    identity, result, link = st.columns([3.5, 1.5, 1], vertical_alignment="center")
                    date = row["completed_at"].strftime("%d/%m/%Y")
                    with identity:
                        st.html('<div class="history-record-copy"><h2>Bài #' + str(row["attempt_id"]) + ' · ' + escape(row["subject_name"]) + '</h2>'
                                '<p>' + escape(DIFFICULTIES.get(row["difficulty_level"], row["difficulty_level"])) + ' · ' + str(row["total_questions"]) + ' câu · ' + date + '</p></div>')
                    with result:
                        st.html('<div class="history-record-score"><strong>' + score_text(row["score"]) + '</strong>'
                                '<span>' + str(row["correct_answers"]) + ' / ' + str(row["total_questions"]) + ' câu đúng</span></div>')
                    with link:
                        st.page_link("pages/Chi_Tiet_Bai_Lam.py", label=f"Xem bài #{row['attempt_id']}", icon=":material/arrow_forward:",
                                     icon_position="right", query_params={"bai": str(row["attempt_id"])})
        page_controls(len(filtered), "history_page")


def render_detail(student):
    with history_layout(student):
        with st.container(key="review_page_header"):
            st.page_link("pages/Lich_Su_Lam_Bai.py", label="Lịch sử làm bài", icon=":material/arrow_back:")
            st.html('<h1 class="history-detail-heading">Chi tiết bài làm</h1>')
        attempt_id = parse_attempt_id(st.query_params.get("bai"))
        if attempt_id is None:
            st.info("Chọn một bài từ lịch sử để xem chi tiết.")
            return
        try:
            result = attempt_result(student["student_id"], attempt_id)
            if result is None:
                st.warning("Bài làm không tồn tại hoặc không thuộc tài khoản của bạn.")
                return
            if result.get("legacy"):
                row = next((row for row in history(student["student_id"]) if row["attempt_id"] == attempt_id), None)
                if row is not None:
                    st.html(summary_markup(row))
                st.info("Bài cũ chưa có bản lưu nội dung chi tiết. Điểm và thông tin tổng hợp vẫn được giữ lại.")
                return
            details = result["details"]
            if not details or any(len(item["options"]) != 4 or item["correct"] not in range(4) or
                                  (item["choice"] is not None and item["choice"] not in range(4)) for item in details):
                raise ValueError("Invalid saved answers")
            row = {"attempt_id": attempt_id, "subject_name": result["subject_name"], "difficulty_level": result["difficulty"],
                   "total_questions": result["total"], "correct_answers": result["correct"], "score": result["score"],
                   "completed_at": datetime.fromtimestamp(result["completed_at"])}
        except Error:
            st.error("Chưa tải được chi tiết bài làm. Vui lòng thử lại.")
            if st.button("Thử lại", key="review_retry"):
                st.rerun()
            return
        except (KeyError, ValueError, TypeError, OverflowError, OSError):
            st.warning("Bản lưu bài làm chưa đọc được đầy đủ. Bạn vẫn có thể xem điểm tổng ở lịch sử.")
            return
        counts = {kind: sum(answer_state(item) == kind for item in details) for kind in ("correct", "wrong", "unanswered")}
        st.html(summary_markup(row, counts))
        with st.container(key="review_toolbar"):
            heading, filtering = st.columns([3, 1], vertical_alignment="center")
            with heading:
                st.html('<h2 class="review-heading">Đối chiếu đáp án</h2>')
            with filtering:
                selected_filter = st.selectbox("Lọc câu hỏi", ["all", "wrong", "correct", "unanswered"],
                    format_func=lambda key: {"all": "Tất cả câu hỏi", "wrong": "Câu sai", "correct": "Câu đúng", "unanswered": "Chưa trả lời"}[key],
                    label_visibility="collapsed", key=f"review_filter_{attempt_id}")
        visible = [(index, item) for index, item in enumerate(details) if selected_filter == "all" or answer_state(item) == selected_filter]
        if not visible:
            st.info("Không có câu hỏi thuộc nhóm này.")
        for position, (index, item) in enumerate(visible):
            kind = answer_state(item)
            label = {"correct": ":blue[Đúng]", "wrong": ":orange[Sai]", "unanswered": "Chưa trả lời"}[kind]
            with st.expander(f"Câu {index + 1} · {label}", expanded=position == 0, key=f"review_{kind}_{attempt_id}_{index}"):
                if item.get("code"):
                    st.code(item["code"])
                st.html(answer_markup(item))
