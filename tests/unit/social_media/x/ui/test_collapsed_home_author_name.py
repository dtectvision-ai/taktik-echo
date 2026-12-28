"""A post's author is not a Home button, even when the name matches one."""

from lxml import etree
from unit.paths import CORE

from taktik.core.social_media.x.ui.screen import read_screen

FIXTURE = CORE / "tests/unit/social_media/x/fixtures/business-credit.xml"
SIZE = (1080, 2340)


def test_collapsed_home_accepts_a_post_by_an_author_named_like_a_button():
    screen = read_screen(FIXTURE.read_text().replace("Fixture Author", "Grok"), SIZE)
    assert screen.kind == "home", screen.reason
    assert screen.collapsed
    assert [post.display_name for post in screen.observable_posts] == ["Grok"]


def test_collapsed_home_rejects_a_leftover_bottom_button():
    root = etree.fromstring(FIXTURE.read_bytes())
    [landing] = root.xpath('.//*[@resource-id="MainLanding"]')
    etree.SubElement(
        landing,
        "node",
        {
            "package": "com.twitter.android",
            "content-desc": "Grok",
            "bounds": "[508,2164][574,2230]",
        },
    )
    assert read_screen(etree.tostring(root), SIZE).kind == "unsupported"
