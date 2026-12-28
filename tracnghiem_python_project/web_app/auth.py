"""Server-session authentication and shared navigation."""
from pathlib import Path
import streamlit as st


def apply_style():
    st.html(Path(__file__).resolve().parent / "exam" / "exam.css")


def sign_in(student):
    st.session_state.clear()
    st.session_state.student = student


def sign_out():
    st.session_state.clear()


def require_student():
    student = st.session_state.get("student")
    if not isinstance(student, dict) or type(student.get("student_id")) is not int:
        st.warning("Vui lòng đăng nhập để truy cập trang này.")
        st.page_link("app.py", label="Đến trang đăng nhập", icon=":material/login:")
        st.stop()
    return student


def navigation(student):
    with st.container(horizontal=True, key="account_navigation"):
        st.page_link("app.py", label="Trang chủ")
        st.page_link("pages/Lam_Bai_Thi.py", label="Làm bài thi")
        st.page_link("pages/Lich_Su_Lam_Bai.py", label="Lịch sử")
        st.page_link("pages/Bai_Duoc_Giao.py", label="Bài được giao")
        st.page_link("pages/On_Tap.py", label="Ôn tập")
        st.caption(student["full_name"])
        if st.button("Đăng xuất", key="sign_out"):
            sign_out()
            st.switch_page("app.py")
