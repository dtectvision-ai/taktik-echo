"""Open a search or a community from Home through the search field, typed with Taktik Keyboard.

These steps drive the `Reddit` navigator's own reads and inputs, as Facebook's search input does.
"""

from functools import partial

from taktik.core.shared.phone_interaction import TextField
from taktik.core.social_media.reddit.services.browsing.version import RedditError
from taktik.core.social_media.reddit.ui.constants import PACKAGE
from taktik.core.social_media.reddit.ui.labels import (
    COMMUNITY_PREFIX,
    POSTS_TAB,
    SEARCH,
    SEND,
)

# The search field and its Send control sit in this one scope of the search screen.
SEARCH_FIELD = TextField(PACKAGE, "middle_content")


def open_posts_results(reddit, query):
    """Send `query` from the search field and show the Posts tab of its results."""
    open_search_field(reddit)
    type_into_field(reddit, query, submit=partial(send, reddit, query))
    results = reddit._settled(
        lambda s: s.kind == "search_results" and s.query == query,
        "the Reddit search results",
    )
    if results.tab != POSTS_TAB:
        reddit._tap(results, POSTS_TAB)


def open_community(reddit, name):
    """Type the community `name` and open it from its suggestion."""
    open_search_field(reddit)
    type_into_field(reddit, name)
    suggested = reddit._settled(
        lambda s: s.kind == "search_entry" and s.query == name and suggestion(s, name),
        f"the community {COMMUNITY_PREFIX}{name} among the search suggestions",
    )
    reddit._tap(suggested, suggestion(suggested, name))


def open_search_field(reddit):
    """The empty search field, opened from For You and focused with Taktik Keyboard already
    selected."""
    screen = reddit._with_bars(
        reddit._settled(), lambda s: SEARCH in s.controls, "search"
    )
    reddit.guard.check()
    reddit.phone.select_keyboard().require()
    reddit._tap(screen, SEARCH)
    return reddit._settled(lambda s: s.kind == "search_entry", "the Reddit search")


def type_into_field(reddit, text, submit=None):
    reddit.guard.check()
    reddit.phone.enter_text(SEARCH_FIELD, text, submit=submit, typos=False).require()


def send(reddit, query):
    """Submit the typed query once the field still holds exactly it. Enter types a line break into
    this field, so Send submits it."""
    screen = reddit._snapshot()
    if screen.kind != "search_entry" or screen.query != query:
        raise RedditError("The Reddit search changed before it was sent.")
    reddit._tap(screen, SEND)


def suggestion(screen, name):
    """The label of the suggested community `name`, in whatever case Reddit shows it."""
    wanted = f"{COMMUNITY_PREFIX}{name}".casefold()
    return next(
        (label for label in screen.controls if label.casefold() == wanted), None
    )
