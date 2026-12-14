"""Scrolling can cross rejected content without promoting it to an observation."""

import hashlib
import json
from copy import deepcopy
from dataclasses import replace
from unittest.mock import Mock

import pytest
from lxml import etree
from PIL import Image
from unit.paths import CORE
from unit.shared.phone_interaction.test_gestures import recording_session
from unit.social_media.x.services.browsing.test_search import (
    SearchReplay,
    shifted_results,
)
from unit.social_media.x.services.browsing.test_search import (
    document as search_document,
)

from scripts.eval.x_caption_validation import check_caption
from taktik.core.shared.behavior.gesture_primitives import _minimum_controlled_travel
from taktik.core.shared.phone_interaction import (
    ForegroundApp,
    InteractionCancelled,
    InteractionError,
    Phone,
    Result,
    SessionExpired,
    Status,
)
from taktik.core.shared.ui.geometry import bounds
from taktik.core.social_media.x.services.browsing import expansion
from taktik.core.social_media.x.services.browsing.browser import XBrowser
from taktik.core.social_media.x.services.browsing.navigation import (
    ADVANCE_MAX_SCROLLS,
    X,
    XError,
    _alignment,
    _scroll_motion,
    _tail_match,
    scroll_region,
)
from taktik.core.social_media.x.ui.screen import (
    ACTION_LABELS,
    PostFragment,
    read_screen,
)

SIZE = (1080, 2340)


def test_unlabeled_inline_content_does_not_supply_missing_movement_evidence():
    fixtures = CORE / "tests/unit/social_media/x/fixtures/coverage"
    before, after = [
        read_screen((fixtures / f"unlabeled-inline-{stage}.xml").read_text(), SIZE)
        for stage in ("before", "after")
    ]
    for screen in (before, after):
        assert not screen.observable_posts
        assert not screen.fragments
        assert screen.rejected_posts[0].reason == "Unrecognized inline body annotation."
    app = X(Mock(spec=Phone))
    app.timeline, app.verified_account = "for_you", "@fixture_owner"

    with pytest.raises(XError, match="no overlapping candidates"):
        app._advance_alignment(before, after, False)


class TimelinePhone:
    def __init__(self, size=SIZE):
        self.document = ""
        self.size = size
        self.scrolls = []
        self.phone = Mock(spec=Phone)
        self.phone.read.side_effect = self.read
        self.phone.foreground_app.return_value = ForegroundApp(
            "com.twitter.android", "com.twitter.app.main.MainActivity"
        )
        self.phone.gesture.side_effect = self.gesture

    def read(self, what):
        return {
            "size": self.size,
            "hierarchy": self.document,
        }[what]

    def gesture(self, *args, **kwargs):
        if self.scrolls:
            self.document = self.scrolls.pop(0)
        return Result(Status.SUCCESS)


FIXTURES = CORE / "tests/unit/social_media/x/fixtures"


def document(stage):
    return (FIXTURES / f"navigation-evidence-{stage}.xml").read_text()


def test_rejected_post_does_not_exhaust_the_scroll_distance():
    device = TimelinePhone()
    device.document = document("before")
    screen = read_screen(device.document, SIZE)
    assert screen.rejected_posts
    assert not screen.observable_posts
    device.phone.gesture.return_value = Result(Status.SUCCESS)
    X(device.phone)._gesture(screen, "up")
    assert device.phone.gesture.call_args.kwargs["distance"] > 400


def test_native_text_verifies_motion_without_parsing_the_rejected_post():
    before = read_screen(document("before"), SIZE)
    after = read_screen(document("after"), SIZE)
    assert before.rejected_posts and after.rejected_posts
    assert _scroll_motion(before, after) == -400
    assert not before.observable_posts and not after.observable_posts


def test_uncovered_edges_verify_motion_when_a_floating_control_covers_the_body():
    before = read_screen(document("covered-before"), SIZE)
    after = read_screen(document("covered-after"), SIZE)
    assert before.rejected_posts and after.rejected_posts
    assert _scroll_motion(before, after) == -607
    app = X(TimelinePhone().phone)
    app.timeline, app.verified_account = "for_you", "@fixture_owner"
    assert app._advance_alignment(before, after, False) == (after, None, True)
    assert app.last_scroll_evidence["post_continuity"] == "not_established"


def test_native_motion_can_bridge_an_unmodeled_quote_video_transition():
    before = read_screen(document("metadata-before"), SIZE)
    after = read_screen(document("metadata-after"), SIZE)
    assert not before.rejected_posts and not after.rejected_posts
    assert _scroll_motion(before, after) == -589
    app = X(TimelinePhone().phone)
    app.timeline, app.verified_account = "for_you", "@fixture_owner"
    assert app._advance_alignment(before, after, False) == (after, None, True)
    assert app.last_scroll_evidence["post_continuity"] == "not_established"


def test_reused_short_label_does_not_override_a_long_exact_content_anchor():
    before = read_screen(document("reused-label-before"), SIZE)
    after = read_screen(document("reused-label-after"), SIZE)
    assert _scroll_motion(before, after) == -601
    app = X(TimelinePhone().phone)
    app.timeline, app.verified_account = "for_you", "@fixture_owner"
    assert app._advance_alignment(before, after, False) == (after, None, True)


def test_two_short_anchors_can_survive_exact_clipping_at_a_floating_control():
    before = read_screen(document("clipped-label-before"), SIZE)
    after = read_screen(document("clipped-label-after"), SIZE)
    assert after.rejected_posts
    assert _scroll_motion(before, after) == -606
    app = X(TimelinePhone().phone)
    app.timeline, app.verified_account = "for_you", "@fixture_owner"
    assert app._advance_alignment(before, after, False) == (after, None, True)


@pytest.mark.parametrize("mutation", ["no_cover", "width", "left", "text", "credit"])
def test_short_anchor_clipping_requires_exact_cover_geometry_and_two_texts(mutation):
    before = read_screen(document("clipped-label-before"), SIZE)
    after = read_screen(document("clipped-label-after"), SIZE)
    if mutation == "no_cover":
        after = replace(after, overlaps=())
    else:
        changed = []
        for anchor in after.scroll_anchors:
            x1, y1, x2, y2 = anchor.visibility.bounds
            if (x1, x2) == (349, 389):
                if mutation == "width":
                    anchor = replace(
                        anchor,
                        visibility=replace(
                            anchor.visibility, bounds=(x1, y1, x2 + 1, y2)
                        ),
                    )
                elif mutation == "left":
                    anchor = replace(
                        anchor,
                        visibility=replace(
                            anchor.visibility, bounds=(x1 + 1, y1, x2, y2)
                        ),
                    )
                elif mutation == "text":
                    anchor = replace(anchor, text="@changed")
            if mutation == "credit" and (x1, x2) == (264, 524):
                anchor = replace(anchor, text="Changed credit")
            changed.append(anchor)
        after = replace(after, scroll_anchors=tuple(changed))
    with pytest.raises(XError):
        _scroll_motion(before, after)


def test_fully_covered_text_edges_do_not_supply_movement_evidence():
    before = read_screen(document("covered-before"), SIZE)
    after = read_screen(document("covered-after"), SIZE)
    after = replace(
        after,
        scroll_anchors=tuple(
            replace(
                a, visibility=replace(a.visibility, overlaps=(a.visibility.bounds,))
            )
            if len(a.text) > 32
            else a
            for a in after.scroll_anchors
        ),
    )
    with pytest.raises(XError):
        _scroll_motion(before, after)


def test_advance_collects_fresh_attributed_evidence_after_unsupported_content():
    device = TimelinePhone()
    device.document = document("selected")
    app = X(device.phone)
    app.timeline, app.verified_account = "for_you", "@fixture_owner"
    app._select(read_screen(device.document, SIZE), 0)
    device.scrolls = [document(stage) for stage in ("before", "after", "next")]
    post = app.advance()
    assert post.author == "@fixture_next"
    assert post.observable
    assert app.observe() == post
    assert device.phone.gesture.call_count == 3
    assert app.verified_account == "@fixture_owner"
    assert app.navigation_gaps
    assert all(
        gap["post_continuity"] == "not_established" for gap in app.navigation_gaps
    )
    browser = XBrowser(device.phone, {"for_you"})
    browser.browser, browser.workflow, browser._valid = app, "for_you", True
    observation = browser.observe()
    assert observation.username == post.author.removeprefix("@")
    assert observation.caption == post.body
    assert observation.post_context["navigation_gaps"] == app.navigation_gaps


def test_deadline_interrupts_navigation_past_rejected_content():
    device = TimelinePhone()
    device.document = document("selected")
    app = X(device.phone)
    app.timeline, app.verified_account = "for_you", "@fixture_owner"
    app._select(read_screen(device.document, SIZE), 0)
    device.scrolls = [document("before"), document("after")]
    device.phone.wait.side_effect = [None, SessionExpired("deadline")]
    with pytest.raises(SessionExpired):
        app.advance()
    assert app.verified_account is None
    assert device.phone.gesture.call_count == 2


@pytest.mark.parametrize(
    "case", ["stationary", "reverse", "conflicting", "duplicate", "missing"]
)
def test_native_motion_never_invents_forward_progress(case):
    before = read_screen(document("before"), SIZE)
    after = read_screen(document("after"), SIZE)
    if case == "stationary":
        assert _scroll_motion(before, before) == 0
        return
    if case == "reverse":
        before, after = after, before
    elif case == "conflicting":
        anchor = next(
            a
            for a in after.scroll_anchors
            if a.visibility.bounds[1] > 1500
            and any(b.text == a.text for b in before.scroll_anchors)
        )
        x1, y1, _x2, y2 = anchor.visibility.bounds
        # Two distinct, long text anchors must agree even when short labels
        # elsewhere would be ignored. This mutation is explicitly synthetic.
        long_text = (
            "A separate long content anchor with independently measured geometry."
        )
        before = replace(
            before,
            scroll_anchors=tuple(
                replace(
                    a,
                    text=long_text,
                    visibility=replace(
                        a.visibility,
                        bounds=(
                            x1,
                            a.visibility.bounds[1],
                            1047,
                            a.visibility.bounds[3],
                        ),
                    ),
                )
                if a.text == anchor.text
                else a
                for a in before.scroll_anchors
            ),
        )
        changed = replace(
            anchor,
            text=long_text,
            visibility=replace(anchor.visibility, bounds=(x1, y1 + 20, 1047, y2 + 20)),
        )
        after = replace(
            after,
            scroll_anchors=tuple(
                changed if a == anchor else a for a in after.scroll_anchors
            ),
        )
    elif case == "duplicate":
        before = replace(before, scroll_anchors=before.scroll_anchors * 2)
    else:
        after = replace(after, scroll_anchors=())
    with pytest.raises(XError):
        _scroll_motion(before, after)


STARTUP_FIXTURES = CORE / "tests/unit/social_media/x/fixtures/startup"
TAP = (568, 1478, 660, 1500)
RESUMED_HOME_SIZE = (720, 1600)
RESUMED_HOME_SIZES = [RESUMED_HOME_SIZE, (1080, 2340), (1440, 3120)]


def startup_document(name):
    return (STARTUP_FIXTURES / f"{name}.xml").read_text()


def stretched(xml, captured, size):
    """A captured layout as a phone of another screen size reports it."""
    if size == captured:
        return xml
    across, down = (new / old for new, old in zip(size, captured))
    root = etree.fromstring(xml.encode())
    for node in root.iter("node"):
        left, top, right, bottom = bounds(node)
        node.set(
            "bounds",
            f"[{round(left * across)},{round(top * down)}]"
            f"[{round(right * across)},{round(bottom * down)}]",
        )
    return etree.tostring(root, encoding="unicode")


class StartupReplay(SearchReplay):
    def __init__(self, size=SIZE):
        super().__init__()
        self.size = size
        self.xml = self.document("launch")
        self.drawer = self.document("drawer")
        self.reset = self.document("reset")
        self.up = [self.document(f"frame-{i}") for i in range(1, 5)]
        self.down = [self.document(f"reveal-{i}") for i in range(1, 3)]
        self.home_error = None
        self.interrupt_gesture = None

    def document(self, name):
        return stretched(startup_document(name), SIZE, self.size)

    def read(self, what):
        if what == "screenshot":
            return Image.new("RGB", self.size)
        if what == "size":
            return self.size
        return super().read(what)

    def command(self, name, value):
        super().command(name, value)
        if name == "launch":
            self.xml = self.document("launch")

    def tap(self, target, exclude, kind):
        if target == TAP:
            self.events.append(("expand", target))
            self.xml = startup_document("expanded")
            return
        screen = read_screen(self.xml, self.size)
        matches = [
            c.label for c in screen.controls if c.visibility.visible_bounds == target
        ]
        assert len(matches) == 1, matches
        label = matches[0]
        self.events.append(("tap", label))
        self.xml = {
            "Show navigation drawer": self.drawer,
            "Close navigation menu": self.document("returned"),
            "Home": self.reset,
        }[label]
        if label == "Home" and self.home_error:
            raise self.home_error

    def gesture(self, intent, direction, region, distance, exclude):
        super().gesture(intent, direction, region, distance, exclude)
        if self.interrupt_gesture:
            self.interrupt_gesture()
        captures = self.up if direction == "up" else self.down
        if captures:
            self.xml = captures.pop(0)


@pytest.mark.parametrize(
    "name,size",
    [("manifest.json", SIZE), ("resumed-home-manifest.json", RESUMED_HOME_SIZE)],
)
def test_startup_fixture_hashes(name, size):
    manifest = json.loads((STARTUP_FIXTURES / name).read_text())
    assert manifest["size"] == list(size)
    for item in manifest["fixtures"]:
        assert (
            hashlib.sha256((STARTUP_FIXTURES / item["file"]).read_bytes()).hexdigest()
            == item["sha256"]
        )


def test_captured_short_framing_scroll_executes_with_its_safe_requested_travel():
    screen = read_screen(startup_document("short-scroll"), SIZE)
    assert not screen.observable_posts
    for seed in range(20):
        phone, raw, _ = recording_session(seed)
        events = []
        phone.configure(diagnostic=events.append)
        X(phone)._gesture(screen, "up")
        raw.swipe_points.assert_called_once()
        path = raw.swipe_points.call_args.args[0]
        travel = abs(path[-1][1] - path[0][1])
        assert 96.325 <= travel <= 105.5
        assert all(0 <= x < 137 and 598 <= y < 2004 for x, y in path)
        assert sum(e["action"] == "gesture_geometry" for e in events) == 1
        phone.close(home=False).require()


def test_startup_resets_home_once_after_captured_framing_exhaustion():
    replay = StartupReplay()
    browser = XBrowser(replay.phone, {"for_you"})
    browser.start("fixture_owner", "for_you")
    observation = browser.observe()
    assert observation.username == "rubana_kh"
    assert browser.browser.verified_account == "@fixture_owner"
    assert replay.events.count(("tap", "Home")) == 1
    assert [e[2] for e in replay.events if e[0] == "gesture"] == ["up"] * 4 + [
        "down"
    ] * 2
    assert observation.post_context["navigation_gaps"] == [
        {
            "basis": "home_reset",
            "reason": "initial_framing_limit",
            "post_continuity": "not_established",
        }
    ]
    replay.phone.close().require()
    assert replay.closed


def test_same_capture_sequence_recovers_after_inline_limit_without_read_credit(
    monkeypatch,
):
    replay = StartupReplay()
    replay.xml = startup_document("source")
    browser = XBrowser(replay.phone, {"for_you"})
    app = browser.browser
    app.timeline = "for_you"
    app.verified_account = app._expected = "@fixture_owner"
    screen = read_screen(replay.xml, SIZE)
    app._select(screen, next(i for i, p in enumerate(screen.posts) if p.observable))
    browser.workflow, browser._username, browser._valid = (
        "for_you",
        "fixture_owner",
        True,
    )
    monkeypatch.setattr(expansion, "_target", lambda *_: TAP)
    source = browser.observe()
    events = []
    result = check_caption(
        browser, source, features={}, covered=lambda *event: events.append(event)
    )
    current = browser.observe()
    assert (
        current.identity != source.identity and current.source_key != source.source_key
    )
    assert current.username == "rubana_kh"
    assert result["original_text_complete"] is False
    assert [name for name, _ in events] == [
        "inline_caption_attempt",
        "inline_limit",
        "recovery",
    ]
    assert replay.events.count(("expand", TAP)) == 1
    assert replay.events.count(("tap", "Home")) == 1
    with pytest.raises(XError):
        browser.act("skip", source)


def test_reset_that_retains_clipped_text_stops_after_one_attempt():
    replay = StartupReplay()
    replay.reset = startup_document("reveal-2")
    browser = XBrowser(replay.phone, {"for_you"})
    with pytest.raises(XError, match="framing limit"):
        browser.start("fixture_owner", "for_you")
    assert replay.events.count(("tap", "Home")) == 1
    assert len([e for e in replay.events if e[0] == "gesture"]) == 10
    assert not browser.browsing_valid


@pytest.mark.parametrize("stage", ["account", "framing", "reveal", "reset"])
def test_changed_context_cannot_be_hidden_by_home_reset(stage):
    replay = StartupReplay()
    if stage == "account":
        replay.drawer = replay.drawer.replace("@fixture_owner", "@different_owner")
    elif stage == "framing":
        replay.up[0] = search_document("explore")
    elif stage == "reveal":
        replay.down[-1] = replay.down[-1].replace('text="For you"', 'text="Following"')
    else:
        replay.reset = search_document("explore")
    browser = XBrowser(replay.phone, {"for_you"})
    with pytest.raises(XError):
        browser.start("fixture_owner", "for_you")
    assert not browser.browsing_valid
    assert replay.events.count(("tap", "Home")) == (1 if stage == "reset" else 0)


@pytest.mark.parametrize(
    "error", [InteractionCancelled("cancelled"), OSError("lost tap")]
)
def test_interrupted_or_uncertain_home_tap_is_never_repeated(error):
    replay = StartupReplay()
    replay.home_error = error
    browser = XBrowser(replay.phone, {"for_you"})
    expected = (
        InteractionCancelled
        if isinstance(error, InteractionCancelled)
        else InteractionError
    )
    with pytest.raises(expected) as raised:
        browser.start("fixture_owner", "for_you")
    if isinstance(error, InteractionCancelled):
        assert isinstance(raised.value, InteractionCancelled)
    else:
        assert raised.value.result.status == Status.UNCERTAIN
    assert replay.events.count(("tap", "Home")) == 1
    assert not browser.browsing_valid
    replay.phone.close().require()
    assert replay.closed


def test_deadline_stops_framing_before_reset():
    replay = StartupReplay()
    replay.interrupt_gesture = lambda: replay.phone.configure(deadline=replay.now)
    browser = XBrowser(replay.phone, {"for_you"})
    with pytest.raises(SessionExpired):
        browser.start("fixture_owner", "for_you")
    assert not browser.browsing_valid
    assert ("tap", "Home") not in replay.events


def test_generic_error_with_same_message_does_not_trigger_reset(monkeypatch):
    replay = StartupReplay()
    app = X(replay.phone)

    def fail(*_):
        raise XError("No observable X post within the framing limit.")

    monkeypatch.setattr(app, "_frame", fail)
    with pytest.raises(XError, match="framing limit"):
        app.start("fixture_owner", "for_you")
    assert ("tap", "Home") not in replay.events


def test_search_framing_failure_does_not_reset_home():
    replay = SearchReplay()
    replay.results = shifted_results(1400)
    app = X(replay.phone)
    with pytest.raises(XError, match="framing limit"):
        app.start("fixture_owner", "search", query="astronomy", result_tab="latest")
    assert ("tap", "Home") not in replay.events


def resumed_home_document(name, size=RESUMED_HOME_SIZE):
    """A screen captured at 720 x 1600, or the same layout stretched to another phone."""
    return stretched(
        (STARTUP_FIXTURES / f"resumed-home-{name}.xml").read_text(),
        RESUMED_HOME_SIZE,
        size,
    )


def later_feed_document(index, size):
    """One step of the feed walk captured at 1080 x 2340 for the preceding-post tests."""
    capture = FIXTURES / f"navigation/preceding-complete-{index}.xml"
    return stretched(capture.read_text(), SIZE, size)


def move(item, down):
    for node in item.iter("node"):
        left, top, right, bottom = bounds(node)
        node.set("bounds", f"[{left},{top + down}][{right},{bottom + down}]")


def cut_to_screen(item, height):
    """Drop what is off screen and report cut edges at the screen edge, as Android does."""
    for node in list(item.iter("node")):
        left, top, right, bottom = bounds(node)
        if bottom <= 0 or top >= height:
            if node is item:
                return None
            if node.getparent() is not None:
                node.getparent().remove(node)
        else:
            node.set("bounds", f"[{left},{max(top, 0)}][{right},{min(bottom, height)}]")
    return item


def captured_post(root):
    return root.xpath('//node[@resource-id="timeline_post"]')[0].getparent()


class ResumedFeed:
    """The resumed capture as later screens of the same feed report it.

    Only the capture is real. A scroll moves its list items up by the travel, an item
    that left the screen leaves the hierarchy, and a cut edge is reported at the screen
    edge, as the captured image tail shows. The capture ends inside the "Who to follow"
    module, so a copy of its post with other text stands in for the next post.
    `image_growth` makes the image taller than the viewport, `same_next_post` keeps
    the text of the copy, and `previous_post` puts another copy above the capture.
    A downward scroll reveals the Home tabs of the feed walk captured at 1080 x 2340,
    because the capture has no such screen.
    """

    def __init__(self, size, image_growth=0, same_next_post=False, previous_post=False):
        self.height = size[1]
        self.root = etree.fromstring(
            resumed_home_document("short-anchor", size).encode()
        )
        post = captured_post(self.root)
        self.list = post.getparent()
        self.items = [post, *post.itersiblings()]
        if previous_post:
            previous = self.renamed(deepcopy(post), "prior")
            move(previous, bounds(post)[1] - bounds(post)[3])
            self.items.insert(0, previous)
        image = post.xpath('.//node[@content-desc="Image"]')[0].getparent()
        for later in [*image.itersiblings(), *post.itersiblings()]:
            move(later, image_growth)
        for node in (post, *image.iter("node")):
            left, top, right, bottom = bounds(node)
            node.set("bounds", f"[{left},{top}][{right},{bottom + image_growth}]")
        following = deepcopy(post)
        if not same_next_post:
            self.renamed(following, "next")
        move(following, bounds(self.items[-1])[3] - bounds(post)[1])
        self.items.append(following)
        self.tabs = etree.fromstring(later_feed_document(2, size).encode())
        self.tabs_list = captured_post(self.tabs).getparent()

    @staticmethod
    def renamed(post, role):
        for node in post.iter("node"):
            for name in ("text", "content-desc"):
                value = node.get(name, "").replace("ixture_author", f"ixture_{role}")
                node.set(name, value.replace("Fixture body", f"Fixture {role}"))
        return post

    def after(self, travel, tabs=False):
        root, feed = (self.tabs, self.tabs_list) if tabs else (self.root, self.list)
        for item in list(feed):
            feed.remove(item)
        for item in self.items:
            moved = deepcopy(item)
            move(moved, -round(travel))
            if cut_to_screen(moved, self.height) is not None:
                feed.append(moved)
        return etree.tostring(root, encoding="unicode")


class FeedPhone(TimelinePhone):
    """Reports the resumed feed after the travel of every requested scroll."""

    def __init__(self, size, travel=0, **feed):
        super().__init__(size)
        self.feed, self.travel = ResumedFeed(size, **feed), travel
        self.reveal = self.feed.after
        self.document = (
            self.feed.after(travel)
            if travel or feed
            else resumed_home_document("short-anchor", size)
        )

    def gesture(self, intent, direction, region, *, distance, exclude=()):
        self.travel += distance if direction == "up" else -distance
        self.document = (
            self.feed.after(self.travel)
            if direction == "up"
            else self.reveal(self.travel, tabs=True)
        )
        return Result(Status.SUCCESS)


def scroll_distances(device):
    return [call.kwargs["distance"] for call in device.phone.gesture.call_args_list]


def image_past_the_screen(size):
    """The resumed layout with an image so tall that its tail and action row are off screen."""
    root = etree.fromstring(resumed_home_document("short-anchor", size).encode())
    post = captured_post(root)
    image = post.xpath('.//node[@content-desc="Image"]')[0].getparent()
    for later in [*image.itersiblings(), *post.itersiblings()]:
        later.getparent().remove(later)
    for node in (post, *image.iter("node")):
        left, top, right, _ = bounds(node)
        node.set("bounds", f"[{left},{top}][{right},{size[1]}]")
    return etree.tostring(root, encoding="unicode")


def image_post_after_scroll(size, travel):
    """The captured image post and its next post after the list moved up by the travel."""
    root = etree.fromstring(resumed_home_document("image-tail-before", size).encode())
    post = root.xpath('//node[@content-desc="Image"]')[0].getparent().getparent()
    for item in list(post.getparent()):
        move(item, -travel)
        if cut_to_screen(item, size[1]) is None:
            item.getparent().remove(item)
    return etree.tostring(root, encoding="unicode")


def text_anchor(screen):
    (post,) = screen.posts
    return post.body_visibility.bounds[3] - screen.content_viewport[1]


@pytest.mark.parametrize("size", RESUMED_HOME_SIZES)
def test_image_bottom_edge_anchors_a_controlled_drag_in_the_resumed_layout(size):
    screen = read_screen(resumed_home_document("short-anchor", size), size)
    (post,) = screen.posts
    assert screen.collapsed and not post.observable
    minimum = _minimum_controlled_travel(size[1])
    assert text_anchor(screen) * 0.75 < minimum
    phone, raw, _ = recording_session(size=size)
    X(phone)._gesture(screen, "up")
    raw.swipe_points.assert_called_once()
    path = raw.swipe_points.call_args.args[0]
    travel = abs(path[-1][1] - path[0][1])
    assert travel >= minimum
    image = post.media[0].visibility.bounds
    assert image[3] - travel > max(image[1], screen.content_viewport[1])
    phone.close(home=False).require()


@pytest.mark.parametrize("size", RESUMED_HOME_SIZES)
def test_first_post_framing_of_the_resumed_layout_is_proven_by_the_image_tail(size):
    device = FeedPhone(size)
    app = X(device.phone)
    app.timeline, app.verified_account = "for_you", "@fixture_owner"
    before = app._screen = read_screen(device.document, size)
    post = app._first_post(before, retained_context=True)
    assert post.author == "@fixture_next" and post.observable
    (travel,) = scroll_distances(device)
    assert travel >= _minimum_controlled_travel(size[1])
    after = read_screen(device.document, size)
    (tail,) = after.fragments
    assert tail.body is None and [m.kind for m in tail.media] == ["image"]
    assert tuple(action.label for action in tail.actions) == ACTION_LABELS
    assert _alignment(before, after, scrolling=True) == (1, True)
    assert app.navigation_gaps == []


@pytest.mark.parametrize("size", RESUMED_HOME_SIZES)
def test_startup_frames_past_the_resumed_layout_without_a_home_reset(size):
    """The screens around the capture were not recorded, so captured feeds stand in."""
    replay = StartupReplay(size)
    resumed = resumed_home_document("short-anchor", size)
    replay.up = [resumed, later_feed_document(4, size)]
    replay.down = [later_feed_document(3, size), later_feed_document(2, size)]
    browser = XBrowser(replay.phone, {"for_you"})
    browser.start("fixture_owner", "for_you")
    observation = browser.observe()
    assert observation.username == "writer_23"
    gestures = [event for event in replay.events if event[0] == "gesture"]
    assert [event[2] for event in gestures] == ["up", "up", "down", "down"]
    assert all(event[4] >= _minimum_controlled_travel(size[1]) for event in gestures)
    (post,) = read_screen(resumed, size).posts
    assert gestures[1][4] < post.media[0].visibility.bounds[3] - gestures[1][3][1]
    assert ("tap", "Home") not in replay.events
    assert "navigation_gaps" not in observation.post_context
    replay.phone.close().require()


@pytest.mark.parametrize("size", RESUMED_HOME_SIZES)
def test_advance_passes_the_resumed_layout_post_without_a_navigation_gap(size):
    device = FeedPhone(size, travel=-0.25 * size[1])
    app = X(device.phone)
    app.timeline, app.verified_account = "for_you", "@fixture_owner"
    screen = read_screen(device.document, size)
    (selected,) = screen.posts
    assert selected.observable and selected.author == "@fixture_author"
    app._select(screen, 0)
    post = app.advance()
    assert post.author == "@fixture_next" and post.observable
    assert app.navigation_gaps == []
    assert app.last_scroll_evidence == {"basis": "ordered_posts"}
    distances = scroll_distances(device)
    assert distances and min(distances) >= _minimum_controlled_travel(size[1])
    assert device.travel > 0


@pytest.mark.parametrize("size", RESUMED_HOME_SIZES)
def test_captured_image_post_and_its_tail_align_as_one_post(size):
    before = read_screen(resumed_home_document("image-tail-before", size), size)
    after = read_screen(resumed_home_document("image-tail-after", size), size)
    post = next(p for p in before.posts if p.media)
    (tail,) = after.fragments
    assert isinstance(tail, PostFragment) and tail.body is None
    assert [m.kind for m in tail.media] == ["image"] and not after.posts
    assert tuple(action.label for action in tail.actions) == ACTION_LABELS
    assert _tail_match(post, tail, before, after, require_overlap=True)
    assert _alignment(before, after, scrolling=True) == (1, True)


@pytest.mark.parametrize("size", RESUMED_HOME_SIZES)
@pytest.mark.parametrize(
    "difference", ["label", "column", "footer", "lower", "no_overlap"]
)
def test_image_tail_of_another_post_does_not_align(size, difference):
    before = read_screen(resumed_home_document("image-tail-before", size), size)
    root = etree.fromstring(resumed_home_document("image-tail-after", size).encode())
    image = root.xpath('//node[@content-desc="Image"]')[0]
    frame = image.getparent()
    step = _minimum_controlled_travel(size[1])
    if difference == "label":
        image.set("content-desc", "Image: another picture")
    elif difference == "column":
        for node in frame.iter("node"):
            left, top, right, bottom = bounds(node)
            node.set("bounds", f"[{left + step},{top}][{right},{bottom}]")
    elif difference == "footer":
        for action in frame.itersiblings():
            move(action, step)
    else:
        tail = frame.getparent()
        old = next(p for p in before.posts if p.media).media[0].visibility.bounds
        if difference == "lower":
            for later in list(tail.itersiblings()):
                later.getparent().remove(later)
            down = old[3] - bounds(image)[3] + step
            for action in frame.itersiblings():
                move(action, down)
            for node in (tail, *frame.iter("node")):
                left, top, right, bottom = bounds(node)
                node.set("bounds", f"[{left},{top}][{right},{bottom + down}]")
        else:
            move(tail, old[1] - bounds(image)[3])
            assert cut_to_screen(tail, size[1]) is not None
    after = read_screen(etree.tostring(root, encoding="unicode"), size)
    assert [type(item) for item in after.fragments] == [PostFragment]
    with pytest.raises(XError):
        _alignment(before, after, scrolling=True)


@pytest.mark.parametrize("size", RESUMED_HOME_SIZES)
def test_image_tail_aligns_with_its_action_row_cut_by_the_screen_top(size):
    captured = read_screen(resumed_home_document("image-tail-before", size), size)
    post = next(p for p in captured.posts if p.media)
    image_bottom = post.media[0].visibility.bounds[3]
    row_height = post.actions[0].visibility.bounds[3] - image_bottom
    step = _minimum_controlled_travel(size[1])
    still_visible = image_bottom - captured.content_viewport[1] - step // 2
    before = read_screen(image_post_after_scroll(size, still_visible), size)
    after = read_screen(
        image_post_after_scroll(size, image_bottom + row_height // 4), size
    )
    assert [m.kind for m in before.fragments[0].media] == ["image"]
    (footer,) = after.fragments
    assert not footer.media and footer.actions[0].visibility.bounds[1] == 0
    assert _alignment(before, after, scrolling=True) == (0, True)


@pytest.mark.parametrize("size", RESUMED_HOME_SIZES)
def test_no_anchored_gesture_is_requested_when_no_anchor_allows_a_controlled_drag(size):
    screen = read_screen(image_past_the_screen(size), size)
    (post,) = screen.posts
    assert not post.actions and post.media[0].visibility.bounds[3] == size[1]
    assert text_anchor(screen) * 0.75 < _minimum_controlled_travel(size[1])
    phone, raw, _ = recording_session(size=size)
    with pytest.raises(XError, match="no room for a controlled scroll"):
        X(phone)._gesture(screen, "up")
    raw.swipe_points.assert_not_called()
    raw.swipe.assert_not_called()
    phone.close(home=False).require()


@pytest.mark.parametrize("size", RESUMED_HOME_SIZES)
def test_unanchored_scroll_of_the_same_screen_is_one_controlled_drag(size):
    screen = read_screen(image_past_the_screen(size), size)
    region, _, _ = scroll_region(screen)
    phone, raw, _ = recording_session(size=size)
    X(phone)._gesture(screen, "up", anchored=False)
    raw.swipe_points.assert_called_once()
    path = raw.swipe_points.call_args.args[0]
    assert abs(path[-1][1] - path[0][1]) >= _minimum_controlled_travel(size[1])
    assert all(region[1] <= y < region[3] for _, y in path)
    phone.close(home=False).require()


@pytest.mark.parametrize("size", RESUMED_HOME_SIZES)
def test_startup_scrolls_on_unverified_when_no_anchor_allows_a_controlled_drag(size):
    """The screens around the capture were not recorded, so captured feeds stand in."""
    replay = StartupReplay(size)
    unanchored = image_past_the_screen(size)
    replay.up = [unanchored, later_feed_document(4, size)]
    replay.down = [later_feed_document(3, size), later_feed_document(2, size)]
    browser = XBrowser(replay.phone, {"for_you"})
    browser.start("fixture_owner", "for_you")
    observation = browser.observe()
    assert observation.username == "writer_23"
    gestures = [event for event in replay.events if event[0] == "gesture"]
    assert [event[2] for event in gestures] == ["up", "up", "down", "down"]
    assert all(event[4] >= _minimum_controlled_travel(size[1]) for event in gestures)
    region, travel = gestures[1][3], gestures[1][4]
    assert travel == scroll_region(read_screen(unanchored, size))[1]
    assert travel <= region[3] - region[1]
    assert ("tap", "Home") not in replay.events
    assert "navigation_gaps" not in observation.post_context
    replay.phone.close().require()


def test_startup_still_resets_home_when_scrolling_on_uses_up_the_framing_limit():
    replay = StartupReplay()
    replay.up[0] = image_past_the_screen(SIZE)
    browser = XBrowser(replay.phone, {"for_you"})
    browser.start("fixture_owner", "for_you")
    observation = browser.observe()
    assert observation.username == "rubana_kh"
    gestures = [event for event in replay.events if event[0] == "gesture"]
    assert [event[2] for event in gestures] == ["up"] * 4 + ["down"] * 2
    assert all(event[4] >= _minimum_controlled_travel(SIZE[1]) for event in gestures)
    assert replay.events.count(("tap", "Home")) == 1
    assert observation.post_context["navigation_gaps"] == [
        {
            "basis": "home_reset",
            "reason": "initial_framing_limit",
            "post_continuity": "not_established",
        }
    ]
    replay.phone.close().require()


def advance_from_the_text_above_a_tall_image(size, **feed):
    device = FeedPhone(size, travel=-0.25 * size[1], image_growth=size[1] // 2, **feed)
    app = X(device.phone)
    app.timeline, app.verified_account = "for_you", "@fixture_owner"
    screen = read_screen(device.document, size)
    (selected,) = screen.posts
    assert selected.observable and not selected.actions
    assert selected.media[0].visibility.bounds[3] == size[1]
    app._select(screen, 0)
    return device, app


@pytest.mark.parametrize("size", RESUMED_HOME_SIZES)
def test_advance_scrolls_on_unanchored_when_no_anchor_allows_a_controlled_drag(size):
    device, app = advance_from_the_text_above_a_tall_image(size)
    post = app.advance()
    assert post.author == "@fixture_next" and post.observable
    assert app.navigation_gaps == [
        {"basis": "unanchored_scroll", "post_continuity": "not_established"}
    ]
    assert app.observe() == post
    gestures = device.phone.gesture.call_args_list
    directions = [call.args[1] for call in gestures]
    assert directions.count("down") == 1 and directions.index("down") >= 3
    assert min(scroll_distances(device)) >= _minimum_controlled_travel(size[1])
    assert len(gestures) <= ADVANCE_MAX_SCROLLS


@pytest.mark.parametrize("size", RESUMED_HOME_SIZES)
def test_unanchored_advance_never_selects_a_post_with_the_content_it_left(size):
    device, app = advance_from_the_text_above_a_tall_image(size, same_next_post=True)
    with pytest.raises(XError, match="scrolling limit"):
        app.advance()
    assert app.verified_account is None
    assert len(device.phone.gesture.call_args_list) <= ADVANCE_MAX_SCROLLS


@pytest.mark.parametrize("size", RESUMED_HOME_SIZES)
def test_unanchored_advance_selects_nothing_on_another_timeline(size):
    device, app = advance_from_the_text_above_a_tall_image(size)
    device.reveal = lambda travel, tabs: device.feed.after(travel, tabs).replace(
        'text="For you"', 'text="Following"'
    )
    with pytest.raises(XError, match="verify the X timeline"):
        app.advance()
    assert app.verified_account is None


@pytest.mark.parametrize("size", RESUMED_HOME_SIZES)
def test_unanchored_advance_selects_nothing_when_the_reveal_shows_an_earlier_post(
    size,
):
    device, app = advance_from_the_text_above_a_tall_image(size, previous_post=True)
    previous_top = bounds(device.feed.items[0])[1]
    earlier = device.feed.after(previous_top - 0.25 * size[1], tabs=True)
    first = read_screen(earlier, size).posts[0]
    assert (first.author, first.observable) == ("@fixture_prior", True)
    device.reveal = lambda travel, tabs: earlier
    with pytest.raises(XError, match="next X post on the verified timeline"):
        app.advance()
    assert app.verified_account is None


TAGGED_SIZE = (720, 1600)
TAGGED_IMAGE = "Image: Synthetic description of the tall image"
RESULT_ROWS = (
    './/*[@resource-id="Search"]/node/node[@scrollable="true"]/node[@scrollable="true"]'
)


def tagged_image_document():
    return (FIXTURES / "navigation/bodyless-tagged-image.xml").read_text()


def scrolled(xml, distance):
    """Explicitly synthetic: the captured rows moved and cut at the screen edges."""
    root = etree.fromstring(xml.encode())
    (rows,) = root.xpath(RESULT_ROWS)
    for node in [node for row in rows for node in row.iter()]:
        left, top, right, bottom = bounds(node)
        top, bottom = max(top + distance, 0), min(bottom + distance, TAGGED_SIZE[1])
        if top < bottom:
            node.set("bounds", f"[{left},{top}][{right},{bottom}]")
        else:
            node.getparent().remove(node)
    return etree.tostring(root, encoding="unicode")


def before_the_tag_entered():
    """Explicitly synthetic screen 334 px before the captured one.

    The gesture log of the device run gives the distance; the screen was not saved.
    The departing row is left out: its header was above the captured screen.
    """
    root = etree.fromstring(scrolled(tagged_image_document(), 334).encode())
    (rows,) = root.xpath(RESULT_ROWS)
    rows.remove(rows[0])
    return etree.tostring(root, encoding="unicode")


def tagged_image_screens():
    return [
        read_screen(xml, TAGGED_SIZE)
        for xml in (before_the_tag_entered(), tagged_image_document())
    ]


def search_app(phone=None):
    app = X(phone or Mock(spec=Phone))
    app.timeline, app.query, app.result_tab = "search", "fixture agency", "top"
    app.verified_account = app._expected = "@fixture_owner"
    return app


def test_selected_bodyless_image_post_is_rejected_once_its_tag_enters():
    before, after = tagged_image_screens()
    (selected,) = before.posts
    assert selected.observable and selected.body is None
    assert selected.media[0].description.startswith(TAGGED_IMAGE)
    assert [p.reason for p in after.rejected_posts] == [
        "Unrecognized media tag annotation.",
        "Unrecognized clipped post media.",
    ]
    assert not after.observable_posts
    with pytest.raises(XError, match="Cannot uniquely verify X advancement"):
        _alignment(before, after, scrolling=True)


def test_described_image_measures_movement_past_the_rejected_post():
    before, after = tagged_image_screens()
    assert _scroll_motion(before, after) == -334
    app = search_app()
    assert app._advance_alignment(before, after, False) == (after, None, True)
    assert app.last_scroll_evidence == {
        "basis": "native_timeline_text",
        "shift": -334,
        "post_continuity": "not_established",
        "rejected_posts": 2,
    }


@pytest.mark.parametrize("problem", ["undescribed", "repeated", "moved_sideways"])
def test_image_that_is_not_one_unique_description_in_place_measures_nothing(problem):
    before, _ = tagged_image_screens()
    root = etree.fromstring(tagged_image_document().encode())
    left, _, tall = root.xpath('.//*[starts-with(@content-desc, "Image:")]')
    if problem == "undescribed":
        tall.set("content-desc", "Image")
    elif problem == "repeated":
        left.set("content-desc", tall.get("content-desc"))
    else:
        tall.set("bounds", "[120,561][677,1330]")
    after = read_screen(etree.tostring(root, encoding="unicode"), TAGGED_SIZE)
    with pytest.raises(XError, match="Cannot verify forward X movement"):
        _scroll_motion(before, after)
    with pytest.raises(XError, match="Cannot uniquely verify X advancement"):
        search_app()._advance_alignment(before, after, False)


def test_advance_from_a_tall_tagged_image_reaches_the_next_post_with_a_gap():
    documents = [
        before_the_tag_entered(),
        tagged_image_document(),
        # Explicitly synthetic continuation; the entering post stays as captured.
        scrolled(tagged_image_document(), -300),
    ]
    phone = Mock(spec=Phone)
    phone.read.side_effect = lambda what: {
        "size": TAGGED_SIZE,
        "hierarchy": documents[phone.gesture.call_count],
    }[what]
    phone.foreground_app.return_value = ForegroundApp(
        "com.twitter.android", "com.twitter.app.main.MainActivity"
    )
    phone.gesture.return_value = Result(Status.SUCCESS)
    browser = XBrowser(phone, {"search"})
    browser.browser = app = search_app(phone)
    browser.workflow, browser.target, browser._valid = "search", app.query, True
    app._select(read_screen(documents[0], TAGGED_SIZE), 0)
    source = browser.observe()

    browser.advance()
    successor = browser.observe()

    assert successor.caption.startswith("Synthetic caption of the entering post")
    assert successor.identity != source.identity
    assert phone.gesture.call_count == 2
    assert browser.browsing_valid
    assert successor.post_context["navigation_gaps"] == [
        {
            "basis": "native_timeline_text",
            "shift": -334,
            "post_continuity": "not_established",
            "rejected_posts": 2,
        }
    ]


def test_captured_described_image_alone_measures_the_movement_native_text_measures():
    before, after = [
        read_screen(
            (FIXTURES / f"navigation/described-image-{stage}.xml").read_text(),
            TAGGED_SIZE,
        )
        for stage in ("before", "after")
    ]
    assert _alignment(before, after, scrolling=True) == (1, True)
    by_text = _scroll_motion(
        replace(before, media_anchors=()), replace(after, media_anchors=())
    )
    by_image = _scroll_motion(
        replace(before, scroll_anchors=()), replace(after, scroll_anchors=())
    )
    assert by_text == by_image == _scroll_motion(before, after) == -335


def test_described_image_fixture_integrity():
    manifest = json.loads(
        (FIXTURES / "navigation/described-image-manifest.json").read_text()
    )
    assert manifest["kind"] == "synthetic_native_layout"
    assert manifest["size"] == list(TAGGED_SIZE)
    for item in manifest["fixtures"]:
        fixture = FIXTURES / "navigation" / item["file"]
        assert hashlib.sha256(fixture.read_bytes()).hexdigest() == item["sha256"]
