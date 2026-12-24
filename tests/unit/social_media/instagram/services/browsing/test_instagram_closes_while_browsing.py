"""Instagram crashes while a grid is browsed, and Android opens it again on its Home feed.

Back leaves Instagram from there, so the browser must not press it to look for the grid. The screens
are real dumps, anonymized: Explore and the Home feed of Instagram 447 in French (1080x2400).
"""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from unit.paths import CORE
from unit.shared.captured_screen_phone import CapturedScreenPhone

from taktik.core.shared.browsing import PlatformError
from taktik.core.social_media.instagram.services.browsing.browser import Instagram

FIXTURES = CORE / "tests/unit/social_media/instagram/fixtures"
PACKAGE = "com.instagram.android"


class RunningInstagram(CapturedScreenPhone):
    process = "17134"

    def app_start(self, package, activity=None):
        pass

    def shell(self, args, **kwargs):
        if args == ["pidof", PACKAGE]:
            return SimpleNamespace(output=self.process, exit_code=0)
        return super().shell(args, **kwargs)


@pytest.fixture
def instagram():
    """Instagram on Explore, and the phone that runs it."""
    device = RunningInstagram(
        {
            name: (FIXTURES / f"ig447_fr_{name}.xml").read_text(encoding="utf-8")
            for name in ("explore_grid", "home_feed")
        },
        "explore_grid",
        size=(1080, 2400),
        package=PACKAGE,
        selector_platforms=("instagram",),
    )
    browser = Instagram(
        device.phone, {"home", "reels", "explore", "search"}, scroll=Mock()
    )
    browser.launch()
    return browser, device


@pytest.mark.parametrize("caption_open", [False, True])
@pytest.mark.parametrize("workflow", ["home", "reels", "explore", "search"])
def test_the_home_feed_android_opened_is_left_untouched(
    instagram, workflow, caption_open
):
    browser, device = instagram
    browser.workflow, browser.caption_open = workflow, caption_open

    device.process, device.screen = "15964", "home_feed"
    with pytest.raises(PlatformError, match="Instagram closed during the session."):
        browser.advance()
    assert device.inputs == []
    browser.scroll.scroll_feed_to_next_post.assert_not_called()


def test_no_back_closes_a_caption_that_closed_with_the_app(instagram):
    browser, device = instagram
    browser.caption_open = True

    device.process, device.screen = "15964", "home_feed"
    with pytest.raises(PlatformError, match="Instagram closed during the session."):
        browser.close_caption()
    assert device.inputs == []
