"""Proof flows of Reddit milestone 6: one rotation of the mixed soak, evaluated into its gates and
coverage; an uncertain change that fails the soak with a pending mutation; and the distribution
gate refusing an archive that ships a browsing source the checkout no longer has."""

import importlib.util

import pytest
from unit.paths import CORE
from unit.scripts.build.test_verify_browsing_distribution import archive
from unit.scripts.eval.test_reddit_soak import soak_replay
from unit.scripts.eval.test_reddit_validation import SERIAL, Connections, Host
from unit.social_media.reddit import engagement as engaged
from unit.social_media.reddit.home import ACCOUNT
from unit.social_media.reddit.inspection import TEXT_QUERY
from unit.social_media.reddit.replay import route_keyboard
from unit.social_media.reddit.search import EMPTY_QUERY

from scripts.eval import reddit_coverage, reddit_validation
from scripts.eval.reddit_soak import Soak
from scripts.eval.reddit_validation import Targets
from scripts.lab.controller_reservations import LocalConfig
from taktik.core.social_media.reddit.services.browsing.browser import RedditBrowser

BROWSING = (
    "start",
    "transition",
    "observe",
    "advance",
    "recover",
    "act",
    "set_vote",
    "saved_state",
    "set_saved",
    "follow",
    "unfollow",
    "not_interested",
    "undo_feedback",
    "read_more",
    "inspect_thread",
    "visit_profile",
    "inspect",
    "copy_link",
)


def soak_of_one_rotation(flow, tmp_path, monkeypatch, replay):
    """The driver's soak over the replay, one post a feed, with the components it crosses spied."""
    route_keyboard(monkeypatch)
    flow.spy(reddit_validation, "Soak driver", "validate")
    flow.spy(RedditBrowser, "RedditBrowser", *BROWSING)
    flow.spy(reddit_coverage, "Coverage evaluator", "evaluate")
    flow.spy(replay.phone, "Phone", "command")
    config = LocalConfig(SERIAL, (tmp_path / "account.lock",), (), ACCOUNT)
    return reddit_validation.validate(
        config,
        "soak",
        tmp_path / "run",
        seconds=300,
        host=Host(),
        connect=Connections(replay),
        targets=Targets(engaged.COMMUNITY, TEXT_QUERY, EMPTY_QUERY),
        soak=Soak(seconds=0, posts=1),
    )


def test_one_soak_rotation_passes_its_gates_and_reports_its_coverage(
    proof_flow, tmp_path, monkeypatch
):
    flow = proof_flow("reddit-soak-rotation", actor="Operator")
    replay = soak_replay()

    record = soak_of_one_rotation(flow, tmp_path, monkeypatch, replay)
    soak = flow.record_outcome(record["soak"])

    assert soak["passed"] and set(soak["gates"].values()) == {True}
    assert soak["coverage"]["posts"] == {"subreddit": 1, "search": 1, "home": 1}
    assert soak["coverage"]["recoveries"]["planned"] == 1
    assert set(replay.votes.values()) == {"none"}


def test_an_uncertain_vote_stops_the_soak_with_a_pending_mutation(
    proof_flow, tmp_path, monkeypatch
):
    flow = proof_flow("reddit-soak-pending-mutation", actor="Operator")
    replay = soak_replay()
    replay.votes_ignored = True

    record = soak_of_one_rotation(flow, tmp_path, monkeypatch, replay)
    soak = flow.record_outcome(record["soak"])

    assert not soak["passed"]
    assert not soak["gates"]["no_pending_mutation"]
    assert not soak["gates"]["no_unhandled_stop"]
    assert "do not repeat" in record["failure"]
    assert record["status"] == "failed"


SPEC = importlib.util.spec_from_file_location(
    "verify_browsing_distribution_proof",
    CORE / "scripts/build/verify_browsing_distribution.py",
)
distribution = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(distribution)
STALE = "taktik/core/social_media/reddit/services/browsing/removed.py"


def test_the_distribution_gate_refuses_a_browsing_source_the_checkout_lacks(
    proof_flow, tmp_path
):
    flow = proof_flow(
        "distribution-refuses-stale-browsing-source", actor="Release check"
    )
    flow.spy(distribution, "Distribution gate", "browsing_files", "verify_archive")
    expected = distribution.browsing_files(CORE)
    wheel = archive(tmp_path, ".whl", {**expected, STALE: b"left by an old build"})

    with pytest.raises(ValueError) as refused:
        distribution.verify_archive(wheel, expected)

    assert (
        flow.record_outcome(str(refused.value)) == f"{wheel.name}: unexpected {STALE}"
    )
