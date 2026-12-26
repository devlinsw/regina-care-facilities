"""Regression checks for the footer feedback contact state."""
from html.parser import HTMLParser
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class FooterParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_footer = False
        self.in_feedback = False
        self.feedback_text = []
        self.footer_links = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "footer":
            self.in_footer = True
        elif self.in_footer and tag == "p" and "footer-feedback" in attributes.get("class", "").split():
            self.in_feedback = True
        elif self.in_footer and tag == "a":
            self.footer_links.append(attributes.get("href", ""))

    def handle_data(self, data):
        if self.in_feedback:
            self.feedback_text.append(data)

    def handle_endtag(self, tag):
        if tag == "p" and self.in_feedback:
            self.in_feedback = False
        elif tag == "footer":
            self.in_footer = False


class FooterFeedbackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = (ROOT / "site" / "index.html").read_text(encoding="utf-8")
        cls.footer = FooterParser()
        cls.footer.feed(cls.page)
        cls.footer.close()

    def test_feedback_invitation_is_in_the_page_footer(self):
        self.assertEqual(
            " ".join(" ".join(self.footer.feedback_text).split()),
            "See something wrong or want to provide feedback? Our contact email will be listed here once it’s available.",
        )

    def test_missing_owner_email_does_not_create_a_dead_or_placeholder_link(self):
        self.assertFalse(any(href.lower().startswith("mailto:") for href in self.footer.footer_links))
        self.assertNotIn("OWNER_SUPPLIED_EMAIL", self.page)
        self.assertNotIn("[email]", self.page)

    def test_feedback_line_keeps_normal_mobile_footer_flow(self):
        self.assertIn(".footer-row { flex-direction: column; }", self.page)
        self.assertIn(".footer-row p { max-width: 750px; margin: 0; }", self.page)


if __name__ == "__main__":
    unittest.main()
