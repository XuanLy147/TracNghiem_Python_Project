"""Questions and answers must be shown exactly as the teacher typed them."""
from pathlib import Path
import sys
import unittest

WEB = Path(__file__).resolve().parents[1] / "web_app"
sys.path.insert(0, str(WEB))
from plain_text import literal_label, plain_html


class PlainTextTests(unittest.TestCase):
    def test_literal_label_escapes_markdown_and_keeps_newlines(self):
        self.assertEqual(literal_label("2*3*4"), r"2\*3\*4")
        self.assertEqual(literal_label("$5 và $10"), r"\$5 và \$10")
        self.assertEqual(literal_label("a\\b"), r"a\\b")
        self.assertEqual(literal_label("dòng 1\ndòng 2"), "dòng 1  \ndòng 2")

    def test_plain_html_escapes_markup(self):
        self.assertEqual(plain_html("<b>2*3</b>", "h2", "plain-text"), '<h2 class="plain-text">&lt;b&gt;2*3&lt;/b&gt;</h2>')
