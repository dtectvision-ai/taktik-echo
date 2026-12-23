"""Facebook lays right-to-left names out with invisible marks, in some labels and not in others."""

import re

import pytest
from lxml import etree
from unit.social_media.facebook.replay import FIXTURES, xml

from taktik.core.social_media.facebook.ui.screen import read_screen

MARKS = "\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"
EDIT_FIELD = "android.widget.EditText"


def marked(captured):
    """The capture with every mark at both ends of every word, so around any name in any label."""
    root = etree.fromstring(captured.encode())
    for node in root.iter("node"):
        if node.get("class") != EDIT_FIELD:
            for attribute in ("text", "content-desc"):
                if value := node.get(attribute):
                    node.set(attribute, re.sub(r"\b", MARKS, value))
    return etree.tostring(root, encoding="unicode")


def test_no_captured_screen_reads_differently_with_direction_marks():
    differing = []
    for path in sorted(FIXTURES.rglob("*.xml")):
        captured = path.read_text(encoding="utf-8")
        size = (720, 1600) if path.parent.name == "galaxy-a06" else (1080, 2340)
        if read_screen(marked(captured), size) != read_screen(captured, size):
            differing.append(path.stem)
    assert not differing


@pytest.mark.parametrize("name", ["search-entry", "search-reels"])
def test_a_typed_query_keeps_its_direction_marks(name):
    root = etree.fromstring(xml(name).encode())
    root.xpath(f'.//*[@class="{EDIT_FIELD}"]')[0].set("text", "\u200fשאילתה")
    screen = read_screen(etree.tostring(root, encoding="unicode"), (1080, 2340))
    assert screen.query == "\u200fשאילתה"
