"""`not_interested` hides a Home post through `Show fewer posts like this`, and `undo_feedback`
brings it back through the Undo control of the receipt left in its place."""

import pytest
from unit.social_media.reddit.engagement import (
    SHOW_FEWER,
    UNDO,
    in_community,
    in_results,
    on_home,
)
from unit.social_media.reddit.home import SIZES
from unit.social_media.reddit.inspection import title_label
from unit.social_media.reddit.replay import xml

from taktik.core.shared.browsing import ActionResult
from taktik.core.shared.phone_interaction import Status
from taktik.core.social_media.reddit.services.browsing.version import RedditError

TITLE = ("long press", title_label("engage-home"))


def inputs(replay):
    return (len(replay.taps), len(replay.gestures), len(replay.keys))


def occurrence(observation):
    return observation.identity.split(":")[2]


@pytest.mark.parametrize("size", SIZES)
def test_show_fewer_hides_the_post_and_selects_the_next_one(size):
    replay, reddit = on_home(size)
    observation = reddit.observe()
    taps = len(replay.taps)

    assert reddit.act("not_interested", observation) == ActionResult(advanced=True)

    assert replay.taps[taps:] == [TITLE, SHOW_FEWER]
    assert replay.screen == "engage-home-hidden"
    later = reddit.observe()
    assert later.source_key != observation.source_key
    assert occurrence(later) != occurrence(observation)
    assert later.post_context["navigation_gaps"] == [
        {"basis": "skipped", "item": "hidden"}
    ]


@pytest.mark.parametrize("size", SIZES)
def test_undo_feedback_brings_the_hidden_post_back_and_selects_it(size):
    replay, reddit = on_home(size)
    hidden = reddit.observe()
    reddit.not_interested(hidden)
    successor = reddit.observe()
    taps = len(replay.taps)

    assert reddit.undo_feedback(successor) == ActionResult(advanced=True)

    assert replay.taps[taps:] == [UNDO]
    assert replay.screen == "engage-home-undone"
    restored = reddit.observe()
    assert restored.source_key == hidden.source_key
    assert occurrence(restored) not in (occurrence(hidden), occurrence(successor))


@pytest.mark.parametrize("session", [in_community, in_results])
def test_outside_home_not_interested_is_unsupported_before_any_input(session):
    replay, reddit = session()
    observation = reddit.observe()
    before = inputs(replay)

    assert "not_interested" not in observation.post_context["available_actions"]
    with pytest.raises(RedditError) as refused:
        reddit.act("not_interested", observation)

    assert refused.value.result.status == Status.UNSUPPORTED
    assert inputs(replay) == before
    assert reddit.browsing_valid


def test_a_menu_without_show_fewer_is_closed_and_unsupported():
    replay, reddit = on_home()
    replay.variants["engage-home-menu"] = xml("engage-home-menu").replace(
        SHOW_FEWER, "Show more posts like this"
    )
    observation = reddit.observe()
    taps, keys = len(replay.taps), len(replay.keys)

    with pytest.raises(RedditError) as refused:
        reddit.not_interested(observation)

    assert refused.value.result.status == Status.UNSUPPORTED
    assert replay.taps[taps:] == [TITLE]
    assert replay.keys[keys:] == ["back"]
    assert replay.screen == "engage-home"
    assert reddit.browsing_valid


def test_undo_without_a_hidden_post_is_unsupported_before_any_input():
    replay, reddit = on_home()
    observation = reddit.observe()
    before = inputs(replay)

    with pytest.raises(RedditError) as refused:
        reddit.undo_feedback(observation)

    assert refused.value.result.status == Status.UNSUPPORTED
    assert inputs(replay) == before


def test_undo_whose_receipt_is_off_screen_is_unsupported_before_any_input():
    replay, reddit = on_home()
    reddit.not_interested(reddit.observe())
    replay.variants["engage-home-hidden"] = xml("engage-home-hidden").replace(
        'resource-id="hidden_post_undo_button"', 'resource-id=""'
    )
    successor = reddit.observe()
    before = inputs(replay)

    with pytest.raises(RedditError) as refused:
        reddit.undo_feedback(successor)

    assert refused.value.result.status == Status.UNSUPPORTED
    assert inputs(replay) == before
    assert reddit.browsing_valid


def test_a_post_that_does_not_disappear_is_uncertain():
    replay, reddit = on_home()
    replay.transitions["engage-home-menu", SHOW_FEWER] = "engage-home"
    observation = reddit.observe()

    with pytest.raises(RedditError) as uncertain:
        reddit.not_interested(observation)

    assert uncertain.value.result.status == Status.UNCERTAIN
    assert replay.taps.count(SHOW_FEWER) == 1
    assert not reddit.browsing_valid
