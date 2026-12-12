"""inspect_thread reads the comments of the post detail with their depth, reports collapsed
comments and rows of more replies without expanding them, and never claims the whole thread."""

import pytest
from lxml import etree
from unit.social_media.reddit.home import SIZES
from unit.social_media.reddit.inspection import in_community, on_home, thread_replay
from unit.social_media.reddit.replay import xml

from taktik.core.social_media.reddit.services.browsing.inspection import COMMENT_LEAD
from taktik.core.social_media.reddit.ui.detail import Comment


def kinds(report):
    return [entry["kind"] for entry in report["comments"]]


@pytest.mark.parametrize("size", SIZES)
def test_nested_comments_are_read_in_thread_order_with_their_depth(size):
    replay, reddit = on_home(thread_replay(size))

    report = reddit.inspect_thread(reddit.observe(), max_posts=20, max_scrolls=8)

    shown = [(e["depth"], e.get("author")) for e in report["comments"]]
    assert shown == [
        (1, "fixture_author_twentysix"),
        (2, "fixture_author_twentyfive"),
        (3, "fixture_author_twentyseven"),
        (4, "fixture_author_twentyeight"),
        (5, "fixture_author_twentyseven"),
        (6, None),
        (5, None),
        (4, None),
        (3, "fixture_author_twentynine"),
    ]
    assert replay.screen == "home-thread"


def test_rows_of_more_replies_are_reported_and_never_tapped():
    replay, reddit = on_home(thread_replay())

    report = reddit.inspect_thread(reddit.observe(), max_posts=20, max_scrolls=8)

    more = [e for e in report["comments"] if e["kind"] == "more_replies"]
    assert [(e["label"], e["count"]) for e in more] == [
        ("1 more reply", 1),
        ("2 more replies", 2),
        ("2 more replies", 2),
    ]
    assert not any("more repl" in tap for tap in replay.taps)


def test_a_comment_longer_than_half_a_screen_is_read_whole():
    _replay, reddit = on_home(thread_replay())

    report = reddit.inspect_thread(reddit.observe(), max_posts=20, max_scrolls=8)

    (long,) = [
        e for e in report["comments"] if e["kind"] == "comment" and e["depth"] == 4
    ]
    assert long["body"].count("\n") == 4
    assert (long["score"], long["age"]) == (97, "2 days ago")
    assert report["partial_comments"] == 0


def without_first_rows(name, count):
    """The detail capture `name` scrolled past its first `count` rows, as a screen that shows
    comments of one depth only."""
    root = etree.fromstring(xml(name).encode("utf-8"))
    column = next(
        n for n in root.iter("node") if n.get("resource-id") == "feed_lazy_column"
    )
    for row in list(column.iterchildren("node"))[:count]:
        column.remove(row)
    return etree.tostring(root, encoding="unicode")


def test_a_row_of_more_replies_keeps_the_depth_an_earlier_screen_placed_it_at():
    replay = thread_replay()
    replay.variants["thread-6-scrolled"] = without_first_rows("thread-6", 3)
    replay.after_swipe["thread-6"] = "thread-6-scrolled"
    replay.transitions["thread-6-scrolled", "Back"] = "home-thread"
    _replay, reddit = on_home(replay)

    report = reddit.inspect_thread(reddit.observe(), max_posts=20, max_scrolls=8)

    more = [e["depth"] for e in report["comments"] if e["kind"] == "more_replies"]
    assert more == [6, 5, 4]


@pytest.mark.parametrize("size", SIZES)
def test_a_comment_the_screen_cuts_is_scrolled_to_the_top_of_the_viewport(size):
    _replay, reddit = on_home(thread_replay(size))
    scrolls = []
    scroll_up = reddit.browser._scroll_up

    def recorded(screen, travel=None):
        scrolls.append((screen, travel))
        scroll_up(screen, travel)

    reddit.browser._scroll_up = recorded

    reddit.inspect_thread(reddit.observe(), max_posts=20, max_scrolls=8)

    cut = [
        (screen, travel, first_cut(screen))
        for screen, travel in scrolls
        if first_cut(screen)
    ]
    assert len(cut) == 2
    for screen, travel, comment in cut:
        lead = screen.size[1] * COMMENT_LEAD
        assert travel == comment.top - screen.viewport[1] - lead


def first_cut(screen):
    return next(
        (r for r in screen.detail.rows if isinstance(r, Comment) and not r.complete),
        None,
    )


def test_the_end_of_what_the_detail_loaded_stops_the_reading():
    _replay, reddit = on_home(thread_replay())

    report = reddit.inspect_thread(reddit.observe(), max_posts=20, max_scrolls=12)

    assert report["stopped"] == "end"
    assert "complete" not in report


def test_collapsed_comments_are_reported_as_such():
    _replay, reddit = in_community()

    report = reddit.inspect_thread(reddit.observe(), max_posts=40, max_scrolls=7)

    collapsed = [e for e in report["comments"] if e["kind"] == "collapsed"]
    assert [(e["depth"], e["author"]) for e in collapsed] == [
        (7, "fixture_author_nineteen"),
        (7, "fixture_author_twenty"),
    ]


def test_the_comment_budget_stops_the_reading_and_bounds_the_report():
    _replay, reddit = in_community()

    report = reddit.inspect_thread(reddit.observe(), max_posts=3, max_scrolls=7)

    assert kinds(report) == ["comment"] * 3
    assert report["stopped"] == "max_posts"
    assert report["returned"] == "same_post"


def test_the_scroll_budget_stops_the_reading():
    replay, reddit = in_community()

    report = reddit.inspect_thread(reddit.observe(), max_posts=40, max_scrolls=2)

    assert (report["stopped"], report["scrolls"]) == ("max_scrolls", 2)
    assert len(replay.gestures) == 2


def test_by_default_four_scrolls_read_what_they_reach_and_the_report_is_retained():
    _replay, reddit = in_community()
    observation = reddit.observe()

    report = reddit.inspect_thread(observation)

    assert reddit.observe().post_context["thread_inspection"] == report
    assert (report["stopped"], report["scrolls"]) == ("max_scrolls", 4)
    assert kinds(report) == ["comment"] * 7


@pytest.mark.parametrize("max_posts", [0, -2, "10"])
def test_a_comment_budget_below_one_is_refused(max_posts):
    _replay, reddit = in_community()

    with pytest.raises(ValueError):
        reddit.inspect_thread(reddit.observe(), max_posts=max_posts)
