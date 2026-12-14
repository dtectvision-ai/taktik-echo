"""inspect opens the post's media in the viewer and captures frames, and every visit ends in one
of three outcomes: the same post selected again, another post selected, or no feed."""

import io

import pytest
from lxml import etree
from PIL import Image
from unit.social_media.reddit.home import SIZES
from unit.social_media.reddit.inspection import (
    DETAIL_ORDER,
    TEXT_QUERY,
    THREAD_ORDER,
    in_community,
    in_results,
    media_replay,
    on_home,
    selected,
    sliding_in,
    thread_replay,
    title_label,
)
from unit.social_media.reddit.replay import CAPTURED_SIZE, xml

from taktik.core.shared.browsing import ActionResult
from taktik.core.shared.device.ui_dump import parse_bounds
from taktik.core.shared.phone_interaction import Status
from taktik.core.social_media.reddit.services.browsing.navigation import LEAVE_MOVES
from taktik.core.social_media.reddit.services.browsing.version import (
    RedditError,
    Refusal,
)
from taktik.core.social_media.reddit.ui.screen import read_screen


def formats(frames):
    return [Image.open(io.BytesIO(frame)).format for frame in frames]


def sizes(frames):
    return [Image.open(io.BytesIO(frame)).size for frame in frames]


def occurrence(observation):
    return int(observation.identity.split(":")[2])


@pytest.mark.parametrize("size", SIZES)
def test_the_gallery_opens_the_viewer_for_one_frame_of_its_image(size):
    replay, reddit = on_home(media_replay(size))
    observation = reddit.observe()

    report = reddit.inspect(observation, frame_count=3)

    assert (report["media_type"], report["title"]) == ("image", observation.title)
    assert report["author"] == "fixture_author_twentyone"
    assert formats(report["frames"]) == ["JPEG"]
    assert report["returned"] == "same_post"
    assert replay.screen == "home-album"


def test_a_frame_shows_only_the_part_of_the_content_no_overlay_covers():
    _replay, reddit = on_home(media_replay())

    report = reddit.inspect(reddit.observe())

    # The capture of `viewer-album`, (0, 142, 607, 1157), within the 1024 pixel box.
    assert sizes(report["frames"]) == [(607, 1015)]
    assert report["partial"] is True


def test_frames_wait_until_the_viewer_stops_sliding_in():
    replay = media_replay()
    replay.arriving["viewer-album"] = sliding_in("viewer-album", 138)
    _replay, reddit = on_home(replay)

    report = reddit.inspect(reddit.observe())

    assert sizes(report["frames"]) == [(607, 1015)]


def test_the_media_of_the_selected_post_is_what_opens_the_viewer():
    replay, reddit = on_home(media_replay())

    reddit.inspect(reddit.observe())

    left, top, right, bottom = selected("home-album").media_bounds
    x, y = replay.points[-2]
    assert left <= x < right and top <= y < bottom


def test_a_video_is_opened_above_the_middle_where_an_ended_one_shows_its_replay_control():
    replay, reddit = on_home(media_replay())
    reddit.advance()

    reddit.inspect(reddit.observe())

    left, top, right, bottom = selected("home-video").media_bounds
    x, y = replay.points[-2]
    assert left <= x < right and top <= y < top + (bottom - top) / 3


def test_a_video_gives_its_frames_apart_and_comes_back_to_the_same_post():
    replay, reddit = on_home(media_replay())
    reddit.advance()
    observation = reddit.observe()
    started = replay.now

    report = reddit.inspect(observation, frame_count=3, interval=0.5)

    assert observation.media_type == "video"
    assert (report["media_type"], len(report["frames"])) == ("video", 3)
    assert replay.now - started >= 1.0
    assert replay.screen == "home-video-back"
    assert report["returned"] == "same_post"


def test_the_frames_are_attached_to_later_observations_with_the_report():
    _replay, reddit = on_home(media_replay())
    reddit.advance()
    observation = reddit.observe()

    report = reddit.inspect(observation, frame_count=2)

    later = reddit.observe()
    assert later.frames == report["frames"]
    assert later.post_context["media_inspection"]["frames"] == 2


def test_an_advance_drops_what_the_inspection_retained():
    _replay, reddit = on_home(media_replay())
    reddit.inspect(reddit.observe())

    reddit.advance()

    later = reddit.observe()
    assert later.frames == []
    assert "media_inspection" not in later.post_context


def without_first_post(name):
    """The feed capture `name` without its first post, so that the post below it, whose media
    the bottom bar covers, is the first one the feed starts."""
    root = etree.fromstring(xml(name).encode("utf-8"))
    column = next(
        n for n in root.iter("node") if n.get("resource-id") == "feed_lazy_column"
    )
    column.remove(next(column.iterchildren("node")))
    return etree.tostring(root, encoding="unicode")


def test_media_drawn_below_the_viewport_is_scrolled_into_view_before_it_opens():
    replay = media_replay()
    replay.variants["home-album"] = without_first_post("home-album")
    _replay, reddit = on_home(replay)
    observation = reddit.observe()

    report = reddit.inspect(observation, frame_count=2)

    assert observation.media_type == "video"
    assert (report["media_type"], len(report["frames"])) == ("video", 2)
    assert report["returned"] == "same_post"


def lowered_feed(hierarchy, offset):
    """`hierarchy` with the content of its feed drawn `offset` pixels lower."""
    root = etree.fromstring(hierarchy.encode("utf-8"))
    column = next(
        n for n in root.iter("node") if n.get("resource-id") == "feed_lazy_column"
    )
    for node in (
        n for child in column.iterchildren("node") for n in child.iter("node")
    ):
        left, top, right, bottom = parse_bounds(node.get("bounds"))
        node.set("bounds", f"[{left},{top + offset}][{right},{bottom + offset}]")
    return etree.tostring(root, encoding="unicode")


def test_a_title_cut_to_a_sliver_is_scrolled_whole_into_view_before_its_tap():
    # As soak run 04 met on the device: the selected post's title showed 8 pixels above the
    # bottom bar, too thin a strip for the phone to tap, and it refused the tap.
    replay = media_replay()
    replay.variants["home-album"] = lowered_feed(without_first_post("home-album"), 19)
    replay.transitions["home-video", title_label("home-video")] = "viewer-video"
    shown = read_screen(replay.variants["home-album"], CAPTURED_SIZE)
    title = shown.posts_within()[0].title_bounds
    assert title[1] + 8 == shown.viewport[3]
    _replay, reddit = on_home(replay)
    observation = reddit.observe()

    with pytest.raises(Refusal, match="media viewer"):
        reddit.read_more(observation)

    assert len(replay.gestures) == 1
    assert replay.taps[-2:] == [title_label("home-video"), "Back"]
    assert reddit.browsing_valid


def test_a_post_without_media_is_unsupported_before_any_input():
    replay, reddit = in_community()
    taps = list(replay.taps)

    with pytest.raises(RedditError) as refused:
        reddit.inspect(reddit.observe())

    assert refused.value.result.status == Status.UNSUPPORTED
    assert replay.taps == taps
    assert reddit.browsing_valid


def test_a_search_result_opens_no_media_from_its_card():
    replay, reddit = in_results(TEXT_QUERY)
    taps = list(replay.taps)

    with pytest.raises(RedditError):
        reddit.inspect(reddit.observe())

    assert replay.taps == taps


@pytest.mark.parametrize("frames", [0, 11, 2.0])
def test_a_frame_count_outside_one_to_ten_is_refused(frames):
    _replay, reddit = on_home(media_replay())

    with pytest.raises(ValueError):
        reddit.inspect(reddit.observe(), frame_count=frames)


def test_coming_back_to_another_post_is_a_new_occurrence_and_an_advance():
    replay, reddit = on_home(media_replay())
    replay.transitions["viewer-album", "Back"] = "home-video"
    observation = reddit.observe()

    result = reddit.act("inspect", observation)

    assert result == ActionResult(advanced=True)
    later = reddit.observe()
    assert later.source_key != observation.source_key
    assert later.identity != observation.identity
    assert later.frames == []
    with pytest.raises(RedditError):
        reddit.act("skip", observation)
    assert reddit.browsing_valid


def test_coming_back_to_no_feed_returns_the_report_and_needs_recover():
    replay, reddit = on_home(thread_replay())
    for shown in THREAD_ORDER:
        replay.transitions[shown, "Back"] = "inbox"

    report = reddit.read_more(reddit.observe())

    assert report["returned"] == "off_feed"
    assert report["body"]
    assert not reddit.browsing_valid
    with pytest.raises(RedditError, match="Recover"):
        reddit.observe()
    replay.transitions["profile", "Home"] = "home-thread"
    reddit.recover()
    assert reddit.observe().title == selected("home-thread").post.title


def test_a_visit_refused_once_open_still_lands_on_another_post_as_a_new_occurrence():
    replay = media_replay()
    replay.transitions["home-album", title_label("home-album")] = "viewer-album"
    replay.transitions["viewer-album", "Back"] = "home-video"
    _replay, reddit = on_home(replay)
    observation = reddit.observe()

    with pytest.raises(RedditError) as refused:
        reddit.act("read_more", observation)

    assert refused.value.result.status == Status.UNSUPPORTED
    assert refused.value.returned == "other_post"
    later = reddit.observe()
    assert later.media_type == "video"
    assert occurrence(later) == occurrence(observation) + 1
    assert reddit.browsing_valid


def test_a_screen_without_a_back_control_is_left_with_the_back_key():
    replay, reddit = in_community()
    replay.transitions["post-menu", "Copy link"] = "post-menu"
    replay.returns["post-menu"] = "detail"

    link = reddit.copy_link(reddit.observe())

    assert replay.keys == ["back"]
    assert link.returned == "same_post"
    assert replay.screen == "subreddit-pinned"


def test_a_back_control_that_leaves_nothing_gives_way_to_the_back_key():
    replay, reddit = on_home(media_replay())
    replay.transitions["viewer-album", "Back"] = "viewer-album"
    replay.returns["viewer-album"] = "home-album"

    report = reddit.inspect(reddit.observe())

    assert replay.keys == ["back"]
    assert report["returned"] == "same_post"
    assert reddit.browsing_valid


def test_a_visit_that_cannot_leave_still_returns_its_report_and_needs_recover():
    replay, reddit = in_community()
    for shown in DETAIL_ORDER:
        replay.transitions[shown, "Back"] = shown
        replay.returns[shown] = shown

    report = reddit.read_more(reddit.observe())

    assert report["complete"]
    assert report["returned"] == "off_feed"
    assert not reddit.browsing_valid


def test_leaving_stops_after_its_moves_on_no_feed():
    replay, reddit = in_community()
    for shown in DETAIL_ORDER:
        replay.transitions[shown, "Back"] = "user-profile"
    taps = len(replay.taps)

    report = reddit.read_more(reddit.observe())

    assert replay.taps[taps:] == [
        title_label("subreddit-pinned"),
        *["Back"] * LEAVE_MOVES,
    ]
    assert replay.screen == "user-profile"
    assert report["returned"] == "off_feed"
    assert not reddit.browsing_valid


@pytest.mark.parametrize("visit", ["detail-3", "post-menu", "user-profile"])
def test_recover_leaves_the_screens_a_failed_visit_left_open(visit):
    replay, reddit = in_community()
    replay.screen = visit
    replay.returns["post-menu"] = "detail"

    reddit.recover()

    assert replay.screen == "subreddit-pinned"
    assert reddit.browsing_valid


def test_an_observation_of_another_post_is_refused_before_any_visit():
    replay, reddit = on_home(media_replay())
    observation = reddit.observe()
    reddit.advance()
    taps = list(replay.taps)

    with pytest.raises(RedditError):
        reddit.inspect(observation)

    assert replay.taps == taps
    assert reddit.browsing_valid
