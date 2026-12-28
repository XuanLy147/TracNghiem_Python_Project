"""Student assignments, persistent exam UI and released-answer study tools."""
from html import escape
import math
import os
from pathlib import Path
import re
import time

import streamlit as st
import ai_tutor
from history_ui import answer_markup, parse_attempt_id
from home_ui import score_text
import learning_repository as learning
from paging import page_controls, paged
from plain_text import literal_label, plain_html
import repository
from school_ui import heading, school_layout, stamp, recovery_navigation
from shared import school


def _ready():
    if learning.schema_ready():
        return True
    st.info("Chức năng học tập theo lớp chưa được kích hoạt. Liên hệ quản trị nhà trường.")
    recovery_navigation()
    return False


def ai_controls(student_id, run, index, prefix, mode="explain"):
    if not run["ai_enabled"]:
        return
    if not ai_tutor.configured():
        st.caption("AI chưa được kích hoạt. Bạn vẫn có thể xem lời giải giáo viên sau khi nộp bài và được công bố.")
        return
    with st.expander("Gợi ý khi luyện tập" if mode == "hint" else "Hỏi AI về câu này"):
        st.caption("AI dựa trên lời giải được duyệt và có thể trả lời sai. Nội dung câu hỏi và câu hỏi thêm của bạn được gửi đến OpenAI.")
        followup = st.text_input("Bạn muốn hỏi thêm điều gì?", max_chars=500, key=f"{prefix}_followup_{index}", placeholder="Ví dụ: Giải thích kỹ hơn bước thứ hai")
        if st.button("Xin gợi ý" if mode == "hint" else "Giải thích giúp mình", key=f"{prefix}_ask_{index}", type="primary"):
            try:
                with st.spinner("Đang chuẩn bị lời giải…"):
                    st.session_state[f"{prefix}_ai_{index}"] = ai_tutor.explain(student_id, run["id"], index, followup, mode)
            except (ValueError, school.AccessDenied) as exc:
                st.warning(str(exc))
            except repository.Error:
                st.error("Chưa lưu được lượt hỗ trợ. Vui lòng thử lại sau.")
        answer = st.session_state.get(f"{prefix}_ai_{index}")
        if answer:
            # Plain text avoids remote media, links and injected markup in model output.
            st.text(answer["answer"])
            if mode == "hint":
                return  # Feedback is accepted once the answers are released, on the result page.
            with st.form(f"{prefix}_feedback_{index}"):
                feedback = st.text_input("Phản ánh nếu lời giải chưa đúng", max_chars=1000)
                if st.form_submit_button("Gửi phản ánh"):
                    try:
                        ai_tutor.report_answer(student_id, answer["request_id"], feedback)
                        st.success("Đã ghi nhận phản ánh để giáo viên kiểm tra.")
                    except (ValueError, school.AccessDenied) as exc:
                        st.warning(str(exc))
                    except repository.Error:
                        st.error("Chưa gửi được phản ánh. Vui lòng thử lại sau.")


def result_answers(result, prefix, student=None, run=None):
    st.html(Path(__file__).with_name("history.css"))
    st.html('<section class="school-result-summary"><h2>' + escape(result.get("assignment_title", result["subject_name"])) +
        '</h2><p class="school-score">' + score_text(result["score"]) + '</p><p>' + str(result["correct"]) +
        ' câu đúng · ' + str(result["total"] - result["correct"] - result["unanswered"]) + ' câu sai · ' + str(result["unanswered"]) + ' câu bỏ trống</p></section>')
    st.subheader("Đối chiếu đáp án")
    states = {"all": "Tất cả câu hỏi", "wrong": "Câu sai và bỏ trống", "correct": "Câu đúng"}
    selected = st.selectbox("Lọc câu hỏi", list(states), format_func=states.get, key=prefix + "_filter")
    marks = {(m["run_id"], m["index"]): m for m in learning.study_items(student["student_id"])} if student else {}
    visible = [(i, item) for i, item in enumerate(result["details"]) if selected == "all" or (selected == "correct") == (item["choice"] == item["correct"])]
    if not visible:
        st.info("Không có câu hỏi trong nhóm này.")
    for position, (index, item) in enumerate(visible):
        status = "Chưa trả lời" if item["choice"] is None else "Đúng" if item["choice"] == item["correct"] else "Sai"
        with st.expander(f"Câu {index + 1} · {status}", expanded=position == 0, key=f"{prefix}_question_{index}"):
            st.html(answer_markup(item))
            if item.get("explanation"):
                st.write("**Lời giải giáo viên**")
                order = item.get("original_labels_in_display_order")
                if order and order != list("ABCD") and re.search(r"\b[A-D]\b", item["explanation"]):
                    st.caption("Nếu lời giải nhắc ký hiệu đề gốc: " + "; ".join(f"{old} ở đề gốc là {chr(65 + i)} ở lượt này" for i, old in enumerate(order)) + ".")
                st.html(plain_html(item["explanation"]))
                if item.get("source_reference"):
                    st.caption("Nguồn: " + literal_label(item["source_reference"]))
            if student and run:
                mark = marks.get((run["id"], index), {})
                a, b, c = st.columns(3)
                for column, flag, enabled, label in ((a, "bookmarked", not mark.get("bookmarked", False), "Bỏ lưu" if mark.get("bookmarked") else "Lưu để ôn"),
                        (b, "needs_help", not mark.get("needs_help", False), "Bỏ yêu cầu" if mark.get("needs_help") else "Em chưa hiểu"),
                        (c, "understood", not mark.get("understood", False), "Cần ôn lại" if mark.get("understood") else "Đã hiểu")):
                    if column.button(label, key=f"{prefix}_{flag}_{index}", width="stretch"):
                        learning.set_study_mark(student["student_id"], run["id"], index, flag, enabled)
                        st.rerun()
                ai_controls(student["student_id"], run, index, prefix)


def _answer_changed(student_id, run_id, index, key):
    value = st.session_state[key]
    if isinstance(value, str) and value in ("0", "1", "2", "3"):
        value = int(value)
    try:
        learning.save_answer(student_id, run_id, index, value)
        st.session_state.pop("durable_pending_answer", None)
    except repository.Error:
        st.session_state.durable_pending_answer = {"run_id": run_id, "index": index, "answer": value}
    except (ValueError, school.AccessDenied) as exc:
        st.session_state.durable_error = str(exc)


def _navigate(student_id, run_id, current):
    try:
        learning.set_current(student_id, run_id, current)
    except repository.Error:
        st.session_state.durable_error = "Chưa lưu được vị trí câu hỏi. Vui lòng thử lại."
    except (ValueError, school.AccessDenied) as exc:
        st.session_state.durable_error = str(exc)


@st.fragment(run_every=1)
def _countdown(student_id, run):
    remaining = max(0, math.ceil(run["deadline"] - time.time()))
    if remaining == 0:
        try:
            learning.get_run(student_id, run["id"])
            st.rerun(scope="app")
        except repository.Error:
            st.error("Đã hết giờ. Đang chờ kết nối để cập nhật trạng thái nộp bài.")
    minutes, seconds = divmod(remaining, 60)
    warning = " timer-warning" if remaining <= 300 else ""
    st.html(f'<div class="timer{warning}" role="timer" aria-label="Còn {minutes} phút {seconds} giây"><span class="clock-icon" aria-hidden="true"></span><div><span>Thời gian còn lại</span><strong>{minutes:02}:{seconds:02}</strong></div></div>')


@st.dialog("Nộp bài thi?", dismissible=False)
def _confirm_submit(student_id, run):
    empty = sum(answer is None for answer in run["answers"])
    st.write(f"Bạn đã trả lời {len(run['questions']) - empty}/{len(run['questions'])} câu.")
    if empty:
        st.warning(f"Còn {empty} câu chưa trả lời. Các câu này không được tính điểm.")
    left, right = st.columns(2)
    if left.button("Tiếp tục làm", width="stretch"):
        st.rerun()
    if right.button("Nộp bài", type="primary", key="durable_confirm_submit", width="stretch"):
        try:
            learning.submit_run(student_id, run["id"])
            st.rerun()
        except repository.Error:
            st.error("Chưa lưu được bài. Đáp án đã lưu vẫn được giữ; vui lòng thử lại.")


def render_run(student, run_id):
    run = learning.get_run(student["student_id"], run_id)
    if run["status"] == "submitted":
        st.success("Bài đã nộp và được lưu.")
        if run["result"] is None and run["score"] is not None:
            st.info(f"Bạn được {score_text(run['score'])}. Đáp án và lời giải mở khi bạn dùng hết lượt hoặc sau {stamp(run['release_at'])} (giờ Việt Nam).")
        elif run["result"] is None:
            st.info("Điểm và lời giải sẽ được công bố sau " + stamp(run["release_at"]) + " (giờ Việt Nam).")
        else:
            result_answers(run["result"], prefix="review_" + run["id"], student=student, run=run)
        return run
    if "durable_error" in st.session_state:
        st.error(st.session_state.pop("durable_error"))
    pending = st.session_state.get("durable_pending_answer")
    pending = pending if pending and pending["run_id"] == run["id"] else None
    if pending:
        st.error("Đáp án vừa chọn chưa được lưu. Thử lưu lại trước khi chuyển câu hoặc nộp bài.")
        if st.button("Thử lưu đáp án", type="primary"):
            learning.save_answer(student["student_id"], run["id"], pending["index"], pending["answer"])
            st.session_state.pop("durable_pending_answer", None)
            st.rerun()
    answered = sum(a is not None for a in run["answers"])
    total, current = len(run["questions"]), run["current"]
    with st.container(key="exam_header"):
        title, progress, timer = st.columns([2.1, 1.15, 1], vertical_alignment="center")
        title.html('<div class="exam-heading"><h1>' + escape(run["title"]) + '</h1><p><strong>' + escape(run["subject_name"]) + '</strong><span>' + escape(repository.DIFFICULTIES.get(run["difficulty"], "Tổng hợp")) + ' · ' + str(total) + ' câu</span></p></div>')
        progress.html(f'<div class="exam-progress"><span>Đã trả lời <b>{answered}/{total}</b></span><progress aria-label="Tiến độ trả lời" value="{answered}" max="{total}"></progress></div>')
        with timer:
            _countdown(student["student_id"], run)
    def matrix(prefix):
        with st.container(key=f"matrix_{prefix}"):
            st.markdown("### Danh sách câu hỏi")
            st.html('<div class="legend"><span><i class="legend-answered" aria-hidden="true"></i>Đã trả lời</span><span><i aria-hidden="true"></i>Đang xem</span><span><i class="legend-empty" aria-hidden="true"></i>Chưa trả lời</span></div>')
            for start in range(0, total, 5):
                for index, column in zip(range(start, min(start + 5, total)), st.columns(5, gap="small")):
                    done = run["answers"][index] is not None
                    column.button(str(index + 1), key=f"{prefix}_{run_id}_{index}", width="stretch", disabled=bool(pending),
                        type="primary" if done else "secondary",
                        help=f"Câu {index + 1}: " + ("đã trả lời" if done else "chưa trả lời") + (", đang xem" if index == current else ""),
                        on_click=_navigate, args=(student["student_id"], run_id, index))
        st.html(f'<style>.st-key-{prefix}_{run_id}_{current} button {{outline:2px solid #2563eb;outline-offset:2px;}}</style>')
    with st.container(key="mobile_matrix"):
        with st.expander("Danh sách câu hỏi"):
            matrix("durable_mobile")
    with st.container(key="exam_layout"):
        question_column, aside = st.columns([2.5, 1], gap="medium")
        with question_column:
            with st.container(border=True, key="question_panel"):
                q = run["questions"][current]
                st.html(f'<div class="question-number">Câu {current + 1}<span> / {total}</span></div>')
                st.html(plain_html(q["text"], "h2"))
                if q.get("code"):
                    st.code(q["code"])
                key = f"durable_answer_{run_id}_{current}"
                value = pending["answer"] if pending and pending["index"] == current else run["answers"][current]
                st.session_state[key] = value
                st.radio("Chọn một đáp án", range(4), index=None, format_func=lambda i: chr(65 + i) + " " + literal_label(q["options"][i]),
                         key=key, on_change=_answer_changed, args=(student["student_id"], run_id, current, key), label_visibility="collapsed", width="stretch")
                with st.container(key="question_navigation"):
                    previous, following = st.columns(2)
                    previous.button("Câu trước", icon=":material/arrow_back:", disabled=current == 0 or bool(pending), on_click=_navigate, args=(student["student_id"], run_id, current - 1))
                    following.button("Câu tiếp", icon=":material/arrow_forward:", icon_position="right", type="primary", disabled=current == total - 1 or bool(pending), on_click=_navigate, args=(student["student_id"], run_id, current + 1))
            if run["practice_mode"]:
                ai_controls(student["student_id"], run, current, "practice_" + run_id, mode="hint")
        with aside:
            with st.container(border=True, key="desktop_matrix"):
                matrix("durable_desktop")
                if st.button("Nộp bài", key="durable_submit_desktop", type="primary", width="stretch", disabled=bool(pending)):
                    _confirm_submit(student["student_id"], run)
    with st.container(key="mobile_submit"):
        if st.button("Nộp bài", key="durable_submit_mobile", type="primary", width="stretch", disabled=bool(pending)):
            _confirm_submit(student["student_id"], run)
    st.caption("Đáp án được lưu sau mỗi lần chọn. Bạn có thể quay lại bài đang làm; thời gian vẫn tiếp tục tính.")
    return run


def render_practice(student):
    # Only the address reopens a finished run; the menu link carries none and offers a new exam.
    run_id = st.query_params.get("run")
    try:
        if run_id is None:
            resumed = learning.resume_practice(student["student_id"])
            run_id = resumed["id"] if resumed else None
        if run_id:
            if st.query_params.get("run") != run_id:
                st.query_params["run"] = run_id
            if learning.get_run(student["student_id"], run_id)["status"] == "active":
                render_run(student, run_id)
                return
            with school_layout(student=student, active="exam"):
                heading("Kết quả tự luyện", "Đối chiếu đáp án rồi luyện tiếp phần còn chưa chắc.")
                run = render_run(student, run_id)
                if run["assignment_id"] is not None:
                    st.warning("Đây là bài được giao theo lớp.")
                if st.button("Làm bài mới", type="primary"):
                    st.query_params.pop("run", None)
                    st.rerun()
            return
        with school_layout(student=student, active="exam"):
            heading("Làm bài thi tự luyện", "Chọn môn học và mức độ phù hợp để bắt đầu bài thi.")
            with st.container(border=True, key="setup"):
                st.subheader("Sẵn sàng bắt đầu?")
                st.write("Chọn một đề tự luyện. Mỗi câu có một đáp án; kết quả và đáp án đúng hiển thị sau khi nộp.")
                subjects = {r["subject_id"]: r["subject_name"] for r in repository.subjects()}
                if not subjects:
                    st.info("Chưa có môn học để làm bài.")
                    return
                subject = st.selectbox("Môn học", list(subjects), format_func=subjects.get)
                difficulty = st.selectbox("Mức độ", list(repository.DIFFICULTIES), format_func=repository.DIFFICULTIES.get)
                available = learning.practice_question_count(subject, difficulty)
                if not available:
                    st.info("Môn và mức độ này hiện chưa có câu để luyện. Hãy chọn mức độ hoặc môn khác.")
                    return
                count = st.number_input("Số câu hỏi", 1, min(100, available), min(10, available))
                minutes = int(os.getenv("EXAM_DURATION_MINUTES", "45"))
                st.write(f"Thời gian làm bài: **{minutes} phút**")
                st.caption("Đáp án được lưu để tiếp tục khi tải lại trang. Đồng hồ bắt đầu ngay khi bạn bắt đầu bài.")
                if st.button("Bắt đầu bài thi", type="primary"):
                    run = learning.start_practice(student["student_id"], subject, difficulty, count, minutes * 60)
                    st.query_params["run"] = run["id"]
                    st.rerun()
    except (ValueError, school.AccessDenied) as exc:
        st.error(str(exc))
        recovery_navigation()
    except repository.Error:
        st.error("Chưa đọc hoặc lưu được bài làm. Đáp án đã lưu được giữ nguyên; vui lòng thử lại.")
        if st.button("Thử lại", key="practice_retry"):
            st.rerun()
        recovery_navigation()


STATES = {"active": "Đang làm", "todo": "Chưa làm", "upcoming": "Sắp mở", "done": "Đã nộp", "missed": "Đã quá hạn"}


def _assignment_changed():
    st.session_state.selected_assignment_id = st.session_state.student_assignment
    st.session_state.assignment_overview = True
    st.query_params["bai"] = str(st.session_state.student_assignment)


def _show_attempts(student, row):
    """Official score first, then any submitted attempt the student chooses."""
    seen = learning.assignment_attempts(student["student_id"], row["assignment_id"])
    submitted = {a["run_id"]: a for a in seen["attempts"] if a["status"] == "submitted"}
    if not submitted:
        return
    if row["max_attempts"] > 1 and seen["official_score"] is not None:
        rule = "lấy điểm cao nhất" if seen["score_policy"] == "best" else "lấy điểm lượt nộp cuối"
        st.markdown(f"**Điểm chính thức: {score_text(seen['official_score'])}** · {rule}")
    chosen = seen["official_run_id"] or list(submitted)[-1]
    if len(submitted) > 1:
        def label(run_id):
            attempt = submitted[run_id]
            return f"Lượt {attempt['number']} · " + (score_text(attempt["score"]) if attempt["score"] is not None else "Chưa công bố điểm") + (" · điểm chính thức" if run_id == seen["official_run_id"] else "")
        # The count in the key returns the choice to the official attempt after each new submission.
        chosen = st.selectbox("Xem lượt", list(submitted), index=list(submitted).index(chosen), format_func=label, key=f"attempt_{row['assignment_id']}_{len(submitted)}")
    render_run(student, chosen)


def render_assignments(student):
    try:
        if not _ready():
            return
        rows = learning.student_assignments(student["student_id"])
        ids = [r["assignment_id"] for r in rows]
        raw_id = st.query_params.get("bai")
        requested = parse_attempt_id(raw_id) if raw_id is not None else st.session_state.get("selected_assignment_id")
        if raw_id is not None and (requested is None or requested not in ids):
            raise school.AccessDenied("Bài không tồn tại hoặc không được giao cho lớp của bạn.")
        selected_id = requested if requested in ids else ids[0] if ids else None
        current = next((r for r in rows if r["assignment_id"] == selected_id), None)
        run = learning.get_run(student["student_id"], current["last_run_id"]) if current and current["last_run_id"] else None
        if run and run["status"] == "active" and not st.session_state.get("assignment_overview", False):
            if st.button("Về danh sách bài", icon=":material/arrow_back:"):
                st.session_state.assignment_overview = True
                st.rerun()
            render_run(student, run["id"])
            return
        with school_layout(student=student, active="assignments"):
            heading("Bài được giao", "Theo dõi bài của lớp, tiếp tục bài đang làm và xem kết quả đã công bố.")
            if not rows:
                st.info("Bạn chưa có bài được giao. Bài sẽ xuất hiện khi giáo viên giao cho lớp của bạn.")
                return
            labels = {r["assignment_id"]: f"{STATES[r['state']]} · {r['title']} · {r['subject_name']} · Đóng {stamp(r['closes_at'])}" for r in rows}
            selected = st.selectbox("Chọn bài của lớp", list(labels), index=ids.index(selected_id), format_func=labels.get, key="student_assignment", on_change=_assignment_changed)
            st.session_state.selected_assignment_id = selected
            row = next(r for r in rows if r["assignment_id"] == selected)
            st.caption(f"Khối {row['grade']} · {row['duration_seconds'] // 60} phút · Đã nộp {row['completed_count']}/{row['max_attempts']} lượt · Giờ Việt Nam (UTC+7)")
            run_id = row["last_run_id"]
            if run_id:
                state = learning.get_run(student["student_id"], run_id)
                if state["status"] == "active":
                    st.info("Bạn có bài đang làm. Thời gian vẫn tiếp tục tính.")
                    if st.button("Tiếp tục bài đang làm", type="primary"):
                        st.session_state.assignment_overview = False
                        st.query_params["bai"] = str(selected)
                        st.rerun()
            if row["completed_count"]:
                _show_attempts(student, row)
            now = time.time()
            if row["completed_count"] < row["max_attempts"] and row["opens_at"] <= now < row["closes_at"]:
                if run_id is None or learning.get_run(student["student_id"], run_id)["status"] == "submitted":
                    if st.button("Bắt đầu bài" if run_id is None else "Làm lượt mới", type="primary"):
                        learning.start_assignment(student["student_id"], selected)
                        st.session_state.assignment_overview = False
                        st.query_params["bai"] = str(selected)
                        st.rerun()
            elif now < row["opens_at"]:
                st.info("Bài sẽ mở lúc " + stamp(row["opens_at"]) + ".")
            elif run_id is None:
                st.info("Đã hết hạn làm bài.")
    except (ValueError, school.AccessDenied) as exc:
        st.error(str(exc))
        recovery_navigation()
    except repository.Error:
        st.error("Chưa tải hoặc lưu được bài được giao. Vui lòng thử lại.")
        if st.button("Thử lại", key="assignments_retry"):
            st.rerun()
        recovery_navigation()


def render_study(student):
    st.html(Path(__file__).with_name("history.css"))
    try:
        run_id = st.query_params.get("run")
        if run_id and learning.get_run(student["student_id"], run_id)["status"] == "active":
            if st.button("Về sổ ôn tập", icon=":material/arrow_back:"):
                st.query_params.pop("run", None)
                st.rerun()
            render_run(student, run_id)
            return
    except (ValueError, school.AccessDenied) as exc:
        st.error(str(exc))
        recovery_navigation(clear_run=True)
        return
    except repository.Error:
        st.error("Chưa tải được bài luyện. Vui lòng thử lại.")
        recovery_navigation(clear_run=True)
        return
    with school_layout(student=student, active="study"):
        try:
            if not _ready():
                return
            run_id = st.query_params.get("run")
            if run_id:
                if st.button("Về sổ ôn tập", icon=":material/arrow_back:"):
                    st.query_params.pop("run", None)
                    st.rerun()
                render_run(student, run_id)
                return
            heading("Ôn tập của bạn", "Xem lại câu sai, lưu điều cần nhớ và luyện thêm theo chủ đề.")
            st.page_link("pages/On_Tap_Flashcard.py", label="Ôn bằng flashcard", icon=":material/style:")
            mode = st.radio("Nội dung ôn tập", ["Cần ôn", "Đã lưu", "Chưa hiểu", "Tiến bộ"], horizontal=True)
            if mode == "Tiến bộ":
                progress = learning.topic_progress(student["student_id"])
                if not progress:
                    st.info("Hoàn thành bài được giao có chủ đề để theo dõi tiến bộ tại đây.")
                st.caption("Thống kê số lượt trả lời trong các bài đã được công bố, gồm cả các lần luyện lại.")
                for topic in progress:
                    st.subheader(literal_label(topic["topic_name"]))
                    st.caption(literal_label(f"{topic['subject_name']} · Khối {topic['grade']} · {topic['chapter_name']}"))
                    st.progress(topic["correct"] / topic["answered"], text=f"{topic['correct']}/{topic['answered']} lượt trả lời đúng")
                    if st.button("Luyện chủ đề này", key=f"practice_topic_{topic['topic_id']}", type="primary"):
                        run = learning.start_topic_practice(student["student_id"], topic["topic_id"])
                        st.query_params["run"] = run["id"]
                        st.rerun()
                return
            items = learning.study_groups(learning.study_items(student["student_id"]), {"Cần ôn": "review", "Đã lưu": "saved", "Chưa hiểu": "help"}[mode])
            if not items:
                st.info("Chưa có câu hỏi trong nhóm này. Sau khi xem kết quả, bạn có thể lưu câu hoặc đánh dấu chưa hiểu.")
                return
            st.caption(f"{len(items)} câu cần xem lại")
            for item in paged(items, "study_page", mode):
                with st.expander(literal_label(" ".join(item["question"]["text"].split())[:120]), key=f"study_{item['run_id']}_{item['index']}"):
                    st.caption(literal_label(item["title"] + " · " + item["subject_name"]) + (f" · Gặp trong {item['times']} bài" if item["times"] > 1 else ""))
                    st.html(answer_markup(item["question"]))
                    if st.button("Mở bài và lời giải", key=f"study_open_{item['run_id']}_{item['index']}"):
                        st.query_params["run"] = item["run_id"]
                        st.rerun()
            page_controls(len(items), "study_page")
        except (ValueError, school.AccessDenied) as exc:
            st.error(str(exc))
        except repository.Error:
            st.error("Chưa tải hoặc lưu được nội dung ôn tập. Vui lòng thử lại.")
            if st.button("Thử lại", key="study_retry"):
                st.rerun()
