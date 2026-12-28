import streamlit as st
from auth import apply_style, require_student
from learning_ui import render_assignments

st.set_page_config(page_title="Bài được giao", page_icon=":material/assignment:", layout="wide")
apply_style()
render_assignments(require_student())
