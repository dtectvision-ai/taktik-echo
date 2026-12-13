"""Observe and advance in a search or a community: the selected post, its mapping, the empty search,
the transitions between the feeds, and recovery into the same feed."""

from dataclasses import replace

import pytest
from unit.social_media.reddit.home import SIZES, inputs
from unit.social_media.reddit.replay import CAPTURED_SIZE, xml
from unit.social_media.reddit.search import (
    COMMUNITY,
    EMPTY_QUERY,
    QUERY,
    keys_while_advancing,
    started,
)

from taktik.core.shared.browsing import PLATFORM_ACTIONS, FeedEmpty
from taktik.core.social_media.reddit.services.browsing.navigation import frame_travel
from taktik.core.social_media.reddit.services.browsing.version import RedditError
from taktik.core.social_media.reddit.ui.screen import read_screen

# The keys the captures show, in feed order; the replay skips a result its capture scroll cut.
SEARCH_KEYS = ["be32c0", "31b7ef", "0a5aaa", "5f90df", "743cc0"]
SUBREDDIT_KEYS = ["0e01c8", "3c95f0", "64783e", "53bad0"]


def short(keys):
    return [key[:6] for key in keys]


@pytest.mark.parametrize("size", SIZES)
def test_search_advances_through_its_results_in_feed_order(size):
    replay, reddit = started("search", QUERY, size=size)

    assert short(keys_while_advancing(reddit, 4)) == SEARCH_KEYS
    assert replay.screen == "search-posts-4"
    assert replay.taps[-1] == "Posts"


@pytest.mark.parametrize("size", SIZES)
def test_a_community_advances_through_its_posts_in_feed_order(size):
    replay, reddit = started("subreddit", COMMUNITY, size=size)

    assert short(keys_while_advancing(reddit, 3)) == SUBREDDIT_KEYS
    assert replay.screen == "subreddit-6"


def test_a_search_result_maps_its_title_community_age_and_counts():
    _, reddit = started("search", QUERY)
    observation = reddit.observe()

    assert observation.platform == "reddit"
    assert observation.workflow == "search"
    assert observation.community == "fixture_sub_27"
    assert observation.username == ""
    assert observation.title.startswith("Fife fi dado'g kugekubed")
    assert observation.caption == ""
    assert (observation.caption_type, observation.media_type) == ("unknown", "unknown")
    assert observation.like_count == 43673
    assert observation.post_context == {
        "score_label": "43,673 upvotes",
        "comment_count": 196,
        "available_actions": [
            "skip",
            "watch",
            "read_more",
            "save",
            "follow",
            "unfollow",
            "inspect_thread",
            "inspect_profile",
        ],
        "search_query": QUERY,
        "search_tab": "posts",
    }


def test_a_community_post_maps_its_author_flair_body_and_counts():
    _, reddit = started("subreddit", COMMUNITY)
    observation = reddit.observe()

    assert observation.workflow == "subreddit"
    assert observation.community == COMMUNITY
    assert observation.username == "fixture_author_three"
    assert observation.title.startswith("Kudekaf digob gubabo bike")
    assert observation.caption and observation.caption_type == "truncated"
    assert observation.media_type == "text"
    assert observation.like_count == 262
    assert observation.post_context == {
        "score_label": "262 upvotes",
        "comment_count": 231,
        "repost_count": 0,
        "translation_available": False,
        "flair": "Fukegugibi",
        "available_actions": [
            action
            for action in PLATFORM_ACTIONS["reddit"]
            if action != "not_interested"
        ],
        "vote": "none",
        "joined": False,
    }


def test_the_community_highlights_before_the_first_post_are_not_selected():
    _, reddit = started("subreddit", COMMUNITY)
    screen = read_screen(xml("subreddit"), CAPTURED_SIZE)

    assert [item.kind for item in screen.items[:2]] == ["highlights", "post"]
    assert reddit.observe().source_key.startswith("0e01c8")


def test_the_related_searches_between_two_results_are_passed_as_unknown_items():
    screen = read_screen(xml("search-posts-3"), CAPTURED_SIZE)
    before_module = screen.items[2]

    assert screen.passed(before_module.key) == ["unknown", "unknown"]
    assert screen.next_post(before_module.key).key.startswith("743cc0")


def test_a_search_result_that_starts_exactly_at_the_top_edge_is_not_on_screen():
    screen = read_screen(xml("search-posts-2"), CAPTURED_SIZE)
    flush, following, *_ = screen.items

    assert flush.bounds[1] == screen.viewport[1]
    assert screen.posts_within()[0] is following


def test_advance_scrolls_the_next_result_to_just_below_the_top_edge():
    replay, reddit = started("search", QUERY)

    reddit.advance()

    (gesture,) = replay.gestures
    start, end = gesture[0][1], gesture[-1][1]
    screen = read_screen(xml("search-posts"), CAPTURED_SIZE)
    upcoming = screen.items[2].bounds[1] - screen.viewport[1]
    assert upcoming - CAPTURED_SIZE[1] * 0.04 < start - end < upcoming


def test_framing_a_cut_result_brings_it_just_below_the_top_edge():
    """A result whose counts the bottom edge cuts is framed by a scroll that must leave it on
    screen, which a result exactly at the top edge is not."""
    screen = read_screen(xml("search-posts"), CAPTURED_SIZE)
    card = screen.next_post(screen.posts_within()[0].key)
    left, top, right, bottom = card.bounds
    travel = frame_travel(screen, card)

    framed = replace(card, bounds=(left, top - travel, right, bottom - travel))

    assert framed.starts_within(screen.viewport[1], screen.viewport[3])


@pytest.mark.parametrize("size", SIZES)
def test_a_search_that_finds_nothing_has_no_post_and_sends_no_input(size):
    replay, reddit = started("search", EMPTY_QUERY, size=size)
    before = inputs(replay)

    with pytest.raises(FeedEmpty, match="found no posts"):
        reddit.observe()
    with pytest.raises(FeedEmpty, match="found no posts"):
        reddit.advance()

    assert inputs(replay) == before
    assert reddit.browsing_valid


@pytest.mark.parametrize("size", SIZES)
def test_an_empty_search_transitions_to_a_search_with_results(size):
    replay, reddit = started("search", EMPTY_QUERY, size=size)

    reddit.transition("search", QUERY)

    assert replay.screen == "search-posts"
    assert short([reddit.observe().source_key]) == SEARCH_KEYS[:1]


@pytest.mark.parametrize(
    "workflow,target,screen",
    [
        ("search", QUERY, "search-posts"),
        ("subreddit", COMMUNITY, "subreddit"),
        ("home", "", "home-tabs"),
    ],
)
@pytest.mark.parametrize(
    "first,first_target",
    [("home", ""), ("search", QUERY), ("subreddit", COMMUNITY)],
)
@pytest.mark.parametrize("size", SIZES)
def test_a_transition_opens_the_other_feed_with_the_account_verified_again(
    first, first_target, workflow, target, screen, size
):
    replay, reddit = started(first, first_target, size=size)
    replay.taps.clear()

    reddit.transition(workflow, target)

    observation = reddit.observe()
    assert observation.workflow == workflow
    if (workflow, target) == (first, first_target):
        assert replay.taps == []
    else:
        assert "You" in replay.taps and replay.screen == screen
    assert reddit.browsing_valid


@pytest.mark.parametrize(
    "first,first_target,back_taps",
    [
        ("search", QUERY, ["Back"]),
        ("subreddit", COMMUNITY, ["Back", "Back"]),
    ],
)
@pytest.mark.parametrize("size", SIZES)
def test_a_transition_leaves_through_the_back_controls_and_never_the_back_key(
    first, first_target, back_taps, size
):
    replay, reddit = started(first, first_target, size=size)
    replay.taps.clear()

    reddit.transition("home")

    assert replay.taps == [*back_taps, "You", "Home"]
    assert replay.keys == []


@pytest.mark.parametrize("size", SIZES)
def test_a_transition_to_another_query_types_it_into_an_empty_field(size):
    replay, reddit = started("search", QUERY, size=size)

    reddit.transition("search", EMPTY_QUERY)

    assert replay.typed == EMPTY_QUERY
    with pytest.raises(FeedEmpty):
        reddit.observe()


def test_a_transition_with_another_tab_is_refused_before_any_input():
    replay, reddit = started("search", QUERY)
    before = inputs(replay)

    with pytest.raises(ValueError, match="Posts tab only"):
        reddit.transition("search", QUERY, search_tab="all")

    assert inputs(replay) == before


@pytest.mark.parametrize(
    "workflow,target,expected",
    [("search", QUERY, "search-posts"), ("subreddit", COMMUNITY, "subreddit")],
)
@pytest.mark.parametrize("size", SIZES)
def test_recover_reopens_the_same_feed_after_reddit_left_the_front(
    workflow, target, expected, size
):
    replay, reddit = started(workflow, target, size=size)
    reddit.advance()
    replay.running = False
    with pytest.raises(RedditError):
        reddit.advance()
    assert not reddit.browsing_valid
    replay.running = True
    replay.taps.clear()

    reddit.recover()

    assert reddit.browsing_valid
    assert reddit.observe().workflow == workflow
    assert replay.screen == expected
    assert replay.taps[-1] in {"Posts", f"r/{COMMUNITY}"}


@pytest.mark.parametrize("size", SIZES)
def test_recover_after_a_failed_transition_reports_the_feed_it_reopened(size):
    replay, reddit = started("search", QUERY, size=size)
    replay.variants["search-typed"] = xml("search-typed").replace(
        f"r/{COMMUNITY}", "r/fixture_sub_98"
    )
    with pytest.raises(RedditError, match=COMMUNITY):
        reddit.transition("subreddit", COMMUNITY)
    del replay.variants["search-typed"]

    reddit.recover()

    observation = reddit.observe()
    assert replay.screen == "subreddit"
    assert observation.workflow == "subreddit"
    assert "search_query" not in observation.post_context
    reddit.transition("search", QUERY)
    assert replay.screen == "search-posts"


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize(
    "workflow,target,feed",
    [("search", QUERY, "search-posts"), ("subreddit", COMMUNITY, "subreddit")],
)
def test_recover_closes_an_overlay_over_the_feed_before_leaving_it(
    size, workflow, target, feed
):
    replay, reddit = started(workflow, target, size=size)
    replay.screen = "community-menu"
    replay.returns["community-menu"] = feed

    reddit.recover()

    assert replay.keys == ["back"]
    assert replay.screen == feed
    assert reddit.observe().workflow == workflow


@pytest.mark.parametrize("size", SIZES)
def test_recover_of_an_empty_search_finds_it_empty_again(size):
    replay, reddit = started("search", EMPTY_QUERY, size=size)
    replay.running = False
    with pytest.raises(RedditError):
        reddit.observe()
    replay.running = True

    reddit.recover()

    assert replay.screen == "search-empty"
    with pytest.raises(FeedEmpty):
        reddit.advance()


def test_a_search_reached_with_another_query_in_its_field_is_not_its_feed():
    replay, reddit = started("search", QUERY)
    replay.variants["search-posts"] = xml("search-posts").replace(
        f'text="{QUERY}"', 'text="fixture other query"'
    )

    with pytest.raises(RedditError, match="no selectable post"):
        reddit.observe()
