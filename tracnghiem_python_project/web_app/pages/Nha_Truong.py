"""Retired management URL: no staff authentication or mutation on the web."""
import streamlit as st
from auth import apply_style

st.set_page_config(page_title='Quản trị local', layout='wide')
apply_style()
st.session_state.pop('staff_account', None)
st.title('Quản trị sử dụng ứng dụng local')
st.info('Giáo viên và quản trị dùng ứng dụng desktop của nhà trường. Web này dành cho học viên.')
st.page_link('app.py', label='Về web học viên', icon=':material/home:')
