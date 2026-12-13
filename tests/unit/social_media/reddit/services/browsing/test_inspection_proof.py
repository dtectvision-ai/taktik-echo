"""Proof flows of milestone 4: the full body through read_more, nested comments, the author's
profile, the frames of a video, the copied share and comments links, and visits that come back to
another post or to no feed."""

import pytest
from unit.social_media.reddit.inspection import (
    COMMUNITY,
    SHARE_LINK,
    THREAD_ORDER,
    in_community,
    media_replay,
    on_home,
    thread_replay,
)

from taktik.core.shared.browsing import ActionResult
from taktik.core.social_media.reddit.services.browsing import inspection, links
from taktik.core.social_media.reddit.services.browsing.version import RedditError


def spy_components(flow, replay, reddit, *, reads=False):
    """The components an inspection crosses, from the browser down to the app. The phone's reads
    are recorded only with `reads`, for the flows whose proof is what they read: the frames'
    screenshots and the clipboard."""
    flow.spy(
        reddit,
        "RedditBrowser",
        "act",
        "observe",
        "read_more",
        "inspect_thread",
        "visit_profile",
        "inspect",
        "copy_link",
    )
    flow.spy(
        reddit.browser,
        "Reddit navigator",
        "read_more",
        "inspect_thread",
        "visit_profile",
        "inspect_media",
        "copy_link",
    )
    # The navigator calls each visit by its module, so the spies go there.
    flow.spy(
        inspection,
        "Inspection visit",
        "read_more",
        "inspect_thread",
        "visit_profile",
        "inspect_media",
    )
    flow.spy(links, "Copied link", "copy_link")
    flow.spy(
        replay.phone,
        "Phone",
        "tap",
        "gesture",
        "command",
        *(("read",) if reads else ()),
    )
    flow.spy(
        replay,
        "Reddit app (fake)",
        "click",
        "swipe_points",
        "press",
        *(("screenshot",) if reads else ()),
    )


def test_read_more_reads_the_whole_body_in_the_post_detail(proof_flow):
    flow = proof_flow("reddit-read-more-in-post-detail", actor="Platform code")
    replay, reddit = in_community()
    observation = reddit.observe()
    spy_components(flow, replay, reddit)

    report = reddit.read_more(observation)

    assert flow.record_outcome(
        {
            "feed_caption": observation.caption_type,
            "paragraphs": report["body"].count("\n") + 1,
            "complete": report["complete"],
            "returned": report["returned"],
        }
    ) == {
        "feed_caption": "truncated",
        "paragraphs": 17,
        "complete": True,
        "returned": "same_post",
    }
    assert reddit.observe().post_context["text_inspection"] == report


def test_inspect_thread_reads_nested_comments_and_reports_more_replies(proof_flow):
    flow = proof_flow("reddit-nested-comments", actor="Platform code")
    replay, reddit = on_home(thread_replay())
    observation = reddit.observe()
    spy_components(flow, replay, reddit)

    report = reddit.inspect_thread(observation, max_posts=20, max_scrolls=8)

    shown = [(entry["kind"], entry["depth"]) for entry in report["comments"]]
    assert flow.record_outcome(shown) == [
        ("comment", 1),
        ("comment", 2),
        ("comment", 3),
        ("comment", 4),
        ("comment", 5),
        ("more_replies", 6),
        ("more_replies", 5),
        ("more_replies", 4),
        ("comment", 3),
    ]
    assert replay.screen == "home-thread"


def test_inspect_profile_visits_the_author_and_comes_back(proof_flow):
    flow = proof_flow("reddit-author-profile-visit", actor="Platform code")
    replay, reddit = in_community()
    observation = reddit.observe()
    spy_components(flow, replay, reddit)

    result = reddit.act("inspect_profile", observation)

    profile = reddit.observe().post_context["profile_inspection"]
    assert flow.record_outcome(
        {
            "advanced": result.advanced,
            "username": profile["username"],
            "author": observation.username,
            "returned": profile["returned"],
        }
    ) == {
        "advanced": False,
        "username": "fixture_author_seven",
        "author": "fixture_author_seven",
        "returned": "same_post",
    }


def test_inspect_captures_frames_of_a_video_in_the_viewer(proof_flow):
    flow = proof_flow("reddit-video-frames", actor="Platform code")
    replay, reddit = on_home(media_replay())
    reddit.advance()
    observation = reddit.observe()
    spy_components(flow, replay, reddit, reads=True)

    report = reddit.inspect(observation, frame_count=3, interval=0.5)

    later = reddit.observe()
    assert flow.record_outcome(
        {
            "media_type": report["media_type"],
            "frames": len(later.frames),
            "returned": report["returned"],
        }
    ) == {"media_type": "video", "frames": 3, "returned": "same_post"}
    assert replay.screen == "home-video-back"


def test_copy_link_gives_the_fresh_share_link_of_the_post(proof_flow):
    flow = proof_flow("reddit-copy-link", actor="Platform code")
    replay, reddit = in_community()
    observation = reddit.observe()
    spy_components(flow, replay, reddit, reads=True)

    link = reddit.copy_link(observation)

    later = reddit.observe()
    assert flow.record_outcome(
        {"url": later.post_url, "native_post_id": later.native_post_id}
    ) == {"url": SHARE_LINK, "native_post_id": None}
    assert link.returned == "same_post"


def test_copy_link_turns_a_comments_link_into_its_canonical_url_and_native_id(
    proof_flow,
):
    flow = proof_flow("reddit-copy-comments-link", actor="Platform code")
    replay, reddit = in_community()
    replay.copies["post-menu", "Copy link"] = (
        f"https://reddit.com/r/{COMMUNITY}/comments/1abc2de/fixture_title/?share_id=x"
    )
    observation = reddit.observe()
    spy_components(flow, replay, reddit, reads=True)

    reddit.copy_link(observation)

    later = reddit.observe()
    assert flow.record_outcome(
        {"url": later.post_url, "native_post_id": later.native_post_id}
    ) == {
        "url": f"https://www.reddit.com/r/{COMMUNITY}/comments/1abc2de/",
        "native_post_id": "1abc2de",
    }


def test_a_visit_that_comes_back_to_another_post_advances(proof_flow):
    flow = proof_flow("reddit-visit-returns-to-another-post", actor="Platform code")
    replay, reddit = on_home(media_replay())
    replay.transitions["viewer-album", "Back"] = "home-video"
    observation = reddit.observe()
    spy_components(flow, replay, reddit)

    result = reddit.act("inspect", observation)

    later = reddit.observe()
    assert flow.record_outcome(
        {
            "result": result,
            "same_post": later.source_key == observation.source_key,
            "media_type": later.media_type,
        }
    ) == {
        "result": ActionResult(advanced=True),
        "same_post": False,
        "media_type": "video",
    }
    assert reddit.browsing_valid


def test_a_visit_that_comes_back_to_no_feed_returns_its_report_and_needs_recover(
    proof_flow,
):
    flow = proof_flow("reddit-visit-returns-to-no-feed", actor="Platform code")
    replay, reddit = on_home(thread_replay())
    for shown in THREAD_ORDER:
        replay.transitions[shown, "Back"] = "inbox"
    observation = reddit.observe()
    spy_components(flow, replay, reddit)

    report = reddit.read_more(observation)

    with pytest.raises(RedditError) as refused:
        reddit.observe()
    assert flow.record_outcome(
        {
            "returned": report["returned"],
            "body_read": bool(report["body"]),
            "browsing_valid": reddit.browsing_valid,
            "next_call": str(refused.value),
        }
    ) == {
        "returned": "off_feed",
        "body_read": True,
        "browsing_valid": False,
        "next_call": "Recover Reddit before browsing on.",
    }
