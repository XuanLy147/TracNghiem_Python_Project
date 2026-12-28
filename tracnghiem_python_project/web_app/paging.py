"""Twenty rows at a time, so long histories stay quick to open."""
import streamlit as st

PAGE_SIZE = 20


def _pages(count):
    return max(1, -(-count // PAGE_SIZE))


def paged(items, key, scope=None):
    """Rows of the current page; a new scope (another filter) starts again at page one."""
    if st.session_state.get(key + "_scope", scope) != scope:
        st.session_state[key] = 1
    st.session_state[key + "_scope"] = scope
    page = st.session_state[key] = min(max(1, st.session_state.get(key, 1)), _pages(len(items)))
    return items[(page - 1) * PAGE_SIZE:page * PAGE_SIZE]


def _turn(key, step):
    st.session_state[key] += step


def page_controls(count, key):
    pages = _pages(count)
    if pages == 1:
        return
    page = st.session_state[key]
    with st.container(horizontal=True, vertical_alignment="center", key=key + "_controls"):
        st.button("Trang trước", icon=":material/arrow_back:", key=key + "_previous", disabled=page == 1, on_click=_turn, args=(key, -1))
        st.caption(f"Trang {page} / {pages}")
        st.button("Trang sau", icon=":material/arrow_forward:", icon_position="right", key=key + "_next", disabled=page == pages, on_click=_turn, args=(key, 1))
