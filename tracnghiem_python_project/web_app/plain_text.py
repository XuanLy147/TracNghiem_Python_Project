"""Show teacher-typed text exactly; Streamlit labels would otherwise read it as Markdown."""
from html import escape
import re
import string

_PUNCTUATION = re.compile("([" + re.escape(string.punctuation) + "])")


def literal_label(text):
    """For radio, expander, caption and heading text."""
    return _PUNCTUATION.sub(r"\\\1", str(text)).replace("\n", "  \n")


def plain_html(text, tag="div", css_class="plain-text"):
    """For st.html; css_class keeps line breaks (see exam.css)."""
    return f'<{tag} class="{css_class}">{escape(str(text))}</{tag}>'
