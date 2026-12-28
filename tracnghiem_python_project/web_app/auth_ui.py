"""Shared, native Streamlit entry layout for the approved split auth surface."""
from contextlib import contextmanager
from pathlib import Path
import streamlit as st


@contextmanager
def auth_layout(register=False):
    st.html(Path(__file__).with_name("auth.css"))
    title = "Đăng ký học viên" if register else "Đăng nhập học viên"
    subtitle = "Tạo tài khoản để bắt đầu làm bài và lưu kết quả của bạn." if register else "Đăng nhập để làm bài và xem lại kết quả của bạn."
    steps = ("Đăng ký", "Đăng nhập", "Làm bài") if register else ("Đăng nhập", "Làm bài", "Xem kết quả")
    orientation = "Vào bài thi, giữ nhịp học tập."
    intro = "Chọn môn học và mức độ phù hợp. Làm bài, xem điểm và theo dõi lịch sử."
    sequence = '<span class="auth-flow-arrow" aria-hidden="true"></span>'.join(
        f'<span class="auth-step{" is-current" if i == 0 else ""}">{step}</span>' for i, step in enumerate(steps)
    )
    with st.container(key="auth_shell"):
        left, right = st.columns([0.433, 0.567], gap=None)
        with left:
            with st.container(key="auth_intro"):
                st.html(f'''<section class="auth-intro-content" aria-label="Hệ thống trắc nghiệm">
                    <p class="auth-product">Hệ thống trắc nghiệm</p>
                    <div class="auth-orientation"><h2>{orientation}</h2>
                    <p>{intro}</p></div>
                    <div class="auth-journey" aria-label="Các bước học tập">{sequence}</div>
                </section>''')
        with right:
            with st.container(key="auth_form"):
                st.html(f'<header class="auth-heading{" auth-heading-register" if register else ""}"><h1>{title}</h1><p>{subtitle}</p></header>')
                yield


def account_switch(register=False):
    with st.container(horizontal=True, horizontal_alignment="center", key="auth_switch"):
        st.write("Bạn đã có tài khoản?" if register else "Chưa có tài khoản?")
        st.page_link("app.py" if register else "pages/Dang_Ki.py", label="Đăng nhập" if register else "Đăng ký")
