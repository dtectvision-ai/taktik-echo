"""Search results can open Reddit's side-by-side title and thumbnail layout."""

import pytest
from lxml import etree
from unit.social_media.reddit.inspection import TEXT_QUERY, in_results
from unit.social_media.reddit.replay import xml

from taktik.core.social_media.reddit.services.browsing.version import (
    RedditError,
    Refusal,
)


def thumbnail_detail(*, title=None, duplicate=False, attribute="text"):
    """Recreate the thumbnail section using the anonymized search fixture's text."""
    root = etree.fromstring(xml("detail-from-search").encode())
    original = root.find(".//node[@resource-id='post_title']")
    original.getparent().remove(original)
    content = root.find(".//node[@resource-id='post_content']")
    section = etree.Element(
        "node",
        {
            "resource-id": "post_unit_title_thumbnail_section",
            "bounds": "[0,232][720,403]",
        },
    )
    content.insert(0, section)
    for _ in range(2 if duplicate else 1):
        etree.SubElement(
            section,
            "node",
            {
                "resource-id": "post_unit_title_thumbnail_title",
                attribute: original.get("text") if title is None else title,
                "bounds": "[30,247][433,323]",
            },
        )
    etree.SubElement(
        section,
        "node",
        {
            "resource-id": "post_unit_title_thumbnail_thumbnail",
            "bounds": "[493,247][690,388]",
        },
    )
    return etree.tostring(root, encoding="unicode")


@pytest.mark.parametrize("action", ["read_more", "inspect_thread"])
@pytest.mark.parametrize("attribute", ["text", "content-desc"])
def test_reads_selected_thumbnail_detail_and_returns(action, attribute):
    replay, reddit = in_results(TEXT_QUERY)
    replay.variants["detail-from-search"] = thumbnail_detail(attribute=attribute)
    selected = reddit.observe()
    report = getattr(reddit, action)(selected)
    assert report["title"] == selected.title
    assert report["returned"] == "same_post"
    assert reddit.observe().source_key == selected.source_key


@pytest.mark.parametrize("invalid", [{"title": ""}, {"duplicate": True}])
def test_repeated_unverifiable_details_return_without_reading(invalid):
    replay, reddit = in_results(TEXT_QUERY)
    replay.variants["detail-from-search"] = thumbnail_detail(**invalid)
    selected = reddit.observe()
    for action in (reddit.read_more, reddit.inspect_thread):
        with pytest.raises(Refusal) as refused:
            action(reddit.observe())
        assert refused.value.returned == "same_post"
        assert reddit.browsing_valid
        after = reddit.observe()
        assert after.source_key == selected.source_key
        assert "text_inspection" not in after.post_context
        assert "thread_inspection" not in after.post_context


def test_temporary_missing_title_can_finish_loading():
    replay, reddit = in_results(TEXT_QUERY)
    replay.arriving["detail-from-search"] = thumbnail_detail(title="")
    selected = reddit.observe()
    assert reddit.read_more(selected)["title"] == selected.title


@pytest.mark.parametrize("title", ["Another post", None])
def test_wrong_thumbnail_title_cannot_be_credited(title):
    replay, reddit = in_results(TEXT_QUERY)
    replay.variants["detail-from-search"] = thumbnail_detail(
        title=title or reddit.observe().title[:8]
    )
    with pytest.raises(RedditError, match="another post"):
        reddit.read_more(reddit.observe())


def test_unverified_return_from_titleless_detail_requires_recovery():
    replay, reddit = in_results(TEXT_QUERY)
    replay.variants["detail-from-search"] = thumbnail_detail(title="")
    replay.transitions["detail-from-search", "Back"] = "profile"
    with pytest.raises(Refusal) as refused:
        reddit.read_more(reddit.observe())
    assert refused.value.returned == "off_feed"
    assert not reddit.browsing_valid
