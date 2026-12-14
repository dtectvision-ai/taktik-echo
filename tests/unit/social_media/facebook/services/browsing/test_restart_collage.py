"""Home advance scrolls through shared posts whose preview images fill the feed.

Persona sessions restarted into a shared post whose three-image collage filled Home, refused to
scroll, and restarted again. Account verification returns to Home from Profile, and Facebook
painted that Home 148 to 370 pixels to the left over the Profile page. The slide exists only in
pixels: the slid captures keep the Home page at full width, so they read like the unslid one.
Live captures add a one-image preview, and a card whose bottom starts clipped at the screen.
Two more keep scrolling while the outer card top, and then its author top, stay clipped at the
feed's top edge. Every frame is a real capture. Account startup is simulated, a tab bar is added
where a start frame had none, and the restart frames are replayed against the direction they were
recorded in.
The frames stop before the next post, so each case ends at the capture limit.
"""

import pytest
from lxml import etree
from unit.social_media.facebook.replay import Replay, xml
from unit.social_media.facebook.test_browser import ACCOUNT

from taktik.core.shared.phone_interaction import InteractionError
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


RESTART = ["home-restart-collage-scrolled", "home-restart-collage-clipped"]
CASES = {
    "collage-unslid": ("home-restart-collage-0", False, [], RESTART),
    "collage-slid-166px": ("home-restart-collage-166", False, [], RESTART),
    "collage-slid-370px": ("home-restart-collage-370", False, [], RESTART),
    "single-image": (
        "home-shared-single-image-0",
        True,
        [[]],
        [f"home-shared-single-image-{index}" for index in range(1, 8)],
    ),
    "bottom-clipped-card": (
        "home-shared-bottom-clip-0",
        True,
        [],
        [f"home-shared-bottom-clip-{index}" for index in range(1, 7)],
    ),
    "held-header": (
        "home-shared-held-header-0",
        True,
        [],
        [f"home-shared-held-header-{index}" for index in range(1, 4)],
    ),
    "held-card": (
        "home-shared-held-card-0",
        True,
        [],
        [f"home-shared-held-card-{index}" for index in range(1, 6)],
    ),
}


class Restart(Replay):
    frames = None

    def click(self, x, y):
        super().click(x, y)
        if self.taps[-1].startswith("Home, tab"):
            self.screen = "restart"

    def swipe_points(self, points, duration):
        if self.frames is None:
            return super().swipe_points(points, duration)
        if not self.frames:
            raise RuntimeError("No captured successor")
        self.gestures.append(points)
        self.screen = self.frames.pop(0)


@pytest.mark.parametrize("start, tabs, reached, frames", CASES.values(), ids=CASES)
def test_home_advance_scrolls_through_shared_preview(
    monkeypatch, start, tabs, reached, frames
):
    monkeypatch.setattr("taktik.core.shared.device.facade.time.sleep", lambda _: None)
    replay = Restart()
    replay.screens["restart"] = with_tabs(start) if tabs else xml(start)
    replay.screens.update({name: xml(name) for name in frames})
    browser = FacebookBrowser(replay.phone, {"home"})
    try:
        browser.start(ACCOUNT, "home")
        source = browser.observe()
        replay.frames = list(frames)
        replay.taps.clear()
        replay.gestures.clear()
        for _ in reached:
            browser.advance()
            successor = browser.observe()
            assert successor.identity != source.identity
            source = successor
        assert source.author_display_name == "Fixture Outer Author"
        with pytest.raises(InteractionError, match="No captured successor"):
            browser.advance()
        assert not replay.frames
        assert len(replay.gestures) == len(frames)
        assert not replay.taps
    finally:
        replay.phone.close().require()
