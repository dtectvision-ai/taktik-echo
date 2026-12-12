"""Start opens a search or a community through the search field of Home, after verifying the account
on the own profile, and refuses a target it cannot type before any input."""

import pytest
from unit.social_media.reddit.home import SIZES, inputs
from unit.social_media.reddit.search import (
    ACCOUNT,
    COMMUNITY,
    EMPTY_QUERY,
    QUERY,
    browser,
    search_replay,
    started,
)

from taktik.core.shared.phone_interaction import InteractionError
from taktik.core.social_media.reddit.services.browsing.version import RedditError

NO_INPUT = {"taps": [], "gestures": 0, "keys": [], "launches": []}
SEARCH_TAPS = ["You", "Home", "Search Reddit", "Send", "Posts"]
COMMUNITY_TAPS = ["You", "Home", "Search Reddit", f"r/{COMMUNITY}"]


@pytest.mark.parametrize("size", SIZES)
def test_a_search_types_the_query_sends_it_and_opens_its_posts(size):
    replay, reddit = started("search", QUERY, size=size)

    assert inputs(replay) == {**NO_INPUT, "taps": SEARCH_TAPS}
    assert replay.typed == QUERY
    assert replay.screen == "search-posts"
    assert reddit.browsing_valid
    assert reddit.observe().workflow == "search"


@pytest.mark.parametrize("size", SIZES)
def test_a_community_is_typed_and_opened_from_its_suggestion(size):
    replay, reddit = started("subreddit", COMMUNITY, size=size)

    assert inputs(replay) == {**NO_INPUT, "taps": COMMUNITY_TAPS}
    assert replay.typed == COMMUNITY
    assert replay.screen == "subreddit"
    assert reddit.observe().community == COMMUNITY


@pytest.mark.parametrize("size", SIZES)
def test_a_community_name_in_another_case_opens_the_suggestion_reddit_shows(size):
    replay, reddit = started("subreddit", COMMUNITY.upper(), size=size)

    assert replay.taps[-1] == f"r/{COMMUNITY}"
    assert reddit.observe().community == COMMUNITY


@pytest.mark.parametrize(
    "workflow,target", [("search", QUERY), ("subreddit", COMMUNITY)]
)
@pytest.mark.parametrize("size", SIZES)
def test_taktik_keyboard_is_selected_before_the_search_field_is_opened(
    workflow, target, size
):
    replay = search_replay(size=size)
    selections_at_search_tap = []
    tap = replay.click

    def watched_tap(x, y):
        if replay.screen in {"home-tabs", "feed-bars"} and replay.taps[-1:] == ["Home"]:
            selections_at_search_tap.append(replay.keyboard_selections)
        tap(x, y)

    replay.click = watched_tap
    browser(replay).start(ACCOUNT, workflow, target)

    assert selections_at_search_tap == [1]


@pytest.mark.parametrize("size", SIZES)
def test_a_search_is_sent_only_with_exactly_the_query_in_its_field(size):
    replay = search_replay(size=size)
    type_text = replay.type_text
    replay.type_text = lambda text: type_text(text + "s")

    with pytest.raises(InteractionError):
        browser(replay).start(ACCOUNT, "search", QUERY)

    assert "Send" not in replay.taps


@pytest.mark.parametrize(
    "query",
    ["", " ", f" {QUERY}", f"{QUERY} ", f"{QUERY}\nmore", f"{QUERY}\tmore"],
)
def test_a_query_that_cannot_be_typed_on_one_line_is_refused_before_any_input(query):
    replay = search_replay()

    with pytest.raises(ValueError, match="query"):
        browser(replay).start(ACCOUNT, "search", query)

    assert inputs(replay) == NO_INPUT
    assert replay.keyboard_selections == 0


@pytest.mark.parametrize(
    "name",
    [
        "",
        f"r/{COMMUNITY}",
        "_fixture",
        "a",
        "fixture sub",
        "fixture-sub",
        "x" * 22,
        f"{COMMUNITY}\n",
    ],
)
def test_a_community_name_reddit_cannot_hold_is_refused_before_any_input(name):
    replay = search_replay()

    with pytest.raises(ValueError, match="community"):
        browser(replay).start(ACCOUNT, "subreddit", name)

    assert inputs(replay) == NO_INPUT


@pytest.mark.parametrize("tab", ["all", "communities", "media", "ask", "Posts"])
def test_a_search_tab_other_than_posts_is_refused_before_any_input(tab):
    replay = search_replay()

    with pytest.raises(ValueError, match="Posts tab only"):
        browser(replay).start(ACCOUNT, "search", QUERY, search_tab=tab)

    assert inputs(replay) == NO_INPUT


@pytest.mark.parametrize(
    "workflow,target", [("search", QUERY), ("subreddit", COMMUNITY)]
)
def test_a_workflow_that_was_not_enabled_is_refused_before_any_input(workflow, target):
    replay = search_replay()

    with pytest.raises(ValueError, match="not enabled"):
        browser(replay, ["home"]).start(ACCOUNT, workflow, target)

    assert inputs(replay) == NO_INPUT


@pytest.mark.parametrize("size", SIZES)
def test_a_community_reddit_does_not_suggest_stops_start_with_the_field_typed(size):
    replay = search_replay(size=size)
    reddit = browser(replay)

    with pytest.raises(RedditError, match="fixture_sub_99"):
        reddit.start(ACCOUNT, "subreddit", "fixture_sub_99")

    assert replay.taps == ["You", "Home", "Search Reddit"]
    assert not reddit.browsing_valid


@pytest.mark.parametrize("size", SIZES)
def test_another_account_stops_a_search_on_the_profile_before_the_search_field(size):
    replay = search_replay(size=size)
    reddit = browser(replay)

    with pytest.raises(RedditError, match="account"):
        reddit.start("fixture_other", "search", QUERY)

    assert replay.taps == ["You"]
    assert replay.keyboard_selections == 0


@pytest.mark.parametrize("size", SIZES)
def test_a_search_that_finds_nothing_starts_on_its_empty_posts(size):
    replay, reddit = started("search", EMPTY_QUERY, size=size)

    assert inputs(replay) == {**NO_INPUT, "taps": SEARCH_TAPS}
    assert replay.screen == "search-empty"
    assert reddit.browsing_valid


@pytest.mark.parametrize("workflow", ["search", "subreddit"])
def test_a_target_that_is_not_text_is_refused_before_any_input(workflow):
    replay = search_replay()

    with pytest.raises(TypeError, match="text"):
        browser(replay).start(ACCOUNT, workflow, 7)

    assert inputs(replay) == NO_INPUT
