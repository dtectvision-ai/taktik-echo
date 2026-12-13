"""read_more opens the post detail from the post's title, reads the whole body down to its counts
row, and comes back to the same post, whose later observations carry the report."""

import pytest
from unit.social_media.reddit.home import SIZES
from unit.social_media.reddit.inspection import (
    DETAIL_ORDER,
    TEXT_QUERY,
    VIDEO_QUERY,
    in_community,
    in_results,
    selected,
)
from unit.social_media.reddit.replay import CAPTURED_SIZE, xml

from taktik.core.shared.browsing import ActionResult
from taktik.core.shared.phone_interaction import Status
from taktik.core.social_media.reddit.services.browsing.version import RedditError
from taktik.core.social_media.reddit.ui.screen import read_screen


def paragraphs(names):
    """Every paragraph the captures show, once, in order."""
    shown = (read_screen(xml(name), CAPTURED_SIZE).detail.paragraphs for name in names)
    return list(dict.fromkeys(p for screen in shown for p in screen))


@pytest.mark.parametrize("size", SIZES)
def test_the_whole_body_is_read_down_to_its_counts_row(size):
    replay, reddit = in_community(size)
    observation = reddit.observe()

    report = reddit.read_more(observation)

    assert report["body"].split("\n") == paragraphs(DETAIL_ORDER[:3])
    assert observation.caption_type == "truncated"
    assert report["body"].startswith("Bobid kufakoke,\n")
    assert (report["title"], report["flair"]) == (observation.title, "Gabofufebe")
    assert (report["complete"], report["scrolls"], report["returned"]) == (
        True,
        2,
        "same_post",
    )
    assert replay.screen == "subreddit-pinned"


def test_the_title_of_the_selected_post_opens_its_detail():
    replay, reddit = in_community()

    reddit.read_more(reddit.observe())

    left, top, right, bottom = selected("subreddit-pinned").title_bounds
    x, y = replay.points[-2]
    assert left <= x < right and top <= y < bottom
    assert replay.taps[-1] == "Back"


def test_a_body_still_running_after_the_scroll_budget_is_reported_incomplete():
    _replay, reddit = in_community()

    report = reddit.read_more(reddit.observe(), max_scrolls=1)

    assert (report["complete"], report["scrolls"]) == (False, 1)
    assert report["body"].split("\n") == paragraphs(DETAIL_ORDER[:2])


def test_the_report_is_attached_to_later_observations_of_the_same_post():
    _replay, reddit = in_community()
    observation = reddit.observe()

    report = reddit.read_more(observation)

    later = reddit.observe()
    assert later.source_key == observation.source_key
    assert later.post_context["text_inspection"] == report
    assert later.caption == observation.caption


def test_act_runs_read_more_and_tells_that_browsing_stayed_on_the_post():
    _replay, reddit = in_community()

    assert reddit.act("read_more", reddit.observe()) == ActionResult(advanced=False)
    assert "text_inspection" in reddit.observe().post_context


def test_a_search_result_opens_its_detail_from_its_title_band():
    replay, reddit = in_results(TEXT_QUERY)

    report = reddit.read_more(reddit.observe())

    assert report["title"] == reddit.observe().title
    assert report["body"].split("\n") == paragraphs(["detail-from-search"])
    assert (report["complete"], report["scrolls"]) == (True, 0)
    assert replay.screen == "search-text"


def test_a_search_result_that_opens_the_media_viewer_is_unsupported_after_coming_back():
    replay, reddit = in_results(VIDEO_QUERY)
    observation = reddit.observe()

    with pytest.raises(RedditError) as refused:
        reddit.read_more(observation)

    assert refused.value.result.status == Status.UNSUPPORTED
    assert replay.screen == "search-video"
    assert replay.taps[-1] == "Back"
    assert reddit.browsing_valid
    assert reddit.observe().source_key == observation.source_key


@pytest.mark.parametrize("max_scrolls", [-1, 1.5, True])
def test_a_scroll_budget_that_is_no_count_is_refused_before_any_input(max_scrolls):
    replay, reddit = in_community()
    taps = list(replay.taps)

    with pytest.raises(ValueError):
        reddit.read_more(reddit.observe(), max_scrolls=max_scrolls)

    assert replay.taps == taps
