"""Server-session authentication and shared navigation."""
from pathlib import Path
import streamlit as st
from repository import Error
from shared import student_sessions

COOKIE = "tn_session"


def apply_style():
    st.html(Path(__file__).resolve().parent / "exam" / "exam.css")


def cookie_token():
    """As sent when the page was loaded; it does not follow later changes made by the page."""
    return st.context.cookies.get(COOKIE)


def _write_cookie():
    """Set by script because Streamlit cannot send Set-Cookie, so it cannot be HttpOnly:
    never put unescaped text on a page. The server side expires and revokes it."""
    token = st.session_state.get("browser_token")
    if token and token != cookie_token():
        value = token + "; path=/; SameSite=Strict"
    elif st.session_state.get("signed_out"):
        value = "; path=/; SameSite=Strict; Max-Age=0"
    else:
        return
    st.html(f"<script>document.cookie='{COOKIE}={value}'+(location.protocol==='https:'?'; Secure':'');</script>", unsafe_allow_javascript=True)


def sign_in(student):
    st.session_state.clear()
    st.session_state.student = student
    try:
        st.session_state.browser_token = student_sessions.create(student["student_id"])
    except Error:
        pass  # Signed in all the same; only a reload would ask for the password again.


def sign_out():
    token = st.session_state.get("browser_token")
    st.session_state.clear()
    st.session_state.signed_out = True
    if token:
        try:
            student_sessions.revoke(token)
        except Error:
            pass  # signed_out still blocks this tab, the cookie is removed and the token expires.


def current_student():
    """The signed-in student, restored from the browser session after a reload."""
    student = st.session_state.get("student")
    if student is None and not st.session_state.get("signed_out"):
        token = cookie_token()
        try:
            student = student_sessions.restore(token) if token else None
        except Error:
            student = None
        if student:
            st.session_state.student = student
            st.session_state.browser_token = token
    _write_cookie()
    return student


def require_student():
    student = current_student()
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
