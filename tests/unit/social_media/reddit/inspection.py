"""Inspection scenarios over the Reddit replay, on the captures of 2026-12-11 and 2026-12-12.

- A community feed, `subreddit-pinned`, selects a pinned text post whose body the feed cuts. Its
  title opens `detail`, whose captures follow each other one scroll apart, `detail-1` to
  `detail-7`: the body over three screens, a promoted post, then comments down to the eighth
  level, with two collapsed comments in `detail-7`. The author line opens `user-profile` though
  no clickable node marks it, as on the capture phone, and the profile's
  Back returns to `detail`. Post menu opens `post-menu`, whose Copy link returns to `detail`
  with a share link on the clipboard. Back on a detail returns to the community feed unchanged,
  and Back on the community returns to the search suggestions.
- Home, `home-album`, selects an album post; its gallery opens `viewer-album`, and Back returns
  to `home-album`. A scroll leads to `home-video`, a video post whose video opens
  `viewer-video`; Back returns to `home-video-back`, the same post scrolled to the top. A scroll
  from there leads to `home-image`, an image post, with `viewer-image` and `home-image-back` the
  same way.
- Home, `home-thread`, selects another album post whose title opens `thread`, followed one scroll
  apart by `thread-1` to `thread-6`: its body, a promoted post, comments down to the fifth level
  with one longer than half a screen, and three rows of more replies in `thread-6`. Back returns
  to `home-thread`.
- The Posts results of `TEXT_QUERY`, `search-text`, open `detail-from-search` from the first card,
  followed by `detail-from-search-1`, and Back returns to the results. The results of
  `VIDEO_QUERY`, `search-video`, open the media viewer `viewer-search-video` from their first card,
  a video post, and Back returns to them.

The community is reached the way milestone 3 reaches one, through a search suggestion: the
suggestions capture is played with its first community renamed to the captured one. No capture
shows a visit that comes back to another post or to no feed, so the tests of those outcomes route
the Back of a captured visit to a captured feed or to the Inbox. The renamed community and those
routings are the synthetic parts of these scenarios, besides the variants that single tests build
from a capture.
"""

from itertools import pairwise

from lxml import etree
from unit.social_media.reddit.home import ACCOUNT, home_replay
from unit.social_media.reddit.replay import CAPTURED_SIZE, tapped_label, xml
from unit.social_media.reddit.search import COMMUNITY as SUGGESTED
from unit.social_media.reddit.search import search_replay

from taktik.core.shared.device.ui_dump import parse_bounds
from taktik.core.social_media.reddit.services.browsing import RedditBrowser
from taktik.core.social_media.reddit.ui.screen import read_screen

COMMUNITY = "fixture_sub_33"
TEXT_QUERY = "kabibu kod fukifa"
VIDEO_QUERY = "fode"
SHARE_LINK = f"https://www.reddit.com/r/{COMMUNITY}/s/Fx7Kq2Lm9P"
# Reddit opens the author's profile from the header's metadata, which no clickable node marks.
AUTHOR_LINE = "post_metadata"
WORKFLOWS = ("home", "search", "subreddit")
DETAIL_ORDER = ["detail", *(f"detail-{n}" for n in range(1, 8))]
THREAD_ORDER = ["thread", *(f"thread-{n}" for n in range(1, 7))]
SEARCH_DETAIL_ORDER = ["detail-from-search", "detail-from-search-1"]


def selected(screen):
    """The post a session started on `screen` selects: the first one the feed starts."""
    return read_screen(xml(screen), CAPTURED_SIZE).posts_within()[0]


def label_at(screen, rect):
    """The label the replay gives a tap in the middle of `rect` on the capture `screen`."""
    return tapped_label(xml(screen), (rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2)


def title_label(screen):
    return label_at(screen, selected(screen).title_bounds)


def media_label(screen):
    return label_at(screen, selected(screen).media_bounds)


def chained(replay, order, source):
    """Captures one scroll apart, each returning to `source` on Back."""
    replay.after_swipe |= dict(pairwise(order))
    for shown in order:
        replay.transitions[shown, "Back"] = source


def community_replay(size=CAPTURED_SIZE):
    replay = search_replay(size=size)
    replay.variants["search-typed"] = xml("search-typed").replace(
        f"r/{SUGGESTED}", f"r/{COMMUNITY}"
    )
    replay.transitions |= {
        ("search-typed", f"r/{COMMUNITY}"): "subreddit-pinned",
        ("subreddit-pinned", title_label("subreddit-pinned")): "detail",
        ("detail", AUTHOR_LINE): "user-profile",
        ("user-profile", "Back"): "detail",
        ("detail", "Post menu"): "post-menu",
        ("post-menu", "Copy link"): "detail",
        ("subreddit-pinned", "Back"): "search-typed",
    }
    replay.copies[("post-menu", "Copy link")] = SHARE_LINK
    replay.touch_targets["detail"] = (AUTHOR_LINE,)
    chained(replay, DETAIL_ORDER, "subreddit-pinned")
    return replay


def media_replay(size=CAPTURED_SIZE):
    replay = feed_replay("home-album", size)
    replay.after_swipe |= {"home-album": "home-video", "home-video-back": "home-image"}
    for feed, viewer, back in (
        ("home-album", "viewer-album", "home-album"),
        ("home-video", "viewer-video", "home-video-back"),
        ("home-image", "viewer-image", "home-image-back"),
    ):
        replay.transitions[feed, media_label(feed)] = viewer
        replay.transitions[viewer, "Back"] = back
    return replay


def sliding_in(name, offset):
    """The viewer `name` while it slides in from the right, `offset` pixels short of its place,
    as a read on the capture phone once caught it: a node that starts on screen is cut at its
    right edge, and one that starts beyond it keeps its bounds."""
    width = CAPTURED_SIZE[0]
    root = etree.fromstring(xml(name).encode("utf-8"))
    viewer = next(n for n in root.iter("node") if n.get("resource-id") == "fbp_screen")
    for node in viewer.iter("node"):
        left, top, right, bottom = parse_bounds(node.get("bounds"))
        left, right = left + offset, right + offset
        if left < width:
            right = min(right, width)
        node.set("bounds", f"[{left},{top}][{right},{bottom}]")
    return etree.tostring(root, encoding="unicode")


def thread_replay(size=CAPTURED_SIZE):
    replay = feed_replay("home-thread", size)
    replay.transitions["home-thread", title_label("home-thread")] = "thread"
    chained(replay, THREAD_ORDER, "home-thread")
    return replay


def feed_replay(screen, size):
    """Home on `screen`, which the own profile returns to."""
    replay = home_replay(screen, size=size)
    replay.transitions |= {(screen, "You"): "profile", ("profile", "Home"): screen}
    return replay


def results_replay(size=CAPTURED_SIZE):
    replay = search_replay(size=size)
    replay.transitions["search-typed", "Send"] |= {
        TEXT_QUERY: "search-text",
        VIDEO_QUERY: "search-video",
    }
    replay.transitions |= {
        ("search-text", title_label("search-text")): "detail-from-search",
        ("search-video", title_label("search-video")): "viewer-search-video",
        ("viewer-search-video", "Back"): "search-video",
    }
    chained(replay, SEARCH_DETAIL_ORDER, "search-text")
    return replay


def browser(replay):
    return RedditBrowser(replay.phone, set(WORKFLOWS))


def in_community(size=CAPTURED_SIZE):
    replay = community_replay(size)
    reddit = browser(replay)
    reddit.start(ACCOUNT, "subreddit", COMMUNITY)
    return replay, reddit


def on_home(replay):
    reddit = browser(replay)
    reddit.start(ACCOUNT, "home")
    return replay, reddit


def in_results(query, size=CAPTURED_SIZE):
    replay = results_replay(size)
    reddit = browser(replay)
    reddit.start(ACCOUNT, "search", query)
    return replay, reddit
