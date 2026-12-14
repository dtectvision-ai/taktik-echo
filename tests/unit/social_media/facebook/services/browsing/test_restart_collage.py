"""Home advance scrolls through shared posts whose preview images fill the feed.

Persona sessions restarted into a shared post whose three-image collage filled Home, refused to
scroll, and restarted again. Account verification returns to Home from Profile, and Facebook
painted that Home 148 to 370 pixels to the left over the Profile page. The slide exists only in
pixels: the slid captures keep the Home page at full width, so they read like the unslid one.
Live captures add a one-image preview, and a card whose bottom starts clipped at the screen.
Two more keep scrolling while the outer card top, and then its author top, stay clipped at the
feed's top edge. A tall share keeps scrolling after its outer name row leaves the hierarchy, and
a start that lands below a share's outer header frames the next post once that header is gone.
Every frame is a real capture. Account startup is simulated, a tab bar is added where a start
frame had none, and the restart frames are replayed against the direction they were recorded in.
Each case ends at the capture limit. One more continues past the last tall-share capture with
synthetic drags that move its real geometry by the dragged distance.
"""

import pytest
from lxml import etree
from unit.social_media.facebook.replay import Replay, xml
from unit.social_media.facebook.test_browser import ACCOUNT

from taktik.core.shared.phone_interaction import InteractionError
from taktik.core.shared.ui.geometry import bounds
from taktik.core.social_media.facebook.services.browsing import FacebookBrowser
from taktik.core.social_media.facebook.ui.constants import PACKAGE


def with_tabs(name):
    root = etree.fromstring(xml(name).encode())
    facebook = next(node for node in root if node.get("package") == PACKAGE)
    tabs = etree.fromstring(xml("home").encode()).xpath(
        './/*[starts-with(@content-desc,"Home, tab")]/..'
    )[0]
    tabs.set("drawing-order", "99")
    facebook[0].append(tabs)
    return etree.tostring(root, encoding="unicode")


OUTER = "Fixture Outer Author"
RESTART = ["home-restart-collage-scrolled", "home-restart-collage-clipped"]
CASES = {
    "collage-unslid": ("home-restart-collage-0", False, [], RESTART, OUTER),
    "collage-slid-166px": ("home-restart-collage-166", False, [], RESTART, OUTER),
    "collage-slid-370px": ("home-restart-collage-370", False, [], RESTART, OUTER),
    "single-image": (
        "home-shared-single-image-0",
        True,
        [[]],
        [f"home-shared-single-image-{index}" for index in range(1, 8)],
        OUTER,
    ),
    "bottom-clipped-card": (
        "home-shared-bottom-clip-0",
        True,
        [],
        [f"home-shared-bottom-clip-{index}" for index in range(1, 7)],
        OUTER,
    ),
    "held-header": (
        "home-shared-held-header-0",
        True,
        [],
        [f"home-shared-held-header-{index}" for index in range(1, 4)],
        OUTER,
    ),
    "held-card": (
        "home-shared-held-card-0",
        True,
        [],
        [f"home-shared-held-card-{index}" for index in range(1, 6)],
        OUTER,
    ),
    "outer-name-recycled": (
        "home-shared-tall-0",
        True,
        [],
        [f"home-shared-tall-{index}" for index in range(1, 6)],
        OUTER,
    ),
    "start-below-outer-header": (
        "home-shared-headless-0",
        False,
        [],
        ["home-shared-headless-1"],
        "Fixture Next Author",
    ),
}


class Restart(Replay):
    frames = ()
    moves = 0

    def click(self, x, y):
        super().click(x, y)
        if self.taps[-1].startswith("Home, tab"):
            self.screen = "restart"

    def swipe_points(self, points, duration):
        if self.screen.startswith("own-"):
            return super().swipe_points(points, duration)
        if not self.frames:
            raise RuntimeError("No captured successor")
        self.moves += 1
        self.screen = self.frames.pop(0)


@pytest.mark.parametrize(
    "start, tabs, reached, frames, author", CASES.values(), ids=CASES
)
def test_home_advance_scrolls_through_shared_preview(
    monkeypatch, start, tabs, reached, frames, author
):
    monkeypatch.setattr("taktik.core.shared.device.facade.time.sleep", lambda _: None)
    replay = Restart()
    replay.screens["restart"] = with_tabs(start) if tabs else xml(start)
    replay.screens.update({name: xml(name) for name in frames})
    replay.frames = list(frames)
    browser = FacebookBrowser(replay.phone, {"home"})
    try:
        browser.start(ACCOUNT, "home")
        source = browser.observe()
        replay.taps.clear()
        for _ in reached:
            browser.advance()
            successor = browser.observe()
            assert successor.identity != source.identity
            source = successor
        assert source.author_display_name == author
        with pytest.raises(InteractionError, match="No captured successor"):
            browser.advance()
        assert not replay.frames
        assert replay.moves == len(frames)
        assert not replay.taps
    finally:
        replay.phone.close().require()


def continued(name, offset):
    """The capture moved up by `offset`, recycling nodes that leave the feed top as on device."""
    root = etree.fromstring(xml(name).encode())
    feed = root.xpath('.//*[@class="androidx.recyclerview.widget.RecyclerView"]')[0]
    edge = bounds(feed)[1]
    for node in list(feed.iterdescendants()):
        left, top, right, bottom = bounds(node)
        if bottom - offset <= edge:
            node.getparent().remove(node)
        else:
            node.set(
                "bounds",
                f"[{left},{max(edge, top - offset)}][{right},{bottom - offset}]",
            )
    return etree.tostring(root, encoding="unicode")


class Continuation(Restart):
    """Drags past the last capture move its content by the dragged distance, up to `limit`."""

    offset = 0
    limit = 700

    def swipe_points(self, points, duration):
        if self.screen.startswith("own-") or self.frames:
            return super().swipe_points(points, duration)
        self.offset += points[0][1] - points[-1][1]
        if self.offset > self.limit:
            raise RuntimeError("No captured successor")
        self.moves += 1
        self.screens["continued"] = continued("home-shared-tall-5", self.offset)
        self.screen = "continued"


def test_home_advance_keeps_inset_evidence_until_the_next_post_takes_over(
    monkeypatch,
):
    """Synthetic drags past the recycled outer name row pass the embedded name row too."""
    monkeypatch.setattr("taktik.core.shared.device.facade.time.sleep", lambda _: None)
    frames = [f"home-shared-tall-{index}" for index in range(1, 6)]
    replay = Continuation()
    replay.screens["restart"] = with_tabs("home-shared-tall-0")
    replay.screens.update({name: xml(name) for name in frames})
    replay.frames = list(frames)
    browser = FacebookBrowser(replay.phone, {"home"})
    try:
        browser.start(ACCOUNT, "home")
        assert browser.observe().author_display_name == OUTER
        with pytest.raises(InteractionError, match="No captured successor"):
            browser.advance()
        # The last capture's embedded name row ends 225 pixels below the feed top.
        assert replay.offset > 225 and replay.moves > len(frames) + 1
    finally:
        replay.phone.close().require()
