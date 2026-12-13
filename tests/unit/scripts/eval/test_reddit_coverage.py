"""The soak passes on its gates alone; what it reached is reported and gates nothing."""

import json
import subprocess
import sys

import pytest
from unit.paths import CORE

from scripts.eval.reddit_coverage import evaluate
from scripts.eval.reddit_soak import SOAK_SECONDS


def post(feed, operation, outcome="verified", **detail):
    return {
        "step": f"r01-{feed}-1",
        "status": "passed",
        "feed": feed,
        "post": "0123456789ab",
        "media_type": "text",
        "caption_type": "full",
        "skipped": [],
        "operation": operation,
        "outcome": outcome,
        **detail,
    }


def record(*posts, seconds=SOAK_SECONDS, failure=None, **checks):
    steps = [
        {"step": "keyboard", "status": "passed"},
        *posts,
        {"step": "soak", "status": "passed", "rotations": 1, "seconds": seconds},
    ]
    return {
        "workflow": "soak",
        "steps": steps,
        "failure": failure,
        "cleanup": True,
        "keyboard_restored": True,
        "locks_released": True,
        **checks,
    }


def test_an_hour_without_a_stop_and_with_clean_checks_passes_whatever_it_reached():
    report = evaluate(record(post("home", "watch")))

    assert report["passed"]
    assert set(report["gates"].values()) == {True}
    assert "operation:vote" in report["not_reached"]
    assert "feed:search" in report["not_reached"]


def test_a_soak_shorter_than_its_duration_fails_its_duration_gate():
    report = evaluate(record(post("home", "watch"), seconds=SOAK_SECONDS - 1))

    assert not report["passed"]
    assert [gate for gate, held in report["gates"].items() if not held] == ["duration"]


def test_a_shorter_duration_can_be_asked_for():
    report = evaluate(record(post("home", "watch"), seconds=60), minimum_seconds=60)

    assert report["passed"] and report["minimum_seconds"] == 60


@pytest.mark.parametrize("check", ["cleanup", "keyboard_restored", "locks_released"])
def test_each_session_check_is_a_gate(check):
    report = evaluate(record(post("home", "watch"), **{check: False}))

    assert not report["passed"] and not report["gates"][check]


def test_a_stop_the_soak_did_not_handle_fails_it():
    failed = {**post("home", "read_more"), "status": "failed"}
    del failed["outcome"]
    report = evaluate(record(failed, failure="RedditError: Recover failed."))

    assert not report["gates"]["no_unhandled_stop"]
    assert report["gates"]["no_pending_mutation"]


@pytest.mark.parametrize("operation", ["vote", "save", "join", "not_interested"])
def test_a_round_trip_that_did_not_end_leaves_a_pending_mutation(operation):
    failed = {**post("subreddit", operation), "status": "failed"}
    del failed["outcome"]
    report = evaluate(record(failed, failure="RedditError: do not repeat it."))

    assert not report["gates"]["no_pending_mutation"]
    assert not report["passed"]


def test_a_refused_round_trip_changed_nothing():
    report = evaluate(record(post("search", "vote", "refused")))

    assert report["gates"]["no_pending_mutation"] and report["passed"]


def test_coverage_counts_feeds_media_skips_and_the_outcome_of_each_operation():
    report = evaluate(
        record(
            post("home", "inspect", media_type="video", skipped=["promoted"]),
            post("home", "read_more", "refused", returned="same_post"),
            post("search", "save", caption_type="unknown", media_type="unknown"),
            post(
                "subreddit",
                "inspect_thread",
                "recovered",
                recovered_from=["RedditError: failed", "off_feed"],
                title_split="ambiguous",
            ),
            post("subreddit", "copy_link", "verified", returned="other_post"),
            {"step": "r01-recover", "status": "passed", "post": "ba9876543210"},
        )
    )
    coverage = report["coverage"]

    assert coverage["posts"] == {"home": 2, "search": 1, "subreddit": 2}
    assert coverage["media_types"] == {"video": 1, "text": 3, "unknown": 1}
    assert coverage["caption_types"] == {"full": 4, "unknown": 1}
    assert coverage["skipped"] == {"promoted": 1}
    assert coverage["operations"]["read_more"] == {"refused": 1}
    assert coverage["operations"]["inspect_thread"] == {"recovered": 1}
    assert coverage["operations"]["vote"] == {}
    assert coverage["recoveries"] == {"after_failure": 2, "planned": 1}
    assert coverage["visits_landing_elsewhere"] == 1
    assert coverage["ambiguous_titles"] == 1
    assert coverage["rotations"] == 1
    assert "operation:read_more" in report["not_reached"]
    assert "operation:inspect" not in report["not_reached"]
    assert "media:video" not in report["not_reached"]
    assert "media:image" in report["not_reached"]


def test_the_evaluator_reads_a_run_log_and_exits_on_its_verdict(tmp_path):
    passed, failed = tmp_path / "passed.json", tmp_path / "failed.json"
    passed.write_text(json.dumps(record(post("home", "watch"))))
    failed.write_text(json.dumps(record(post("home", "watch"), seconds=10)))

    def evaluated(path, *options):
        return subprocess.run(
            [sys.executable, "-m", "scripts.eval.reddit_coverage", str(path), *options],
            cwd=CORE,
            capture_output=True,
            text=True,
            check=False,
        )

    shown = evaluated(passed)
    assert shown.returncode == 0 and json.loads(shown.stdout)["passed"]
    assert evaluated(failed).returncode == 1
    assert evaluated(failed, "--minimum-seconds", "10").returncode == 0
