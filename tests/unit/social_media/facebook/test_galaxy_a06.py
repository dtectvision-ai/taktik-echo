"""Facebook read on a second phone: a Galaxy A06 on Android 16, edge to edge, three-button navigation."""

import hashlib
import json
from types import SimpleNamespace

import pytest
from lxml import etree
from unit.social_media.facebook.replay import FIXTURES, Replay, xml
from unit.social_media.facebook.test_browser import ACCOUNT

from taktik.core.shared.input import taktik_keyboard as keyboard
from taktik.core.social_media.facebook.services.browsing import FacebookBrowser
from taktik.core.social_media.facebook.services.browsing.engagement import settled_menu
from taktik.core.social_media.facebook.ui.screen import read_screen
from taktik.core.social_media.facebook.ui.startup import blank_startup

A06 = FIXTURES / "galaxy-a06"
SIZE = (720, 1600)


def screen(name):
    return read_screen(xml("galaxy-a06/" + name), SIZE)


def test_capture_integrity_and_build_provenance():
    manifest = json.loads((A06 / "manifest.json").read_text())
    assert manifest["version_name"] == "587.0.0.39.55"
    assert manifest["version_code"] == 707414324
    assert manifest["size"] == list(SIZE)
    assert set(manifest["files"]) == {p.name for p in A06.glob("*.xml")}
    for name, evidence in manifest["files"].items():
        data = (A06 / name).read_bytes()
        assert hashlib.sha256(data).hexdigest() == evidence["sha256"]
        assert evidence["anonymized"] and not evidence["synthetic_variant"]


STATUS_BAR = (0, 0, 720, 43)
NAVIGATION_BAR = (0, 1510, 720, 1600)
BETWEEN_BARS = (0, 43, 720, 1510)


def with_window(name, package, rect):
    """A capture with one more top-level window: a synthetic variant."""
    root = etree.fromstring(xml("galaxy-a06/" + name).encode())
    window = etree.SubElement(root, "node")
    left, top, right, bottom = rect
    window.attrib.update(
        {
            "package": package,
            "class": "android.widget.FrameLayout",
            "bounds": f"[{left},{top}][{right},{bottom}]",
            "visible-to-user": "true",
            "enabled": "true",
            "clickable": "false",
        }
    )
    return read_screen(etree.tostring(root, encoding="unicode"), SIZE)


@pytest.mark.parametrize(
    ("name", "kind"),
    [
        ("feed-scrolled-3", "feed"),
        ("own-settings-top", "own_settings"),
        ("post-menu-feed", "post_menu"),
        ("reel-menu", "post_menu"),
        ("media-viewer-photo", "media_viewer"),
        ("author-profile-page", "profile"),
        ("search-entry-after-results-back", "search_entry"),
    ],
)
def test_system_bar_windows_inset_the_viewport_and_are_not_overlays(name, kind):
    read = screen(name)
    assert read.kind == kind
    assert read.viewport == BETWEEN_BARS
    assert read.overlays == ()
    assert all(region[1] >= 43 and region[3] <= 1510 for region in read.scroll_regions)


def test_a_keyboard_over_the_comments_stays_an_overlay():
    read = screen("comments-feed-photo")
    assert read.kind == "comments"
    assert read.overlays == ((0, 928, 720, 1510),)


@pytest.mark.parametrize(
    ("package", "rect"),
    [
        ("com.android.systemui", (24, 0, 696, 160)),
        ("com.android.systemui", (0, 0, 720, 400)),
        ("com.android.systemui", (0, 600, 720, 700)),
        ("com.example.other", (0, 0, 720, 120)),
    ],
)
def test_a_window_that_is_not_a_system_bar_still_covers_the_screen(package, rect):
    read = with_window("feed-scrolled-3", package, rect)
    assert read.kind == "feed"
    assert rect in read.overlays


def test_search_reads_between_the_bars():
    entry = screen("search-entry-typed")
    assert entry.kind == "search_entry"
    assert entry.query == "astronomy"
    results = screen("search-results-reels")
    assert results.kind == "search_results"
    assert results.search_tab == "reels"
    assert results.query == "astronomy"
    assert results.posts and all(p.kind == "reel_result" for p in results.posts)


def test_comments_close_header_sits_below_the_status_bar():
    for name in ("comments-feed-photo-no-keyboard", "comments-from-counts-row"):
        assert screen(name).comments_close_present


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


def test_notification_shade_beside_the_navigation_bar_is_a_system_cover():
    read = screen("system-shade-over-home")
    assert read.kind == "system_cover"
    assert read.overlays == ((0, 0, *SIZE),)
    assert not read.posts and not read.controls


def test_a_full_display_system_window_without_the_notification_panel_is_no_shade():
    root = etree.fromstring(xml("galaxy-a06/system-shade-over-home").encode())
    panel = root.xpath(
        './/*[@resource-id="com.android.systemui:id/notification_panel"]'
    )
    panel[0].getparent().remove(panel[0])
    read = read_screen(etree.tostring(root, encoding="unicode"), SIZE)
    assert read.kind != "system_cover"


def blank_shell(*extra_windows):
    """Synthetic: an empty edge-to-edge Facebook window between the captured A06 bars."""
    root = etree.fromstring(xml("galaxy-a06/home-top").encode())
    facebook = next(w for w in root if w.get("package") == "com.facebook.katana")
    for child in list(facebook):
        facebook.remove(child)
    content = etree.SubElement(facebook, "node")
    content.attrib.update({**facebook.attrib, "resource-id": "android:id/content"})
    for window in extra_windows:
        root.append(window)
    return etree.tostring(root, encoding="unicode")


def test_blank_startup_shell_is_recognized_between_system_bar_windows():
    assert blank_startup(blank_shell(), SIZE)
    other = etree.Element("node")
    other.attrib.update(
        {"package": "com.example.other", "bounds": "[0,600][720,700]", "class": "x"}
    )
    assert not blank_startup(blank_shell(other), SIZE)


TOP_BAR_TO_TABS = (0, 126, 720, 1405)


@pytest.mark.parametrize(
    "name",
    [
        "home-top",
        "home-relaunched",
        "home-after-search-exit",
        "home-chrome-revealed-midfeed",
        "feed-after-profile-back",
        "feed-after-media-back",
        "feed-caption-expanded",
        "feed-counts-row",
    ],
)
def test_home_without_a_menu_button_reads_between_its_top_bar_and_tabs(name):
    home = screen(name)
    assert home.kind == "home"
    assert home.viewport == TOP_BAR_TO_TABS
    assert home.posts[0].author_display_name
    assert not any(c.label == "Menu" for c in home.controls)


def test_post_detail_reads_with_its_own_top_bar():
    detail = screen("detail-post-from-timestamp")
    assert detail.kind == "detail"
    assert detail.viewport == BETWEEN_BARS


def test_menu_tab_page_is_the_account_menu():
    menu = screen("account-menu")
    assert menu.kind == "account_menu"
    assert not menu.posts


def test_a_second_unknown_page_beside_the_menu_page_is_refused():
    root = etree.fromstring(xml("galaxy-a06/account-menu").encode())
    page = root.xpath('.//*[@resource-id="android:id/content"]')[-1]
    extra = etree.SubElement(page, "node")
    extra.attrib.update({**page[0].attrib, "bounds": "[0,600][720,900]"})
    read = read_screen(etree.tostring(root, encoding="unicode"), SIZE)
    assert read.kind == "unsupported"


def test_a_clickable_layer_below_the_top_bar_is_still_refused():
    root = etree.fromstring(xml("galaxy-a06/home-top").encode())
    bar = root.xpath('.//*[@class="android.widget.FrameLayout" and @clickable="true"]')[
        0
    ]
    bar.set("bounds", "[0,600][720,683]")
    read = read_screen(etree.tostring(root, encoding="unicode"), SIZE)
    assert read.kind == "unsupported"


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


def with_tabs(name):
    """Synthetic: the captured Home tab row over a captured feed screen, as Home."""
    root = etree.fromstring(xml("galaxy-a06/" + name).encode())
    tabs = etree.fromstring(xml("galaxy-a06/home-top").encode()).xpath(
        './/*[starts-with(@content-desc,"Home, tab")]/..'
    )[0]
    tabs.set("drawing-order", "99")
    facebook = next(w for w in root if w.get("package") == "com.facebook.katana")
    facebook[0].append(tabs)
    return etree.tostring(root, encoding="unicode")


@pytest.mark.parametrize("name", ["feed-scrolled-4", "feed-after-comments-close"])
def test_engagement_bar_with_a_counts_row_offers_the_count_as_comments_entry(name):
    post = screen(name).posts[0]
    labels = [c.label for c in post.controls]
    assert "2.4K comments" in labels and "Comment" in labels
    assert not any(label.startswith("Comment, ") for label in labels)


def test_a_screen_with_only_an_engagement_bar_reads_as_feed():
    root = etree.fromstring(xml("galaxy-a06/feed-scrolled-4").encode())
    landmarks = './/*[starts-with(@content-desc,"More options for ") or starts-with(@content-desc,"View reel by")]'
    for node in root.xpath(landmarks):
        node.set("content-desc", "")
    assert read_screen(etree.tostring(root, encoding="unicode"), SIZE).kind == "feed"
    for node in root.xpath('.//*[@content-desc="Comment"]'):
        node.set("content-desc", "Reply")
    assert (
        read_screen(etree.tostring(root, encoding="unicode"), SIZE).kind
        == "unsupported"
    )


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


@pytest.mark.parametrize(
    ("name", "first"),
    [
        ("comments-feed-photo-no-keyboard", ("Ron Seymor", "Put real American")),
        ("comments-feed-photo-scrolled", ("Selvan Kugan", "I thought that Ukraine")),
        ("comments-from-counts-row", ("Outsports", "https://www.outsports.com")),
        ("reel-comments", ("JM Barry", 'Is his an "honorary"')),
    ],
)
def test_bubble_comments_read_author_and_body(name, first):
    comments = screen(name).posts
    assert comments and all(c.kind == "comment" and c.observable for c in comments)
    assert comments[0].author_display_name == first[0]
    assert comments[0].caption.startswith(first[1])


def test_a_bubble_without_a_text_body_is_not_a_comment():
    names = [c.author_display_name for c in screen("reel-comments").posts]
    assert "Claire Bigelow" not in names


def test_short_profile_header_names_its_owner_despite_a_post_by_them_below():
    profile = screen("author-profile-page")
    assert profile.kind == "profile"
    assert profile.display_name == "Context Corner"
    assert [c.label for c in profile.profile_actions] == ["Add friend", "Message"]


def test_profile_with_a_biography_keeps_its_actions():
    profile = screen("reel-author-profile")
    assert profile.display_name == "Parker Lane"
    assert [c.label for c in profile.profile_actions] == ["Follow", "Message"]


def test_without_a_known_action_row_a_post_by_the_owner_keeps_the_name_ambiguous():
    root = etree.fromstring(xml("galaxy-a06/author-profile-page").encode())
    for node in root.xpath('.//*[@content-desc="Add friend" or @text="Add friend"]'):
        node.set("content-desc", "Unknown")
        node.set("text", "Unknown")
    read = read_screen(etree.tostring(root, encoding="unicode"), SIZE)
    assert read.kind == "profile"
    assert read.display_name is None and read.profile_actions == ()


def test_a_window_still_sliding_in_is_not_read():
    read = screen("own-settings-sliding-in")
    assert read.kind == "window_moving"
    assert read.viewport is None and not read.controls and not read.posts


def test_the_same_window_at_rest_is_read():
    assert screen("account-verification-2").kind == "own_settings"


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
