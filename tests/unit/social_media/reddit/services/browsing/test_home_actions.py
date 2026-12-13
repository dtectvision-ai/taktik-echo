"""Skip and watch send no input, and every action Reddit does not offer yet is refused unread."""

from dataclasses import replace

import pytest
from unit.social_media.reddit.home import started

from taktik.core.shared.browsing import ACTIONS, PLATFORM_ACTIONS, ActionResult
from taktik.core.shared.phone_interaction import Status
from taktik.core.social_media.reddit.services.browsing.version import RedditError


@pytest.mark.parametrize("action", ["skip", "watch"])
def test_skip_and_watch_on_the_selected_post_send_no_input(action):
    replay, reddit = started()
    observation = reddit.observe()
    before = (list(replay.taps), len(replay.gestures), list(replay.keys))

    assert reddit.act(action, observation) == ActionResult()

    assert (replay.taps, len(replay.gestures), replay.keys) == before


@pytest.mark.parametrize(
    "action", [*sorted(set(ACTIONS) - set(PLATFORM_ACTIONS["reddit"])), "downvote"]
)
def test_an_action_reddit_does_not_offer_is_unsupported_before_the_screen_is_read(
    action,
):
    replay, reddit = started()
    observation = reddit.observe()
    replay.screen = "video-player"

    with pytest.raises(RedditError) as refused:
        reddit.act(action, observation)

    assert refused.value.result.status == Status.UNSUPPORTED
    assert reddit.browsing_valid


@pytest.mark.parametrize(
    "difference", [{"source_key": "another post"}, {"platform": "facebook"}]
)
def test_a_decision_about_another_post_is_discarded_and_browsing_stays_valid(
    difference,
):
    replay, reddit = started()
    observation = replace(reddit.observe(), **difference)

    with pytest.raises(RedditError, match="does not refer to the current post"):
        reddit.act("skip", observation)

    assert reddit.browsing_valid
    assert replay.taps == ["You", "Home"]


def test_a_decision_applies_to_the_same_post_seen_again_after_an_advance():
    replay, reddit = started()
    reddit.advance()
    observation = reddit.observe()
    replay.screen = "feed-promoted"

    assert reddit.act("skip", observation) == ActionResult()


def test_after_an_advance_the_earlier_decision_is_discarded():
    _, reddit = started()
    observation = reddit.observe()
    reddit.advance()

    with pytest.raises(RedditError, match="does not refer to the current post"):
        reddit.act("watch", observation)

    assert reddit.browsing_valid
