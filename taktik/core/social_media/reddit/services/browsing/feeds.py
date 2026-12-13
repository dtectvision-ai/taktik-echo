"""The feeds Reddit browses, one per workflow: the target each accepts, the screen that shows it,
how it opens from For You, what it adds to an observation's context, and how its posts engage.

`refuses` holds the actions every post of the feed refuses before any input. `shows_votes` tells
that its posts show their vote control, `long_press_menu` that a long press on a post's title opens
the post's menu, and `shows_membership` that the feed shows the Join or Leave control of the
community its posts belong to.
"""

import re
from dataclasses import dataclass
from typing import ClassVar

from taktik.core.social_media.reddit.services.browsing.search_input import (
    open_community,
    open_posts_results,
)
from taktik.core.social_media.reddit.ui.labels import COMMUNITY_PREFIX, POSTS_TAB

# The only search tab browsing supports, as the public contract names it.
SEARCH_TAB = "posts"
# Reddit community names: letters, digits and underscores, at most 21, the first no underscore.
COMMUNITY_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_]{1,20}")


@dataclass(frozen=True)
class HomeFeed:
    """The For You feed of Home, where every start passes on its way from the profile."""

    target: str = ""
    workflow: ClassVar[str] = "home"
    refuses: ClassVar[frozenset[str]] = frozenset()
    shows_votes: ClassVar[bool] = True
    long_press_menu: ClassVar[bool] = True
    shows_membership: ClassVar[bool] = False

    def __post_init__(self):
        if self.target:
            raise ValueError("Reddit Home takes no target.")

    def shows(self, screen):
        return screen.kind == "feed"

    def open(self, reddit):
        pass

    def context(self):
        return {}


@dataclass(frozen=True)
class SearchFeed:
    """The Posts results of the query `target`."""

    target: str
    workflow: ClassVar[str] = "search"
    # A result card shows no vote control and opens its media only through its detail, and Show
    # fewer posts like this is a Home entry.
    refuses: ClassVar[frozenset[str]] = frozenset(
        {"like", "downvote", "inspect", "not_interested"}
    )
    shows_votes: ClassVar[bool] = False
    long_press_menu: ClassVar[bool] = False
    shows_membership: ClassVar[bool] = False

    def __post_init__(self):
        if not usable_query(self.target):
            raise ValueError(
                "A Reddit search needs a query on one line, without surrounding spaces."
            )

    def shows(self, screen):
        return (
            screen.kind == "search_results"
            and screen.query == self.target
            and screen.tab == POSTS_TAB
        )

    def open(self, reddit):
        open_posts_results(reddit, self.target)

    def context(self):
        return {"search_query": self.target, "search_tab": SEARCH_TAB}


@dataclass(frozen=True)
class CommunityFeed:
    """The own feed of the community named `target`, without its `r/` prefix."""

    target: str
    workflow: ClassVar[str] = "subreddit"
    refuses: ClassVar[frozenset[str]] = frozenset({"not_interested"})
    shows_votes: ClassVar[bool] = True
    long_press_menu: ClassVar[bool] = True
    shows_membership: ClassVar[bool] = True

    def __post_init__(self):
        if not COMMUNITY_NAME.fullmatch(self.target):
            raise ValueError(
                f"A Reddit community is named without its {COMMUNITY_PREFIX} prefix, "
                "in letters, digits and underscores."
            )

    def shows(self, screen):
        return (
            screen.kind == "subreddit"
            and (screen.community or "").casefold() == self.target.casefold()
        )

    def open(self, reddit):
        open_community(reddit, self.target)

    def context(self):
        return {}


FEEDS = {feed.workflow: feed for feed in (HomeFeed, SearchFeed, CommunityFeed)}


def feed_of(workflow, target):
    """The feed of `workflow` and `target`, refused before any input when it cannot be one."""
    if workflow not in FEEDS:
        raise ValueError("Reddit supports Home, Search and Subreddit.")
    if not isinstance(target, str):
        raise TypeError("A Reddit target is text.")
    return FEEDS[workflow](target)


def usable_query(query):
    return bool(query) and query.strip() == query and query.isprintable()
