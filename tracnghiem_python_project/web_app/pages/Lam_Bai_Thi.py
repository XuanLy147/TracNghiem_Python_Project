"""Authenticated timed examination screen using the shared MySQL question bank."""
from pathlib import Path
from html import escape
import os
import streamlit as st
from auth import navigation, require_student
from plain_text import literal_label, plain_html
from exam.engine import create_attempt, freeze_attempt, remaining_seconds
from repository import DIFFICULTIES, Error, load_questions, question_count, save_submission, subjects

st.set_page_config(page_title="Làm bài thi", page_icon=":material/quiz:", layout="wide", initial_sidebar_state="collapsed")
st.html(Path(__file__).resolve().parents[1] / "exam" / "exam.css")
student = require_student()
try:
    import learning_repository as learning
    durable_ready = learning.schema_ready()
except Error:
    durable_ready = False
if durable_ready and "exam_attempt" not in st.session_state:
    from learning_ui import render_practice
    render_practice(student)
    st.stop()
if "exam_attempt" in st.session_state and st.session_state.exam_attempt.get("student_id") != student["student_id"]:
    del st.session_state.exam_attempt
    st.session_state.exam_current = 0


def choose_answer(index, key):
    attempt = st.session_state.exam_attempt
    if attempt["status"] == "active" and remaining_seconds(attempt) > 0:
        value = st.session_state[key]
        # Radio events may carry a numeric string after a client-side remount.
        if isinstance(value, str) and value in ("0", "1", "2", "3"):
            value = int(value)
        if value is None or type(value) is int and value in range(4):
            attempt["answers"][index] = value


def navigate(index):
    st.session_state.exam_current = index


def finalize_submission():
    freeze_attempt(st.session_state.exam_attempt, reason="manual")


def show_matrix(attempt, prefix):
    current = st.session_state.exam_current
    with st.container(key=f"matrix_{prefix}"):
        st.markdown("### Danh sách câu hỏi")
        st.html('<div class="legend"><span><i class="legend-answered" aria-hidden="true"></i>Đã trả lời</span><span><i aria-hidden="true"></i>Đang xem</span><span><i class="legend-empty" aria-hidden="true"></i>Chưa trả lời</span></div>')
        for start in range(0, len(attempt["questions"]), 5):
            columns = st.columns(5, gap="small")
            for offset, col in enumerate(columns):
                index = start + offset
                if index >= len(attempt["questions"]):
                    continue
                answered = attempt["answers"][index] is not None
                state = "đã trả lời" if answered else "chưa trả lời"
                if current == index:
                    state += ", đang xem"
                with col:
                    st.button(f"{index + 1}{' ✓' if answered else ''}", key=f"{prefix}_jump_{index}",
                              help=f"Câu {index + 1}: {state}", type="primary" if answered else "secondary",
                              width="stretch", on_click=navigate, args=(index,))
        st.html(f'<style>.st-key-{prefix}_jump_{current} button {{outline:2px solid #2563eb;outline-offset:2px;border-bottom:4px solid #1745a6;}}</style>')


@st.fragment(run_every=1)
def countdown():
    attempt = st.session_state.exam_attempt
    remaining = remaining_seconds(attempt)
    if remaining <= 0 and attempt["status"] == "active":
        freeze_attempt(attempt, reason="timeout")
        st.rerun(scope="app")
    warning = " timer-warning" if remaining <= 300 else ""
    minutes, seconds = divmod(remaining, 60)
    st.html(f'<div class="timer{warning}" role="timer" aria-label="Còn {minutes} phút {seconds} giây"><span class="clock-icon" aria-hidden="true"></span><div><span>Thời gian còn lại</span><strong>{minutes:02}:{seconds:02}</strong></div></div>')


@st.dialog("Nộp bài thi?", dismissible=False)
def confirm_submission():
    attempt = st.session_state.exam_attempt
    empty = sum(answer is None for answer in attempt["answers"])
    st.write(f"Bạn đã trả lời **{len(attempt['questions']) - empty}/{len(attempt['questions'])}** câu.")
    if empty:
        st.warning(f"Còn {empty} câu chưa trả lời. Các câu này sẽ không được tính điểm.")
    else:
        st.write("Bạn đã trả lời tất cả câu hỏi. Nộp bài để xem kết quả.")
    left, right = st.columns(2)
    if left.button("Tiếp tục làm", width="stretch"):
        st.rerun()
    if right.button("Nộp bài", type="primary", width="stretch", key="confirm_submit", on_click=finalize_submission):
        st.rerun()


def submit_button(key):
    if st.button("Nộp bài", type="primary", width="stretch", key=key):
        if remaining_seconds(st.session_state.exam_attempt) <= 0:
            freeze_attempt(st.session_state.exam_attempt, reason="timeout")
            st.rerun()
        confirm_submission()


def show_result(result):
    navigation(student)
    st.title("Kết quả bài thi")
    if result["reason"] == "timeout":
        st.info("Đã hết thời gian. Hệ thống đã tự nộp bài với các đáp án bạn đã chọn.")
    st.success("Bài làm đã được lưu vào lịch sử của bạn.")
    with st.container(border=True, key="result"):
        st.markdown(f"## {result['score']:g} / 10")
        st.write(f"**{result['correct']} câu đúng** · {result['total'] - result['correct'] - result['unanswered']} câu sai · {result['unanswered']} câu chưa trả lời")
        duration = result["elapsed_seconds"]
        st.caption(f"Thời gian làm bài: {duration // 60:02}:{duration % 60:02} · {result['subject_name']}")
    st.subheader("Xem lại bài làm")
    for index, detail in enumerate(result["details"]):
        status = "Đúng" if detail["is_correct"] else "Chưa trả lời" if detail["choice"] is None else "Sai"
        with st.expander(f"Câu {index + 1} · {status}"):
            st.html(plain_html(detail["text"]))
            if detail.get("code"):
                st.code(detail["code"], language="python")
            choice = detail["choice"]
            st.html(plain_html("Bạn chọn: " + (detail["options"][choice] if choice is not None else "Chưa trả lời")))
            st.html(plain_html("Đáp án đúng: " + detail["options"][detail["correct"]]))
    if st.button("Làm bài mới", type="primary"):
        del st.session_state.exam_attempt
        st.session_state.exam_current = 0
        st.rerun()


def start_screen():
    navigation(student)
    st.title("Làm bài thi")
    with st.container(border=True, key="setup"):
        st.subheader("Sẵn sàng bắt đầu?")
        st.write("Mỗi câu có một đáp án. Bạn có thể chuyển câu và đổi đáp án trong thời gian làm bài. Khi hết giờ, hệ thống tự nộp bài; đúng/sai chỉ hiển thị sau khi nộp.")
        try:
            available = subjects()
            if not available:
                st.info("Chưa có môn học. Vui lòng quay lại sau khi quản trị viên bổ sung dữ liệu.")
                return
            subject_map = {row["subject_id"]: row["subject_name"] for row in available}
            subject_id = st.selectbox("Môn học", list(subject_map), format_func=subject_map.get)
            difficulty = st.selectbox("Mức độ", list(DIFFICULTIES), format_func=DIFFICULTIES.get)
            available_count = question_count(subject_id, difficulty)
            if available_count == 0:
                st.info("Môn và mức độ này chưa có câu hỏi. Vui lòng chọn mức độ hoặc môn khác.")
                return
            st.caption(f"Có {available_count} câu hỏi phù hợp trong ngân hàng.")
            count = st.number_input("Số câu hỏi", min_value=1, max_value=min(100, available_count), value=min(10, available_count))
            minutes = int(os.getenv("EXAM_DURATION_MINUTES", "45"))
            if not 1 <= minutes <= 180:
                raise ValueError("Thời lượng đề thi chưa hợp lệ. Vui lòng liên hệ quản trị viên.")
            st.write(f"Thời gian làm bài: **{minutes} phút**")
            st.caption("Đồng hồ bắt đầu khi bạn nhấn Bắt đầu bài thi. Tải lại trang có thể làm mất bài đang làm.")
            if st.button("Bắt đầu bài thi", type="primary"):
                questions = load_questions(subject_id, difficulty, int(count))
                st.session_state.exam_attempt = create_attempt(questions, minutes * 60,
                    context={"student_id": student["student_id"], "subject_id": subject_id,
                             "subject_name": subject_map[subject_id], "difficulty": difficulty})
                st.session_state.exam_current = 0
                st.rerun()
        except Error:
            st.error("Không tải được ngân hàng câu hỏi. Kiểm tra kết nối MySQL rồi thử lại.")
            if st.button("Thử lại"):
                st.rerun()
        except ValueError as exc:
            st.error(str(exc))


if "exam_attempt" not in st.session_state:
    start_screen()
    st.stop()
attempt = st.session_state.exam_attempt
attempt["answers"] = [int(a) if isinstance(a, str) and a in ("0", "1", "2", "3") else a for a in attempt["answers"]]
if attempt["status"] == "active" and remaining_seconds(attempt) <= 0:
    freeze_attempt(attempt, reason="timeout")
if attempt["status"] == "pending":
    try:
        with st.spinner("Đang lưu bài làm…"):
            result = save_submission(attempt["result"], student["student_id"])
        attempt["result"] = result
        attempt["status"] = "submitted"
    except Error:
        st.title("Chưa lưu được bài làm")
        st.error("Không thể lưu kết quả lúc này. Đáp án đã được giữ và khóa để bạn thử lưu lại.")
        if st.button("Thử lưu lại", type="primary"):
            st.rerun()
        st.stop()
    except ValueError as exc:
        st.error(str(exc))
        st.stop()
if attempt["status"] == "submitted":
    show_result(attempt["result"])
    st.stop()
answered = sum(answer is not None for answer in attempt["answers"])
total = len(attempt["questions"])
current = st.session_state.exam_current
question = attempt["questions"][current]
with st.container(key="exam_header"):
    title_col, progress_col, timer_col = st.columns([2.1, 1.15, 1], vertical_alignment="center")
    with title_col:
        st.html(f'<div class="exam-heading"><h1>Làm bài thi</h1><p><strong>{escape(attempt["subject_name"])}</strong><span>{DIFFICULTIES[attempt["difficulty"]]} · {total} câu</span></p></div>')
    with progress_col:
        st.html(f'<div class="exam-progress"><span>Đã trả lời <b>{answered}/{total}</b></span><progress aria-label="Tiến độ trả lời" value="{answered}" max="{total}"></progress></div>')
    with timer_col:
        countdown()
with st.container(key="mobile_matrix"):
    with st.expander("Danh sách câu hỏi"):
        show_matrix(attempt, "mobile")
with st.container(key="exam_layout"):
    question_col, matrix_col = st.columns([2.5, 1], gap="medium")
    with question_col:
        with st.container(border=True, key="question_panel"):
            st.html(f'<div class="question-number">Câu {current + 1}<span> / {total}</span></div>')
            st.html(plain_html(question["text"], "h2"))
            if question.get("code"):
                st.code(question["code"], language="python")
            widget_key = f"answer_v2_{attempt['id']}_{current}"
            # The answer map survives widget cleanup when another question is rendered.
            if widget_key not in st.session_state or st.session_state[widget_key] != attempt["answers"][current]:
                st.session_state[widget_key] = attempt["answers"][current]
            st.radio("Chọn một đáp án", range(4), index=None,
                     format_func=lambda i: f"{chr(65 + i)} {literal_label(question['options'][i])}",
                     key=widget_key, on_change=choose_answer, args=(current, widget_key),
                     label_visibility="collapsed", width="stretch")
            with st.container(key="question_navigation"):
                previous, next_button = st.columns(2)
                previous.button("Câu trước", icon=":material/arrow_back:", disabled=current == 0,
                                on_click=navigate, args=(current - 1,), width="content")
                next_button.button("Câu tiếp", icon=":material/arrow_forward:", icon_position="right", type="primary", disabled=current == total - 1, key="next_question",
                                   on_click=navigate, args=(current + 1,), width="content")
    with matrix_col:
        with st.container(border=True, key="desktop_matrix"):
            show_matrix(attempt, "desktop")
            submit_button("submit_desktop")
with st.container(key="mobile_submit"):
    submit_button("submit_mobile")
st.caption(f"Học viên: {student['full_name']} · Kết quả được lưu vào lịch sử sau khi nộp bài")
