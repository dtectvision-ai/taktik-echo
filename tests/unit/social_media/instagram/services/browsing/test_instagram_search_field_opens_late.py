"""The typing screen opens a moment after a tap on Explore's search bar, later in an app just opened.

Explore's bar has the resource ID of the field to type in, but is a button. The screens are real
dumps, anonymized: Explore of Instagram 447, and the open keyboard of 410 (1080x2400).
"""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from unit.paths import CORE
from unit.shared.captured_screen_phone import CapturedScreenPhone

from taktik.core.shared.browsing import PlatformError
from taktik.core.social_media.instagram.services.browsing.browser import Instagram

FIXTURES = CORE / "tests/unit/social_media/instagram/fixtures"
CAPTURES = {
    "explore": "ig447_fr_explore_grid.xml",
    "typing": "ig410_en_search_keyboard_open.xml",
}


class SlowInstagram(CapturedScreenPhone):
    """Shows the typing screen only once the screen was read `reads_to_open` times after the tap."""

    def __init__(self, reads_to_open):
        super().__init__(
            {
                name: (FIXTURES / capture).read_text(encoding="utf-8")
                for name, capture in CAPTURES.items()
            },
            "explore",
            size=(1080, 2400),
            package="com.instagram.android",
            selector_platforms=("instagram",),
        )
        self.reads_to_open = reads_to_open
        self.typed_on = []
        self.phone.enter_text = self.enter_text

    def dump_hierarchy(self):
        if self.inputs:
            self.reads_to_open -= 1
            if self.reads_to_open < 0:
                self.screen = "typing"
        return super().dump_hierarchy()

    def enter_text(self, field, text, submit):
        self.typed_on.append((self.screen, text))
        self.screen, self.inputs = "explore", []
        return SimpleNamespace(require=lambda: None)


@pytest.mark.parametrize("reads_to_open", [0, 1, 4])
def test_the_query_is_typed_once_the_typing_screen_is_open(reads_to_open):
    device = SlowInstagram(reads_to_open)
    browser = Instagram(device.phone, {"search"}, scroll=Mock())

    browser.transition("search", "elections")

    assert device.typed_on == [("typing", "elections")]
    assert (browser.workflow, browser.target) == ("search", "elections")


def test_nothing_is_typed_when_the_typing_screen_never_opens():
    device = SlowInstagram(reads_to_open=100)
    browser = Instagram(device.phone, {"search"}, scroll=Mock())

    with pytest.raises(PlatformError, match="missing or ambiguous"):
        browser.transition("search", "elections")
    assert device.typed_on == []
