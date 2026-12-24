"""An Instagram ad reaches the caller as excluded, so nobody spends a decision on it.

Instagram labels an ad "Ad" (« Sponsorisé » in French) under its author. The label counts only for
the post it belongs to: an ad above or below the framed post, or a caption that says "Sponsored",
leaves that post readable.

The screens are real dumps, anonymized: Instagram 410 in English and French on a Pixel 3a
(1080x2220) and Instagram 458 in English (720x1600). No saved screen shows a readable post under an
ad, or a caption that says "Sponsored": those are organic screens with the text added (derived).
"""

from unittest.mock import Mock

import pytest
from lxml import etree
from unit.paths import CORE
from unit.shared.captured_screen_phone import CapturedScreenPhone

from taktik.core.social_media.instagram.services.browsing.browser import Instagram
from taktik.core.social_media.instagram.ui.selectors import locales

FIXTURES = CORE / "tests/unit/social_media/instagram/fixtures"
PIXEL_3A = (1080, 2220)
CAPTION = "com.instagram.ui.widget.textview.IgTextLayoutView"


def capture(name):
    return (FIXTURES / f"{name}.xml").read_text(encoding="utf-8")


def with_ad_label_above_the_post(xml):
    root = etree.fromstring(xml.encode("utf-8"))
    label = next(n for n in root.iter("node") if ends_with(n, "secondary_label"))
    ad = etree.SubElement(label.getparent(), "node", dict(label.attrib))
    ad.set("text", "Ad")
    ad.set("content-desc", "Ad")
    ad.set("bounds", "[134,200][958,274]")
    return etree.tostring(root, encoding="unicode")


def with_sponsored_in_the_caption(xml):
    root = etree.fromstring(xml.encode("utf-8"))
    captions = [n for n in root.iter("node") if n.get("class") == CAPTION]
    assert captions
    for caption in captions:
        caption.set("text", caption.get("text") + " Sponsored by my grandmother")
    return etree.tostring(root, encoding="unicode")


def ends_with(node, resource_id):
    return node.get("resource-id", "").endswith(f":id/{resource_id}")


@pytest.fixture
def observe(monkeypatch):
    monkeypatch.setattr("taktik.core.shared.device.facade.time.sleep", lambda _: None)
    before = locales.active_locale()

    def observed(xml, size=PIXEL_3A, language="en"):
        locales.set_active_locale(language)
        feed = CapturedScreenPhone(
            {"post": xml},
            "post",
            size=size,
            package="com.instagram.android",
            selector_platforms=("instagram",),
        )
        browser = Instagram(feed.phone, {"home"}, scroll=Mock())
        return browser.observe(1, 1.0), feed

    yield observed
    locales.set_active_locale(before)


@pytest.mark.parametrize(
    "name,size,language",
    [
        ("ig410_en_home_feed_video_ad_labelled_ad", PIXEL_3A, "en"),
        ("ig458_en_home_feed_ad_framed_next_header_below", (720, 1600), "en"),
        ("ig410_fr_feed_two_captions", PIXEL_3A, "fr"),
        ("ig410_fr_home_feed_reel_row", PIXEL_3A, "fr"),
    ],
)
def test_an_ad_is_excluded_without_a_frame_or_an_input(observe, name, size, language):
    observation, feed = observe(capture(name), size, language)
    assert observation.excluded
    assert observation.frames == []
    assert feed.inputs == []


@pytest.mark.parametrize(
    "name,language",
    [
        ("ig410_en_share_sheet_over_sponsored_post", "en"),
        ("ig410_fr_home_feed_framed_post_hides_likes", "fr"),
    ],
)
def test_a_post_with_an_ad_below_it_is_still_read(observe, name, language):
    observation, _ = observe(capture(name), language=language)
    assert not observation.excluded
    assert len(observation.frames) == 1


def test_a_post_with_an_ad_above_it_is_still_read(observe):
    xml = with_ad_label_above_the_post(capture("ig410_en_home_feed_carousel_post"))
    observation, _ = observe(xml)
    assert not observation.excluded
    assert len(observation.frames) == 1


def test_a_caption_that_says_sponsored_does_not_make_a_post_an_ad(observe):
    xml = with_sponsored_in_the_caption(capture("ig410_en_feed_post_hours_ago"))
    observation, _ = observe(xml)
    assert "Sponsored by my grandmother" in observation.caption
    assert not observation.excluded


def test_an_ad_whose_caption_says_sponsored_is_still_excluded(observe):
    xml = with_sponsored_in_the_caption(
        capture("ig410_en_home_feed_video_ad_labelled_ad")
    )
    assert observe(xml)[0].excluded
