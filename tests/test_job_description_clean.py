"""Provider descriptions arrive as plain text, HTML, or HTML escaped once or twice; the API returns plain text."""
from types import SimpleNamespace

import pytest

from src.jobify.services.jobs import clean_description, job_responsibilities


def test_double_escaped_html_becomes_plain_text_with_bullets():
    raw = ("&lt;p&gt;We&amp;#39;re hiring.&lt;/p&gt; &lt;h3&gt;What you do&lt;/h3&gt; &lt;ul&gt; "
           "&lt;li&gt;Build and maintain production-quality software&lt;/li&gt; "
           "&lt;li&gt;Design and implement backend services&lt;/li&gt;&lt;/ul&gt;")
    out = clean_description(raw)
    assert "&lt;" not in out and "<" not in out and "&amp;" not in out
    assert out.startswith("We're hiring.")
    assert job_responsibilities(SimpleNamespace(description=raw)) == [
        "Build and maintain production-quality software", "Design and implement backend services"]


def test_real_html_is_stripped():
    assert clean_description("<p>Hello <b>there</b></p><br/>Next") == "Hello there\n\nNext"


@pytest.mark.parametrize("text", ["Plain text only.", "- a bullet point here\n- another bullet point"])
def test_plain_text_is_unchanged(text):
    assert clean_description(text) == text


def test_entities_in_plain_text_and_blank_runs():
    assert clean_description("Tom &amp; Jerry\n\n\n\nEnd") == "Tom & Jerry\n\nEnd"


def test_empty_values():
    assert clean_description(None) == "" and clean_description("") == ""
