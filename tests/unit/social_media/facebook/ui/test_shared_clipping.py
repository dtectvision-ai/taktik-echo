"""Captured owner clipping accepts motion without inventing a later successor."""

from dataclasses import replace

import pytest
from lxml import etree
from unit.social_media.facebook.replay import Replay, with_home_chrome, xml
from unit.social_media.facebook.test_browser import ACCOUNT

from taktik.core.shared.phone_interaction import InteractionError
from taktik.core.shared.ui.geometry import bounds
from taktik.core.social_media.facebook.services.browsing import FacebookBrowser
from taktik.core.social_media.facebook.services.browsing.navigation import motion
from taktik.core.social_media.facebook.ui.screen import read_screen


@pytest.fixture(params=["home-shared-clipping", "home-shared-card-clipping"])
def clipping_prefix(request):
    return request.param


def captured_boundary(prefix="home-shared-clipping"):
    return tuple(
        read_screen(xml(f"{prefix}-{stage}"), (1080, 2340))
        for stage in ("before", "after")
    )


class ClippingBoundary(Replay):
    boundary_started = False
    boundary_consumed = False

    def swipe_points(self, points, duration):
        if self.boundary_started:
            if self.boundary_consumed:
                raise RuntimeError("No captured post-clipping successor")
            self.boundary_consumed = True
        super().swipe_points(points, duration)


def test_native_clipping_preserves_independent_motion(clipping_prefix):
    before, after = captured_boundary(clipping_prefix)
    assert before.posts[0].content_key == after.posts[0].content_key
    assert (
        before.posts[0].context["shared_post"] == after.posts[0].context["shared_post"]
    )
    expected = -37 if clipping_prefix == "home-shared-card-clipping" else -121
    assert motion(before, after) == expected


def test_synthetic_shifted_boundary_uses_native_container_geometry(clipping_prefix):
    screens = []
    for stage in ("before", "after"):
        root = etree.fromstring(xml(f"{clipping_prefix}-{stage}").encode())
        for node in root.iter("node"):
            left, top, right, bottom = bounds(node)
            node.set("bounds", f"[{left},{top + 40}][{right},{bottom + 40}]")
        screens.append(read_screen(etree.tostring(root), (1080, 2380)))
    assert screens[0].posts[0].shared_scroll_bounds[1] == 176
    expected = -37 if clipping_prefix == "home-shared-card-clipping" else -121
    assert motion(*screens) == expected


@pytest.mark.parametrize(
    "attribute,value", [("scrollable", "false"), ("class", "android.view.ViewGroup")]
)
def test_synthetic_unverified_scroll_owner_cannot_explain_clipping(
    clipping_prefix, attribute, value
):
    screens = []
    for stage in ("before", "after"):
        root = etree.fromstring(xml(f"{clipping_prefix}-{stage}").encode())
        for node in root.xpath(
            './/*[@class="androidx.recyclerview.widget.RecyclerView"]'
        ):
            node.set(attribute, value)
        screens.append(read_screen(etree.tostring(root), (1080, 2340)))
    assert screens[0].posts[0].shared_scroll_bounds is None
    assert motion(*screens) is None


@pytest.mark.parametrize("change", ["viewport", "overlay", "size", "scroll_regions"])
def test_synthetic_changed_environment_does_not_explain_clipping(
    clipping_prefix, change
):
    before, after = captured_boundary(clipping_prefix)
    changes = {
        "viewport": (0, 1, 1080, 2340),
        "overlay": (*after.overlays, (0, 2300, 1080, 2340)),
        "size": (1080, 2400),
        "scroll_regions": (*after.scroll_regions, (0, 140, 1080, 2340)),
    }
    attribute = "overlays" if change == "overlay" else change
    assert motion(before, replace(after, **{attribute: changes[change]})) is None


@pytest.mark.parametrize(
    "change",
    [
        "author_top",
        "author_bottom",
        "card_top",
        "card_bottom",
        "inset_top",
        "inset_bottom",
        "container",
        "body",
    ],
)
def test_synthetic_clipping_contradictions_still_refuse(clipping_prefix, change):
    before, after = captured_boundary(clipping_prefix)
    post = after.posts[0]
    if change.startswith("author"):
        rect = list(post.author.bounds)
        rect[1 if change == "author_top" else 3] += 3
        post = replace(post, author=replace(post.author, bounds=tuple(rect)))
    elif change.startswith("card"):
        rect = list(post.bounds)
        rect[1 if change == "card_top" else 3] += 3
        post = replace(post, bounds=tuple(rect))
    elif change.startswith("inset"):
        rect = list(post.embedded_bounds)
        rect[1 if change == "inset_top" else 3] += 3
        post = replace(post, embedded_bounds=tuple(rect))
    elif change == "container":
        post = replace(post, shared_scroll_bounds=None)
    else:
        shared = dict(
            post.context["shared_post"], accessibility_caption="Changed known body"
        )
        post = replace(post, context=dict(post.context, shared_post=shared))
    assert motion(before, replace(after, posts=(post, *after.posts[1:]))) is None


def test_clipping_requires_independent_movement_and_refuses_unchanged_screen(
    clipping_prefix,
):
    before, after = captured_boundary(clipping_prefix)
    assert motion(before, before) is None
    without_anchors = [
        replace(
            screen,
            posts=tuple(replace(post, navigation_spans=()) for post in screen.posts),
            navigation_modules=(),
        )
        for screen in (before, after)
    ]
    assert motion(*without_anchors) is None


def with_top(rect, top):
    return (rect[0], top, *rect[2:])


@pytest.mark.parametrize(
    "change",
    [None, "card_leaves_edge", "author_leaves_edge", "author_reflow", "inset_reflow"],
)
def test_synthetic_already_clipped_card_moves_only_with_the_feed(
    clipping_prefix, change
):
    before, after = captured_boundary(clipping_prefix)
    old, new = before.posts[0], after.posts[0]
    edge = old.shared_scroll_bounds[1]
    old = replace(old, bounds=with_top(old.bounds, edge))
    if change == "card_leaves_edge":
        new = replace(new, bounds=with_top(new.bounds, edge + 3))
    elif change == "author_leaves_edge":
        old = replace(
            old, author=replace(old.author, bounds=with_top(old.author.bounds, edge))
        )
        new = replace(
            new,
            author=replace(new.author, bounds=with_top(new.author.bounds, edge + 3)),
        )
    elif change == "author_reflow":
        left, top, right, bottom = new.author.bounds
        new = replace(
            new, author=replace(new.author, bounds=(left, top + 3, right, bottom + 3))
        )
    elif change == "inset_reflow":
        left, top, right, bottom = new.embedded_bounds
        new = replace(new, embedded_bounds=(left, top + 3, right, bottom + 3))
    expected = -37 if clipping_prefix == "home-shared-card-clipping" else -121
    assert motion(
        replace(before, posts=(old, *before.posts[1:])),
        replace(after, posts=(new, *after.posts[1:])),
    ) == (None if change else expected)


class CardClippingBoundary(Replay):
    native_steps = None

    def swipe_points(self, points, duration):
        if self.native_steps is None:
            return super().swipe_points(points, duration)
        if not self.native_steps:
            raise RuntimeError("No captured post-clipping successor")
        self.gestures.append(points)
        self.screen = self.native_steps.pop(0)


@pytest.mark.parametrize("seed", [1, 2])
def test_public_card_only_clipping_reaches_uncaptured_successor_limit(
    monkeypatch, seed
):
    monkeypatch.setattr("taktik.core.shared.device.facade.time.sleep", lambda _: None)
    replay = CardClippingBoundary(seed=seed)
    for stage in ("home", "before", "after"):
        replay.screens[stage] = xml(f"home-shared-card-clipping-{stage}")
    browser = FacebookBrowser(replay.phone, {"home"})
    try:
        browser.start(ACCOUNT, "home")
        source = browser.observe()
        assert source.author_display_name == "Fixture Outer Author"
        # Enrollment and the jump from Home to the earlier boundary are synthetic.
        replay.native_steps = ["before", "after"]
        replay.taps.clear()
        replay.gestures.clear()
        with pytest.raises(
            InteractionError, match="No captured post-clipping successor"
        ):
            browser.advance()
        assert not replay.native_steps
        assert len(replay.gestures) == 2
        assert not replay.taps and not browser.browsing_valid
    finally:
        replay.phone.close().require()


@pytest.mark.parametrize("seed", [1, 2])
def test_public_clipping_boundary_reaches_uncaptured_successor_limit(monkeypatch, seed):
    monkeypatch.setattr("taktik.core.shared.device.facade.time.sleep", lambda _: None)
    replay = ClippingBoundary(seed=seed)
    # Account enrollment and the earlier-frame jump are synthetic setup only.
    replay.screens["home"] = with_home_chrome(xml("home-shared-profile-before"))
    replay.screens["before"] = xml("home-shared-clipping-before")
    replay.screens["after"] = xml("home-shared-clipping-after")
    replay.next_scroll = "before"
    browser = FacebookBrowser(replay.phone, {"home"})
    try:
        browser.start(ACCOUNT, "home")
        browser.advance()
        browser.advance()
        source = browser.observe()
        assert source.author_display_name == "Fixture Successor Author"
        replay.boundary_started = True
        replay.next_scroll = "after"
        replay.taps.clear()
        replay.gestures.clear()
        with pytest.raises(
            InteractionError, match="No captured post-clipping successor"
        ):
            browser.advance()
        assert replay.boundary_consumed
        assert len(replay.gestures) == 1
        assert not replay.taps and not browser.browsing_valid
    finally:
        replay.phone.close().require()
