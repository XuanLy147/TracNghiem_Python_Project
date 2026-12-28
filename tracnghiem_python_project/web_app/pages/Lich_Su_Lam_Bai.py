import streamlit as st
from auth import apply_style, require_student
from history_ui import render_history

st.set_page_config(page_title="Lịch sử làm bài", page_icon=":material/history:", layout="wide")
apply_style()
render_history(require_student())
