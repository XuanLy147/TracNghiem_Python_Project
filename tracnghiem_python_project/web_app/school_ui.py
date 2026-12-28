"""Learner navigation for assigned work and study. Staff use local Tkinter."""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path
import streamlit as st
from auth import sign_out

VN = timezone(timedelta(hours=7))


def stamp(value):
    return datetime.fromtimestamp(value, VN).strftime('%d/%m/%Y %H:%M')


def heading(title, subtitle):
    st.html('<header class="school-heading"><h1>' + escape(title) + '</h1><p>' + escape(subtitle) + '</p></header>')


def recovery_navigation(clear_run=False):
    with st.container(horizontal=True, key='school_recovery'):
        if clear_run and st.button('Về sổ ôn tập', icon=':material/arrow_back:', key='recovery_clear_run'):
            st.query_params.pop('run', None)
            st.rerun()
        st.page_link('app.py', label='Về trang chủ', icon=':material/home:')
        if st.button('Đăng xuất', icon=':material/logout:', key='recovery_sign_out'):
            sign_out()
            st.switch_page('app.py')


@contextmanager
def school_layout(student, active='assignments'):
    from home_ui import home_navigation
    folder = Path(__file__).parent
    st.html(folder / 'home.css')
    st.html(folder / 'school.css')
    with st.container(key='school_shell'):
        with st.container(key='home_shell'):
            rail, main = st.columns([272, 1264], gap=None)
            with rail:
                home_navigation(student, active=active)
            with main:
                with st.container(key='home_main'):
                    yield
