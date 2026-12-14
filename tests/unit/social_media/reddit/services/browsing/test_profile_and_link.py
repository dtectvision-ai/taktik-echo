"""visit_profile opens the author's profile from the post detail's author line, and copy_link
copies the post's share link from the detail's menu; both come back to the same post."""

import pytest
from lxml import etree
from unit.social_media.reddit.home import ACCOUNT, SIZES
from unit.social_media.reddit.inspection import (
    AUTHOR_LINE,
    COMMUNITY,
    SHARE_LINK,
    browser,
    community_replay,
    in_community,
)
from unit.social_media.reddit.replay import CAPTURED_SIZE, xml

from taktik.core.shared.browsing import ActionResult
from taktik.core.shared.phone_interaction import Status
from taktik.core.social_media.reddit.services.browsing.version import (
    RedditError,
    Refusal,
)
from taktik.core.social_media.reddit.ui.screen import read_screen


@pytest.mark.parametrize("size", SIZES)
def test_the_author_line_opens_the_profile_of_the_author(size):
    replay, reddit = in_community(size)
    observation = reddit.observe()

    report = reddit.visit_profile(observation)

    assert report == {
        "username": observation.username,
        "display_name": "fixture_author_seven",
        "karma": "726,181 Karma",
        "contributions": "90,078 Contributions",
        "account_age": "Account is 13 years old",
        "active_in": "Active in 6 communities",
        "returned": "same_post",
    }
    assert replay.taps[-3:] == [AUTHOR_LINE, "Back", "Back"]
    assert replay.screen == "subreddit-pinned"


def test_act_inspect_profile_visits_the_author_and_retains_the_report():
    _replay, reddit = in_community()

    assert reddit.act("inspect_profile", reddit.observe()) == ActionResult()
    assert reddit.observe().post_context["profile_inspection"]["username"] == (
        "fixture_author_seven"
    )


def test_a_detail_that_shows_no_author_line_is_unsupported_after_coming_back():
    replay = community_replay()
    replay.variants["detail"] = xml("detail").replace(
        f'resource-id="{AUTHOR_LINE}"', 'resource-id=""'
    )
    reddit = browser(replay)
    reddit.start(ACCOUNT, "subreddit", COMMUNITY)

    with pytest.raises(RedditError) as refused:
        reddit.visit_profile(reddit.observe())

    assert refused.value.result.status == Status.UNSUPPORTED
    assert AUTHOR_LINE not in replay.taps
    assert replay.screen == "subreddit-pinned"
    assert reddit.browsing_valid


def test_a_profile_that_shows_no_username_is_refused_after_coming_back():
    # As soak run 04 met on the device: the author line opened a profile with a display name and
    # a description but no `u/` username, so nothing tells whether it is the author's.
    replay, reddit = in_community()
    replay.transitions["detail", AUTHOR_LINE] = "visit-profile-no-username"
    replay.transitions["visit-profile-no-username", "Back"] = "detail"

    with pytest.raises(Refusal, match="no username") as refused:
        reddit.visit_profile(reddit.observe())

    assert refused.value.returned == "same_post"
    assert replay.taps[-3:] == [AUTHOR_LINE, "Back", "Back"]
    assert replay.screen == "subreddit-pinned"
    assert reddit.browsing_valid


def test_a_profile_behind_the_age_gate_is_refused_after_coming_back():
    # As soak runs 03 and 04 met on the device: Reddit asked for a birthday before the author's
    # profile, and Back closed the prompt onto the profile, which then failed to load.
    replay, reddit = in_community()
    replay.transitions["detail", AUTHOR_LINE] = "visit-birthday-prompt"
    replay.returns["visit-birthday-prompt"] = "visit-profile-error"
    replay.returns["visit-profile-error"] = "detail"

    with pytest.raises(Refusal, match="birthday") as refused:
        reddit.visit_profile(reddit.observe())

    assert refused.value.returned == "same_post"
    assert replay.keys[-2:] == ["back", "back"]
    assert "Save Birthday" not in replay.taps and "Not Now" not in replay.taps
    assert replay.screen == "subreddit-pinned"
    assert reddit.browsing_valid


def test_recover_backs_out_of_one_unknown_screen_onto_another():
    # The age gate once read as unknown, as soak run 03 met it: Back closed it onto the profile,
    # which had failed to load and read as unknown too.
    replay, reddit = in_community()
    replay.variants["visit-birthday-prompt"] = xml("visit-birthday-prompt").replace(
        "age_gating_title_testTag", ""
    )
    replay.screen = "visit-birthday-prompt"
    replay.returns["visit-birthday-prompt"] = "visit-profile-error"
    replay.returns["visit-profile-error"] = "detail"

    reddit.recover()

    assert replay.keys[-2:] == ["back", "back"]
    assert replay.screen == "subreddit-pinned"
    assert reddit.browsing_valid


@pytest.mark.parametrize("size", SIZES)
def test_copy_link_gives_the_fresh_share_link_of_the_post(size):
    replay, reddit = in_community(size)
    observation = reddit.observe()

    link = reddit.copy_link(observation)

    assert (link.url, link.native_post_id) == (SHARE_LINK, None)
    assert (link.source_key, link.returned) == (observation.source_key, "same_post")
    assert replay.taps[-3:] == ["Post menu", "Copy link", "Back"]
    later = reddit.observe()
    assert (later.post_url, later.native_post_id) == (SHARE_LINK, None)


def closing_menu():
    """The post menu's sheet as Reddit closes it after Copy link: its entries already gone."""
    root = etree.fromstring(xml("post-menu").encode("utf-8"))
    for node in [
        n
        for n in root.iter("node")
        if n.get("resource-id") == "action_item_list"
        or n.get("content-desc") == "Close sheet"
    ]:
        node.getparent().remove(node)
    return etree.tostring(root, encoding="unicode")


def test_copy_link_waits_for_the_menu_it_closes_before_coming_back():
    # As soak run 01 met on the device: the first read after Copy link showed the menu's sheet,
    # emptied while Reddit closed it, which no visit leaves.
    replay, reddit = in_community()
    closing = closing_menu()
    assert read_screen(closing, CAPTURED_SIZE).kind == "sheet"
    replay.arriving["detail"] = closing
    observation = reddit.observe()

    link = reddit.copy_link(observation)

    assert link.returned == "same_post"
    assert replay.taps[-3:] == ["Post menu", "Copy link", "Back"]
    assert reddit.browsing_valid


def test_a_comments_link_gives_the_canonical_url_and_the_native_id():
    replay, reddit = in_community()
    replay.copies[("post-menu", "Copy link")] = (
        f"https://reddit.com/r/{COMMUNITY}/comments/1abc2de/a_title_slug/?share_id=x"
    )

    link = reddit.copy_link(reddit.observe())

    assert link.url == f"https://www.reddit.com/r/{COMMUNITY}/comments/1abc2de/"
    assert link.native_post_id == "1abc2de"


def test_a_clipboard_that_did_not_change_is_no_evidence_of_a_copy():
    replay, reddit = in_community()
    replay.clipboard = SHARE_LINK

    with pytest.raises(RedditError, match="freshly copied"):
        reddit.copy_link(reddit.observe())

    assert not reddit.browsing_valid


@pytest.mark.parametrize(
    "copied",
    ["https://www.reddit.com/r/another_sub/s/Fx7Kq2Lm9P", "a copied text"],
)
def test_a_link_of_another_community_or_no_link_is_refused(copied):
    replay, reddit = in_community()
    replay.copies[("post-menu", "Copy link")] = copied

    with pytest.raises(RedditError):
        reddit.copy_link(reddit.observe())

    assert not reddit.browsing_valid
