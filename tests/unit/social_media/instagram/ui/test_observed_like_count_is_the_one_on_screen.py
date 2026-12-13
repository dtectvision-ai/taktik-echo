"""An Instagram observation reports the like count its post shows on screen.

Instagram 458 in English (720x1600) can label a post's media "0 likes, 1 comment" while the counter
beside its heart shows 224, or 28. Instagram 447 in French (1080x2400) writes the count in full in
the label ("14 194 J’aime") and shortens it in the counter ("14,1 K").
"""

from unittest.mock import Mock

import pytest
from unit.paths import CORE
from unit.shared.captured_screen_phone import CapturedScreenPhone

from taktik.core.social_media.instagram.services.browsing.browser import Instagram

FIXTURES = CORE / "tests/unit/social_media/instagram/fixtures"


def observe(capture, size):
    feed = CapturedScreenPhone(
        {"post": (FIXTURES / capture).read_text(encoding="utf-8")},
        "post",
        size=size,
        package="com.instagram.android",
        selector_platforms=("instagram",),
    )
    return Instagram(feed.phone, {"home"}, scroll=Mock()).observe(0, 1.0)


@pytest.mark.parametrize(
    "capture,shown",
    [
        ("ig458_en_home_feed_label_0_likes_counter_224.xml", 224),
        ("ig458_en_home_feed_label_0_likes_counter_28.xml", 28),
    ],
)
def test_the_counter_on_screen_wins_over_a_media_label_it_contradicts(capture, shown):
    assert observe(capture, (720, 1600)).like_count == shown


def test_the_media_label_s_exact_count_stays_when_the_counter_shortens_it():
    observation = observe("ig447_fr_post_opened_from_search_profile.xml", (1080, 2400))
    assert observation.like_count == 14194
