import streamlit as st
from auth import apply_style, require_student, sign_in
from repository import Error, change_student_password
from school_ui import heading, school_layout

st.set_page_config(page_title="Đổi mật khẩu", page_icon=":material/key:", layout="wide")
apply_style()
student = require_student()
with school_layout(student=student, active="password"):
    heading("Đổi mật khẩu", "Mật khẩu mới có hiệu lực từ lần đăng nhập tiếp theo.")
    if st.session_state.pop("password_changed", False):
        st.success("Đã đổi mật khẩu.")
    with st.form("change_password", clear_on_submit=True):
        current = st.text_input("Mật khẩu hiện tại", type="password", key="password_current", autocomplete="current-password")
        new = st.text_input("Mật khẩu mới", type="password", key="password_new", autocomplete="new-password", help="Dùng ít nhất 6 ký tự.")
        confirmation = st.text_input("Nhập lại mật khẩu mới", type="password", key="password_confirm", autocomplete="new-password")
        submitted = st.form_submit_button("Lưu mật khẩu mới", type="primary")
    if submitted:
        if new != confirmation:
            st.error("Mật khẩu nhập lại chưa khớp.")
        else:
            try:
                change_student_password(student["student_id"], current, new)
                sign_in(student)  # Every other browser session has just ended; keep this one.
                st.session_state.password_changed = True
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))
            except Error:
                st.error("Chưa đổi được mật khẩu. Vui lòng thử lại sau.")
