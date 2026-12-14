"""Search and community scenarios over the Reddit replay, on the captures of 2026-12-10.

Search Reddit on Home opens `search-entry`, the empty search field. The first typed text shows
`search-typed`, whose suggestions offer three communities. Send shows the All tab of the results,
`search-all` for the query and `search-empty-all` for the query that finds nothing; Posts shows
`search-posts` and `search-empty`.

The Posts captures follow each other in feed order, one capture scroll apart:
`search-posts`, then `search-posts-1` to `search-posts-4`, where a module of related searches
shows between two results. A capture scroll moved the feed further than the scroll of an advance,
so a result it left cut at the top edge is never selected in the replay.

The community suggestion opens `subreddit`, the feed of the community with its highlights module
first. Its captures follow each other the same way, `subreddit-1` to `subreddit-6`.

The Back control of the results returns to Home with its bars, `feed-bars`. The Back control of
the community returns to the search field it was opened from, and the Back control of the search
field returns to Home. A tap that opens the search field clears it, as the app does.
"""

from itertools import pairwise

from unit.social_media.reddit.home import home_replay
from unit.social_media.reddit.replay import CAPTURED_SIZE

from taktik.core.social_media.reddit.services.browsing import RedditBrowser

ACCOUNT = "fixture_account"
QUERY = "bagi"
EMPTY_QUERY = '"dofobegabifidu"'
COMMUNITY = "fixture_sub_27"
WORKFLOWS = ("home", "search", "subreddit")
SEARCH_ORDER = [
    "search-posts",
    "search-posts-1",
    "search-posts-2",
    "search-posts-3",
    "search-posts-4",
]
SUBREDDIT_ORDER = [
    "subreddit",
    "subreddit-1",
    "subreddit-2",
    "subreddit-3",
    "subreddit-4",
    "subreddit-5",
    "subreddit-6",
]
RESULTS = [*SEARCH_ORDER, "search-all", "search-empty-all", "search-empty"]


def search_replay(screen="home-tabs", *, size=CAPTURED_SIZE):
    replay = home_replay(screen, size=size)
    replay.after_swipe |= dict(pairwise(SEARCH_ORDER)) | dict(pairwise(SUBREDDIT_ORDER))
    replay.typing = {"search-entry": "search-typed"}
    replay.transitions |= {
        ("home-tabs", "Search Reddit"): "search-entry",
        ("feed-bars", "Search Reddit"): "search-entry",
        ("search-typed", "Send"): {
            QUERY: "search-all",
            EMPTY_QUERY: "search-empty-all",
        },
        ("search-all", "Posts"): "search-posts",
        ("search-empty-all", "Posts"): "search-empty",
        ("search-typed", f"r/{COMMUNITY}"): "subreddit",
        ("search-entry", "Back"): "feed-bars",
        ("search-typed", "Back"): "feed-bars",
    }
    for shown in RESULTS:
        replay.transitions[shown, "Back"] = "feed-bars"
    for shown in SUBREDDIT_ORDER:
        replay.transitions[shown, "Back"] = "search-typed"
    return replay


def browser(replay, workflows=WORKFLOWS):
    return RedditBrowser(replay.phone, set(workflows))


def started(workflow, target, *, size=CAPTURED_SIZE):
    """A browser that verified the fixture account and selected a post of the feed."""
    replay = search_replay(size=size)
    reddit = browser(replay)
    reddit.start(ACCOUNT, workflow, target)
    return replay, reddit


def keys_while_advancing(reddit, advances):
    keys = [reddit.observe().source_key]
    for _ in range(advances):
        reddit.advance()
        keys.append(reddit.observe().source_key)
    return keys
