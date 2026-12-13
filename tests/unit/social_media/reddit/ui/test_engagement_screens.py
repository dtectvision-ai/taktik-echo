"""What engagement reads, from the captures of 2026-12-13: the vote control of a feed post and
the vote its screenshot shows, the post's menu, the receipt of a hidden post, a community's
membership, the sheets and the dialog joining and leaving show, and the community icon of a
post detail."""

import pytest
from PIL import Image
from unit.shared.rescaled_screens import rescale
from unit.social_media.reddit.engagement import COMMUNITY
from unit.social_media.reddit.home import SIZES
from unit.social_media.reddit.replay import CAPTURED_SIZE, FIXTURES, xml

from taktik.core.social_media.reddit.ui.screen import OVERLAYS, read_screen
from taktik.core.social_media.reddit.ui.votes import arrows, read_vote


def screen(name, size=CAPTURED_SIZE):
    captured = xml(name)
    if size != CAPTURED_SIZE:
        captured = rescale(captured, CAPTURED_SIZE, size)
    return read_screen(captured, size)


# The Join control of `engage-community-toolbar`'s toolbar.
TOOLBAR_MEMBERSHIP = (577, 83, 690, 159)


def scaled(rect, size):
    width, height = size[0] / CAPTURED_SIZE[0], size[1] / CAPTURED_SIZE[1]
    left, top, right, bottom = rect
    return (left * width, top * height, right * width, bottom * height)


def close(rect, expected):
    return all(abs(edge - exact) <= 1 for edge, exact in zip(rect, expected))


def drawn(state, pill, size=CAPTURED_SIZE):
    """A screenshot of `size` that shows only the vote control `pill` in `state`, as the capture
    phone drew it."""
    image = Image.new("RGB", size)
    crop = Image.open(FIXTURES / f"vote-{state}.png").convert("RGB")
    left, top, right, bottom = pill
    image.paste(crop.resize((right - left, bottom - top)), (left, top))
    return image


@pytest.mark.parametrize("size", SIZES)
def test_the_vote_control_of_a_feed_post_is_the_first_node_of_its_footer(size):
    shown = screen("engage-community", size)
    post = shown.posts_within()[0]

    assert close(post.vote_bounds, scaled((30, 1218, 231, 1278), size))


def test_a_search_result_shows_no_vote_control():
    assert all(card.vote_bounds is None for card in screen("search-text").items)


@pytest.mark.parametrize("size", SIZES)
def test_a_search_result_is_opened_from_the_middle_fifth_of_its_card(size):
    """On device a tap in the card's middle third opened the community of a one-line title."""
    card = next(item for item in screen("search-text", size).items if item.post)
    left, top, right, bottom = card.bounds
    fifth = (bottom - top) // 5

    assert card.title_bounds == (
        left,
        top + 2 * fifth,
        (left + right) // 2,
        bottom - 2 * fifth,
    )


def test_each_arrow_fills_a_square_as_tall_as_the_control_at_its_end():
    assert arrows((30, 1218, 231, 1278)) == (
        (30, 1218, 90, 1278),
        (171, 1218, 231, 1278),
    )


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("state", ["none", "up", "down"])
def test_the_vote_is_read_from_the_colors_of_the_arrows(state, size):
    pill = tuple(round(edge) for edge in scaled((30, 1218, 231, 1278), size))

    assert read_vote(drawn(state, pill, size), pill) == state


def test_a_control_that_the_screenshot_does_not_draw_gives_no_vote():
    pill = (30, 1218, 231, 1278)

    assert read_vote(Image.new("RGB", CAPTURED_SIZE), pill) is None
    assert read_vote(Image.new("RGB", CAPTURED_SIZE, "white"), pill) is None


def test_a_long_press_menu_offers_save_and_on_home_show_fewer():
    community, saved = (
        screen("engage-community-menu"),
        screen("engage-community-saved-menu"),
    )
    home = screen("engage-home-menu")

    assert community.kind == saved.kind == home.kind == "post_menu"
    assert "Save" in community.controls and "Unsave" not in community.controls
    assert "Unsave" in saved.controls and "Save" not in saved.controls
    assert {"Save", "Show fewer posts like this"} <= set(home.controls)
    assert "Show fewer posts like this" not in community.controls


def test_the_detail_menu_shows_unsave_once_the_post_is_saved():
    assert "Unsave" in screen("engage-detail-saved-menu").controls
    assert "Save" in screen("post-menu").controls


@pytest.mark.parametrize("size", SIZES)
def test_a_hidden_post_leaves_a_receipt_that_names_its_community_and_its_undo(size):
    shown = screen("engage-home-hidden", size)
    (receipt,) = [item for item in shown.items if item.kind == "hidden"]

    assert receipt.receipt.community == COMMUNITY
    assert close(receipt.receipt.undo, scaled((608, 220, 698, 310), size))
    assert receipt.key is None
    assert [item.kind for item in shown.posts_within()] == ["post"]


@pytest.mark.parametrize("size", SIZES)
def test_a_community_feed_shows_its_membership_in_its_header(size):
    shown, joined = (
        screen("engage-community", size),
        screen("engage-community-joined", size),
    )

    assert shown.membership.joined is False
    assert joined.membership.joined is True
    assert close(shown.membership.bounds, scaled((577, 206, 690, 290), size))


@pytest.mark.parametrize("size", SIZES)
def test_once_the_header_went_under_the_toolbar_the_toolbar_shows_the_membership(size):
    shown = screen("engage-community-toolbar", size)

    assert shown.membership.joined is False
    assert close(shown.membership.bounds, scaled(TOOLBAR_MEMBERSHIP, size))


def test_only_a_community_feed_shows_a_membership():
    assert screen("engage-home").membership is None
    assert screen("engage-home-community").membership.joined is False
    assert screen("engage-home-community-joined").membership.joined is True


@pytest.mark.parametrize("name", ["engage-welcome-sheet", "engage-alerts-sheet"])
def test_the_welcome_and_the_alerts_sheets_are_overlays(name):
    shown = screen(name)

    assert shown.kind == "sheet"
    assert "sheet" in OVERLAYS


def test_the_leave_dialog_names_the_community_and_offers_leave_and_cancel():
    shown = screen("engage-leave-dialog")

    assert (shown.kind, shown.community) == ("leave_dialog", COMMUNITY)
    assert {"Leave", "Cancel"} <= set(shown.controls)
    assert "leave_dialog" in OVERLAYS


@pytest.mark.parametrize("size", SIZES)
def test_the_community_icon_of_a_detail_is_left_of_the_author_line(size):
    shown = screen("engage-home-detail", size)

    assert shown.detail.community == COMMUNITY
    assert close(shown.detail.community_target, scaled((30, 184, 75, 229), size))
    assert shown.detail.community_target[2] <= shown.detail.author_target[0]
