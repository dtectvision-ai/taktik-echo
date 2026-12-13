"""An observation maps the selected Home post: community, title, body, score, age and media.

The selected post is the first recognized post whose header starts inside the visible feed, below
the top bar when the top bar is shown. A post cut by the top edge is not selected.
"""

import re
from dataclasses import replace
from datetime import datetime
from typing import NamedTuple

import pytest
from unit.social_media.reddit.home import SIZES, started
from unit.social_media.reddit.replay import xml

from taktik.core.shared.browsing import PLATFORM_ACTIONS
from taktik.core.shared.ui.post_time import UTC, post_time_utc
from taktik.core.social_media.reddit.services.browsing.version import RedditError


class Observed(NamedTuple):
    community: str
    title: str
    caption: str
    caption_type: str | None
    media_type: str
    like_count: int
    date_label: str
    comment_count: int
    repost_count: int
    translation_available: bool


# fmt: off
OBSERVED = {
    "home-tabs": Observed("fixture_sub_01", "Fidag? Giba bi G fidugik?", "", "full", "image", 24526, "6 days ago", 1409, 1, False),
    "feed-promoted": Observed("fixture_sub_03", "Fed godu Dubekifu dad bobo bid??", "", "full", "text", 18, "3 days ago", 41, 0, True),
    "feed-after-promoted": Observed("fixture_sub_04", "Bub duga 40, giba ku keb gibi gab kade keb dodo keb'f bobef ga 25?", "", "full", "text", 84, "3 days ago", 101, 0, False),
    "feed-full-body": Observed("fixture_sub_03", "Digu bobukoge fogaka, bafo G dik kaf bi dugo, feku dibuku fuf’g dugo", "Giba’f gi buba gidud de? Gifi bif guk bobukoge fefa feb dodif do dabik, fafafek bebakufid do, fafafek kegogab, feb fafafek fugage fidaf. Keb’go kakifak do bi gadu do keb’go fabadeg? Fof guk fige dugud bu ki gafoko ba... keb gafef ge boke.", "full", "text", 59, "3 days ago", 62, 0, True),
    "feed-truncated-body": Observed("fixture_sub_08", "B 31- bogi dadefu bidafok bog kodedeg fok D bi fodudod ga gifobe geboko bubag bubu bobidu Kafoka Fabokifa", "Dibad daba fugobo gibi. G dig'g kodedeg fok dob gidakidebefu go goded geku kaded. G dig'g bodakad beb befakukaf. Kaf kubigab bi gu dodabed ga bobo dof fad ki debekuko bukogeb. G bi gigu fu dof bakuf daka ge ki gabadid kak dide bogi bubu go begobu. De fogifo fego fefifa bubag bubu. G bi dago bobidu 7", "truncated", "text", 0, "4 days ago", 16, 0, False),
    "feed-gallery": Observed("fixture_sub_11", "Ki dub (7) bofofud bobo gogi gafu kafebo bibif", "", "full", "album", 26549, "4 days ago", 8028, 20, False),
    "feed-video": Observed("fixture_sub_14", "Bufedi begaguk Kokoki Deduke fad geka bubag bekifa k fokafo bi guk bifo, kogu fe gekuf", "", "full", "video", 48783, "3 days ago", 6870, 29, False),
    "feed-bars": Observed("fixture_sub_19", "guk bod fi’f dugafeka’kof bobo fakab kofi de’f def fi dekub", "", "full", "video", 17142, "10 hours ago", 451, 7, False),
    "feed-after-communities": Observed("fixture_sub_05", "Bad gigoguke debuge dogadeg bi do kofi G'b 5, giba'f gakekifek bi Bifagaf?", "", "full", "image", 53, "3 days ago", 145, 0, False),
    # The milestone 1 capture, in the layout of 2026-12-07 without the For You tabs. Its body was
    # replaced by hand without keeping its length, so whether the feed cut it is not asserted.
    "home": Observed("fixture_sub_one", "Why do fixture buyers prefer paying on arrival instead of paying inside the fixture shop?", "Hello all! This fixture body stands in for the text of a post with several sentences. The fixture shop is in one place. The shop sells fixture goods, but buyers do not want to pay inside the shop and are happy to pay on arrival. I thought it only happened to the fixture shop. I asked other fixture shops – the ", None, "text", 0, "9 hours ago", 14, 0, False),
}
# fmt: on


def observed(screen, *, size=None):
    replay, reddit = started(size=size) if size else started()
    replay.screen = screen
    return reddit.observe()


@pytest.mark.parametrize("screen", sorted(OBSERVED))
def test_the_observation_maps_the_selected_post(screen):
    expected = OBSERVED[screen]
    observation = observed(screen)

    assert observation.platform == "reddit"
    assert observation.workflow == "home"
    assert observation.community == expected.community
    assert observation.username == ""
    assert observation.title == expected.title
    assert observation.caption == expected.caption
    if expected.caption_type:
        assert observation.caption_type == expected.caption_type
    assert observation.media_type == expected.media_type
    assert observation.like_count == expected.like_count
    assert observation.date_label == expected.date_label
    assert observation.post_context["score_label"] == f"{expected.like_count} upvotes"
    assert observation.post_context["comment_count"] == expected.comment_count
    assert observation.post_context["repost_count"] == expected.repost_count
    assert (
        observation.post_context["translation_available"]
        == expected.translation_available
    )
    assert observation.post_context["available_actions"] == PLATFORM_ACTIONS["reddit"]


def test_title_and_body_are_not_repeated_in_the_post_context():
    observation = observed("feed-full-body")
    assert observation.title not in observation.post_context.values()
    assert observation.caption not in observation.post_context.values()


@pytest.mark.parametrize("size", SIZES[1:])
@pytest.mark.parametrize("screen", sorted(OBSERVED))
def test_every_screen_size_selects_and_maps_the_same_post(screen, size):
    assert observed(screen, size=size).source_key == observed(screen).source_key


@pytest.mark.parametrize("screen", ["home-tabs", "feed-bars"])
def test_the_post_time_is_derived_from_the_age_label(screen):
    before = datetime.now(UTC)
    observation = observed(screen)
    after = datetime.now(UTC)

    assert observation.post_time in {
        post_time_utc(observation.date_label, before),
        post_time_utc(observation.date_label, after),
    }


def test_the_identity_names_the_session_the_occurrence_and_the_content():
    observation = observed("home-tabs")

    assert re.fullmatch(
        r"reddit:[0-9a-f]{32}:\d+:" + re.escape(observation.source_key),
        observation.identity,
    )


def test_the_same_post_keeps_its_content_key_in_another_capture():
    assert observed("feed-app-post").source_key == observed("feed-promoted").source_key


def test_two_posts_of_one_community_have_different_content_keys():
    short, full = observed("feed-promoted"), observed("feed-full-body")
    assert short.community == full.community
    assert short.source_key != full.source_key


def test_a_body_whose_split_from_the_title_is_unclear_is_reported_as_such():
    """Synthetic variant: the body no longer starts with a capital, so no comma marks the title."""
    replay, reddit = started()
    replay.variants["feed-full-body"] = xml("feed-full-body").replace(
        ", Giba’f gi", ", giba’f gi"
    )
    replay.screen = "feed-full-body"

    observation = reddit.observe()

    assert observation.title == "Digu bobukoge fogaka"
    assert observation.caption.startswith("bafo G dik kaf bi dugo, ")
    assert observation.post_context["title_split"] == "ambiguous"


def test_a_clear_split_is_not_reported():
    assert "title_split" not in observed("feed-full-body").post_context


def test_a_post_cut_before_its_body_reports_its_body_and_media_as_unknown():
    """In `feed-app-post` the selected post shows its header and title only, so its text may still
    hold a body and its media may still be below the screen."""
    observation = observed("feed-app-post")

    assert observation.title == "Fed godu Dubekifu dad bobo bid??"
    assert (observation.caption, observation.caption_type) == ("", "unknown")
    assert observation.media_type == "unknown"


def test_reddit_not_in_front_stops_the_observation_without_reading_the_feed():
    replay, reddit = started()
    replay.running = False

    with pytest.raises(RedditError, match="not in front"):
        reddit.observe()

    assert not reddit.browsing_valid


def test_a_screen_without_a_selectable_post_stops_the_observation():
    replay, reddit = started()
    replay.screen = "video-player"

    with pytest.raises(RedditError):
        reddit.observe()

    assert not reddit.browsing_valid


def test_a_frame_of_another_post_ends_gathering_and_browsing_stays_valid():
    _, reddit = started()
    other = replace(reddit.observe(), source_key="another post")

    with pytest.raises(RedditError, match="changed while gathering"):
        reddit.observe(previous=other)

    assert reddit.browsing_valid
