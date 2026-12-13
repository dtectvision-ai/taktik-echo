"""`follow` joins and `unfollow` leaves the community that owns the post: in the community's own
feed through its membership control, elsewhere through the community the post's detail opens."""

import pytest
from unit.social_media.reddit.engagement import (
    COMMUNITY,
    COMMUNITY_ICON,
    JOIN,
    LEAVE,
    MOVED_RESULT_TITLE,
    browser,
    community_replay,
    in_community,
    on_home,
    search_membership_replay,
    searched,
)
from unit.social_media.reddit.home import ACCOUNT, SIZES
from unit.social_media.reddit.inspection import title_label
from unit.social_media.reddit.replay import xml

from taktik.core.shared.browsing import ActionResult
from taktik.core.shared.phone_interaction import Status
from taktik.core.social_media.reddit.services.browsing.version import RedditError
from taktik.core.social_media.reddit.ui.screen import read_screen

HOME_TITLE = title_label("engage-home")


def inputs(replay):
    return (len(replay.taps), len(replay.gestures), len(replay.keys))


@pytest.mark.parametrize("size", SIZES)
def test_follow_in_the_community_joins_it_and_backs_out_of_the_welcome_sheet(size):
    replay, reddit = in_community(size)
    observation = reddit.observe()
    assert observation.post_context["joined"] is False
    taps, keys = len(replay.taps), len(replay.keys)

    assert reddit.act("follow", observation) == ActionResult()

    assert replay.taps[taps:] == [JOIN]
    assert replay.keys[keys:] == ["back"]
    assert replay.screen == "engage-community-joined"
    later = reddit.observe()
    assert (later.source_key, later.post_context["joined"]) == (
        observation.source_key,
        True,
    )


@pytest.mark.parametrize("size", SIZES)
def test_unfollow_in_the_community_leaves_it_once_the_dialog_is_confirmed(size):
    replay, reddit = in_community(size)
    replay.screen = "engage-community-joined"
    observation = reddit.observe()
    taps = len(replay.taps)

    assert reddit.act("unfollow", observation) == ActionResult()

    assert replay.taps[taps:] == [LEAVE, "Leave"]
    assert replay.screen == "engage-community"
    assert reddit.observe().post_context["joined"] is False


@pytest.mark.parametrize("size", SIZES)
def test_once_the_header_went_under_the_toolbar_the_toolbar_control_joins(size):
    replay, reddit = in_community(size)
    toolbar_joined = xml("engage-community-toolbar").replace(JOIN, LEAVE)
    replay.variants["engage-toolbar-joined"] = toolbar_joined
    replay.transitions["engage-community-toolbar", JOIN] = "engage-welcome-sheet"
    replay.returns["engage-welcome-sheet"] = "engage-toolbar-joined"
    replay.touch_targets["engage-community-toolbar"] = (JOIN,)
    replay.screen = "engage-community-toolbar"
    left, top, right, bottom = read_screen(replay.displayed(), size).membership.bounds
    observation = reddit.observe()

    assert reddit.follow(observation) == ActionResult()

    x, y = replay.points[-1]
    assert left <= x < right and top <= y < bottom
    assert reddit.observe().source_key == observation.source_key


@pytest.mark.parametrize(
    "screen,action",
    [("engage-community", "unfollow"), ("engage-community-joined", "follow")],
)
def test_a_matching_membership_in_the_community_sends_no_input(screen, action):
    replay, reddit = in_community()
    replay.screen = screen
    observation = reddit.observe()
    before = inputs(replay)

    assert reddit.act(action, observation) == ActionResult()

    assert inputs(replay) == before


def test_a_join_the_rereads_never_show_is_uncertain():
    replay, reddit = in_community()
    replay.transitions["engage-community", JOIN] = "engage-community"
    observation = reddit.observe()

    with pytest.raises(RedditError) as uncertain:
        reddit.follow(observation)

    assert uncertain.value.result.status == Status.UNCERTAIN
    assert replay.taps.count(JOIN) == 1
    assert not reddit.browsing_valid


@pytest.mark.parametrize("size", SIZES)
def test_on_home_the_detail_opens_the_community_which_is_joined_and_left_behind(size):
    replay, reddit = on_home(size)
    observation = reddit.observe()
    assert "joined" not in observation.post_context
    taps, keys = len(replay.taps), len(replay.keys)

    assert reddit.act("follow", observation) == ActionResult()

    assert replay.taps[taps:] == [HOME_TITLE, COMMUNITY_ICON, JOIN, "Back", "Back"]
    assert replay.keys[keys:] == ["back"]
    assert replay.screen == "engage-home"
    assert reddit.observe().source_key == observation.source_key


@pytest.mark.parametrize("size", SIZES)
def test_on_a_search_result_the_detail_opens_the_community_which_is_joined_and_left_behind(
    size,
):
    replay, reddit = searched(search_membership_replay(size))
    observation = reddit.observe()
    taps, keys = len(replay.taps), len(replay.keys)

    assert reddit.act("follow", observation) == ActionResult()

    assert replay.taps[taps:] == [
        MOVED_RESULT_TITLE,
        COMMUNITY_ICON,
        JOIN,
        "Back",
        "Back",
    ]
    assert replay.keys[keys:] == ["back"]
    assert replay.screen == "search-text"
    assert reddit.observe().source_key == observation.source_key


def test_on_a_search_result_unfollow_leaves_the_community_the_detail_opens():
    replay, reddit = searched(search_membership_replay())
    replay.transitions["detail-from-search", COMMUNITY_ICON] = (
        "engage-home-community-joined"
    )
    observation = reddit.observe()
    taps = len(replay.taps)

    assert reddit.unfollow(observation) == ActionResult()

    assert replay.taps[taps:] == [
        MOVED_RESULT_TITLE,
        COMMUNITY_ICON,
        LEAVE,
        "Leave",
        "Back",
        "Back",
    ]
    assert replay.screen == "search-text"


def test_on_home_unfollow_leaves_the_community_the_detail_opens():
    replay, reddit = on_home()
    replay.transitions["engage-home-detail", COMMUNITY_ICON] = (
        "engage-home-community-joined"
    )
    observation = reddit.observe()
    taps = len(replay.taps)

    assert reddit.unfollow(observation) == ActionResult()

    assert replay.taps[taps:] == [
        HOME_TITLE,
        COMMUNITY_ICON,
        LEAVE,
        "Leave",
        "Back",
        "Back",
    ]
    assert replay.screen == "engage-home"


def test_on_home_a_matching_membership_only_visits_the_community():
    replay, reddit = on_home()
    replay.transitions["engage-home-detail", COMMUNITY_ICON] = (
        "engage-home-community-joined"
    )
    observation = reddit.observe()
    taps = len(replay.taps)

    assert reddit.follow(observation) == ActionResult()

    assert replay.taps[taps:] == [HOME_TITLE, COMMUNITY_ICON, "Back", "Back"]


def test_on_home_a_community_page_of_another_community_fails_without_joining():
    replay, reddit = on_home()
    replay.variants["engage-home-community"] = xml("engage-home-community").replace(
        COMMUNITY, "fixture_sub_41"
    )
    observation = reddit.observe()

    with pytest.raises(RedditError, match="another community"):
        reddit.follow(observation)

    assert JOIN not in replay.taps
    assert not reddit.browsing_valid


@pytest.mark.parametrize("action", ["follow", "unfollow"])
def test_a_post_of_a_user_profile_is_unsupported_before_any_input(action):
    replay, reddit = on_home()
    replay.variants["engage-home"] = xml("engage-home").replace(
        f"From {COMMUNITY}, Posted", "From u/fixture_author_thirtysix, Posted"
    )
    observation = reddit.observe()
    before = inputs(replay)

    assert action not in observation.post_context["available_actions"]
    with pytest.raises(RedditError) as refused:
        reddit.act(action, observation)

    assert refused.value.result.status == Status.UNSUPPORTED
    assert inputs(replay) == before
    assert reddit.browsing_valid


def test_starting_a_community_whose_alerts_sheet_shows_backs_out_of_the_sheet():
    replay = community_replay()
    replay.transitions["search-typed", f"r/{COMMUNITY}"] = "engage-alerts-sheet"
    replay.returns["engage-alerts-sheet"] = "engage-community-joined"
    reddit = browser(replay)

    reddit.start(ACCOUNT, "subreddit", COMMUNITY)

    assert replay.keys[-1] == "back"
    assert reddit.observe().post_context["joined"] is True
