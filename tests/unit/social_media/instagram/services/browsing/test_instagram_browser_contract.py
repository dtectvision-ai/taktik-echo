"""Instagram browsing under the shared browser contract.

The screens are real dumps, anonymized: the home feed of Instagram 410 in English on a Pixel 3a
(1080x2220). The liked screen is the observed post's dump with its Like button selected, the one
state the capture does not hold.
"""

from unittest.mock import Mock

import pytest
from unit.paths import CORE
from unit.shared.captured_screen_phone import CapturedScreenPhone

from taktik.core.compat.selectors import platforms
from taktik.core.shared import browsing_evidence
from taktik.core.shared.browsing import ActionResult, PlatformError
from taktik.core.shared.phone_interaction import Phone, Result, Status
from taktik.core.shared.platform_browser import PlatformBrowser
from taktik.core.social_media.instagram.services.browsing import (
    browser as browser_module,
)
from taktik.core.social_media.instagram.services.browsing.browser import Instagram
from taktik.core.social_media.instagram.ui.selectors.domains import CATALOGUES
from taktik.core.social_media.instagram.ui.selectors.surfaces.post.detail import (
    POST_SELECTORS,
)

FIXTURES = CORE / "tests/unit/social_media/instagram/fixtures"
SHARE = 'resource-id="com.instagram.android:id/row_feed_button_share" class="android.widget.Button" package="com.instagram.android" content-desc="Send post"'
LIKE = 'content-desc="Like" checkable="false" checked="false" clickable="false" enabled="true" focusable="false" focused="false" scrollable="false" long-clickable="false" password="false" selected="false"'


def capture(name):
    return (FIXTURES / f"ig410_en_{name}.xml").read_text(encoding="utf-8")


@pytest.fixture
def feed(monkeypatch):
    monkeypatch.setattr("taktik.core.shared.device.facade.time.sleep", lambda _: None)
    post = capture("feed_post_day_ago")
    assert post.count(LIKE) == 1
    return CapturedScreenPhone(
        {
            "post": post,
            "liked": post.replace(
                LIKE, LIKE.replace('selected="false"', 'selected="true"')
            ),
            "other": capture("controlled_scroll_feed_before"),
        },
        "post",
        size=(1080, 2220),
        package="com.instagram.android",
        selector_platforms=("instagram",),
    )


@pytest.fixture
def browser(feed):
    return Instagram(feed.phone, {"home"}, scroll=Mock())


def taps(feed):
    return [sent for sent in feed.inputs if sent[0] == "tap"]


def test_instagram_is_a_platform_browser():
    assert issubclass(Instagram, PlatformBrowser)


def test_an_unsupported_action_is_refused_as_unsupported_without_a_screen_read(
    feed, browser, proof_flow
):
    flow = proof_flow("instagram-unsupported-action-refusal", actor="Browsing session")
    flow.spy(feed, "Android device (fake)", "dump_hierarchy", "click")
    flow.spy(browser.phone, "Phone", "read", "command", "tap")
    flow.spy(browser, "Instagram browser", "observe", "act")
    observation = browser.observe(0, 1.0)
    reads = feed.reads
    with pytest.raises(PlatformError) as refused:
        browser.act("downvote", observation)
    assert flow.record_outcome(refused.value.result) == Result(
        Status.UNSUPPORTED, detail="Unsupported Instagram action: downvote."
    )
    assert feed.reads == reads
    assert feed.inputs == []


def test_an_action_outside_the_registry_leaves_an_open_caption_open(feed, browser):
    observation = browser.observe(0, 1.0)
    browser.caption_open = True
    with pytest.raises(PlatformError, match="Unsupported Instagram action: downvote."):
        browser.act("downvote", observation)
    assert browser.caption_open
    assert feed.inputs == []


def test_like_taps_the_observed_post_once_and_is_confirmed(feed, browser):
    feed.after_tap["post"] = "liked"
    browser.act("like", browser.observe(0, 1.0))
    assert len(taps(feed)) == 1
    assert feed.screen == "liked"


def test_like_finds_the_like_control_by_the_post_catalogue(feed, browser, proof_flow):
    feed.after_tap["post"] = "liked"
    observation = browser.observe(0, 1.0)
    flow = proof_flow("instagram-like-by-catalogue-control", actor="Platform workflow")
    flow.spy(browser, "Instagram browser", "act")
    # The browser queries the screen by the name its module imported.
    flow.spy(browser_module, "Screen query", "nodes")
    flow.spy(feed, "Android device (fake)", "dump_hierarchy", "click")

    browser.act("like", observation)

    assert flow.record_outcome(feed.screen) == "liked"
    queried = [
        step["arguments"]["selectors"] for step in flow.steps if step["call"] == "nodes"
    ]
    assert POST_SELECTORS.like_toggle in queried
    assert len(taps(feed)) == 1


def test_like_on_an_already_liked_post_sends_nothing(feed, browser):
    feed.screen = "liked"
    browser.act("like", browser.observe(0, 1.0))
    assert feed.inputs == []


def test_an_earlier_decision_applies_once_its_post_is_back_on_screen(feed, browser):
    feed.after_tap["post"] = "liked"
    observation = browser.observe(0, 1.0)
    feed.screen = "other"
    browser.observe(0, 1.0)
    feed.screen = "post"
    browser.act("like", observation)
    assert len(taps(feed)) == 1


def test_an_action_on_another_post_is_discarded_without_input(feed, browser):
    observation = browser.observe(0, 1.0)
    feed.screen = "other"
    with pytest.raises(PlatformError, match="no longer on screen; action discarded"):
        browser.act("like", observation)
    assert feed.inputs == []


def test_a_discarded_action_leaves_browsing_usable(feed, browser):
    feed.after_tap["other"] = "other"
    stale = browser.observe(0, 1.0)
    feed.screen = "liked"
    current = browser.observe(0, 1.0)
    feed.screen = "other"
    with pytest.raises(PlatformError):
        browser.act("like", stale)
    feed.screen = "liked"
    browser.act("like", current)
    assert feed.inputs == []


@pytest.mark.parametrize("action", ["skip", "watch"])
def test_skip_and_watch_return_without_reading_the_screen(feed, browser, action):
    observation = browser.observe(0, 1.0)
    reads = feed.reads
    assert browser.act(action, observation) == ActionResult()
    assert feed.reads == reads


def test_a_disabled_workflow_is_refused_at_transition(browser):
    with pytest.raises(PlatformError, match="The requested workflow is disabled."):
        browser.transition("reels", "")


def test_no_workflow_is_needed_to_build_the_browser(feed):
    """Reading the logged-in account (`start_current_account`) enables no workflow."""
    assert Instagram(feed.phone, [], scroll=Mock()).enabled == set()


def test_workflows_outside_the_registry_are_not_checked_at_construction(feed):
    assert Instagram(feed.phone, {"for_you"}, scroll=Mock()).enabled == {"for_you"}


def test_connect_opens_the_phone_with_the_requested_workflows(feed, monkeypatch):
    monkeypatch.setattr(Phone, "connect", Mock(return_value=feed.phone))
    browser = Instagram.connect("serial-1", ["home"])
    Phone.connect.assert_called_once_with("serial-1", selector_platforms=("instagram",))
    assert browser.phone is feed.phone
    assert browser.enabled == {"home"}


def test_connect_registers_only_instagram_s_selector_catalogues(feed, monkeypatch):
    monkeypatch.setattr(platforms, "_LOADERS", {})
    monkeypatch.setattr(platforms, "_LOADED", {})
    monkeypatch.setattr(Phone, "connect", Mock(return_value=feed.phone))
    Instagram.connect("serial-1", ["home"])
    assert platforms.registered_platforms() == ("instagram",)
    assert platforms.platform_selectors("instagram") is CATALOGUES


def test_a_phone_connected_without_instagram_s_catalogues_is_refused():
    # `Phone.connect(serial)` names no platform, so its Instagram would read baseline selectors.
    unmatched = CapturedScreenPhone(
        {}, "post", size=(1080, 2220), package="com.instagram.android"
    )
    with pytest.raises(
        ValueError, match=r"Instagram\.register_selector_catalogues\(\)"
    ):
        Instagram(unmatched.phone, ["home"], scroll=Mock())
    assert unmatched.reads == 0


def test_evidence_capture_finds_the_observed_posts_one_share_control(browser):
    observation = browser.observe(0, 1.0)
    view = browser.observed_view(observation)
    assert len(browser.reveal_share_buttons(view, observation)) == 1


def test_evidence_capture_refuses_a_post_that_is_no_longer_on_screen(feed, browser):
    observation = browser.observe(0, 1.0)
    feed.screen = "other"
    with pytest.raises(PlatformError, match="no longer on screen"):
        browser.observed_view(observation)


def test_evidence_capture_reveals_a_share_control_outside_the_frame(feed, browser):
    post = feed.screens["post"]
    assert post.count(SHARE) == 1
    feed.screens["row_hidden"] = post.replace(
        SHARE,
        'resource-id="" class="android.widget.Button" package="com.instagram.android" content-desc=""',
    )
    feed.screen = "row_hidden"
    observation = browser.observe(0, 1.0)
    view = browser.observed_view(observation)

    def reveal_row(identity, row):
        feed.screen = "post"
        return True

    browser.scroll.show_framed_post_row_of.side_effect = reveal_row
    assert len(browser.reveal_share_buttons(view, observation)) == 1
    browser.scroll.show_framed_post_row_of.assert_called_once()


class SharingFeedPhone(CapturedScreenPhone):
    """The feed whose Share control opens the share sheet, and whose Copy link fills the clipboard."""

    def __init__(self, screens, screen, copied_link, **kwargs):
        super().__init__(screens, screen, **kwargs)
        self.after_tap = {"post": "share_sheet", "share_sheet": "post"}
        self.copied_link = copied_link
        self.clipboard = ""

    def click(self, x, y):
        if self.screen == "share_sheet":
            self.clipboard = self.copied_link
        super().click(x, y)


def test_evidence_capture_copies_the_observed_posts_link_through_the_public_hooks(
    monkeypatch, proof_flow
):
    monkeypatch.setattr("taktik.core.shared.device.facade.time.sleep", lambda _: None)
    flow = proof_flow("instagram-evidence-capture", actor="Ground truth run")
    raw = flow.spy(
        SharingFeedPhone(
            {
                "post": capture("feed_post_day_ago"),
                "share_sheet": capture("share_sheet_over_sponsored_post"),
            },
            "post",
            "https://www.instagram.com/p/C8xYz12AbCd/?igsh=bWVtb3J5",
            size=(1080, 2220),
            package="com.instagram.android",
            selector_platforms=("instagram",),
        ),
        "Android device (fake)",
        "click",
        "press",
    )
    browser = Instagram(raw.phone, {"home"}, scroll=Mock())
    observation = browser.observe(0, 1.0)
    browser.caption_open = True
    flow.spy(raw.phone, "Phone", "read", "command", "tap")
    flow.spy(
        browser,
        "Instagram browser",
        "observed_view",
        "close_caption",
        "reveal_share_buttons",
        "tap",
        "resolve_copied_link",
    )
    flow.spy(browsing_evidence, "Evidence capture", "capture_evidence")

    url, png, screen, copied = browsing_evidence.capture_evidence(browser, observation)

    assert flow.record_outcome(url) == "https://www.instagram.com/p/C8xYz12AbCd/"
    assert copied == raw.copied_link
    assert png.startswith(b"\x89PNG") and screen.startswith(b"<hierarchy")
    assert not browser.caption_open
    assert raw.screen == "post"
