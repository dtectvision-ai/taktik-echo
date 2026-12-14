"""The tri-state vote of a feed post: `set_vote`, `like` and `downvote` tap the one arrow each
change needs, once, and verify the vote on the next screenshots."""

import pytest
from PIL import Image
from unit.social_media.reddit.engagement import description, in_community, in_results
from unit.social_media.reddit.home import SIZES, started
from unit.social_media.reddit.replay import xml

from taktik.core.shared.browsing import ActionResult
from taktik.core.shared.phone_interaction import Status
from taktik.core.social_media.reddit.services.browsing.version import RedditError

POST = description("engage-community")
TRANSITIONS = [
    ("none", "up", "Upvote", "up"),
    ("none", "down", "Downvote", "down"),
    ("up", None, "Upvote", "none"),
    ("down", None, "Downvote", "none"),
    ("up", "down", "Downvote", "down"),
    ("down", "up", "Upvote", "up"),
]


def inputs(replay):
    return (len(replay.taps), len(replay.gestures), len(replay.keys))


def without_footers(capture):
    """The capture as drawn before any post's footer, and so its vote control, is drawn."""
    return xml(capture).replace('resource-id="post_footer"', 'resource-id=""')


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("before,wanted,arrow,after", TRANSITIONS)
def test_each_transition_taps_the_one_arrow_it_needs_and_is_verified(
    before, wanted, arrow, after, size
):
    replay, reddit = in_community(size)
    replay.votes[POST] = before
    observation = reddit.observe()
    assert observation.post_context["vote"] == before
    taps = len(replay.taps)

    assert reddit.set_vote(observation, wanted) == ActionResult()

    assert replay.taps[taps:] == [arrow]
    assert replay.votes[POST] == after
    assert reddit.observe().post_context["vote"] == after
    assert reddit.browsing_valid


@pytest.mark.parametrize("action,after", [("like", "up"), ("downvote", "down")])
def test_like_votes_up_and_downvote_votes_down(action, after):
    replay, reddit = in_community()

    assert reddit.act(action, reddit.observe()) == ActionResult()

    assert replay.votes[POST] == after


@pytest.mark.parametrize("state", ["up", "down", "none"])
def test_a_vote_that_already_matches_sends_no_input(state):
    replay, reddit = in_community()
    replay.votes[POST] = state
    observation = reddit.observe()
    before = inputs(replay)

    assert reddit.set_vote(observation, None if state == "none" else state) == (
        ActionResult()
    )

    assert inputs(replay) == before


def test_a_screenshot_that_shows_the_vote_late_is_read_again():
    replay, reddit = in_community()
    replay.vote_delay = 3
    observation = reddit.observe()

    assert reddit.set_vote(observation, "up") == ActionResult()

    assert replay.taps.count("Upvote") == 1
    assert reddit.observe().post_context["vote"] == "up"


def test_a_vote_the_rereads_never_show_is_uncertain_and_not_repeated():
    replay, reddit = in_community()
    replay.votes_ignored = True
    observation = reddit.observe()

    with pytest.raises(RedditError) as uncertain:
        reddit.set_vote(observation, "up")

    assert uncertain.value.result.status == Status.UNCERTAIN
    assert "do not repeat" in str(uncertain.value)
    assert replay.taps.count("Upvote") == 1
    assert not reddit.browsing_valid


@pytest.mark.parametrize("size", SIZES)
def test_a_vote_control_below_the_bottom_bar_is_scrolled_into_view_first(size):
    replay, reddit = started(size=size)
    replay.screen = "feed-after-promoted"
    observation = reddit.observe()
    post = description("feed-body")
    replay.votes[post] = "none"
    assert observation.post_context["vote"] == "unknown"

    assert reddit.set_vote(observation, "up") == ActionResult()

    assert replay.screen == "feed-body"
    assert replay.votes[post] == "up"


@pytest.mark.parametrize("size", SIZES)
def test_a_vote_control_not_drawn_yet_is_scrolled_into_view_first(size):
    replay, reddit = started(size=size)
    replay.screen = "feed-after-promoted"
    replay.variants["feed-after-promoted"] = without_footers("feed-after-promoted")
    observation = reddit.observe()
    post = description("feed-body")
    replay.votes[post] = "none"
    assert observation.post_context["vote"] == "unknown"

    assert reddit.act("like", observation) == ActionResult()

    assert replay.screen == "feed-body"
    assert replay.votes[post] == "up"


def test_a_search_result_shows_no_vote_and_is_unsupported_before_any_input():
    replay, reddit = in_results()
    observation = reddit.observe()
    before = inputs(replay)

    for action in ("like", "downvote"):
        with pytest.raises(RedditError) as refused:
            reddit.act(action, observation)
        assert refused.value.result.status == Status.UNSUPPORTED

    assert "vote" not in observation.post_context
    assert inputs(replay) == before
    assert reddit.browsing_valid


def test_a_post_at_the_top_that_shows_no_vote_control_is_unsupported_before_any_input():
    replay, reddit = started()
    replay.variants["home-tabs"] = without_footers("home-tabs")
    observation = reddit.observe()
    before = inputs(replay)

    with pytest.raises(RedditError) as refused:
        reddit.set_vote(observation, "up")

    assert refused.value.result.status == Status.UNSUPPORTED
    assert inputs(replay) == before
    assert reddit.browsing_valid


def test_an_unreadable_vote_is_unknown_and_unsupported_before_any_input():
    replay, reddit = in_community()
    replay.votes[POST] = None
    observation = reddit.observe()
    before = inputs(replay)

    assert observation.post_context["vote"] == "unknown"
    with pytest.raises(RedditError) as refused:
        reddit.set_vote(observation, "up")

    assert refused.value.result.status == Status.UNSUPPORTED
    assert inputs(replay) == before
    assert reddit.browsing_valid


@pytest.mark.parametrize("action", ["skip", "like"])
def test_an_action_checks_its_post_from_the_hierarchy_alone(action, monkeypatch):
    replay, reddit = in_community()
    observation = reddit.observe()
    screenshot = replay.screenshot
    reads = []
    monkeypatch.setattr(replay, "screenshot", lambda: reads.append(1) or screenshot())

    reddit.act(action, observation)

    # A vote reads the screenshot before its tap and after it; the post check reads none.
    assert len(reads) == (0 if action == "skip" else 2)


def test_a_screenshot_of_another_size_reads_as_an_unknown_vote(monkeypatch):
    replay, reddit = in_community()
    monkeypatch.setattr(replay, "screenshot", lambda: Image.new("RGB", (100, 100)))

    observation = reddit.observe()

    assert observation.post_context["vote"] == "unknown"
    assert reddit.browsing_valid


@pytest.mark.parametrize("direction", ["sideways", "", True])
def test_a_direction_other_than_up_down_or_none_is_refused_before_any_input(direction):
    replay, reddit = in_community()
    observation = reddit.observe()
    before = inputs(replay)

    with pytest.raises(ValueError):
        reddit.set_vote(observation, direction)

    assert inputs(replay) == before
