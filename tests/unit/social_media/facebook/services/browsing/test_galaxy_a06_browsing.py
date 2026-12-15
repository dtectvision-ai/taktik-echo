"""Facebook browsed on a second phone: replays of Galaxy A06 captures (Android 16, edge to edge)."""

from itertools import pairwise
from types import SimpleNamespace

import pytest
from lxml import etree
from unit.social_media.facebook.replay import Replay, xml
from unit.social_media.facebook.test_browser import ACCOUNT
from unit.social_media.facebook.ui.test_galaxy_a06_screens import (
    SIZE,
    screen,
    with_tabs,
)

from taktik.core.shared.input import taktik_keyboard as keyboard
from taktik.core.social_media.facebook.services.browsing import FacebookBrowser
from taktik.core.social_media.facebook.services.browsing.engagement import settled_menu
from taktik.core.social_media.facebook.services.browsing.navigation import motion
from taktik.core.social_media.facebook.ui.screen import read_screen


@pytest.mark.parametrize("name", ["post-menu-feed", "reel-menu"])
def test_an_open_menu_settles_without_system_bar_overlays(name):
    menu = screen(name)
    app = SimpleNamespace(
        _snapshot=lambda: menu,
        phone=SimpleNamespace(wait=lambda *_, **__: None),
        guard=SimpleNamespace(check=lambda: None),
    )
    assert menu.menu_labels
    assert settled_menu(app, menu) == menu


A06_START = {
    ("galaxy-a06/home-top", "Profile, tab 4 of 6"): "galaxy-a06/own-profile-top",
    # The link row is captured after scrolling; these two captures are not one gesture apart.
    ("galaxy-a06/own-profile-top", "More profile settings"): (
        "galaxy-a06/own-settings-scrolled-to-link"
    ),
    ("galaxy-a06/own-settings-scrolled-to-link", "Back"): (
        "galaxy-a06/own-profile-top"
    ),
    ("galaxy-a06/own-profile-top", "Home, tab 1 of 6"): "galaxy-a06/home-top",
    # The profile's filter tab lies beneath the Home tab, and the replay's hit test picks the
    # smallest node instead of the one drawn on top, as the phone does.
    ("galaxy-a06/own-profile-top", "All, 1 of 3"): "galaxy-a06/home-top",
}


@pytest.fixture
def a06(monkeypatch):
    monkeypatch.setattr("taktik.core.shared.device.facade.time.sleep", lambda _: None)
    replay = Replay("galaxy-a06/home-top", size=SIZE)
    replay.transitions.update(A06_START)
    return replay


def test_account_verification_and_home_observation(a06):
    browser = FacebookBrowser(a06.phone, {"home"})
    browser.start(ACCOUNT, "home")
    assert browser.browsing_valid
    assert a06.taps[:3] == ["Profile, tab 4 of 6", "More profile settings", "Back"]
    assert a06.screen == "galaxy-a06/home-top"
    assert not a06.gestures
    assert browser.observe().author_display_name == "Errol Gager"


class SearchReplay(Replay):
    """Typing goes into the captured entry's field; Enter shows the captured All results."""

    entry = "galaxy-a06/search-entry-empty"

    def __init__(self):
        super().__init__("galaxy-a06/home-top", size=SIZE)
        self.transitions.update(A06_START)
        self.transitions["galaxy-a06/home-top", "Search"] = self.entry
        reels = "Reels search results, 2 of 7"
        self.transitions["galaxy-a06/search-results-default", reels] = (
            "galaxy-a06/search-results-reels"
        )
        self.query = "Search"

    def dump_hierarchy(self):
        value = super().dump_hierarchy()
        if self.screen != self.entry:
            return value
        root = etree.fromstring(value.encode())
        root.xpath('.//*[@class="android.widget.EditText"]')[0].set("text", self.query)
        return etree.tostring(root, encoding="unicode")

    def click(self, x, y):
        if self.screen == self.entry:
            self.transitions[self.screen, self.query] = lambda: None
        super().click(x, y)

    def press(self, key):
        if key == "enter":
            self.screen = "galaxy-a06/search-results-default"
        else:
            super().press(key)


@pytest.fixture
def search(monkeypatch):
    monkeypatch.setattr("taktik.core.shared.device.facade.time.sleep", lambda _: None)
    replay = SearchReplay()
    monkeypatch.setattr(
        keyboard, "run_adb_shell", lambda *a: keyboard.TAKTIK_KEYBOARD_IME
    )
    monkeypatch.setattr(keyboard, "select_taktik_keyboard", lambda *a: True)
    monkeypatch.setattr(keyboard, "wait_until_bound", lambda *a: None)
    monkeypatch.setattr(keyboard, "restore_original_keyboard", lambda *a: True)

    def clear(*args):
        replay.query = ""
        return True

    def type_text(serial, value, **kwargs):
        replay.query += value
        return True

    monkeypatch.setattr(keyboard, "clear_text_with_taktik_keyboard", clear)
    monkeypatch.setattr(keyboard, "type_text_human", type_text)
    return replay


def test_search_starts_from_the_top_bar_button_labelled_search(search):
    browser = FacebookBrowser(search.phone, {"search"})
    browser.start(ACCOUNT, "search", "astronomy", search_tab="reels")
    assert "Search" in search.taps and "Search Facebook" not in search.taps
    assert search.screen == "galaxy-a06/search-results-reels"
    assert browser.observe().workflow == "search"


def test_search_types_while_the_cursor_handle_has_its_own_window(search):
    search.entry = "galaxy-a06/search-handle-window"
    search.transitions["galaxy-a06/home-top", "Search"] = search.entry
    assert read_screen(xml(search.entry), SIZE).kind == "search_entry"
    browser = FacebookBrowser(search.phone, {"search"})
    browser.start(ACCOUNT, "search", "astronomy", search_tab="reels")
    assert "Search" in search.taps and "Search Facebook" not in search.taps
    assert search.screen == "galaxy-a06/search-results-reels"
    assert browser.observe().workflow == "search"


def test_comments_open_through_the_count_not_the_composer_button(a06):
    a06.screens["counts-home"] = with_tabs("feed-scrolled-4")
    a06.transitions["galaxy-a06/own-profile-top", "Home, tab 1 of 6"] = "counts-home"
    a06.transitions["galaxy-a06/own-profile-top", "All, 1 of 3"] = "counts-home"
    a06.transitions["counts-home", "2.4K comments"] = (
        "galaxy-a06/comments-feed-photo-no-keyboard"
    )
    a06.transitions["galaxy-a06/comments-feed-photo-no-keyboard", "Close"] = (
        "counts-home"
    )
    browser = FacebookBrowser(a06.phone, {"home"})
    browser.start(ACCOUNT, "home")
    source = browser.observe()
    assert source.author_display_name == "Context Corner"
    a06.taps.clear()
    report = browser.inspect_thread(source, max_scrolls=0)
    assert a06.taps == ["2.4K comments", "Close"]
    assert [c["author_display_name"] for c in report["comments"]] == [
        "Ron Seymor",
        "Brian Flahive",
        "Marta Camargo",
        "Selvan Kugan",
    ]
    assert report["source_key"] == source.source_key
    assert browser.observe(previous=source).identity == source.identity


VERIFICATION = [f"galaxy-a06/account-verification-{i}" for i in range(6)]


def test_account_verification_waits_for_settings_at_rest_before_scrolling(a06):
    """Captured verification frames; the sliding frame comes from another run (synthetic order)."""
    profile, opening, *settings = VERIFICATION
    a06.transitions["galaxy-a06/home-top", "Profile, tab 4 of 6"] = profile
    a06.transitions[profile, "Profile, tab 4 of 6"] = profile
    a06.transitions[settings[-1], "Back"] = profile
    a06.transitions[profile, "Home, tab 1 of 6"] = "galaxy-a06/home-top"
    a06.transitions[profile, "All, 1 of 3"] = "galaxy-a06/home-top"
    arriving = ["galaxy-a06/own-settings-sliding-in", opening]
    read_at_gesture = []

    def open_settings():
        a06.screen = settings[0]

    a06.transitions[profile, "More profile settings"] = open_settings
    original = a06.dump_hierarchy

    def read():
        if a06.screen == settings[0] and arriving:
            return xml(arriving.pop(0))
        return original()

    a06.dump_hierarchy = read
    scrolls = iter(settings[1:])

    def swipe(points, duration):
        read_at_gesture.append(a06.screen)
        a06.gestures.append(points)
        a06.screen = next(scrolls)

    a06.swipe_points = swipe
    browser = FacebookBrowser(a06.phone, {"home"})
    browser.start(ACCOUNT, "home")
    assert browser.browsing_valid
    assert read_at_gesture == settings[:3]


def lagging(name, travel):
    """Synthetic: a captured feed screen whose list moved only `travel` pixels further, as it
    does when a swipe reaches the end of what Facebook has loaded."""
    root = etree.fromstring(xml("galaxy-a06/" + name).encode())
    facebook = next(w for w in root if w.get("package") == "com.facebook.katana")
    for node in facebook.iter("node"):
        left, top, right, bottom = map(
            int, node.get("bounds").replace("][", ",").strip("[]").split(",")
        )
        if top > 43:
            node.set(
                "bounds", f"[{left},{max(43, top - travel)}][{right},{bottom - travel}]"
            )
    return etree.tostring(root, encoding="unicode")


def test_a_swipe_that_stalls_at_the_loaded_end_waits_before_the_next(a06):
    a06.screens["galaxy-a06/home-feed"] = with_tabs("feed-swipe-0")
    a06.screens["galaxy-a06/stalled"] = lagging("feed-swipe-1", 20)
    for tab in ("Home, tab 1 of 6", "All, 1 of 3"):
        a06.transitions["galaxy-a06/own-profile-top", tab] = "galaxy-a06/home-feed"
    swipes = iter(
        ["galaxy-a06/feed-swipe-1", "galaxy-a06/stalled", "galaxy-a06/feed-swipe-2"]
        + ["galaxy-a06/feed-swipe-3"]
    )
    swiped_at = []

    def swipe(points, duration):
        swiped_at.append((a06.screen, a06.now))
        a06.gestures.append(points)
        a06.screen = next(swipes)

    browser = FacebookBrowser(a06.phone, {"home"})
    browser.start(ACCOUNT, "home")
    a06.swipe_points = swipe
    assert browser.observe().author_display_name == "Roya News English"
    browser.advance()
    assert browser.observe().author_display_name == "Nick Raley"
    # How long each screen a swipe landed on stayed before the next swipe.
    pauses = {screen: later - now for (_, now), (screen, later) in pairwise(swiped_at)}
    assert pauses["galaxy-a06/stalled"] >= 3
    assert pauses["galaxy-a06/feed-swipe-1"] < 3
    assert pauses["galaxy-a06/feed-swipe-2"] < 3


def test_startup_launches_a_fresh_facebook_so_home_opens_at_its_head(a06):
    """A resumed Facebook reopens mid-feed (captured: home-reopened-midfeed), where no post can
    prove Home; startup stops the app first so it opens Home at the top."""
    a06.screen = "galaxy-a06/home-reopened-midfeed"
    original = a06.app_stop

    def app_stop(package):
        original(package)
        a06.screen = "galaxy-a06/home-top"

    a06.app_stop = app_stop
    browser = FacebookBrowser(a06.phone, {"home"})
    browser.start(ACCOUNT, "home")
    assert browser.browsing_valid
    assert a06.lifecycle[:2] == [
        ("stop", "com.facebook.katana"),
        ("start", "com.facebook.katana"),
    ]
    assert a06.taps[0] == "Profile, tab 4 of 6"


THREADS = [f"feed-threads-promotion-{i}" for i in range(3)]


def test_threads_promotion_is_a_known_module_that_proves_movement():
    reads = [screen(name) for name in THREADS]
    for read in reads:
        assert [m.key for m in read.navigation_modules] == [
            ("threads_promotion", "Fixture, discover new threads")
        ]
    # The last read has no post with an author: only the promotion shows the feed moved.
    assert not any(p.author_display_name for p in reads[2].posts)
    assert [motion(a, b) for a, b in pairwise(reads)] == [-23.0, -25.0]


def test_a_discover_threads_title_off_the_options_line_is_no_module():
    root = etree.fromstring(xml("galaxy-a06/" + THREADS[0]).encode())
    title = root.xpath('.//*[@content-desc="Fixture, discover new threads"]')[0]
    title.set("bounds", "[66,1400][396,1436]")
    read = read_screen(etree.tostring(root, encoding="unicode"), SIZE)
    assert not read.navigation_modules
