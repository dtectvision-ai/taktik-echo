"""inspect opens the post's media in the viewer and captures frames, and every visit ends in one
of three outcomes: the same post selected again, another post selected, or no feed."""

import io

import pytest
from PIL import Image
from unit.social_media.reddit.home import SIZES
from unit.social_media.reddit.inspection import (
    TEXT_QUERY,
    THREAD_ORDER,
    in_community,
    in_results,
    media_replay,
    on_home,
    selected,
    sliding_in,
    thread_replay,
)

from taktik.core.shared.browsing import ActionResult
from taktik.core.shared.phone_interaction import Status
from taktik.core.social_media.reddit.services.browsing.version import RedditError


def formats(frames):
    return [Image.open(io.BytesIO(frame)).format for frame in frames]


def sizes(frames):
    return [Image.open(io.BytesIO(frame)).size for frame in frames]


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
