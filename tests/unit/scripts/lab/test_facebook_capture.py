"""Owned capture cleanup preserves interruptions and releases its account lock."""

import json
import time

import pytest
from unit.social_media.facebook.replay import Replay

from scripts.lab.facebook_capture import Capture, capture_session
from scripts.lab.pinned_capture import SAVE_INTERVAL_S
from taktik.core.shared.phone_interaction import InteractionCancelled, Result, Status
from taktik.core.shared.phone_interaction.locks import exclusive
from taktik.core.social_media.facebook.services.browsing.version import VersionGuard

FACEBOOK = {
    "package": "com.facebook.katana",
    "activity": "com.facebook.katana.MainActivity",
}


@pytest.mark.parametrize("interrupt", [False, True])
def test_capture_records_cleanup_and_releases_ownership(tmp_path, interrupt):
    replay = Replay()
    lock = tmp_path / "account.lock"
    output = tmp_path / "capture"
    checked = []

    def run():
        with capture_session(
            "fixture-capture",
            output,
            account_locks=[lock],
            reservation_check=checked.append,
            seconds=60,
            connect=lambda _: replay.phone,
        ) as capture:
            capture.snapshot("home")
            if interrupt:
                raise InteractionCancelled("fixture interrupt")

    if interrupt:
        with pytest.raises(InteractionCancelled):
            run()
    else:
        run()
    assert checked == ["fixture-capture"]
    assert (
        json.loads((output / "result.json").read_text())["cleanup"]["status"]
        == "success"
    )
    with exclusive(lock, "restored owner"):
        pass


def test_cleanup_failure_does_not_mask_interruption(tmp_path):
    replay = Replay()
    replay.phone.close = lambda: Result(
        Status.UNCERTAIN, detail="fixture restore failed"
    )
    output = tmp_path / "capture"
    with (
        pytest.raises(InteractionCancelled) as caught,
        capture_session(
            "fixture-capture",
            output,
            account_locks=[tmp_path / "account"],
            reservation_check=lambda _: None,
            seconds=60,
            connect=lambda _: replay.phone,
        ),
    ):
        raise InteractionCancelled("fixture interrupt")
    assert caught.value.cleanup_result.status == Status.UNCERTAIN
    assert (
        json.loads((output / "result.json").read_text())["cleanup"]["status"]
        == "uncertain"
    )


def test_capture_records_the_foreground_app_read(tmp_path):
    replay = Replay()
    output = tmp_path / "capture"
    with capture_session(
        "fixture-capture",
        output,
        account_locks=[tmp_path / "account"],
        reservation_check=lambda _: None,
        seconds=60,
        connect=lambda _: replay.phone,
    ) as capture:
        capture.phone.foreground_app()
    reads = json.loads((output / "result.json").read_text())["reads"]
    assert {"kind": "app", "value": FACEBOOK} in reads


def test_a_capture_built_directly_is_bound_to_facebook(tmp_path):
    capture = Capture(Replay().phone, tmp_path / "capture")
    assert isinstance(capture.guard, VersionGuard)
    assert "scripts/lab/facebook_capture.py" in capture.record["source_sha256"]


def _fixture_events(output):
    events = json.loads((output / "result.json").read_text())["events"]
    return [event["fixture"] for event in events if "fixture" in event]


def test_events_within_a_second_are_written_once_and_all_at_the_end(
    tmp_path, monkeypatch
):
    """Each event wrote the whole record again: a run re-encoded all it had recorded at every new
    line. Within a second the record is written once; the end of the session writes all of it."""
    now = [1000.0]
    monkeypatch.setattr(time, "monotonic", lambda: now[0])
    replay = Replay()
    output = tmp_path / "capture"
    with capture_session(
        "fixture-capture",
        output,
        account_locks=[tmp_path / "account"],
        reservation_check=lambda _: None,
        seconds=60,
        connect=lambda _: replay.phone,
    ) as capture:
        now[0] += SAVE_INTERVAL_S
        for index in range(3):
            capture.diagnostic({"fixture": index})
        assert _fixture_events(output) == [0]
        now[0] += SAVE_INTERVAL_S
        capture.diagnostic({"fixture": 3})
        capture.diagnostic({"fixture": 4})
        assert _fixture_events(output) == [0, 1, 2, 3]
    assert _fixture_events(output) == [0, 1, 2, 3, 4]
