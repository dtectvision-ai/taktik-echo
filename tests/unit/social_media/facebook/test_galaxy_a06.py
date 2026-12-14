"""Facebook read on a second phone: a Galaxy A06 on Android 16, edge to edge, three-button navigation."""

import hashlib
import json
from types import SimpleNamespace

import pytest
from lxml import etree
from unit.social_media.facebook.replay import FIXTURES, xml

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
