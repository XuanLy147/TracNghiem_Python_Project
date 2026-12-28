import streamlit as st
from auth import apply_style, current_student, sign_in
from auth_ui import account_switch, auth_layout
from repository import Error, authenticate
from home_ui import render_home

st.set_page_config(page_title="Hệ thống trắc nghiệm", page_icon=":material/school:", layout="wide")
apply_style()
st.session_state.pop("staff_account", None)

student = current_student()
if student is None:
    with auth_layout():
        with st.form("student_login", border=False):
            username = st.text_input("Tên đăng nhập", max_chars=50, key="login_username", placeholder="Nhập tên đăng nhập", autocomplete="username")
            password = st.text_input("Mật khẩu", type="password", key="login_password", placeholder="Nhập mật khẩu", autocomplete="current-password")
            submitted = st.form_submit_button("Đăng nhập", type="primary", width="stretch")
        if submitted:
            if not username.strip() or not password:
                st.error("Vui lòng nhập tên đăng nhập và mật khẩu.")
            else:
                try:
                    with st.spinner("Đang đăng nhập…"):
                        authenticated = authenticate(username, password)
                    if authenticated:
                        sign_in(authenticated)
                        st.rerun()
                    else:
                        st.error("Tên đăng nhập hoặc mật khẩu không đúng.")
                except ValueError as exc:
                    st.error(str(exc))
                except Error:
                    st.error("Chưa kết nối được hệ thống. Vui lòng thử lại sau.")
        account_switch()
    st.stop()

render_home(student)
