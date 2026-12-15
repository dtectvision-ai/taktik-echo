"""Captured native attribution and conservative ambiguity boundaries."""

import hashlib
import json

import pytest
from lxml import etree
from unit.social_media.facebook.replay import FIXTURES, xml

from taktik.core.social_media.facebook.ui.account import FacebookAccount
from taktik.core.social_media.facebook.ui.screen import read_screen


def screen(name):
    return read_screen(xml(name), (1080, 2340))


def test_capture_integrity_and_build_provenance():
    manifest = json.loads((FIXTURES / "manifest.json").read_text())
    assert manifest["version_name"] == "587.0.0.39.55"
    assert manifest["version_code"] == 707414324
    assert set(manifest["files"]) == {p.name for p in FIXTURES.glob("*.xml")}
    for name, evidence in manifest["files"].items():
        data = (FIXTURES / name).read_bytes()
        assert hashlib.sha256(data).hexdigest() == evidence["sha256"]
        assert evidence["anonymized"]


def test_removed_resource_ids_and_unicode_author_are_read_from_header():
    post = screen("home").posts[0]
    assert post.author_display_name == "מקור בדיקה"
    assert "שלום" in post.caption
    assert post.caption_complete is False
    assert post.context["translation"] == "translated"
    assert not post.context["advertising"]


def test_account_menu_does_not_expose_underlying_home_posts():
    menu = screen("menu")
    assert menu.kind == "account_menu"
    assert not menu.posts


def test_own_settings_require_a_visible_canonical_reference():
    assert screen("own-settings").profile_url is None
    assert (
        screen("own-settings-link").profile_url
        == "https://www.facebook.com/profile.php?id=100000000000001"
    )


@pytest.mark.parametrize(
    "value",
    [
        "Fixture Account",
        "https://www.facebook.com/share/ABC123/",
        "https://facebook.com/profile.php?id=1&id=2",
        "https://facebook.com.evil.test/person",
        "https://facebook.com/reel/123",
        "https://facebook.com:443/person",
    ],
)
def test_account_identity_rejects_display_names_and_opaque_or_ambiguous_urls(value):
    with pytest.raises(ValueError):
        FacebookAccount(value)


def test_reel_full_accessibility_caption_does_not_claim_visible_reading():
    post = screen("reels").posts[0]
    assert "#fixturecreator" in post.context["accessibility_caption"]
    assert post.caption is None
    assert post.caption_complete is None
    assert post.context["reaction"] == "none"


def test_album_members_keep_caption_and_content_identity_as_tiles_appear():
    before = screen("home-album").posts[0]
    after = screen("home-album-scrolled").posts[0]
    assert before.content_key == after.content_key
    assert before.navigation_key == after.navigation_key
    assert "+18" not in after.navigation_key[2]
    assert after.context["album_count"] == 21
    assert [m.index for m in before.media] == [0, 1]
    assert [m.index for m in after.media] == [0, 1, 2]


def test_authored_plus_number_is_not_assumed_to_be_an_album_control():
    root = etree.fromstring(xml("home-album-scrolled").encode())
    counter = root.xpath('.//*[@text="+18"]')[0]
    sibling = counter.getparent()[0]
    sibling.set("content-desc", "Unidentified image")
    counter.getparent().set("class", "android.view.ViewGroup")
    after = read_screen(etree.tostring(root), (1080, 2340)).posts[0]
    assert "+18" in after.navigation_key[2]


@pytest.mark.parametrize(
    "change", ["absent_close", "wrong_container", "unrelated_close"]
)
def test_prompt_words_without_native_prompt_structure_remain_authored(change):
    root = etree.fromstring(xml("home-clipped-interest-prompt").encode())
    title = root.xpath('.//*[@text="Are you interested in this post?"]')[0]
    prompt = title.getparent().getparent()
    close = prompt.xpath('./node[@content-desc="Close"]')[0]
    if change == "absent_close":
        prompt.remove(close)
    elif change == "wrong_container":
        prompt.set("class", "android.view.ViewGroup")
    else:
        close.set("bounds", "[10,100][80,180]")
    post = read_screen(etree.tostring(root), (1080, 2340)).posts[0]
    assert "Are you interested in this post?" in post.navigation_key[2]
    assert post.caption_complete is False


def test_mixed_search_results_never_become_posts():
    result = screen("search-all")
    assert (result.kind, result.query, result.search_tab) == (
        "search_results",
        "astronomy",
        "all",
    )
    assert not result.posts


def test_reels_result_tiles_have_independent_attribution_and_truncated_captions():
    result = screen("search-reels")
    assert len(result.posts) == 4
    assert all(
        p.observable and p.kind == "reel_result" and p.caption_complete is False
        for p in result.posts
    )
    assert result.posts[0].author_display_name == "Reel Author A"
    assert result.posts[0].author is None


def test_comments_never_supply_main_post_author_or_caption():
    result = screen("comments")
    assert result.kind == "comments"
    assert all(p.kind == "comment" for p in result.posts)
    assert result.posts[0].author_display_name == "Comment Author A"
    assert all(p.author_display_name != "מקור בדיקה" for p in result.posts)


def test_native_detail_separates_reporter_mention_from_outer_author():
    post = screen("home-expanded").posts[0]
    assert post.author_display_name == "מקור בדיקה"
    assert post.caption.endswith("Fixture Reporter")
    assert post.caption_complete is True


def test_duplicate_author_control_leaves_identity_unknown():
    root = etree.fromstring(xml("home").encode())
    author = root.xpath('.//*[@text="מקור בדיקה" and @class="android.widget.Button"]')[
        0
    ]
    author.getparent().append(etree.fromstring(etree.tostring(author)))
    post = read_screen(etree.tostring(root), (1080, 2340)).posts[0]
    assert post.author_display_name is None
    assert not post.observable


@pytest.mark.parametrize(
    "value",
    [
        "garbage",
        "<hierarchy>",
        '<!DOCTYPE hierarchy [<!ENTITY x "secret">]><hierarchy/>',
    ],
)
def test_malformed_or_entity_hierarchies_are_unsupported(value):
    assert read_screen(value, (1080, 2340)).kind == "unsupported"


@pytest.mark.parametrize(
    "name", ["collage-post-image-response", "gallery-post-image-response"]
)
def test_image_response_page_below_the_status_bar_reads_as_feed_without_posts(name):
    read = screen(name)
    assert read.kind == "feed"
    assert read.viewport[1] == 136
    assert read.overlays == ()
    assert not read.posts
