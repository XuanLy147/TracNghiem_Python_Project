import streamlit as st
from auth import apply_style
from auth_ui import account_switch, auth_layout
from repository import AccountExists, Error, register_student

st.set_page_config(page_title="Đăng ký học viên", page_icon=":material/person_add:", layout="wide")
apply_style()
fields = ("register_full_name", "register_username", "register_password", "register_confirmation")


def register_another():
    st.session_state.pop("registration_complete", None)
    for key in fields:
        st.session_state.pop(key, None)


with auth_layout(register=True):
    if st.session_state.get("registration_complete"):
        # This branch renders no password widgets; remove their values before output.
        for key in fields:
            st.session_state.pop(key, None)
        with st.container(key="registration_success"):
            st.success("Đã tạo tài khoản. Bạn có thể đăng nhập ngay.")
            if st.button("Đến trang đăng nhập", type="primary", width="stretch"):
                st.switch_page("app.py")
            st.button("Tạo tài khoản khác", width="stretch", on_click=register_another)
    else:
        with st.form("register_student", border=False):
            full_name = st.text_input("Họ và tên", max_chars=100, key=fields[0], placeholder="Nhập họ và tên", autocomplete="name")
            username = st.text_input("Tên đăng nhập", max_chars=50, key=fields[1], placeholder="Chọn tên đăng nhập", autocomplete="username", help="4–50 ký tự: chữ không dấu, số, dấu chấm, gạch dưới, gạch ngang.")
            password = st.text_input("Mật khẩu", type="password", key=fields[2], placeholder="Tạo mật khẩu", autocomplete="new-password", help="Dùng ít nhất 6 ký tự.")
            confirmation = st.text_input("Nhập lại mật khẩu", type="password", key=fields[3], placeholder="Nhập lại mật khẩu", autocomplete="new-password")
            submitted = st.form_submit_button("Tạo tài khoản", type="primary", width="stretch")
        if submitted:
            if password != confirmation:
                st.error("Mật khẩu nhập lại chưa khớp.")
            elif len(password.encode("utf-8")) > 72:
                st.error("Mật khẩu quá dài. Vui lòng dùng mật khẩu ngắn hơn.")
            else:
                try:
                    with st.spinner("Đang tạo tài khoản…"):
                        register_student(username, password, full_name)
                except (ValueError, AccountExists) as exc:
                    st.error(str(exc))
                except Error:
                    st.error("Chưa tạo được tài khoản. Vui lòng thử lại sau.")
                else:
                    st.session_state.registration_complete = True
                    st.rerun()
        account_switch(register=True)
