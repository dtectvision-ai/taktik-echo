"""Proof flows of milestone 3: a community feed opened by its name, a transition to the Posts
results of a search, and a search that finds nothing."""

import pytest
from unit.social_media.reddit.search import (
    ACCOUNT,
    COMMUNITY,
    EMPTY_QUERY,
    QUERY,
    browser,
    search_replay,
    started,
)

from taktik.core.shared.browsing import FeedEmpty
from taktik.core.social_media.reddit.services.browsing import feeds
from taktik.core.social_media.reddit.services.browsing.feeds import (
    CommunityFeed,
    SearchFeed,
)


def spy_components(flow, replay, reddit):
    """The components a search or community flow crosses, from the browser down to the app."""
    flow.spy(reddit, "RedditBrowser", "start", "transition", "observe")
    flow.spy(reddit.browser, "Reddit navigator", "start", "observe")
    flow.spy(CommunityFeed, "Community feed", "open")
    flow.spy(SearchFeed, "Search feed", "open")
    # The feeds call the search input by the names they imported, so the spies go there.
    flow.spy(feeds, "Search input", "open_community", "open_posts_results")
    flow.spy(replay.phone, "Phone", "tap", "select_keyboard", "enter_text")
    flow.spy(replay, "Reddit app (fake)", "click", "select_keyboard", "type_text")


def shown(observation):
    return {
        "workflow": observation.workflow,
        "community": observation.community,
        "username": observation.username,
        "title": observation.title[:24],
        "search_query": observation.post_context.get("search_query"),
    }


def test_a_community_feed_opens_by_its_name(proof_flow):
    flow = proof_flow("reddit-community-feed-by-name", actor="Platform code")
    replay = search_replay()
    reddit = browser(replay)
    spy_components(flow, replay, reddit)

    reddit.start(ACCOUNT, "subreddit", COMMUNITY)

    assert flow.record_outcome(shown(reddit.observe())) == {
        "workflow": "subreddit",
        "community": COMMUNITY,
        "username": "fixture_author_three",
        "title": "Kudekaf digob gubabo bik",
        "search_query": None,
    }


def test_a_transition_opens_the_posts_results_of_a_search(proof_flow):
    flow = proof_flow("reddit-transition-to-search-posts", actor="Platform code")
    replay, reddit = started("subreddit", COMMUNITY)
    spy_components(flow, replay, reddit)

    reddit.transition("search", QUERY)

    assert flow.record_outcome(shown(reddit.observe())) == {
        "workflow": "search",
        "community": COMMUNITY,
        "username": "",
        "title": "Fife fi dado'g kugekubed",
        "search_query": QUERY,
    }
    assert replay.screen == "search-posts"


def test_a_search_that_finds_nothing_raises_feed_empty(proof_flow):
    flow = proof_flow("reddit-empty-search", actor="Platform code")
    replay = search_replay()
    reddit = browser(replay)
    spy_components(flow, replay, reddit)
    reddit.start(ACCOUNT, "search", EMPTY_QUERY)
    taps = list(replay.taps)

    with pytest.raises(FeedEmpty) as raised:
        reddit.observe()

    assert flow.record_outcome(str(raised.value)) == (
        f"The Reddit search for {EMPTY_QUERY!r} found no posts."
    )
    assert replay.screen == "search-empty"
    assert replay.taps == taps
    assert reddit.browsing_valid
