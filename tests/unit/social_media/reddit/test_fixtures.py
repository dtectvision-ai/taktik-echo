"""The Reddit captures: the build they pin, their integrity, and what anonymization left."""

import hashlib
import re

import pytest
from lxml import etree
from PIL import Image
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
def test_the_account_and_every_user_named_by_u_are_fixture_values(name):
    accounts = [
        value
        for value in values(name, "content-desc") + values(name, "text")
        # The post menu offers to block the post's author, a label that names no account.
        if value.endswith(" account") and value != "Block account"
    ]
    users = [
        value
        for value in values(name, "content-desc") + values(name, "text")
        if value.startswith("u/")
    ]
    assert set(accounts) <= {"fixture_account account"}
    assert all(re.fullmatch(r"u/fixture_(account|author_[a-z]+)", u) for u in users)


def test_the_profile_names_the_fixture_account():
    assert "u/fixture_account" in values("profile.xml", "text")


def posts(name):
    return [v for v in values(name, "content-desc") if v.startswith("From ")]


def search_results(name):
    """The result cards; a post detail's header names its community the same way."""
    return [
        v
        for v in values(name, "content-desc")
        if ", Posted in r/" in v and not v.startswith("Posted by ")
    ]


COMMUNITY_FEEDS = ("subreddit", "engage-community", "engage-home-community")


@pytest.mark.parametrize("name", CAPTURES)
def test_every_community_author_and_advertiser_is_a_fixture_value(name):
    # A community feed names each post's author where Home names its community.
    origin = (
        r"fixture_author_\w+(, a mod)?"
        if name.startswith(COMMUNITY_FEEDS)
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


@pytest.mark.parametrize("name", CAPTURES)
def test_every_detail_header_comment_author_and_advertiser_is_a_fixture_value(name):
    described = values(name, "content-desc")
    for header in (v for v in described if v.startswith("Posted by ")):
        assert re.match(
            r"Posted by u/fixture_author_[a-z]+, Posted in r/fixture_sub_\d+, ", header
        )
    for comment in (v for v in described if v.startswith("Level ")):
        assert re.match(r"Level \d+ comment by fixture_author_[a-z]+(,|$)", comment)
    for ad in (v for v in described if v.startswith("Ad from ")):
        assert re.match(r"Ad from fixture_brand_\d+, Promoted, ", ad)


# The screens an inspection visits show one post, or a user, and no feed of posts.
VISITS = {
    name
    for name in CAPTURES
    if name.startswith(("detail", "thread", "viewer-")) or name == "post-menu.xml"
}
WITHOUT_POSTS = VISITS | {
    "home-loading.xml",
    "profile.xml",
    "following.xml",
    "inbox.xml",
    "video-player.xml",
    "search-entry.xml",
    "search-typed.xml",
    "search-empty-all.xml",
    "search-empty.xml",
    "engage-alerts-sheet.xml",
    "engage-community-menu.xml",
    "engage-community-saved-menu.xml",
    "engage-detail-saved-menu.xml",
    "engage-home-detail.xml",
    "engage-home-menu.xml",
    "engage-leave-dialog.xml",
    "engage-welcome-sheet.xml",
    "visit-birthday-prompt.xml",
    "visit-profile-error.xml",
    "visit-profile-no-username.xml",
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


# Labels that Reddit itself puts among a post's title and body.
APP_LABELS = {"Image", "gallery", "Video", "Translations", "available"}
MADE_UP = re.compile(
    r"([a-z]|([bcdfghjklmnpqrstvwxz][aeiouy])+[bcdfghjklmnpqrstvwxz]?)",
    re.IGNORECASE,
)
# The first captures were reworded by hand, in English.
REWORDED_BY_HAND = {"home.xml", "home-scrolled.xml", "home-loading.xml"}


def real_words(text):
    """The words of a title or a body that the anonymizing script would not write."""
    text = re.sub(r"fixture_\w+", "", text)
    return [
        word
        for word in re.findall(r"[A-Za-z]+", text)
        if word not in APP_LABELS and not MADE_UP.fullmatch(word)
    ]


@pytest.mark.parametrize("name", sorted(set(CAPTURES) - REWORDED_BY_HAND))
def test_every_title_and_body_is_made_of_made_up_words(name):
    texts = [result.split(", Posted in r/")[0] for result in search_results(name)]
    for post in posts(name):
        after_the_age = re.sub(
            r"^From .*?, (Promoted post|Posted [^,]+), |Flair: ", "", post
        )
        texts.append(re.split(r", [\d,]+ upvotes?", after_the_age)[0])
    for body in tree(name).iter("node"):
        if body.get("resource-id") == "formatted_fbp_body":
            texts += [node.get("text") for node in body.iter("node")]
    assert [word for text in texts for word in real_words(text or "")] == []


def test_a_real_word_among_made_up_ones_is_found():
    assert real_words("Dobuk gifi the gik, r/fixture_sub_27") == ["the"]


def test_the_manifest_lists_exactly_the_prompts():
    listed = set(MANIFEST["prompts"]["files"])
    assert listed == {
        f"prompts/{path.name}" for path in (FIXTURES / "prompts").iterdir()
    }


VOTE_CROPS = {"vote-none.png", "vote-up.png", "vote-down.png"}


def test_the_manifest_lists_the_vote_control_crops_of_the_capture_phone():
    assert set(MANIFEST["images"]) == VOTE_CROPS
    assert {path.name for path in FIXTURES.glob("*.png")} == VOTE_CROPS


@pytest.mark.parametrize("name", sorted(VOTE_CROPS))
def test_each_vote_crop_matches_its_hash_and_its_crop_of_a_capture_screenshot(name):
    evidence = MANIFEST["images"][name]
    data = (FIXTURES / name).read_bytes()
    left, top, right, bottom = evidence["crop"]
    assert hashlib.sha256(data).hexdigest() == evidence["sha256"]
    assert re.fullmatch(r"[0-9a-f]{64}", evidence["source_sha256"])
    assert evidence["source"].startswith("tests/smoke/reddit-plan/5-engagement/")
    assert Image.open(FIXTURES / name).size == (right - left, bottom - top)
