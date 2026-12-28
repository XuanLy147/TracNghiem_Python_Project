import streamlit as st
from auth import apply_style, require_student
from history_ui import render_detail

st.set_page_config(page_title="Chi tiết bài làm", page_icon=":material/fact_check:", layout="wide")
apply_style()
render_detail(require_student())
