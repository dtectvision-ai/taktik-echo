"""`not_interested` hides a Home post through `Show fewer posts like this`, and `undo_feedback`
brings it back through the Undo control of the receipt left in its place."""

import re

import pytest
from lxml import etree
from unit.social_media.reddit.engagement import (
    SHOW_FEWER,
    UNDO,
    in_community,
    in_results,
    on_home,
    receipt_in_place_of,
)
from unit.social_media.reddit.home import SIZES, started
from unit.social_media.reddit.inspection import label_at, selected, title_label
from unit.social_media.reddit.replay import CAPTURED_SIZE, tapped_label, xml

from taktik.core.shared.browsing import ActionResult
from taktik.core.shared.device.ui_dump import parse_bounds
from taktik.core.shared.phone_interaction import Status
from taktik.core.social_media.reddit.services.browsing.version import RedditError
from taktik.core.social_media.reddit.ui.screen import SYSTEM_NAVIGATION, read_screen

TITLE = ("long press", title_label("engage-home"))
COMMUNITY_ROW = re.compile("Don't recommend r/")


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


def test_an_earlier_receipt_of_the_same_community_is_told_from_the_new_one():
    replay, reddit = on_home()
    # The promoted item above the post becomes the receipt of a post of the same community hidden
    # before, which stays in the loaded feed.
    for name in ("engage-home", "engage-home-hidden", "engage-home-undone"):
        replay.variants[name] = receipt_in_place_of(xml(name), 0)
    hidden = reddit.observe()

    assert reddit.act("not_interested", hidden) == ActionResult(advanced=True)
    assert reddit.undo_feedback(reddit.observe()) == ActionResult(advanced=True)

    assert replay.taps[-1] == UNDO
    assert reddit.observe().source_key == hidden.source_key


def test_after_a_hide_the_post_below_the_receipt_is_selected_not_one_above_it():
    replay, reddit = started()
    replay.screen = "feed-after-promoted"
    reddit.advance()
    above, chosen, *_ = read_screen(xml("feed-body"), CAPTURED_SIZE).posts_within()
    observation = reddit.observe()
    assert observation.source_key == chosen.key
    replay.long_presses["feed-body", label_at("feed-body", chosen.title_bounds)] = [
        "engage-home-menu"
    ]
    replay.transitions["engage-home-menu", SHOW_FEWER] = "feed-body-hidden"
    replay.variants["feed-body-hidden"] = receipt_in_place_of(
        xml("feed-body"),
        read_screen(xml("feed-body"), CAPTURED_SIZE).items.index(chosen),
        chosen.post.community,
    )
    replay.after_swipe["feed-body-hidden"] = "feed-before-communities"

    assert reddit.act("not_interested", observation) == ActionResult(advanced=True)

    successor = reddit.observe()
    assert successor.source_key == selected("feed-before-communities").key
    assert successor.source_key not in (above.key, chosen.key)


def without_community_row(hierarchy):
    """`hierarchy` without the receipt's row that names the community, which Android leaves out
    of the hierarchy while the row is below the screen."""
    root = etree.fromstring(hierarchy.encode("utf-8"))
    for node in [
        n for n in root.iter("node") if COMMUNITY_ROW.match(n.get("content-desc", ""))
    ]:
        node.getparent().remove(node)
    return etree.tostring(root, encoding="unicode")


def with_gesture_navigation(hierarchy, lowered=0):
    """`hierarchy` as a phone with gesture navigation draws it: no navigation bar, so that the
    feed runs to the bottom of the screen, with the feed's content `lowered` pixels lower and its
    bounds clipped to the screen there, as Android clips them."""
    root = etree.fromstring(hierarchy.encode("utf-8"))
    for node in [
        n for n in root.iter("node") if n.get("resource-id") == SYSTEM_NAVIGATION
    ]:
        node.getparent().remove(node)
    column = next(
        n for n in root.iter("node") if n.get("resource-id") == "feed_lazy_column"
    )
    height = CAPTURED_SIZE[1]
    for node in (
        n for child in column.iterchildren("node") for n in child.iter("node")
    ):
        left, top, right, bottom = parse_bounds(node.get("bounds"))
        top, bottom = (min(edge + lowered, height) for edge in (top, bottom))
        node.set("bounds", f"[{left},{top}][{right},{bottom}]")
    return etree.tostring(root, encoding="unicode")


@pytest.mark.parametrize("gesture_navigation", [False, True])
def test_a_receipt_cut_by_the_bottom_of_the_feed_counts_without_its_community(
    gesture_navigation,
):
    # As soak run 01 met on the device: the post sat low on the screen, so its receipt ran past
    # the bottom of the feed and the row naming the community was not drawn.
    replay, reddit = started()
    if gesture_navigation:
        for name in ("feed-after-promoted", "feed-before-communities"):
            replay.variants[name] = with_gesture_navigation(xml(name))
        # Lower, so that the selected post runs past the bottom of the screen as well.
        replay.variants["feed-body"] = with_gesture_navigation(xml("feed-body"), 50)
    feed = replay.variants.get("feed-body", xml("feed-body"))
    replay.screen = "feed-after-promoted"
    reddit.advance()
    screen = read_screen(feed, CAPTURED_SIZE)
    _, chosen, *_ = screen.posts_within()
    place = screen.items.index(chosen)
    assert chosen.bounds[3] >= screen.feed_viewport[3]
    title = chosen.title_bounds
    middle = ((title[0] + title[2]) // 2, (title[1] + title[3]) // 2)
    replay.long_presses["feed-body", tapped_label(feed, *middle)] = ["engage-home-menu"]
    replay.transitions["engage-home-menu", SHOW_FEWER] = "feed-body-hidden"
    replay.variants["feed-body-hidden"] = without_community_row(
        receipt_in_place_of(feed, place, chosen.post.community)
    )
    replay.after_swipe["feed-body-hidden"] = "feed-before-communities"

    assert reddit.act("not_interested", reddit.observe()) == ActionResult(advanced=True)

    assert replay.taps.count(SHOW_FEWER) == 1
    assert reddit.observe().source_key == selected("feed-before-communities").key


def test_a_receipt_on_screen_that_names_no_community_is_uncertain():
    replay, reddit = on_home()
    replay.variants["engage-home-hidden"] = without_community_row(
        xml("engage-home-hidden")
    )

    with pytest.raises(RedditError) as uncertain:
        reddit.not_interested(reddit.observe())

    assert uncertain.value.result.status == Status.UNCERTAIN
    assert replay.taps.count(SHOW_FEWER) == 1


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
