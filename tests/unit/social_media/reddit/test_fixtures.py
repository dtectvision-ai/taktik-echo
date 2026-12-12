"""The Reddit captures: the build they pin, their integrity, and what anonymization left."""

import hashlib
import re

import pytest
from lxml import etree
from unit.social_media.reddit.replay import FIXTURES, MANIFEST

from taktik.core.shared.ui.geometry import bounds

CAPTURES = sorted(MANIFEST["files"])
SYSTEM_UI = "com.android.systemui"
KEYBOARD = "com.alexal1.adbkeyboard"
# The search field is focused on these screens, so the keyboard window shows with Reddit.
WITH_KEYBOARD = {"search-entry.xml", "search-typed.xml"}


def tree(name):
    return etree.parse(str(FIXTURES / name)).getroot()


def values(name, attribute):
    return [
        node.get(attribute) for node in tree(name).iter("node") if node.get(attribute)
    ]


def test_the_manifest_pins_the_build_and_screen_read_from_the_capture_phone():
    assert MANIFEST["package"] == "com.reddit.frontpage"
    assert MANIFEST["activity"] == "launcher.default"
    assert MANIFEST["version_name"] == "2026.48.2"
    assert MANIFEST["version_code"] == 2648040
    assert MANIFEST["size"] == [720, 1600]


def test_the_manifest_lists_exactly_the_fixtures():
    assert set(MANIFEST["files"]) == {path.name for path in FIXTURES.glob("*.xml")}


@pytest.mark.parametrize("name", CAPTURES)
def test_each_fixture_matches_its_hash_and_is_an_anonymized_capture(name):
    evidence = MANIFEST["files"][name]
    data = (FIXTURES / name).read_bytes()
    assert hashlib.sha256(data).hexdigest() == evidence["sha256"]
    assert evidence["anonymized"]
    assert not evidence["synthetic_variant"]
    assert re.fullmatch(r"[0-9a-f]{64}", evidence["source_sha256"])
    assert evidence["source_sha256"] != evidence["sha256"]
    assert evidence["source"].startswith("tests/smoke/reddit-plan/")


@pytest.mark.parametrize("name", CAPTURES)
def test_each_fixture_shows_the_pinned_app_on_the_captured_screen(name):
    nodes = list(tree(name).iter("node"))
    windows = {MANIFEST["package"], SYSTEM_UI}
    if name in WITH_KEYBOARD:
        windows.add(KEYBOARD)
    assert {node.get("package") for node in nodes} == windows
    rects = [bounds(node) for node in nodes if bounds(node)]
    width, height = MANIFEST["size"]
    assert max(rect[2] for rect in rects) == width
    assert max(rect[3] for rect in rects) == height


@pytest.mark.parametrize("name", CAPTURES)
def test_the_account_is_a_fixture_value(name):
    accounts = [
        value
        for value in values(name, "content-desc") + values(name, "text")
        if value.endswith(" account") or value.startswith("u/")
    ]
    assert set(accounts) <= {
        "fixture_account account",
        "u/fixture_account",
        "u/fixture_author_one",
    }


def test_the_profile_names_the_fixture_account():
    assert "u/fixture_account" in values("profile.xml", "text")


def posts(name):
    return [v for v in values(name, "content-desc") if v.startswith("From ")]


def search_results(name):
    return [v for v in values(name, "content-desc") if ", Posted in r/" in v]


@pytest.mark.parametrize("name", CAPTURES)
def test_every_community_author_and_advertiser_is_a_fixture_value(name):
    # A community feed names each post's author where Home names its community.
    origin = (
        r"fixture_author_\w+(, a mod)?"
        if name.startswith("subreddit")
        else r"fixture_sub_\w+"
    )
    for post in posts(name):
        assert re.match(
            rf"From ({origin}, Posted |fixture_brand_\d+, Promoted post, )", post
        )
    for result in search_results(name):
        assert re.search(r", Posted in r/fixture_sub_\d+ ", result)
    for community in values(name, "text"):
        if community.startswith("r/"):
            assert re.fullmatch(r"r/\ufeff?fixture_sub_\w+", community)


WITHOUT_POSTS = {
    "home-loading.xml",
    "profile.xml",
    "following.xml",
    "inbox.xml",
    "video-player.xml",
    "search-entry.xml",
    "search-typed.xml",
    "search-empty-all.xml",
    "search-empty.xml",
}


@pytest.mark.parametrize("name", CAPTURES)
def test_only_the_loaded_feed_captures_show_posts(name):
    shown = search_results(name) if name.startswith("search") else posts(name)
    assert bool(shown) == (name not in WITHOUT_POSTS)


@pytest.mark.parametrize("name", CAPTURES)
def test_the_status_bar_shows_no_notification_and_no_real_time(name):
    root = tree(name)
    icons = root.xpath(f'//node[@resource-id="{SYSTEM_UI}:id/notificationIcons"]')
    assert icons and all(len(icon) == 0 for icon in icons)
    clocks = root.xpath(f'//node[@resource-id="{SYSTEM_UI}:id/clock"]')
    assert [clock.get("text") for clock in clocks] == ["12:00"]
