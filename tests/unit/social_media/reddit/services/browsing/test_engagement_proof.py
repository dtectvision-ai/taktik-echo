"""Proof flows of milestone 5: an upvote and a downvote each set and cleared, a save and its
undoing, a community joined and left, and a Home post hidden and restored, each a round trip that
ends where it started."""

from unit.social_media.reddit.engagement import (
    description,
    in_community,
    in_results,
    on_home,
)

from taktik.core.social_media.reddit.services.browsing import engagement


def spy_components(flow, replay, reddit, *, reads=False):
    """The components an engagement crosses, from the browser down to the app. The phone's reads
    are recorded only with `reads`, for the flows whose proof is what a screenshot shows."""
    flow.spy(
        reddit,
        "RedditBrowser",
        "act",
        "set_vote",
        "set_saved",
        "saved_state",
        "follow",
        "unfollow",
        "not_interested",
        "undo_feedback",
    )
    flow.spy(
        reddit.browser,
        "Reddit navigator",
        "set_vote",
        "set_saved",
        "saved_state",
        "set_joined",
        "not_interested",
        "undo_feedback",
    )
    # The navigator calls each engagement by its module, so the spies go there.
    flow.spy(
        engagement,
        "Engagement",
        "set_vote",
        "set_saved",
        "saved_state",
        "set_joined",
        "not_interested",
        "undo_feedback",
    )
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
        "long_click",
        "press",
        *(("screenshot",) if reads else ()),
    )


def test_an_upvote_and_a_downvote_are_verified_on_the_screenshot_then_cleared(
    proof_flow,
):
    flow = proof_flow("reddit-vote-round-trip", actor="Platform code")
    replay, reddit = in_community()
    post = description("engage-community")
    observation = reddit.observe()
    spy_components(flow, replay, reddit, reads=True)

    reddit.act("like", observation)
    upvoted = shown_vote(reddit)
    reddit.set_vote(observation, None)
    cleared = shown_vote(reddit)
    reddit.act("downvote", observation)
    downvoted = shown_vote(reddit)
    reddit.set_vote(observation, None)

    assert flow.record_outcome(
        {
            "before": observation.post_context["vote"],
            "after_like": upvoted,
            "after_clear": cleared,
            "after_downvote": downvoted,
            "after_second_clear": shown_vote(reddit),
            "arrows_tapped": [tap for tap in replay.taps if "vote" in str(tap)],
        }
    ) == {
        "before": "none",
        "after_like": "up",
        "after_clear": "none",
        "after_downvote": "down",
        "after_second_clear": "none",
        "arrows_tapped": ["Upvote", "Upvote", "Downvote", "Downvote"],
    }
    assert replay.votes[post] == "none"


def shown_vote(reddit):
    return reddit.observe().post_context["vote"]


def test_a_feed_post_is_saved_and_unsaved_through_its_long_press_menu(proof_flow):
    flow = proof_flow("reddit-save-round-trip", actor="Platform code")
    replay, reddit = in_community(
        menus=[
            "engage-community-menu",
            "engage-community-menu",
            "engage-community-saved-menu",
            "engage-community-saved-menu",
            "engage-community-saved-menu",
            "engage-community-menu",
        ]
    )
    observation = reddit.observe()
    spy_components(flow, replay, reddit)

    before = reddit.saved_state(observation)
    reddit.act("save", observation)
    saved = reddit.saved_state(observation)
    reddit.set_saved(observation, False)

    assert flow.record_outcome(
        {
            "before": before,
            "saved": saved,
            "entries_tapped": [tap for tap in replay.taps if tap in ("Save", "Unsave")],
            "back_on_post": reddit.observe().source_key == observation.source_key,
        }
    ) == {
        "before": False,
        "saved": True,
        "entries_tapped": ["Save", "Unsave"],
        "back_on_post": True,
    }


def test_a_search_result_is_saved_through_the_post_menu_of_its_detail(proof_flow):
    flow = proof_flow("reddit-search-result-save", actor="Platform code")
    replay, reddit = in_results()
    observation = reddit.observe()
    spy_components(flow, replay, reddit)

    result = reddit.act("save", observation)

    assert flow.record_outcome(
        {
            "advanced": result.advanced,
            "screen": replay.screen,
            "entries_tapped": [tap for tap in replay.taps if tap in ("Save", "Unsave")],
        }
    ) == {"advanced": False, "screen": "search-text", "entries_tapped": ["Save"]}


def test_the_community_is_joined_and_left_from_its_own_feed(proof_flow):
    flow = proof_flow("reddit-join-and-leave", actor="Platform code")
    replay, reddit = in_community()
    observation = reddit.observe()
    spy_components(flow, replay, reddit)

    reddit.act("follow", observation)
    joined = reddit.observe().post_context["joined"]
    reddit.act("unfollow", observation)

    assert flow.record_outcome(
        {
            "before": observation.post_context["joined"],
            "after_follow": joined,
            "after_unfollow": reddit.observe().post_context["joined"],
            "screen": replay.screen,
        }
    ) == {
        "before": False,
        "after_follow": True,
        "after_unfollow": False,
        "screen": "engage-community",
    }


def test_a_home_post_is_hidden_with_show_fewer_then_restored(proof_flow):
    flow = proof_flow("reddit-not-interested-and-undo", actor="Platform code")
    replay, reddit = on_home()
    observation = reddit.observe()
    spy_components(flow, replay, reddit)

    hidden = reddit.act("not_interested", observation)
    successor = reddit.observe()
    restored = reddit.undo_feedback(successor)

    assert flow.record_outcome(
        {
            "hidden_advanced": hidden.advanced,
            "successor_is_another_post": successor.source_key != observation.source_key,
            "restored_advanced": restored.advanced,
            "restored_post": reddit.observe().source_key == observation.source_key,
        }
    ) == {
        "hidden_advanced": True,
        "successor_is_another_post": True,
        "restored_advanced": True,
        "restored_post": True,
    }
