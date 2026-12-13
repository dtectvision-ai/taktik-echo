"""Save and unsave: through the menu a long press on a feed post's title opens, or the Post menu
of a search result's detail, verified by opening the menu again."""

import pytest
from unit.social_media.reddit.engagement import in_community, in_results
from unit.social_media.reddit.home import SIZES
from unit.social_media.reddit.inspection import title_label
from unit.social_media.reddit.replay import xml

from taktik.core.shared.browsing import ActionResult
from taktik.core.shared.phone_interaction import Status
from taktik.core.social_media.reddit.services.browsing.engagement import MENU_REOPENS
from taktik.core.social_media.reddit.services.browsing.version import RedditError

TITLE = ("long press", title_label("engage-community"))
SAVED_FIRST = ["engage-community-saved-menu", "engage-community-menu"]


@pytest.mark.parametrize("size", SIZES)
def test_save_in_a_feed_taps_save_and_verifies_unsave_in_the_reopened_menu(size):
    replay, reddit = in_community(size)
    observation = reddit.observe()
    taps, keys = len(replay.taps), len(replay.keys)

    assert reddit.set_saved(observation, True) == ActionResult()

    assert replay.taps[taps:] == [TITLE, "Save", TITLE]
    assert replay.keys[keys:] == ["back"]
    assert replay.screen == "engage-community"
    assert reddit.observe().source_key == observation.source_key


def test_unsave_taps_unsave_and_verifies_save_in_the_reopened_menu():
    replay, reddit = in_community(menus=SAVED_FIRST)
    observation = reddit.observe()
    taps = len(replay.taps)

    assert reddit.set_saved(observation, False) == ActionResult()

    assert replay.taps[taps:] == [TITLE, "Unsave", TITLE]
    assert replay.screen == "engage-community"


def test_act_save_saves_the_post():
    replay, reddit = in_community()

    assert reddit.act("save", reddit.observe()) == ActionResult()

    assert "Save" in replay.taps


@pytest.mark.parametrize(
    "menus,selected", [(SAVED_FIRST, True), (["engage-community-menu"], False)]
)
def test_a_matching_state_only_opens_and_closes_the_menu(menus, selected):
    replay, reddit = in_community(menus=menus)
    observation = reddit.observe()
    taps, keys = len(replay.taps), len(replay.keys)

    assert reddit.set_saved(observation, selected) == ActionResult()

    assert replay.taps[taps:] == [TITLE]
    assert replay.keys[keys:] == ["back"]
    assert replay.screen == "engage-community"


def test_a_menu_that_does_not_show_the_new_state_is_uncertain():
    replay, reddit = in_community(menus=["engage-community-menu"])
    observation = reddit.observe()

    with pytest.raises(RedditError) as uncertain:
        reddit.set_saved(observation, True)

    assert uncertain.value.result.status == Status.UNCERTAIN
    assert replay.taps.count("Save") == 1
    assert replay.taps.count(TITLE) == 1 + MENU_REOPENS
    assert not reddit.browsing_valid


def test_a_menu_that_still_shows_the_old_state_is_closed_and_reopened():
    replay, reddit = in_community(
        menus=["engage-community-menu"] * 2 + ["engage-community-saved-menu"]
    )
    observation = reddit.observe()
    taps, keys = len(replay.taps), len(replay.keys)

    assert reddit.set_saved(observation, True) == ActionResult()

    assert replay.taps[taps:] == [TITLE, "Save", TITLE, TITLE]
    assert replay.keys[keys:] == ["back", "back"]
    assert replay.screen == "engage-community"


def test_a_reopened_menu_that_offers_neither_entry_yet_is_reopened():
    replay, reddit = in_community(
        menus=[
            "engage-community-menu",
            "engage-unready-menu",
            "engage-community-saved-menu",
        ]
    )
    replay.variants["engage-unready-menu"] = xml("engage-community-menu").replace(
        'text="Save"', 'text=""'
    )
    observation = reddit.observe()
    taps, keys = len(replay.taps), len(replay.keys)

    assert reddit.set_saved(observation, True) == ActionResult()

    assert replay.taps[taps:] == [TITLE, "Save", TITLE, TITLE]
    assert replay.keys[keys:] == ["back", "back"]
    assert reddit.browsing_valid


def test_a_menu_without_save_is_unsupported_and_closed():
    replay, reddit = in_community()
    replay.variants["engage-community-menu"] = xml("engage-community-menu").replace(
        'text="Save"', 'text="Keep"'
    )
    observation = reddit.observe()
    taps = len(replay.taps)

    with pytest.raises(RedditError) as refused:
        reddit.set_saved(observation, True)

    assert refused.value.result.status == Status.UNSUPPORTED
    assert replay.taps[taps:] == [TITLE]
    assert replay.screen == "engage-community"
    assert reddit.browsing_valid


@pytest.mark.parametrize("size", SIZES)
def test_a_search_result_is_saved_through_the_post_menu_of_its_detail(size):
    replay, reddit = in_results(size)
    observation = reddit.observe()
    taps = len(replay.taps)

    assert reddit.act("save", observation) == ActionResult()

    assert replay.taps[taps:] == [
        title_label("search-text"),
        "Post menu",
        "Save",
        "Post menu",
        "Back",
    ]
    assert replay.screen == "search-text"
    assert reddit.observe().source_key == observation.source_key


@pytest.mark.parametrize(
    "menus,selected", [(("engage-detail-saved-menu",), True), (("post-menu",), False)]
)
def test_a_matching_state_on_a_search_result_only_visits_its_detail(menus, selected):
    replay, reddit = in_results(menus=menus)
    observation = reddit.observe()
    taps, keys = len(replay.taps), len(replay.keys)

    assert reddit.set_saved(observation, selected) == ActionResult()

    assert replay.taps[taps:] == [title_label("search-text"), "Post menu", "Back"]
    assert replay.keys[keys:] == ["back"]
    assert replay.screen == "search-text"


def test_a_detail_menu_that_still_shows_the_old_state_is_closed_and_reopened():
    replay, reddit = in_results(
        menus=["post-menu", "post-menu", "engage-detail-saved-menu"]
    )
    observation = reddit.observe()
    taps = len(replay.taps)

    assert reddit.set_saved(observation, True) == ActionResult()

    assert replay.taps[taps:] == [
        title_label("search-text"),
        "Post menu",
        "Save",
        "Post menu",
        "Post menu",
        "Back",
    ]
    assert replay.screen == "search-text"


def test_a_selection_other_than_true_or_false_is_refused_before_any_input():
    replay, reddit = in_community()
    observation = reddit.observe()
    taps = len(replay.taps)

    with pytest.raises(TypeError):
        reddit.set_saved(observation, "yes")

    assert len(replay.taps) == taps
