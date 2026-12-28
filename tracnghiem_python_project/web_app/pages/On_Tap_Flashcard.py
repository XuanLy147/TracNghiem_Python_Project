"""Ôn tập bằng thẻ lật: xem câu hỏi, tự nhớ đáp án rồi lật thẻ để kiểm tra."""
from html import escape
from pathlib import Path
import streamlit as st
from auth import apply_style, require_student
import learning_repository as learning
from plain_text import plain_html
import repository
from school_ui import heading, school_layout


def _move(step):
    st.session_state.card_index += step
    st.session_state.card_flipped = False


def _flip():
    st.session_state.card_flipped = not st.session_state.card_flipped


def _exit():
    st.session_state.pop("cards", None)


def render_setup():
    subjects = repository.subjects()
    if not subjects:
        st.info("Chưa có môn học nào.")
        return
    names = {s["subject_id"]: s["subject_name"] for s in subjects}
    with st.form("card_setup"):
        subject = st.selectbox("Môn học", list(names), format_func=names.get, key="card_subject")
        difficulty = st.selectbox("Mức độ", list(repository.DIFFICULTIES), format_func=repository.DIFFICULTIES.get, key="card_difficulty")
        count = st.slider("Số thẻ", 5, 50, 20, 5, key="card_count")
        started = st.form_submit_button("Bắt đầu ôn tập", type="primary", key="card_start")
    if started:
        cards = learning.flashcards(subject, difficulty, count)
        if not cards:
            st.info("Môn và mức độ này hiện chưa có câu để ôn. Hãy chọn mức độ hoặc môn khác.")
            return
        st.session_state.update(cards=cards, card_index=0, card_flipped=False)
        st.rerun()


def render_card(cards):
    index, flipped = st.session_state.card_index, st.session_state.card_flipped
    card = cards[index]
    options = "".join(f"<li>{escape(option)}</li>" for option in card["options"])
    back = f'<p class="flashcard-label">Đáp án đúng</p><p class="flashcard-answer plain-text">{escape(card["options"][card["correct"]])}</p>'
    st.html('<section class="flashcard' + (" flipped" if flipped else "") + f'"><p class="flashcard-label">Thẻ {index + 1} / {len(cards)}</p>'
            + plain_html(card["text"], "h2") + (back if flipped else f'<ol type="A">{options}</ol>') + "</section>")
    with st.container(horizontal=True, horizontal_alignment="center", key="card_controls"):
        st.button("Thẻ trước", icon=":material/arrow_back:", key="card_previous", disabled=index == 0, on_click=_move, args=(-1,))
        st.button("Úp thẻ lại" if flipped else "Lật thẻ", type="primary", key="card_flip", on_click=_flip)
        st.button("Thẻ sau", icon=":material/arrow_forward:", icon_position="right", key="card_next", disabled=index == len(cards) - 1, on_click=_move, args=(1,))
    st.button("Chọn bộ thẻ khác", icon=":material/close:", key="card_exit", on_click=_exit)


st.set_page_config(page_title="Flashcard", page_icon=":material/style:", layout="wide")
apply_style()
student = require_student()
with school_layout(student=student, active="study"):
    st.html(Path(__file__).parents[1] / "flashcard.css")
    heading("Ôn tập bằng flashcard", "Đọc câu hỏi, tự nhớ đáp án rồi lật thẻ để kiểm tra.")
    try:
        if not learning.schema_ready():
            st.info("Chức năng ôn tập chưa được kích hoạt. Liên hệ quản trị nhà trường.")
        elif st.session_state.get("cards"):
            render_card(st.session_state.cards)
        else:
            render_setup()
    except ValueError as exc:
        st.error(str(exc))
    except repository.Error:
        st.error("Chưa tải được bộ thẻ. Vui lòng thử lại.")
