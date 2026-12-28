import streamlit as st
from auth import apply_style, require_student
from learning_ui import render_study

st.set_page_config(page_title="Ôn tập", page_icon=":material/menu_book:", layout="wide")
apply_style()
render_study(require_student())
