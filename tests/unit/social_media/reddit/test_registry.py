"""Reddit is registered with what milestone 5 supports, and observations can carry its fields."""

from dataclasses import fields

from taktik.core.shared.browsing import (
    ACTIONS,
    PLATFORM_ACTIONS,
    PLATFORM_WORKFLOWS,
    PostObservation,
)
from taktik.core.shared.platform_browser import PlatformBrowser
from taktik.core.social_media.reddit.services.browsing import Reddit, RedditBrowser
from taktik.core.social_media.reddit.services.browsing.version import RedditError


def test_reddit_offers_the_home_search_and_subreddit_workflows():
    assert PLATFORM_WORKFLOWS["reddit"] == ["home", "search", "subreddit"]


def test_reddit_offers_every_shared_action_downvote_and_the_two_inspections():
    assert PLATFORM_ACTIONS["reddit"] == [
        *ACTIONS,
        "downvote",
        "inspect_thread",
        "inspect_profile",
    ]
    assert "downvote" not in ACTIONS


def test_an_observation_carries_a_title_and_a_community_that_default_to_none():
    names = [field.name for field in fields(PostObservation)]
    assert names[-2:] == ["title", "community"]
    observation = PostObservation(username="", caption="", identity="", workflow="")
    assert (observation.title, observation.community) == (None, None)


def test_the_reddit_browser_is_a_platform_browser_named_reddit():
    assert issubclass(RedditBrowser, PlatformBrowser)
    assert (RedditBrowser.name, RedditBrowser.error_type) == ("reddit", RedditError)
    assert Reddit is not RedditBrowser
