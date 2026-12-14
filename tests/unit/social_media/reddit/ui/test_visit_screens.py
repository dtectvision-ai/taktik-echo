"""The screens an inspection visits, read from their captures: the post detail with its body and
its thread, the post menu, another user's profile and the media viewer."""

import pytest
from lxml import etree
from unit.shared.rescaled_screens import rescale
from unit.social_media.reddit.home import SIZES
from unit.social_media.reddit.replay import CAPTURED_SIZE, xml

from taktik.core.shared.ui.geometry import bounds, intersection
from taktik.core.social_media.reddit.ui.detail import Comment, MoreReplies
from taktik.core.social_media.reddit.ui.screen import read_screen


def screen(name, size=CAPTURED_SIZE, captured=None):
    captured = captured or xml(name)
    if size != CAPTURED_SIZE:
        captured = rescale(captured, CAPTURED_SIZE, size)
    return read_screen(captured, size)


def comments(name, size=CAPTURED_SIZE):
    return [row for row in screen(name, size).detail.rows if isinstance(row, Comment)]


def test_a_post_detail_names_the_post_its_author_and_its_community():
    detail = screen("detail").detail

    assert (detail.title, detail.author, detail.community) == (
        "Gadodag kigek bedake fobid.",
        "fixture_author_seven",
        "fixture_sub_33",
    )
    assert (detail.age, detail.flair) == ("4 months ago", "Gabofufebe")


@pytest.mark.parametrize("size", SIZES)
def test_the_author_line_is_the_first_line_of_the_header_metadata(size):
    shown = screen("detail", size)
    left, top, right, bottom = shown.detail.author_target

    assert left < right and top < bottom
    assert shown.viewport[1] <= top and bottom <= shown.viewport[3]


def test_the_body_holds_whole_paragraphs_without_list_bullets_and_ends_off_screen():
    detail = screen("detail").detail

    assert detail.paragraphs[0] == "Bobid kufakoke,"
    assert len(detail.paragraphs) == 10
    assert "•" not in detail.paragraphs
    assert not detail.body_ended


def test_the_counts_row_below_the_body_ends_it():
    assert screen("detail-2").detail.body_ended
    assert screen("detail-from-search").detail.body_ended


@pytest.mark.parametrize("size", SIZES)
def test_the_viewport_of_a_detail_ends_above_its_comment_field(size):
    shown = screen("detail", size)
    width, height = size

    assert shown.kind == "post_detail"
    assert shown.viewport[0] == 0 and shown.viewport[2] == width
    assert shown.viewport[3] < height * 0.9
    (next_comment,) = shown.interactive
    assert shown.viewport[1] < next_comment[1] < shown.viewport[3]


def test_a_detail_offers_its_back_control_and_its_post_menu():
    assert {"Back", "Post menu"} <= set(screen("detail").controls)


def test_a_comment_carries_its_depth_author_age_score_and_body():
    first, moderator, *_ = comments("detail-3")

    assert (first.depth, first.author, first.age) == (
        1,
        "fixture_author_nine",
        "4 months ago",
    )
    assert (first.score, first.score_label, first.body) == (172, "172 votes", "!bedake")
    assert (moderator.depth, moderator.author, moderator.score) == (
        2,
        "fixture_author_seven",
        106,
    )
    assert first.complete and not first.collapsed


def test_a_comment_whose_footer_is_off_screen_is_incomplete():
    *_, cut = comments("detail-3")

    assert (cut.author, cut.body, cut.complete) == (
        "fixture_author_eleven",
        "[GIF]",
        False,
    )


def test_a_row_cut_above_its_header_is_left_to_the_screen_that_drew_the_header():
    shown = comments("detail-7")

    assert shown[0].author == "fixture_author_eighteen"
    assert len(shown) == 7


def test_a_collapsed_comment_shows_its_author_and_age_only():
    collapsed = [c for c in comments("detail-7") if c.collapsed]

    assert [(c.depth, c.author, c.age, c.score, c.body) for c in collapsed] == [
        (7, "fixture_author_nineteen", "2 months ago", None, ""),
        (7, "fixture_author_twenty", "3 months ago", None, ""),
    ]
    assert all(c.complete for c in collapsed)


@pytest.mark.parametrize("size", SIZES)
def test_rows_of_more_replies_take_the_depth_their_indentation_lines_up_with(size):
    more = [
        r for r in screen("thread-6", size).detail.rows if isinstance(r, MoreReplies)
    ]

    assert [(r.label, r.count, r.depth) for r in more] == [
        ("1 more reply", 1, 6),
        ("2 more replies", 2, 5),
        ("2 more replies", 2, 4),
    ]


def test_the_post_menu_offers_copy_link():
    menu = screen("post-menu")

    assert menu.kind == "post_menu"
    assert {"Copy link", "Save", "Share"} <= set(menu.controls)


def test_another_users_profile_names_the_user_and_offers_back():
    profile = screen("user-profile")

    assert profile.kind == "user_profile"
    assert "Back" in profile.controls
    assert profile.user.username == "fixture_author_seven"
    assert (profile.user.karma, profile.user.account_age) == (
        "726,181 Karma",
        "Account is 13 years old",
    )


def test_a_profile_that_shows_no_username_still_reads_as_another_users_profile():
    profile = screen("visit-profile-no-username")

    assert profile.kind == "user_profile"
    assert "Back" in profile.controls
    assert profile.user.username is None
    assert profile.user.display_name == "fixture_author_thirtynine"


def test_the_birthday_prompt_reads_as_the_age_gate():
    assert screen("visit-birthday-prompt").kind == "age_gate"


def test_the_profile_that_failed_to_load_reads_as_unknown():
    assert screen("visit-profile-error").kind == "unknown"


@pytest.mark.parametrize(
    ("name", "media", "author"),
    [
        ("viewer-album", "image", "fixture_author_twentyone"),
        ("viewer-video", "video", "fixture_author_twentytwo"),
        ("viewer-image", "image", "fixture_author_twentythree"),
    ],
)
def test_the_media_viewer_names_its_content_and_the_post(name, media, author):
    viewer = screen(name).viewer

    assert (viewer.media, viewer.author) == (media, author)
    assert viewer.content[3] > CAPTURED_SIZE[1] // 2
    assert viewer.title


# What the viewer draws over its content, each a control, a label or a bar.
OVERLAID = (
    "com.android.systemui:id/status_bar",
    "fbp_header",
    "creditBar_avatar",
    "creditBar_primary_nameplate",
    "upvote_button",
    "share_button",
    "gallery_indicator",
    "bottom_controls",
)


def overlaid(captured):
    root = etree.fromstring(captured.encode("utf-8"))
    return [bounds(n) for n in root.iter("node") if n.get("resource-id") in OVERLAID]


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("name", ["viewer-album", "viewer-video", "viewer-image"])
def test_frames_of_the_viewer_leave_out_its_overlays_and_the_status_bar(name, size):
    viewer = screen(name, size).viewer
    drawn = overlaid(rescale(xml(name), CAPTURED_SIZE, size))

    assert intersection(viewer.capture, viewer.content) == viewer.capture
    assert not any(intersection(viewer.capture, o) for o in drawn)
    assert viewer.capture != viewer.content


def test_frames_take_the_largest_part_of_the_content_no_overlay_covers():
    viewer = screen("viewer-album").viewer

    assert viewer.content == (0, 43, 720, 1382)
    # Left of the action rail, between the header and the author line.
    assert viewer.capture == (0, 142, 607, 1157)


def without_overlays(name):
    """The viewer a few seconds after it opened, once its overlays hid."""
    root = etree.fromstring(xml(name).encode("utf-8"))
    content = next(
        n for n in root.iter("node") if n.get("resource-id") == "content_video_view"
    )
    content.set("content-desc", "Video, overlays hidden")
    for node in list(content) + [
        n for n in root.iter("node") if n.get("resource-id") == "fbp_header"
    ]:
        node.getparent().remove(node)
    return etree.tostring(root, encoding="unicode")


def test_frames_of_a_viewer_whose_overlays_hid_take_its_whole_content():
    viewer = screen("viewer-video", captured=without_overlays("viewer-video")).viewer

    assert viewer.media == "video"
    assert viewer.capture == viewer.content == (0, 43, 720, 1382)


@pytest.mark.parametrize("size", SIZES)
def test_a_feed_post_tells_where_its_title_and_its_media_are_drawn(size):
    album, video = screen("home-album", size).posts_within()

    assert album.title_bounds[3] <= album.media_bounds[1]
    assert video.title_bounds[3] <= video.media_bounds[1]
    assert screen("subreddit-pinned", size).posts_within()[0].media_bounds is None
