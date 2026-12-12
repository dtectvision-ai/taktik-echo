"""Public identities require exact platform hosts and direct native post paths."""

import pytest

from taktik.core.shared.post_urls import canonicalize, links_in, post_link_in


@pytest.mark.parametrize(
    "host",
    [
        "x.com",
        "www.x.com",
        "m.x.com",
        "twitter.com",
        "www.twitter.com",
        "mobile.twitter.com",
        "m.twitter.com",
    ],
)
def test_x_aliases_preserve_native_identity_without_share_tracking(host):
    assert canonicalize(
        "x", f"https://{host}/NASA/status/123456789/?s=19&t=abc#top"
    ) == (
        "https://x.com/NASA/status/123456789",
        "123456789",
    )


@pytest.mark.parametrize(
    "value",
    [
        "http://x.com/NASA/status/123",
        "https://x.com.evil.test/NASA/status/123",
        "https://evil.test/NASA/status/123",
        "https://x.com@evil.test/NASA/status/123",
        "https://user@x.com/NASA/status/123",
        "https://@x.com/NASA/status/123",
        "https://x.com:443/NASA/status/123",
        "https://x.com:0/NASA/status/123",
        "https://x.com:bad/NASA/status/123",
        "https://x.com/NASA/status/0",
        "https://x.com/NASA/status/0123",
        "https://x.com/NASA/status/18446744073709551616",
        "https://x.com/NASA/status/123/photo/1",
        "https://x.com/NASA/status/123/other",
        "https://x.com/NASA/status/١٢٣",
        "https://x.com/NASA/status/1\n",
        "https://x.com/NASA/status/1\\foo",
        "https://x.com/NASA/status/%31",
        "https://x.com/NASA/status/123 https://x.com/other/status/456",
        "https://x.com/NASA",
        "https://x.com/i/web/status/123",
        "https://x.com/i/status/123",
        "https://t.co/abc",
        None,
    ],
)
def test_x_rejects_unattributed_ambiguous_or_non_native_links(value):
    with pytest.raises(ValueError):
        canonicalize("x", value)


@pytest.mark.parametrize(
    "platform,value,expected",
    [
        (
            "instagram",
            "https://www.instagram.com/reel/Ab_c/?igsh=abc&utm_source=copy&other=1",
            ("https://www.instagram.com/reel/Ab_c/", "Ab_c"),
        ),
        (
            "tiktok",
            "https://m.tiktok.com/@creator/photo/123?is_copy_url=1&other=1",
            ("https://www.tiktok.com/@creator/photo/123", "123"),
        ),
    ],
)
def test_the_path_alone_names_an_instagram_or_tiktok_post(platform, value, expected):
    assert canonicalize(platform, value) == expected


@pytest.mark.parametrize(
    "path",
    ["/p/Ab_c/", "/alice.b/p/Ab_c", "/alice/p/Ab_c/"],
)
def test_an_instagram_author_prefix_names_the_same_post(path):
    assert canonicalize("instagram", "https://www.instagram.com" + path) == (
        "https://www.instagram.com/p/Ab_c/",
        "Ab_c",
    )


def test_instagram_reel_spellings_share_one_url():
    reel = ("https://www.instagram.com/reel/Ab_c/", "Ab_c")
    assert canonicalize("instagram", "https://instagram.com/reels/Ab_c") == reel
    assert (
        canonicalize("instagram", "https://www.instagram.com/alice/reel/Ab_c/") == reel
    )


def test_instagram_tv_posts_keep_their_kind():
    assert canonicalize("instagram", "https://www.instagram.com/tv/Ab_c/?igsh=x") == (
        "https://www.instagram.com/tv/Ab_c/",
        "Ab_c",
    )


@pytest.mark.parametrize("platform", ["reddit", "unknown"])
def test_a_platform_without_post_rules_is_refused_as_a_value_error(platform):
    with pytest.raises(ValueError):
        canonicalize(platform, "https://reddit.com/r/a/comments/1/")


def test_a_post_link_is_found_inside_free_text():
    text = "Look (https://www.tiktok.com/@creator/video/123?is_copy_url=1)."
    assert post_link_in("tiktok", text) == "https://www.tiktok.com/@creator/video/123"


def test_the_first_link_that_names_a_post_wins():
    text = "https://example.com/a https://www.instagram.com/p/Ab_c/, https://www.instagram.com/p/Zz/"
    assert post_link_in("instagram", text) == "https://www.instagram.com/p/Ab_c/"


@pytest.mark.parametrize(
    "text",
    [
        None,
        "",
        "no link here",
        "http://www.instagram.com/p/Ab_c/",
        "https://user@www.instagram.com/p/Ab_c/",
        "https://www.instagram.com/alice/",
        "https://www.tiktok.com/@creator/video/123",
    ],
)
def test_text_without_a_post_link_of_the_platform_names_none(text):
    assert post_link_in("instagram", text) is None


def test_a_facebook_post_link_keeps_the_query_that_names_the_post():
    link = "https://www.facebook.com/permalink.php?story_fbid=123&id=456"
    assert post_link_in("facebook", f"see {link}.") == link


def test_links_in_drop_the_punctuation_that_trails_them_in_prose():
    text = "a (https://x.test/a), https://x.test/b. http://x.test/c"
    assert links_in(text) == ["https://x.test/a", "https://x.test/b"]
    assert links_in(None) == []


@pytest.mark.parametrize(
    "value",
    [
        "https://www.reddit.com/r/cats/comments/1abc2de/a_title_slug/",
        "https://reddit.com/r/cats/comments/1abc2de/a_title_slug/?share_id=x&utm_source=y",
        "https://old.reddit.com/r/cats/comments/1abc2de",
        "https://m.reddit.com/r/cats/comments/1abc2de/a_title_slug",
    ],
)
def test_a_reddit_comments_link_names_its_post_by_its_native_id(value):
    assert canonicalize("reddit", value) == (
        "https://www.reddit.com/r/cats/comments/1abc2de/",
        "1abc2de",
    )


def test_a_reddit_share_link_stays_opaque_without_a_native_id():
    assert canonicalize("reddit", "https://www.reddit.com/r/cats/s/u5Pv9znTbs?x=1") == (
        "https://www.reddit.com/r/cats/s/u5Pv9znTbs",
        None,
    )


@pytest.mark.parametrize(
    "value",
    [
        "http://www.reddit.com/r/cats/comments/1abc2de/",
        "https://www.reddit.com.evil.example/r/cats/comments/1abc2de/",
        "https://user@www.reddit.com/r/cats/comments/1abc2de/",
        "https://www.reddit.com/r/cats/comments/1abc2de/a_title_slug/kxyz12/",
        "https://www.reddit.com/r/cats/",
        "https://www.reddit.com/user/someone/comments/1abc2de/",
        "https://redd.it/1abc2de",
    ],
)
def test_reddit_refuses_other_hosts_comments_and_pages_that_are_no_post(value):
    with pytest.raises(ValueError):
        canonicalize("reddit", value)
