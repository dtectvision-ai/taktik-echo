"""The mixed soak browses the three feeds in rotations, one operation a post, goes on after what
it can handle, stops where the account may be left changed, and passes on its gates alone."""

import json
from collections import Counter
from types import SimpleNamespace
from unittest.mock import create_autospec

import pytest
from unit.scripts.eval.test_reddit_validation import (
    SERIAL,
    engagement_replay,
    outcomes,
    run,
)
from unit.social_media.reddit import engagement as engaged
from unit.social_media.reddit.home import ACCOUNT
from unit.social_media.reddit.inspection import TEXT_QUERY
from unit.social_media.reddit.replay import Replay, route_keyboard
from unit.social_media.reddit.search import EMPTY_QUERY

from scripts.eval import reddit_soak
from scripts.eval.reddit_soak import OPERATIONS, ROUND_TRIP_LIMIT, Soak, soak_operation
from scripts.eval.reddit_validation import Targets
from scripts.lab.controller_reservations import LocalConfig
from taktik.core.shared.browsing import ActionResult, FeedEmpty
from taktik.core.shared.phone_interaction import Result, Status
from taktik.core.social_media.reddit.services.browsing.browser import RedditBrowser
from taktik.core.social_media.reddit.services.browsing.version import (
    RedditError,
    Refusal,
)


def soak_replay():
    """The engagement replay, where the recovery that ends a rotation finds Home as the hidden
    post's undo left it."""
    replay = engagement_replay()
    replay.transitions["engage-home-undone", "You"] = "profile"
    return replay


def soak_run(tmp_path, monkeypatch, replay=None, *, soak=None):
    route_keyboard(monkeypatch)
    config = LocalConfig(SERIAL, (tmp_path / "account.lock",), (), ACCOUNT)
    return run(
        replay or soak_replay(),
        tmp_path,
        workflow="soak",
        config=config,
        targets=Targets(engaged.COMMUNITY, TEXT_QUERY, EMPTY_QUERY),
        soak=soak or Soak(seconds=0, posts=1),
    )


ROTATION = [
    "r01-subreddit",
    "r01-subreddit-1",
    "r01-search",
    "r01-search-1",
    "r01-home",
    "r01-home-1",
    "r01-leave",
    "r01-recover",
]


def test_one_rotation_of_the_soak_browses_each_feed_and_restores_its_round_trips(
    tmp_path, monkeypatch
):
    replay = soak_replay()

    record, _ = soak_run(tmp_path, monkeypatch, replay)
    steps = {step["step"]: step for step in record["steps"]}

    assert record["status"] == "passed", record
    assert outcomes(record) == dict.fromkeys(["keyboard", *ROTATION, "soak"], "passed")
    posts = [steps[f"r01-{feed}-1"] for feed in ("subreddit", "search", "home")]
    assert [(p["feed"], p["operation"], p["outcome"]) for p in posts] == [
        ("subreddit", "vote", "verified"),
        ("search", "save", "verified"),
        ("home", "not_interested", "verified"),
    ]
    assert set(replay.votes.values()) == {"none"}
    assert steps["soak"]["rotations"] == 1
    assert record["soak"]["passed"] and record["soak"]["coverage"]["posts"] == {
        "subreddit": 1,
        "search": 1,
        "home": 1,
    }


def test_the_soak_log_names_no_account_community_author_or_post_text(
    tmp_path, monkeypatch
):
    record, _ = soak_run(tmp_path, monkeypatch)
    log = json.dumps(record)

    assert "fixture_account" not in log and "fixture_sub" not in log
    assert "fixture_author" not in log
    assert TEXT_QUERY not in log


class Scripted:
    """A Reddit browser whose calls answer from a script: each call of a method takes the next
    answer of its list, an exception to raise, a callable to call or a value to return, and the
    default otherwise. Only RedditBrowser's own methods answer, called as their signatures allow.
    """

    def __init__(self, script, observations):
        self.script = {name: list(answers) for name, answers in script.items()}
        self.observations = observations
        self.calls = []
        self.browsing_valid = True
        self.api = create_autospec(RedditBrowser, instance=True)

    def answer(self, name, default=None):
        self.calls.append(name)
        answers = self.script.get(name)
        answer = answers.pop(0) if answers else default
        if isinstance(answer, BaseException):
            raise answer
        return answer() if callable(answer) else answer

    def observe(self):
        """The next observation of the list, then its last one again."""
        self.answer("observe")
        number = self.calls.count("observe") - 1
        return self.observations[min(number, len(self.observations) - 1)]

    def __getattr__(self, name):
        method = getattr(self.api, name)

        def answered(*args, **kwargs):
            method(*args, **kwargs)
            return self.answer(name, VISITED.get(name))

        return answered


VISITED = {
    "read_more": {"returned": "same_post"},
    "inspect_thread": {"returned": "same_post"},
    "visit_profile": {"returned": "same_post"},
    "inspect": {"returned": "same_post"},
    "copy_link": SimpleNamespace(returned="same_post"),
    "follow": ActionResult(),
    "unfollow": ActionResult(),
}


def observed(*actions, vote=None, joined=None, number=0):
    context = {"available_actions": list(actions)}
    if vote:
        context["vote"] = vote
    if joined is not None:
        context["joined"] = joined
    return SimpleNamespace(
        source_key=f"post {number}",
        media_type="text",
        caption_type="full",
        workflow="home",
        post_context=context,
    )


def scripted_soak(tmp_path, monkeypatch, script, observations, **plan):
    """The soak over the scripted browser, by default two posts of Home in one rotation."""
    browser = Scripted(script, observations)
    monkeypatch.setattr(reddit_soak, "RedditBrowser", lambda phone, workflows: browser)
    replay = Replay()
    replay.phone.select_keyboard = lambda: Result(Status.SUCCESS)
    config = LocalConfig(SERIAL, (tmp_path / "account.lock",), (), ACCOUNT)
    record, _ = run(
        replay,
        tmp_path,
        workflow="soak",
        config=config,
        soak=Soak(**{"seconds": 0, "posts": 2, "feeds": ("home",)} | plan),
    )
    return record, browser


def soak_posts(record):
    return [step for step in record["steps"] if "operation" in step]


def test_a_refused_visit_is_logged_and_the_soak_goes_on(tmp_path, monkeypatch):
    record, browser = scripted_soak(
        tmp_path,
        monkeypatch,
        {"read_more": [Refusal("Reddit shows no title for this post.")]},
        [observed("read_more", number=n) for n in range(2)],
    )
    first, second = soak_posts(record)

    assert (first["operation"], first["outcome"]) == ("read_more", "refused")
    assert second["status"] == "passed" and browser.calls.count("advance") == 1
    assert record["soak"]["passed"]


def test_a_failure_that_ends_browsing_is_recovered_and_the_soak_goes_on(
    tmp_path, monkeypatch
):
    record, browser = scripted_soak(
        tmp_path,
        monkeypatch,
        {"read_more": [RedditError("Reddit left the post detail.")]},
        [observed("read_more", number=n) for n in range(2)],
    )
    first, second = soak_posts(record)

    assert first["outcome"] == "recovered"
    assert first["recovered_from"] == ["RedditError: failed"]
    assert browser.calls.count("recover") == 2  # the failure's and the rotation's
    assert second["status"] == "passed" and record["soak"]["passed"]
    assert record["soak"]["coverage"]["recoveries"] == {
        "after_failure": 1,
        "planned": 1,
    }


def test_each_recovery_of_one_post_is_logged_and_counted(tmp_path, monkeypatch):
    record, _ = scripted_soak(
        tmp_path,
        monkeypatch,
        {
            "observe": [RedditError("Reddit left its home feed.")],
            "read_more": [RedditError("Reddit left the post detail.")],
        },
        [observed("read_more", number=n) for n in range(2)],
    )
    first, _ = soak_posts(record)

    assert first["recovered_from"] == ["RedditError: failed"] * 2
    assert len(first["failure_evidence"]) == 2
    assert record["soak"]["coverage"]["recoveries"]["after_failure"] == 2


@pytest.mark.parametrize(
    "answer",
    [RedditError("Reddit left the post detail."), {"returned": "off_feed"}],
    ids=["failure", "off_feed"],
)
def test_the_screen_a_post_left_is_kept_before_its_recovery(
    tmp_path, monkeypatch, answer
):
    kept = tmp_path / "run" / "failure-03-r01-home-1"
    kept_at_recovery = []
    record, _ = scripted_soak(
        tmp_path,
        monkeypatch,
        {
            "read_more": [answer],
            "recover": [
                lambda: kept_at_recovery.append(kept.with_suffix(".png").is_file())
            ],
        },
        [observed("read_more", number=n) for n in range(2)],
    )
    first, _ = soak_posts(record)

    assert first["failure_evidence"] == [kept.with_suffix(".png").name]
    assert kept_at_recovery == [True]
    assert "<hierarchy" in kept.with_suffix(".xml").read_text(encoding="utf-8")


def test_a_recovery_that_fails_stops_the_soak(tmp_path, monkeypatch):
    record, _ = scripted_soak(
        tmp_path,
        monkeypatch,
        {
            "read_more": [RedditError("Reddit left the post detail.")],
            "recover": [RedditError("Reddit shows another account.")],
        },
        [observed("read_more")],
    )

    assert outcomes(record)["r01-home-1"] == "failed"
    assert not record["soak"]["gates"]["no_unhandled_stop"]
    assert record["status"] == "failed"


def test_an_uncertain_change_stops_the_soak_with_a_pending_mutation(
    tmp_path, monkeypatch
):
    uncertain = RedditError(
        "Reddit outcome is unverified; do not repeat it.",
        result=Result(Status.UNCERTAIN),
    )
    record, browser = scripted_soak(
        tmp_path,
        monkeypatch,
        {"set_vote": [None, uncertain]},
        [observed("like", vote="none")] * 2,
    )

    assert outcomes(record)["r01-home-1"] == "failed"
    assert soak_posts(record)[0]["operation"] == "vote"
    assert not record["soak"]["gates"]["no_pending_mutation"]
    assert browser.calls.count("set_vote") == 2


def test_a_round_trip_refused_before_its_change_changed_nothing(tmp_path, monkeypatch):
    record, browser = scripted_soak(
        tmp_path,
        monkeypatch,
        {"set_vote": [None, Refusal("Reddit shows no vote control here.")]},
        [observed("like", vote="none", number=n) for n in range(3)],
    )
    first, second = soak_posts(record)

    assert (first["operation"], first["outcome"]) == ("vote", "refused")
    assert second["status"] == "passed" and record["soak"]["passed"]
    assert browser.calls.count("set_vote") == 2


def test_a_round_trip_refused_after_its_change_stops_with_a_pending_mutation(
    tmp_path, monkeypatch
):
    record, _ = scripted_soak(
        tmp_path,
        monkeypatch,
        {"set_vote": [None, None, Refusal("Reddit shows no vote control here.")]},
        # Read for the no-op, after it, for the first change, then the vote it shows.
        [*[observed("like", vote="none")] * 3, observed("like", vote="up")],
    )

    assert "refused after it may have changed the account" in record["failure"]
    assert not record["soak"]["gates"]["no_pending_mutation"]


def test_a_membership_refused_on_its_restoration_stops_with_a_pending_mutation(
    tmp_path, monkeypatch
):
    record, browser = scripted_soak(
        tmp_path,
        monkeypatch,
        {"unfollow": [Refusal("Reddit shows no Leave control here.")]},
        # Read for the post, for the round trip, then after the change.
        [*[observed("follow", joined=False)] * 2, observed("follow", joined=True)],
    )

    assert soak_posts(record)[0]["operation"] == "join"
    assert "refused after it may have changed the account" in record["failure"]
    assert browser.calls.count("follow") == 2
    assert not record["soak"]["gates"]["no_pending_mutation"]


def test_a_visit_that_lands_on_another_post_is_not_advanced_past(tmp_path, monkeypatch):
    record, browser = scripted_soak(
        tmp_path,
        monkeypatch,
        {"read_more": [{"returned": "other_post"}]},
        [observed("read_more", number=n) for n in range(2)],
    )
    first, _ = soak_posts(record)

    assert first["returned"] == "other_post"
    assert "advance" not in browser.calls


def test_a_visit_that_lands_off_the_feed_is_recovered(tmp_path, monkeypatch):
    record, browser = scripted_soak(
        tmp_path,
        monkeypatch,
        {"read_more": [{"returned": "off_feed"}]},
        [observed("read_more", number=n) for n in range(2)],
    )
    first, _ = soak_posts(record)

    assert (first["outcome"], first["recovered_from"]) == ("verified", ["off_feed"])
    assert browser.calls.count("recover") == 2
    assert record["soak"]["coverage"]["recoveries"]["after_failure"] == 1


def test_an_empty_search_ends_the_browsing_of_its_feed(tmp_path, monkeypatch):
    record, browser = scripted_soak(
        tmp_path,
        monkeypatch,
        {"observe": [FeedEmpty("The Reddit search found no posts.")]},
        [observed()],
    )

    assert soak_posts(record) == []
    assert outcomes(record)["r01-home-1"] == "passed"
    assert "r01-home-2" not in outcomes(record)
    assert "advance" not in browser.calls


def test_each_post_takes_the_operation_it_offers_that_ran_least(tmp_path, monkeypatch):
    record, _ = scripted_soak(
        tmp_path,
        monkeypatch,
        {},
        [observed("read_more", "inspect_thread", number=n) for n in range(5)],
        posts=5,
    )

    assert [post["operation"] for post in soak_posts(record)] == [
        "read_more",
        "inspect_thread",
        "copy_link",
        "watch",
        "read_more",
    ]


def test_round_trips_stop_at_their_limit():
    voted = observed("like", vote="none")
    below = Counter(dict.fromkeys(OPERATIONS, ROUND_TRIP_LIMIT - 1))
    reached = Counter(dict.fromkeys(OPERATIONS, ROUND_TRIP_LIMIT))

    assert soak_operation(voted, below) == "vote"
    assert soak_operation(voted, reached) == "copy_link"


def test_rotations_repeat_until_the_soak_lasted_its_duration(tmp_path, monkeypatch):
    ticks = iter(range(0, 10_000, 100))
    record, _ = scripted_soak(
        tmp_path,
        monkeypatch,
        {},
        [observed(number=n) for n in range(20)],
        seconds=250,
        posts=1,
        clock=lambda: next(ticks),
    )
    soak = record["steps"][-1]

    assert soak["step"] == "soak" and soak["rotations"] == 3
    assert soak["seconds"] >= 250
    assert record["soak"]["minimum_seconds"] == 250 and record["soak"]["passed"]
