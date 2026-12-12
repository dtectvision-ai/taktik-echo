"""Feed items that browsing passes are named by the module they belong to, and a flair splits a
post's title from its body."""

from lxml import etree
from unit.social_media.reddit.replay import xml

from taktik.core.social_media.reddit.ui.posts import (
    BODY_PREVIEW_UNITS,
    read_item,
    split_title,
)

TITLE = "Fixture title"


def test_the_suggested_communities_header_alone_belongs_to_its_module():
    """Home holds the header inside the module; a community feed shows it as an item of its own
    above the module (run 06 of milestone 3), as read here from the Home capture."""
    root = etree.fromstring(xml("feed-communities").encode("utf-8"))
    (header,) = root.xpath('//node[@resource-id="communities_grid_header"]')

    item = read_item(header, community="fixture_sub_27")

    assert item.kind == "communities"


def test_a_flair_followed_by_one_separator_splits_its_body_for_certain():
    split = split_title(f"{TITLE}, Flair: Question, A body.", "shown")

    assert (split.title, split.flair, split.body) == (TITLE, "Question", "A body.")
    assert (split.caption_type, split.ambiguous) == ("full", False)


def test_a_flair_followed_by_more_separators_is_an_ambiguous_split():
    split = split_title(
        f"{TITLE}, Flair: Question, Help, A body, with a comma.", "shown"
    )

    assert (split.title, split.flair) == (TITLE, "Question")
    assert split.ambiguous


def test_a_body_cut_at_the_preview_length_ends_a_flair_that_holds_a_separator():
    body = "b" * BODY_PREVIEW_UNITS
    split = split_title(f"{TITLE}, Flair: Question, Help, {body}", "shown")

    assert (split.flair, split.body) == ("Question, Help", body)
    assert (split.caption_type, split.ambiguous) == ("truncated", False)
