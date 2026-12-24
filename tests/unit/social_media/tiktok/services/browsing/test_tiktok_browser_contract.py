"""TikTok browsing under the shared browser contract.

The screens are real dumps, anonymized: two For You videos of TikTok in French (1080x2400). The
browser reads engagement state from English labels only, so these captures cover the guard and the
capability checks, and no completed like.
"""

from itertools import pairwise
from unittest.mock import Mock
from xml.etree import ElementTree as ET

import pytest
from unit.paths import CORE
from unit.shared.captured_screen_phone import CapturedScreenPhone

from taktik.core.compat.selectors import platforms
from taktik.core.compat.selectors.setup import apply_version_overrides
from taktik.core.shared.browsing import ActionResult, FeedEmpty, PlatformError
from taktik.core.shared.phone_interaction import Phone, Result, Status
from taktik.core.shared.platform_browser import PlatformBrowser
from taktik.core.social_media.tiktok.services.browsing.browser import TikTok
from taktik.core.social_media.tiktok.ui.selectors.domains import CATALOGUES

FIXTURES = CORE / "tests/unit/social_media/tiktok/fixtures"


def capture(name):
    return (FIXTURES / f"{name}.xml").read_text(encoding="utf-8")


@pytest.fixture
def feed(monkeypatch):
    monkeypatch.setattr("taktik.core.shared.device.facade.time.sleep", lambda _: None)
    return CapturedScreenPhone(
        {
            "post": capture("tt4314_fr_for_you_video"),
            "other": capture("tt4703_fr_draft_banner_for_you"),
        },
        "post",
        size=(1080, 2400),
        package="com.zhiliaoapp.musically",
        selector_platforms=("tiktok",),
    )


@pytest.fixture
def browser(feed):
    return TikTok(feed.phone, {"for_you"})


def test_tiktok_is_a_platform_browser():
    assert issubclass(TikTok, PlatformBrowser)


def test_an_unsupported_action_is_refused_as_unsupported_without_a_screen_read(
    feed, browser, proof_flow
):
    flow = proof_flow("tiktok-unsupported-action-refusal", actor="Browsing session")
    flow.spy(feed, "Android device (fake)", "dump_hierarchy", "click")
    flow.spy(browser.phone, "Phone", "read", "command", "tap")
    flow.spy(browser, "TikTok browser", "observe", "act")
    observation = browser.observe(0, 1.0)
    reads = feed.reads
    with pytest.raises(PlatformError) as refused:
        browser.act("downvote", observation)
    assert flow.record_outcome(refused.value.result) == Result(
        Status.UNSUPPORTED, detail="Unsupported TikTok action: downvote."
    )
    assert feed.reads == reads
    assert feed.inputs == []


def test_connect_refuses_unavailable_workflows_before_opening_the_phone(
    feed, monkeypatch
):
    monkeypatch.setattr(Phone, "connect", Mock(return_value=feed.phone))
    with pytest.raises(ValueError, match="Unavailable TikTok workflow."):
        TikTok.connect("serial-1", ["home"])
    Phone.connect.assert_not_called()


def test_connect_registers_only_tiktok_s_selector_catalogues(feed, monkeypatch):
    monkeypatch.setattr(platforms, "_LOADERS", {})
    monkeypatch.setattr(platforms, "_LOADED", {})
    monkeypatch.setattr(Phone, "connect", Mock(return_value=feed.phone))
    TikTok.connect("serial-1", ["for_you"])
    Phone.connect.assert_called_once_with("serial-1", selector_platforms=("tiktok",))
    assert platforms.registered_platforms() == ("tiktok",)
    assert platforms.platform_selectors("tiktok") is CATALOGUES


def test_a_phone_connected_without_tiktok_s_catalogues_is_refused():
    # `Phone.connect(serial)` names no platform, so its TikTok would read baseline selectors.
    unmatched = CapturedScreenPhone(
        {}, "post", size=(1080, 2400), package="com.zhiliaoapp.musically"
    )
    with pytest.raises(ValueError, match=r"TikTok\.register_selector_catalogues\(\)"):
        TikTok(unmatched.phone, ["for_you"])
    assert unmatched.reads == 0


def test_an_action_on_the_observed_post_passes_the_guard(feed, browser):
    assert browser.act("skip", browser.observe(0, 1.0)) == ActionResult()
    assert feed.inputs == []


def test_an_earlier_decision_applies_once_its_post_is_back_on_screen(feed, browser):
    observation = browser.observe(0, 1.0)
    feed.screen = "other"
    browser.observe(0, 1.0)
    feed.screen = "post"
    assert browser.act("skip", observation) == ActionResult()


def test_an_action_on_another_post_is_discarded_without_input(feed, browser):
    observation = browser.observe(0, 1.0)
    feed.screen = "other"
    with pytest.raises(
        PlatformError, match="The TikTok post changed before the action."
    ):
        browser.act("like", observation)
    assert feed.inputs == []


def test_a_discarded_action_leaves_browsing_usable(feed, browser):
    stale = browser.observe(0, 1.0)
    feed.screen = "other"
    with pytest.raises(PlatformError):
        browser.act("skip", stale)
    assert browser.act("skip", browser.observe(0, 1.0)) == ActionResult()


def test_an_excluded_observation_authorizes_no_action(feed, browser):
    observation = browser.observe(0, 1.0)
    observation.excluded = True
    with pytest.raises(
        PlatformError, match="The TikTok post changed before the action."
    ):
        browser.act("skip", observation)


def test_a_disabled_workflow_is_refused_at_transition(browser):
    with pytest.raises(PlatformError, match="The requested workflow is disabled."):
        browser.transition("search", "astronomy")


def test_no_workflow_is_needed_to_build_the_browser(feed):
    """Reading the logged-in account (`start_current_account`) enables no workflow."""
    assert TikTok(feed.phone, []).enabled == set()


def test_a_workflow_outside_the_registry_is_refused_at_construction(feed):
    with pytest.raises(ValueError, match="Unavailable TikTok workflow."):
        TikTok(feed.phone, {"home"})


def test_evidence_capture_finds_the_observed_posts_one_share_control(browser):
    observation = browser.observe(0, 1.0)
    view = browser.observed_view(observation)
    assert len(browser.reveal_share_buttons(view, observation)) == 1


def test_a_search_tiktok_answers_with_no_results_reads_as_an_empty_feed():
    """TikTok shows no results for a phrase it associates with its guidelines."""
    screen = CapturedScreenPhone(
        {"empty": capture("tt4703_en_search_no_results")},
        "empty",
        size=(1080, 2340),
        package="com.zhiliaoapp.musically",
        selector_platforms=("tiktok",),
    )
    browser = TikTok(screen.phone, {"search"})
    browser.workflow = "search"
    with pytest.raises(FeedEmpty):
        browser.observe(0, 1.0)


@pytest.fixture
def on_47_0_3():
    apply_version_overrides("tiktok", "47.0.3")
    yield
    apply_version_overrides("tiktok", "43.1.4")


def test_a_search_result_still_showing_its_cover_counts_as_opened(
    on_47_0_3, monkeypatch
):
    """A video that is still loading shows its cover image, as a result cell does."""
    monkeypatch.setattr("taktik.core.shared.device.facade.time.sleep", lambda _: None)
    screen = CapturedScreenPhone(
        {
            "results": capture("tt4703_en_search_results_grid"),
            "post": capture("tt4703_en_search_result_loading_cover"),
        },
        "results",
        size=(1080, 2340),
        package="com.zhiliaoapp.musically",
        selector_platforms=("tiktok",),
    )

    def tap(x, y):
        screen.inputs.append(("tap", x, y))
        if y > 400:  # Below the tabs, the tap lands on a result.
            screen.screen = "post"

    screen.click = tap
    browser = TikTok(screen.phone, {"search"})
    monkeypatch.setattr(browser, "_search_results", lambda query: None)

    browser.transition("search", "air strikes")

    assert browser.workflow == "search"
    assert [step[0] for step in screen.inputs].count("tap") == 2


def test_search_waits_for_the_results_page_after_submitting(on_47_0_3, monkeypatch):
    """The first read after submitting can still show the search page."""
    monkeypatch.setattr("taktik.core.shared.device.facade.time.sleep", lambda _: None)
    screen = CapturedScreenPhone(
        {
            "typed": capture("tt4703_en_search_query_typed"),
            "results": capture("tt4703_en_search_results_grid"),
            "post": capture("tt4703_en_search_result_loading_cover"),
        },
        "typed",
        size=(1080, 2340),
        package="com.zhiliaoapp.musically",
        selector_platforms=("tiktok",),
    )
    show = screen.dump_hierarchy

    def dump_hierarchy():
        xml = show()
        if screen.screen == "typed":
            screen.screen = "results"
        return xml

    def tap(x, y):
        screen.inputs.append(("tap", x, y))
        if y > 400:
            screen.screen = "post"

    screen.dump_hierarchy = dump_hierarchy
    screen.click = tap
    browser = TikTok(screen.phone, {"search"})
    monkeypatch.setattr(browser, "_search_results", lambda query: None)

    browser.transition("search", "air strikes")

    assert browser.workflow == "search"


def searching_phone(screens, screen, monkeypatch):
    """Screens of one live search on the 1440x3216 phone that reported VERIFAI-240."""
    monkeypatch.setattr("taktik.core.shared.device.facade.time.sleep", lambda _: None)
    return CapturedScreenPhone(
        {name: capture(f"tt4703_en_{fixture}") for name, fixture in screens.items()},
        screen,
        size=(1440, 3216),
        package="com.zhiliaoapp.musically",
        selector_platforms=("tiktok",),
    )


def test_home_reached_by_the_last_back_press_counts_as_reached(on_47_0_3, monkeypatch):
    """Back first closed an overlay on the ad, so leaving the search took five presses."""
    screen = searching_phone(
        {
            "ad under an overlay": "search_ad_opened",
            "ad": "search_ad_opened",
            "results": "search_results_ad_second",
            "search page with keyboard": "search_page_recent",
            "search page": "search_page_recent",
            "home": "home",
        },
        "ad under an overlay",
        monkeypatch,
    )
    order = list(screen.screens)
    screen.after_back = dict(pairwise(order))

    TikTok(screen.phone, {"search"}).go_tab("home_tab")

    assert screen.screen == "home"
    assert screen.inputs == [("press", "back")] * 5


def test_home_out_of_reach_is_reported(on_47_0_3, monkeypatch):
    screen = searching_phone({"ad": "search_ad_opened"}, "ad", monkeypatch)

    with pytest.raises(PlatformError):
        TikTok(screen.phone, {"search"}).go_tab("home_tab")


def profile_before_covered_home(covered_reads, monkeypatch):
    """The Home tap opens a feed whose top bar a banner hides for `covered_reads` reads."""
    monkeypatch.setattr("taktik.core.shared.device.facade.time.sleep", lambda _: None)
    screen = CapturedScreenPhone(
        {
            "profile": capture("tt4703_fr_own_profile_not_recommended"),
            "covered": capture("tt4703_fr_draft_banner_for_you"),
            "home": capture("tt4703_fr_home"),
        },
        "profile",
        size=(1080, 2400),
        package="com.zhiliaoapp.musically",
        selector_platforms=("tiktok",),
    )
    screen.after_tap = {"profile": "covered"}
    show = screen.dump_hierarchy

    def dump_hierarchy():
        nonlocal covered_reads
        if screen.screen == "covered":
            if not covered_reads:
                screen.screen = "home"
            covered_reads -= 1
        return show()

    screen.dump_hierarchy = dump_hierarchy
    return screen


def test_for_you_opens_once_its_late_tab_appears(on_47_0_3, monkeypatch):
    screen = profile_before_covered_home(2, monkeypatch)

    TikTok(screen.phone, {"for_you"}).transition("for_you")

    assert screen.screen == "home"


def test_for_you_reports_a_tab_that_never_appears(on_47_0_3, monkeypatch):
    screen = profile_before_covered_home(float("inf"), monkeypatch)

    with pytest.raises(PlatformError):
        TikTok(screen.phone, {"for_you"}).transition("for_you")


def test_search_taps_its_button_once_it_appears_late(on_47_0_3, monkeypatch):
    """The phone stays on Home after the tap, so the search ends at its missing field."""
    screen = profile_before_covered_home(2, monkeypatch)

    with pytest.raises(PlatformError):
        TikTok(screen.phone, {"search"}).transition("search", "air strikes")

    _, x, y = screen.inputs[-1]
    assert 933 <= x <= 1080 and 134 <= y <= 281


def test_search_taps_nothing_while_its_button_never_appears(on_47_0_3, monkeypatch):
    screen = profile_before_covered_home(float("inf"), monkeypatch)

    with pytest.raises(PlatformError):
        TikTok(screen.phone, {"search"}).transition("search", "air strikes")

    assert len(screen.inputs) == 1  # Only the Home tab.


def test_search_opens_a_normal_result_rather_than_an_ad(on_47_0_3, monkeypatch):
    """The first result plays, which hides its cover, so the ad is the first cell found."""
    screen = searching_phone(
        {"results": "search_results_ad_second", "post": "search_ad_opened"},
        "results",
        monkeypatch,
    )
    opened = []

    def tap(x, y):
        if y > 544:  # Below the tabs, the tap lands on a result.
            opened.append((x, y))
            screen.screen = "post"

    screen.click = tap
    browser = TikTok(screen.phone, {"search"})
    monkeypatch.setattr(browser, "_search_results", lambda query: None)

    browser.transition("search", "garden planning")

    ((x, y),) = opened
    assert not (728 <= x <= 1424 and 544 <= y <= 1994), "the tap landed on the ad"


def test_a_post_still_covering_the_results_page_counts_as_opened(
    on_47_0_3, monkeypatch
):
    """TikTok keeps the results page under an opening post, longest under an ad."""
    screen = searching_phone(
        {"results": "search_results_ad_second", "post": "search_post_over_results"},
        "results",
        monkeypatch,
    )
    opened = []

    def tap(x, y):
        if y > 544:
            opened.append((x, y))
            screen.screen = "post"

    screen.click = tap
    browser = TikTok(screen.phone, {"search"})
    monkeypatch.setattr(browser, "_search_results", lambda query: None)

    browser.transition("search", "garden planning")

    assert browser.workflow == "search"
    assert len(opened) == 1


def test_search_never_taps_a_result_under_an_opening_post(on_47_0_3, monkeypatch):
    """The results page's cells still match there, over the post's Like button."""
    screen = searching_phone(
        {
            "results": "search_results_ad_second",
            "opening": "search_post_over_result_cells",
            "post": "search_ad_opened",
        },
        "results",
        monkeypatch,
    )
    opened = []
    reads_until_opened = iter([False] * 8)
    show = screen.dump_hierarchy

    def dump_hierarchy():
        if screen.screen == "opening" and next(reads_until_opened, True):
            screen.screen = "post"
        return show()

    def tap(x, y):
        if y > 544:
            opened.append((x, y))
            screen.screen = "opening"

    screen.dump_hierarchy = dump_hierarchy
    screen.click = tap
    browser = TikTok(screen.phone, {"search"})
    monkeypatch.setattr(browser, "_search_results", lambda query: None)

    browser.transition("search", "garden planning")

    assert screen.screen == "post"
    assert len(opened) == 1


def test_search_taps_again_when_the_first_tap_opens_nothing(on_47_0_3, monkeypatch):
    screen = searching_phone(
        {"results": "search_results_ad_second", "post": "search_ad_opened"},
        "results",
        monkeypatch,
    )
    opened = []

    def tap(x, y):
        if y > 544:
            opened.append((x, y))
            if len(opened) == 2:
                screen.screen = "post"

    screen.click = tap
    browser = TikTok(screen.phone, {"search"})
    monkeypatch.setattr(browser, "_search_results", lambda query: None)

    browser.transition("search", "garden planning")

    assert len(opened) == 2


def photo_marker(label="Photo"):
    # Replay the reported media area and absence of image and pagination bounds
    # on a captured For You player.
    root = ET.fromstring(
        capture("tt4693_en_for_you_video").replace("[1080,2208]", "[1080,2139]")
    )
    post = root.find(".//*[@resource-id='com.zhiliaoapp.musically:id/view_rootview']")
    ET.SubElement(post, "node", text=label, bounds="[90,1750][250,1800]")
    return root


def add_touch_layer(root):
    widgets = root.find(
        ".//*[@resource-id='com.zhiliaoapp.musically:id/widget_container']"
    )
    return ET.SubElement(
        widgets,
        "node",
        {
            "class": "android.widget.FrameLayout",
            "resource-id": "com.zhiliaoapp.musically:id/j5l",
            "bounds": "[0,0][1080,2139]",
            "text": "",
            "content-desc": "",
            "clickable": "true",
            "scrollable": "false",
        },
    )


@pytest.mark.parametrize("label", ["Photo", "1/3"])
@pytest.mark.parametrize("touch_layer", [True, False])
def test_photo_marker_with_clear_feed_advances_up(feed, browser, label, touch_layer):
    root = photo_marker(label)
    if touch_layer:
        add_touch_layer(root)
    feed.screens["post"] = ET.tostring(root, encoding="unicode")
    browser.advance()
    [(action, (x1, y1, x2, y2))] = feed.inputs
    assert action == "swipe"
    # Both endpoints clear the top tabs, bottom controls and right action rail.
    assert 284 < y2 < y1 < 1006
    assert 0 < x1 < 864 and 0 < x2 < 864


@pytest.mark.parametrize(
    "obstruction",
    [
        {"clickable": "true"},
        {"scrollable": "true"},
        {"class": "android.widget.SeekBar"},
        {"text": "Dialog"},
    ],
)
def test_photo_marker_does_not_allow_swiping_an_overlay(feed, browser, obstruction):
    root = photo_marker()
    ET.SubElement(root, "node", obstruction, bounds="[200,600][800,900]")
    feed.screens["post"] = ET.tostring(root, encoding="unicode")
    with pytest.raises(PlatformError, match="safe swipe area"):
        browser.advance()
    assert feed.inputs == []


@pytest.mark.parametrize(
    "problem",
    [
        "missing_feed_pager",
        "duplicate_player",
        "partial_player",
        "duplicate_surface",
        "unknown_surface",
        "carousel",
        "search",
    ],
)
def test_photo_marker_needs_one_verified_feed_player(feed, browser, problem):
    root = photo_marker()
    player = root.find(".//*[@resource-id='com.zhiliaoapp.musically:id/player_view']")
    if problem == "missing_feed_pager":
        wrapper = ".//*[@resource-id='com.zhiliaoapp.musically:id/view_pager_layout_wrapper']"
        root.find(wrapper).set("resource-id", "")
    elif problem == "duplicate_player":
        root.append(player)
    elif problem == "partial_player":
        player.set("bounds", "[0,800][1080,1800]")
    elif problem == "duplicate_surface":
        add_touch_layer(root)
        add_touch_layer(root)
    elif problem == "unknown_surface":
        add_touch_layer(root).set("resource-id", "com.zhiliaoapp.musically:id/other")
    elif problem == "carousel":
        pager = ET.SubElement(player, "node", bounds="[0,284][1080,1924]")
        pager.set("resource-id", "com.zhiliaoapp.musically:id/r_y")
    else:
        browser.workflow = "search"
    feed.screens["post"] = ET.tostring(root, encoding="unicode")
    with pytest.raises(PlatformError, match="safe swipe area"):
        browser.advance()
    assert feed.inputs == []
