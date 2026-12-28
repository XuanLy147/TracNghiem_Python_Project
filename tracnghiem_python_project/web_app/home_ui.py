"""Student home: approved navigation rail, real summary and recent results."""
from html import escape
from pathlib import Path

import streamlit as st
from auth import sign_out
import learning_repository as learning
from repository import DIFFICULTIES, Error, history, subjects
from school_ui import stamp


def score_text(value):
    text = f"{float(value):.2f}"
    return (text[:-1] if text.endswith("0") else text).replace(".", ",") + " / 10"


def student_work(student_id):
    """None when assignments cannot be read; the rest of the home page still works."""
    try:
        return learning.home_work(student_id) if learning.schema_ready() else None
    except (Error, learning.AccessDenied):
        return None


def _work_row(name, detail, label, page, **link):
    text, action = st.columns([3, 1], vertical_alignment="center")
    text.html('<div class="home-work-row"><strong>' + escape(name) + '</strong><span>' + escape(detail) + '</span></div>')
    with action:
        st.page_link(page, label=label, icon=":material/arrow_forward:", icon_position="right", **link)


def render_work(work):
    tasks = work["active"] + work["todo"] if work else []
    if not work or not (tasks or work["active_practice"]):
        return
    with st.container(key="home_work"):
        st.html('<h2 class="home-recent-title">Việc cần làm</h2>')
        if work["active_practice"]:
            _work_row("Bài tự luyện đang làm dở", "Thời gian vẫn đang tính", "Làm tiếp", "pages/Lam_Bai_Thi.py")
        for row in tasks[:3]:
            running = row["state"] == "active"
            _work_row(row["title"], f"{row['subject_name']} · " + ("Đang làm" if running else "Chưa làm") + f" · Hạn {stamp(row['closes_at'])}",
                      "Làm tiếp" if running else "Vào bài", "pages/Bai_Duoc_Giao.py", query_params={"bai": str(row["assignment_id"])})
        if len(tasks) > 3:
            st.page_link("pages/Bai_Duoc_Giao.py", label=f"Xem cả {len(tasks)} bài")


def recent_results(rows):
    """Semantic, escaped table; CSS rearranges each row on narrow screens."""
    body = []
    for index, row in enumerate(rows[:3]):
        completed = row["completed_at"]
        date = completed.strftime("%d/%m/%Y") if completed else "Chưa có"
        difficulty = DIFFICULTIES.get(row["difficulty_level"], row["difficulty_level"])
        latest = '<span class="home-latest-label">Mới nhất</span>' if index == 0 else ''
        score = max(0, min(10, float(row["score"])))
        body.append(
            '<tr><th scope="row">' + escape(row["subject_name"]) + latest + '</th>'
            '<td class="home-level">' + escape(str(difficulty)) + ' · ' + escape(str(row["total_questions"])) + ' câu</td>'
            '<td class="home-date">' + escape(date) + '</td>'
            '<td class="home-score"><span>' + score_text(row["score"]) + '</span>'
            '<meter class="home-score-bar" min="0" max="10" value="' + str(score) +
            '" aria-label="Điểm bài làm trên thang 10">' + score_text(row["score"]) + '</meter></td></tr>'
        )
    return ('<table class="home-results"><caption class="home-sr-only">Ba bài làm gần đây nhất</caption>'
            '<thead><tr><th scope="col">Môn học</th><th scope="col">Mức độ · Số câu</th>'
            '<th scope="col">Ngày làm</th><th scope="col">Điểm số</th></tr></thead>'
            '<tbody>' + ''.join(body) + '</tbody></table>')


def home_navigation(student, active="home"):
    active_idx = {"home": 1, "exam": 2, "history": 3, "assignments": 4, "study": 5, "password": 0}.get(active, 1)
    with st.container(key="home_rail"):
        st.html('<p class="home-product">Hệ thống <br>trắc nghiệm</p>')
        with st.container(key="home_nav"):
            st.page_link("app.py", label="Trang chủ", icon=":material/home:")
            st.page_link("pages/Lam_Bai_Thi.py", label="Làm bài thi", icon=":material/assignment:")
            st.page_link("pages/Lich_Su_Lam_Bai.py", label="Lịch sử", icon=":material/history:")
            st.page_link("pages/Bai_Duoc_Giao.py", label="Bài được giao", icon=":material/assignment_turned_in:")
            st.page_link("pages/On_Tap.py", label="Ôn tập", icon=":material/menu_book:")
        st.html(f'''<style>
            .st-key-home_nav [data-testid="stPageLink"] a {{ background: transparent !important; }}
            .st-key-home_nav [data-testid="stPageLink"] a p, .st-key-home_nav [data-testid="stPageLink"] a [data-testid="stIconMaterial"] {{ color: #526078 !important; font-weight: 500 !important; }}
            .st-key-home_nav [data-testid="stElementContainer"]:nth-child({active_idx}) a,
            .st-key-home_nav [data-testid="stLayoutWrapper"]:nth-child({active_idx}) a {{
                background: #edf3ff !important;
                border-left: 3px solid #2563eb !important;
            }}
            .st-key-home_nav [data-testid="stElementContainer"]:nth-child({active_idx}) a p,
            .st-key-home_nav [data-testid="stLayoutWrapper"]:nth-child({active_idx}) a p,
            .st-key-home_nav [data-testid="stElementContainer"]:nth-child({active_idx}) a [data-testid="stIconMaterial"],
            .st-key-home_nav [data-testid="stLayoutWrapper"]:nth-child({active_idx}) a [data-testid="stIconMaterial"] {{
                color: #2563eb !important;
                font-weight: 600 !important;
            }}
        </style>''')
        with st.container(key="home_account"):
            st.html('<p class="home-account-name"><span class="home-person-icon" aria-hidden="true"></span>'
                    '<span>' + escape(student["full_name"]) + '</span></p>')
            st.page_link("pages/Doi_Mat_Khau.py", label="Đổi mật khẩu", icon=":material/key:")
            if st.button("Đăng xuất", icon=":material/logout:", key="home_sign_out", width="stretch"):
                sign_out()
                st.switch_page("app.py")


def render_home(student):
    st.html(Path(__file__).with_name("home.css"))
    failed = False
    try:
        attempts = history(student["student_id"])
        available_subjects = subjects()
    except Error:
        failed = True
        attempts, available_subjects = [], []

    with st.container(key="home_shell"):
        rail, main = st.columns([272, 1264], gap=None)
        with rail:
            home_navigation(student)
        with main:
            with st.container(key="home_main"):
                st.html('<header class="home-heading"><h1>Xin chào, ' + escape(student["full_name"]) +
                        '</h1><p>Chọn môn, mức độ và bắt đầu bài kiểm tra của bạn.</p></header>')
                render_work(student_work(student["student_id"]))
                with st.container(key="home_action"):
                    copy, action = st.columns([3, 1.15], gap="large", vertical_alignment="center")
                    with copy:
                        st.html('<div class="home-action-copy"><h2>Sẵn sàng cho bài thi mới?</h2>'
                                '<p>Làm bài kiểm tra để đánh giá kiến thức và theo dõi tiến bộ của bạn.</p>'
                                '<ol class="home-task-steps" aria-label="Các bước làm bài">'
                                '<li><span aria-hidden="true">1</span>Chọn đề</li>'
                                '<li><span aria-hidden="true">2</span>Làm bài</li>'
                                '<li><span aria-hidden="true">3</span>Xem điểm</li></ol></div>')
                    with action:
                        if st.button("Bắt đầu làm bài", type="primary", key="home_start", width="stretch",
                                     icon=":material/arrow_forward:", icon_position="right",
                                     disabled=not failed and not available_subjects):
                            st.switch_page("pages/Lam_Bai_Thi.py")
                if failed:
                    st.error("Chưa tải được kết quả và môn học. Vui lòng thử lại.")
                    if st.button("Thử lại", key="home_retry"):
                        st.rerun()
                    return
                if not available_subjects:
                    st.info("Chưa có môn học để làm bài. Vui lòng quay lại sau.")
                average = sum(float(row["score"]) for row in attempts) / len(attempts) if attempts else None
                with st.container(key="home_stats"):
                    columns = st.columns(3, gap=None)
                    for column, label, value in zip(columns,
                            ("Tự luyện hoàn thành", "Điểm tự luyện", "Môn học"),
                            (str(len(attempts)), score_text(average) if average is not None else "Chưa có", str(len(available_subjects)))):
                        with column:
                            average_bar = ('<meter class="home-average-bar" min="0" max="10" value="' +
                                           str(max(0, min(10, average))) +
                                           '" aria-label="Điểm trung bình trên thang 10">' + value + '</meter>') if label == "Điểm tự luyện" and average is not None else ''
                            st.html('<dl class="home-stat"><dt>' + label + '</dt><dd>' + value + '</dd></dl>' + average_bar)
                with st.container(key="home_recent"):
                    title, link = st.columns([2, 1], vertical_alignment="center")
                    with title:
                        st.html('<h2 class="home-recent-title">Bài tự luyện gần đây</h2>')
                    with link:
                        st.page_link("pages/Lich_Su_Lam_Bai.py", label="Xem tất cả lịch sử")
                    if attempts:
                        st.html(recent_results(attempts))
                    else:
                        st.html('<div class="home-empty"><p>Bạn chưa hoàn thành bài tự luyện nào.</p>'
                                '<p>Bắt đầu bài thi đầu tiên để xem kết quả tại đây.</p></div>')
