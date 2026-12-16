"""Native prompts seen after an upvote, over an existing captured feed."""

from functools import cache

import pytest
from lxml import etree
from unit.shared.rescaled_screens import rescale
from unit.social_media.reddit.engagement import on_home
from unit.social_media.reddit.home import ACCOUNT, SIZES, browser, home_replay
from unit.social_media.reddit.replay import CAPTURED_SIZE, MANIFEST, xml

from taktik.core.shared.phone_interaction import Status
from taktik.core.social_media.reddit.services.browsing.version import RedditError
from taktik.core.social_media.reddit.ui.screen import read_screen


@cache
def prompt(name):
    fragment = rescale(
        xml(f"prompts/{name}"), tuple(MANIFEST["prompts"]["size"]), CAPTURED_SIZE
    )
    if name == "upvote-share":
        return fragment
    home = etree.fromstring(xml("home-tabs").encode())
    home.append(etree.fromstring(fragment.encode())[0])
    return etree.tostring(home, encoding="unicode")


def rating_replay():
    replay = home_replay("rating")
    replay.variants["rating"] = prompt("rating")
    replay.restarted = "home-tabs"
    return replay


def test_a_rating_window_blocks_the_feed_and_its_controls():
    rating = read_screen(prompt("rating"), CAPTURED_SIZE)
    assert rating.kind == "rating_prompt"
    assert not rating.controls and not rating.items


@pytest.mark.parametrize(
    "label", ["Are you enjoying Reddit?", "Love it!", "Not really"]
)
def test_other_toasts_do_not_trigger_a_restart(label):
    other = prompt("rating").replace(label, "Something else")
    assert read_screen(other, CAPTURED_SIZE).kind == "unknown"


def test_a_rating_prompt_that_disappears_by_itself_needs_no_restart():
    replay = home_replay()
    replay.in_motion = prompt("rating")
    reddit = browser(replay)
    reddit.start(ACCOUNT, "home")
    assert not replay.keys and not replay.stops
    assert replay.taps == ["You", "Home"]


def test_restart_verifies_the_account_without_answering_the_rating(proof_flow):
    replay = rating_replay()
    reddit = browser(replay)
    flow = proof_flow("reddit-start-over-rating-prompt", actor="Persona Engine")
    flow.spy(reddit, "RedditBrowser", "start", "observe")
    flow.spy(reddit.browser, "Reddit navigator", "start", "observe")
    flow.spy(replay.phone, "Phone", "command", "tap")
    flow.spy(replay, "Reddit app (fake)", "app_stop", "app_start", "click", "press")
    reddit.start(ACCOUNT, "home")
    assert flow.record_outcome(reddit.observe().workflow) == "home"
    assert replay.stops == [MANIFEST["package"]]
    assert replay.launches == [(MANIFEST["package"], MANIFEST["activity"])]
    assert replay.taps == ["You", "Home"]
    assert not replay.keys


def test_another_account_after_a_restart_still_stops_browsing():
    replay = rating_replay()
    reddit = browser(replay)
    with pytest.raises(RedditError, match="another account"):
        reddit.start("fixture_other", "home")
    assert replay.taps == ["You"]
    assert not reddit.browsing_valid


def test_a_prompt_that_survives_a_restart_stops_browsing():
    replay = rating_replay()
    replay.restarted = "rating"
    reddit = browser(replay)
    with pytest.raises(RedditError, match="rating"):
        reddit.start(ACCOUNT, "home")
    assert len(replay.stops) == len(replay.launches) == 1
    assert not replay.keys and not replay.taps and not reddit.browsing_valid


def share_after_vote(replay, monkeypatch, back_to):
    vote = replay._vote

    def share(post, arrow):
        vote(post, arrow)
        replay.screen = "share"

    monkeypatch.setattr(replay, "_vote", share)
    replay.variants["share"] = prompt("upvote-share")
    replay.returns["share"] = back_to


@pytest.mark.parametrize("size", SIZES)
def test_the_share_sheet_is_closed_to_verify_the_same_post_once(monkeypatch, size):
    replay, reddit = on_home(size)
    share_after_vote(replay, monkeypatch, "engage-home")
    reddit.act("like", reddit.observe())
    assert replay.keys == ["back"]
    assert replay.taps.count("Upvote") == 1
    assert reddit.observe().post_context["vote"] == "up"


def test_a_rating_after_share_keeps_the_vote_uncertain_across_recovery(monkeypatch):
    replay, reddit = on_home()
    share_after_vote(replay, monkeypatch, "rating")
    replay.variants["rating"] = prompt("rating")
    replay.restarted = "home-tabs"
    with pytest.raises(RedditError) as error:
        reddit.act("like", reddit.observe())
    assert error.value.result.status == Status.UNCERTAIN
    assert not reddit.browsing_valid and not replay.stops
    reddit.recover()
    assert reddit.browsing_valid
    assert replay.keys == ["back"]
    assert replay.taps[-3:] == ["Upvote", "You", "Home"]
    assert replay.taps.count("Upvote") == 1
    assert len(replay.stops) == 1


@pytest.mark.parametrize("back_to", ["share", "home-tabs"])
def test_a_stuck_share_sheet_or_different_post_cannot_confirm_a_vote(
    monkeypatch, back_to
):
    replay, reddit = on_home()
    share_after_vote(replay, monkeypatch, back_to)
    with pytest.raises(RedditError) as error:
        reddit.act("like", reddit.observe())
    assert error.value.result.status == Status.UNCERTAIN
    assert replay.keys == ["back"]
    assert replay.taps.count("Upvote") == 1
    assert not replay.stops and not reddit.browsing_valid
