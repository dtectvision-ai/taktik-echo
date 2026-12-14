"""Start verifies the account on the own profile, then selects a post of the For You feed."""

import pytest
from lxml import etree
from unit.social_media.reddit.home import (
    ACCOUNT,
    SIZES,
    browser,
    home_replay,
    inputs,
    started,
)
from unit.social_media.reddit.replay import MANIFEST, xml

from taktik.core.social_media.reddit.services.browsing.version import RedditError


def another_users_profile():
    """Synthetic variant of `profile`: the profile of `fixture_other`, where the bottom navigation
    offers You instead of showing it selected."""
    profile = xml("profile").replace("u/fixture_account", "u/fixture_other")
    root = etree.fromstring(profile.encode("utf-8"))
    (you,) = root.xpath('//node[@resource-id="bottom_nav_button"][@selected="true"]')
    you.set("selected", "false")
    you.set("clickable", "true")
    return etree.tostring(root, encoding="unicode")


NO_INPUT = {"taps": [], "gestures": 0, "keys": [], "launches": []}


@pytest.mark.parametrize("size", SIZES)
def test_start_reads_the_account_on_the_own_profile_and_returns_to_home(size):
    replay, reddit = started(size=size)

    assert inputs(replay) == {**NO_INPUT, "taps": ["You", "Home"]}
    assert reddit.browsing_valid
    assert reddit.observe().community == "fixture_sub_01"


@pytest.mark.parametrize(
    "account", ["fixture_account", "u/fixture_account", "Fixture_Account"]
)
def test_the_account_is_a_username_with_or_without_its_prefix_in_any_case(account):
    replay = home_replay()
    reddit = browser(replay)

    reddit.start(account, "home")

    assert reddit.observe().workflow == "home"


def test_another_account_stops_start_on_the_profile():
    replay = home_replay()
    reddit = browser(replay)

    with pytest.raises(RedditError, match="account"):
        reddit.start("fixture_other", "home")

    assert inputs(replay) == {**NO_INPUT, "taps": ["You"]}
    assert not reddit.browsing_valid
    with pytest.raises(RedditError):
        reddit.observe()


@pytest.mark.parametrize(
    "account,target", [("", ""), ("u/", ""), (ACCOUNT, "fixture_sub_01")]
)
def test_a_missing_account_or_a_home_target_is_refused_before_any_input(
    account, target
):
    replay = home_replay()

    with pytest.raises(ValueError):
        browser(replay).start(account, "home", target)

    assert inputs(replay) == NO_INPUT


@pytest.mark.parametrize("workflows", [set(), {"reels"}, {"home", "explore"}])
def test_only_the_home_search_and_subreddit_workflows_can_be_enabled(workflows):
    with pytest.raises(ValueError, match="Reddit supports Home, Search and Subreddit"):
        browser(home_replay(), workflows)


def test_another_build_is_refused_before_any_input():
    replay = home_replay()
    replay.version_code += 1

    with pytest.raises(RedditError, match=MANIFEST["version_name"]):
        browser(replay).start(ACCOUNT, "home")

    assert inputs(replay) == NO_INPUT


@pytest.mark.parametrize("size", SIZES)
def test_a_reddit_that_is_not_running_is_launched_through_its_catalog_entry(size):
    replay = home_replay(size=size)
    replay.running = False
    replay.loading_seconds = 3

    reddit = browser(replay)
    reddit.start(ACCOUNT, "home")

    assert replay.launches == [(MANIFEST["package"], MANIFEST["activity"])]
    assert replay.taps == ["You", "Home"]
    assert reddit.observe().community == "fixture_sub_01"


@pytest.mark.parametrize("size", SIZES)
def test_the_following_tab_is_left_for_the_for_you_feed(size):
    replay, reddit = started("following", size=size)

    assert replay.taps == ["You", "Home", "For You"]
    assert reddit.observe().community == "fixture_sub_19"


@pytest.mark.parametrize("size", SIZES)
def test_another_tab_is_left_through_the_bottom_navigation(size):
    replay, reddit = started("inbox", size=size)

    assert inputs(replay) == {**NO_INPUT, "taps": ["You", "Home"]}
    assert reddit.observe().community == "fixture_sub_19"


@pytest.mark.parametrize("size", SIZES)
def test_an_open_community_menu_gets_one_back_before_the_account_is_read(size):
    replay, reddit = started("community-menu", size=size)

    assert inputs(replay) == {**NO_INPUT, "taps": ["You", "Home"], "keys": ["back"]}
    assert reddit.observe().community == "fixture_sub_19"


@pytest.mark.parametrize("size", SIZES)
def test_a_full_screen_post_is_left_with_back_and_hidden_bars_are_revealed(size):
    replay, reddit = started("video-player", size=size)

    assert replay.keys == ["back"]
    assert len(replay.gestures) == 1
    assert replay.taps == ["You", "Home"]
    assert reddit.observe().community == "fixture_sub_19"


@pytest.mark.parametrize("size", SIZES)
def test_another_users_profile_gets_one_back_and_the_account_is_read_on_the_own_one(
    size,
):
    replay = home_replay("other-profile", size=size)
    replay.variants["other-profile"] = another_users_profile()
    replay.returns["other-profile"] = "feed-bars"
    reddit = browser(replay)

    reddit.start(ACCOUNT, "home")

    assert inputs(replay) == {**NO_INPUT, "taps": ["You", "Home"], "keys": ["back"]}
    assert reddit.browsing_valid


@pytest.mark.parametrize("size", SIZES)
def test_start_brings_a_post_cut_at_the_bottom_up_into_view(size):
    """Home on the profile returns to `feed-app-post`, whose one selectable post shows only its
    header and title."""
    replay = home_replay(size=size)
    replay.transitions["profile", "Home"] = "feed-app-post"

    browser(replay).start(ACCOUNT, "home")

    assert replay.screen == "feed-promoted"
    assert len(replay.gestures) == 1


@pytest.mark.parametrize("size", SIZES)
def test_hidden_bars_over_a_tall_app_post_get_a_flick_that_fits_beside_it(size):
    """In `feed-app-post` the bars are hidden and the app post leaves only a short strip of the
    feed free to flick in."""
    replay = home_replay("feed-app-post", size=size)
    replay.after_reveal["feed-app-post"] = "feed-bars"

    browser(replay).start(ACCOUNT, "home")

    assert len(replay.gestures) == 1
    assert replay.taps == ["You", "Home"]


def test_hidden_bars_that_one_flick_leaves_hidden_get_another_flick():
    replay = home_replay("video-player")
    replay.after_reveal = {"feed-after-back": "feed-video", "feed-video": "feed-bars"}

    browser(replay).start(ACCOUNT, "home")

    assert len(replay.gestures) == 2
    assert replay.taps == ["You", "Home"]


def test_bars_three_flicks_leave_hidden_come_back_with_reddit_started_afresh():
    replay = home_replay("video-player")
    replay.after_reveal = {}
    replay.restarted = "home-tabs"

    browser(replay).start(ACCOUNT, "home")

    assert len(replay.gestures) == 3
    assert replay.stops == [MANIFEST["package"]]
    assert replay.launches == [(MANIFEST["package"], MANIFEST["activity"])]
    assert replay.taps == ["You", "Home"]


def test_bars_that_never_come_back_stop_start_after_one_fresh_start():
    replay = home_replay("video-player")
    replay.after_reveal = {}
    reddit = browser(replay)

    with pytest.raises(RedditError, match="no way to its profile"):
        reddit.start(ACCOUNT, "home")

    assert len(replay.gestures) == 3
    assert len(replay.stops) == 1
    assert not replay.taps


def test_a_screen_that_one_back_does_not_leave_stops_start():
    replay = home_replay("video-player")
    replay.returns["video-player"] = "video-player"
    reddit = browser(replay)

    with pytest.raises(RedditError):
        reddit.start(ACCOUNT, "home")

    assert inputs(replay) == {**NO_INPUT, "keys": ["back"]}
    assert not reddit.browsing_valid
