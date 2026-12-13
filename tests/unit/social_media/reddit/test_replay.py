"""The Reddit replay answers what the capture phone answered, through the real Phone."""

import pytest
from lxml import etree
from unit.social_media.reddit.replay import (
    CAPTURED_SIZE,
    LAUNCHER,
    MANIFEST,
    Replay,
    tapped_label,
    xml,
)

from taktik.core.shared.phone_interaction import AppInfo, ForegroundApp
from taktik.core.shared.ui.geometry import bounds
from taktik.core.social_media.reddit.ui.votes import read_vote

SIZES = [CAPTURED_SIZE, (540, 1170), (1440, 3120)]
PINNED = AppInfo(
    MANIFEST["package"], True, MANIFEST["version_name"], MANIFEST["version_code"]
)


def feed(replay):
    root = etree.fromstring(replay.phone.read("hierarchy").encode("utf-8"))
    (column,) = root.xpath('//node[@resource-id="feed_lazy_column"]')
    return bounds(column)


def test_a_capture_is_read_unchanged_at_the_captured_size():
    replay = Replay()
    assert replay.phone.read("hierarchy") == xml("home")
    assert replay.phone.read("size") == CAPTURED_SIZE


def test_the_foreground_app_is_the_captured_launcher_activity():
    assert Replay().phone.foreground_app() == ForegroundApp(
        MANIFEST["package"], MANIFEST["activity"]
    )


def test_the_installed_build_is_the_captured_build():
    replay = Replay()
    assert replay.phone.app_info(MANIFEST["package"]) == PINNED
    assert not replay.launches


@pytest.mark.parametrize(
    "field,value,expected",
    [
        (
            "version_name",
            "2026.48.3",
            AppInfo(PINNED.package, True, "2026.48.3", 2648040),
        ),
        ("version_code", 2648041, AppInfo(PINNED.package, True, "2026.48.2", 2648041)),
        ("installed", False, AppInfo(PINNED.package, False)),
    ],
)
def test_another_build_or_a_missing_app_is_answered_as_such(field, value, expected):
    replay = Replay()
    setattr(replay, field, value)
    assert replay.phone.app_info(MANIFEST["package"]) == expected


@pytest.mark.parametrize("size", SIZES)
def test_a_scroll_over_the_feed_plays_the_capture_it_leads_to(size):
    replay = Replay(size=size)
    replay.phone.gesture("scroll", "up", feed(replay)).require()
    assert len(replay.gestures) == 1
    assert replay.screen == "home-scrolled"


@pytest.mark.parametrize("size", SIZES)
def test_every_read_reports_the_replayed_screen_size(size):
    replay = Replay(size=size)
    root = etree.fromstring(replay.phone.read("hierarchy").encode("utf-8"))
    assert replay.phone.read("size") == size
    assert (0, 0, *size) in [bounds(node) for node in root.iter("node")]
    assert replay.phone.read("screenshot").size == size


def test_a_stop_puts_the_launcher_in_front_and_a_launch_brings_reddit_back():
    replay = Replay()
    replay.phone.command("stop", MANIFEST["package"]).require()
    assert replay.phone.foreground_app().package == LAUNCHER
    launch = (MANIFEST["package"], MANIFEST["activity"])
    replay.phone.command("launch", launch).require()
    assert replay.phone.foreground_app() == ForegroundApp(
        MANIFEST["package"], MANIFEST["activity"]
    )
    assert replay.phone.read("hierarchy") == xml("home")
    assert (replay.stops, replay.launches) == ([MANIFEST["package"]], [launch])


def test_a_launch_shows_the_loading_capture_for_the_loading_time():
    replay = Replay()
    replay.loading_seconds = 3
    replay.phone.command("launch", MANIFEST["package"]).require()
    assert replay.phone.read("hierarchy") == xml("home-loading")
    replay.sleep(3)
    assert replay.phone.read("hierarchy") == xml("home")


def test_closing_the_session_sends_only_the_home_key():
    replay = Replay()
    replay.phone.close().require()
    assert replay.keys == ["home"]
    assert not (replay.taps or replay.gestures or replay.launches)


def test_a_tap_plays_the_capture_its_control_leads_to_at_every_size():
    for size in SIZES:
        replay = Replay("home-tabs", size=size)
        replay.transitions["home-tabs", "You"] = "profile"
        root = etree.fromstring(replay.phone.read("hierarchy").encode("utf-8"))
        (you,) = root.xpath('//node[@text="You"]/..')
        replay.phone.tap(bounds(you)).require()
        assert (replay.taps, replay.screen) == (["You"], "profile")


def test_a_tap_the_test_did_not_list_fails_the_test():
    replay = Replay("home-tabs")
    with pytest.raises(pytest.fail.Exception, match="Unexpected tap on 'You'"):
        replay.click(630, 1460)


def test_back_plays_the_capture_it_returns_to_and_an_unlisted_back_fails():
    replay = Replay("community-menu")
    replay.returns["community-menu"] = "feed-bars"
    replay.phone.command("back").require()
    assert replay.screen == "feed-bars"
    with pytest.raises(pytest.fail.Exception, match="Unexpected Back"):
        replay.press("back")


def test_a_downward_swipe_plays_the_capture_that_reveals_the_bars():
    replay = Replay("feed-after-back")
    replay.after_reveal["feed-after-back"] = "feed-bars"
    replay.after_swipe["feed-after-back"] = "feed-promoted"
    replay.phone.gesture("scroll", "down", feed(replay)).require()
    assert replay.screen == "feed-bars"


def test_the_home_key_puts_the_launcher_in_front():
    replay = Replay()
    replay.phone.command("home").require()
    assert replay.phone.foreground_app().package == LAUNCHER


def test_a_synthetic_variant_is_played_in_place_of_its_capture():
    replay = Replay("home-tabs")
    replay.variants["home-tabs"] = xml("feed-bars")
    assert replay.phone.read("hierarchy") == xml("feed-bars")


def test_a_gesture_that_touches_an_interactive_post_fails_the_test():
    replay = Replay("feed-app-post")
    with pytest.raises(pytest.fail.Exception, match="touched an interactive post"):
        replay.swipe(360, 900, 360, 500)
    assert not replay.gestures


ENGAGED_POST = (0, 906, 720, 1293)
PILL = (30, 1218, 231, 1278)


def engaged_post_label():
    return tapped_label(xml("engage-community"), 360, 1000)


def test_a_long_press_plays_its_capture_and_a_short_hold_is_a_tap():
    replay = Replay("engage-community")
    label = engaged_post_label()
    replay.long_presses["engage-community", label] = "engage-community-menu"
    replay.phone.tap((0, 980, 720, 1030), kind="long_press").require()
    assert (replay.taps, replay.screen) == (
        [("long press", label)],
        "engage-community-menu",
    )
    with pytest.raises(pytest.fail.Exception, match="Unexpected tap"):
        Replay("engage-community").long_click(360, 1000, 0.1)


def test_a_transition_to_a_list_plays_its_captures_in_turn_then_its_last_again():
    replay = Replay("detail")
    replay.transitions["detail", "Post menu"] = [
        "post-menu",
        "engage-detail-saved-menu",
    ]
    replay.returns["post-menu"] = replay.returns["engage-detail-saved-menu"] = "detail"
    shown = []
    for _ in range(3):
        replay.click(588, 96)
        shown.append(replay.screen)
        replay.press("back")
    assert shown == [
        "post-menu",
        "engage-detail-saved-menu",
        "engage-detail-saved-menu",
    ]


@pytest.mark.parametrize("size", SIZES)
def test_screenshots_draw_each_vote_control_in_the_state_of_its_post(size):
    replay = Replay("engage-community", size=size)
    post = tapped_label(xml("engage-community"), 360, 1000)
    pill = scaled(PILL, size)
    assert read_vote(replay.phone.read("screenshot"), pill) == "none"
    replay.votes[post] = "down"
    assert read_vote(replay.phone.read("screenshot"), pill) == "down"
    replay.votes[post] = None
    assert read_vote(replay.phone.read("screenshot"), pill) is None


def test_a_tap_on_an_arrow_votes_as_reddit_does_and_the_score_fails_the_test():
    replay = Replay("engage-community")
    post = engaged_post_label()
    replay.votes[post] = "none"
    replay.click(50, 1240)
    assert (replay.taps, replay.votes[post]) == (["Upvote"], "up")
    replay.click(210, 1240)
    assert (replay.taps[-1], replay.votes[post]) == ("Downvote", "down")
    replay.click(210, 1240)
    assert replay.votes[post] == "none"
    with pytest.raises(pytest.fail.Exception, match="hit the score"):
        replay.click(130, 1240)


def test_a_vote_delay_shows_the_earlier_vote_in_that_many_screenshots():
    replay = Replay("engage-community")
    post = engaged_post_label()
    replay.votes[post] = "none"
    replay.vote_delay = 2
    replay.click(50, 1240)
    shown = [read_vote(replay.phone.read("screenshot"), PILL) for _ in range(3)]
    assert shown == ["none", "none", "up"]


def test_ignored_votes_record_the_tap_and_keep_the_vote():
    replay = Replay("engage-community")
    post = engaged_post_label()
    replay.votes[post] = "up"
    replay.votes_ignored = True
    replay.click(50, 1240)
    assert (replay.taps, replay.votes[post]) == (["Upvote"], "up")


def test_a_touch_target_named_by_its_description_answers_an_unclickable_button():
    replay = Replay("engage-community")
    join = "Join r/﻿fixture_sub_40"
    replay.touch_targets["engage-community"] = (join,)
    replay.transitions["engage-community", join] = "engage-welcome-sheet"
    replay.click(630, 250)
    assert (replay.taps, replay.screen) == ([join], "engage-welcome-sheet")


def scaled(rect, size):
    width, height = size[0] / CAPTURED_SIZE[0], size[1] / CAPTURED_SIZE[1]
    left, top, right, bottom = rect
    return (
        round(left * width),
        round(top * height),
        round(right * width),
        round(bottom * height),
    )
