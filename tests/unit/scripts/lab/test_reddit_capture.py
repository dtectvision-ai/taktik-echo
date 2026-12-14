"""An owned Reddit capture session: pinned build, recorded snapshots, released locks."""

import json
from pathlib import Path

import pytest
from unit.paths import CORE
from unit.social_media.reddit.replay import CAPTURED_SIZE, MANIFEST, Replay, xml

from scripts.lab.pinned_capture import SessionOutcome
from taktik.core.shared.phone_interaction import InteractionCancelled, Result, Status
from taktik.core.shared.phone_interaction.locks import device_lock, exclusive

SERIAL = "fixture-capture"


def reddit_capture():
    from scripts.lab import reddit_capture

    return reddit_capture


def reddit_error():
    from taktik.core.social_media.reddit.services.browsing.version import RedditError

    return RedditError


def session(replay, output, lock, **options):
    return reddit_capture().capture_session(
        SERIAL,
        output,
        account_locks=[lock],
        reservation_check=options.pop("reservation_check", lambda _: None),
        seconds=options.pop("seconds", 60),
        connect=options.pop("connect", lambda _: replay.phone),
        **options,
    )


def record(output):
    return json.loads((Path(output) / "result.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("interrupt", [False, True])
def test_capture_records_cleanup_and_releases_ownership(tmp_path, interrupt):
    replay = Replay()
    lock = tmp_path / "account.lock"
    output = tmp_path / "capture"
    checked = []

    def run():
        with session(replay, output, lock, reservation_check=checked.append) as capture:
            capture.snapshot("home")
            if interrupt:
                raise InteractionCancelled("fixture interrupt")

    if interrupt:
        with pytest.raises(InteractionCancelled):
            run()
    else:
        run()
    assert checked == [SERIAL]
    assert record(output)["cleanup"]["status"] == "success"
    with exclusive(lock, "restored owner"), device_lock(SERIAL):
        pass


def test_cleanup_failure_does_not_mask_interruption(tmp_path):
    replay = Replay()
    replay.phone.close = lambda: Result(
        Status.UNCERTAIN, detail="fixture restore failed"
    )
    output = tmp_path / "capture"
    outcome = SessionOutcome()
    with (
        pytest.raises(InteractionCancelled) as caught,
        session(replay, output, tmp_path / "account", outcome=outcome),
    ):
        raise InteractionCancelled("fixture interrupt")
    assert caught.value.cleanup_result.status == Status.UNCERTAIN
    assert outcome.cleanup is caught.value.cleanup_result
    assert record(output)["cleanup"]["status"] == "uncertain"


def test_a_snapshot_stores_the_screen_and_records_its_build_and_size(tmp_path):
    replay = Replay()
    output = tmp_path / "capture"
    with session(replay, output, tmp_path / "account") as capture:
        assert capture.snapshot("home") == "000-home"
    assert (output / "000-home.xml").read_text(encoding="utf-8") == xml("home")
    assert (output / "000-home.png").is_file()
    assert record(output)["steps"] == [
        {
            "label": "home",
            "stem": "000-home",
            "size": list(CAPTURED_SIZE),
            "app": {
                "package": MANIFEST["package"],
                "installed": True,
                "version_name": MANIFEST["version_name"],
                "version_code": MANIFEST["version_code"],
            },
            "native": False,
        }
    ]


def test_the_record_names_the_revision_and_hashes_the_reddit_sources(tmp_path):
    replay = Replay()
    output = tmp_path / "capture"
    with session(replay, output, tmp_path / "account"):
        pass
    captured = record(output)
    assert len(captured["revision"]) == 40
    assert captured["visual_review"] == "pending"
    assert {
        "taktik/core/social_media/reddit/ui/constants.py",
        "taktik/core/social_media/reddit/services/browsing/version.py",
        "scripts/lab/reddit_capture.py",
        "scripts/eval/reddit_validation.py",
        "scripts/eval/device_run.py",
        "scripts/eval/reddit_soak.py",
        "scripts/eval/reddit_steps.py",
        "scripts/eval/reddit_coverage.py",
    } <= set(captured["source_sha256"])


def test_the_outcome_holds_the_recorded_revision_and_the_typed_cleanup(tmp_path):
    output = tmp_path / "capture"
    outcome = SessionOutcome()
    with session(Replay(), output, tmp_path / "account", outcome=outcome):
        pass
    assert outcome.revision == record(output)["revision"]
    assert outcome.cleanup.status == Status.SUCCESS


def test_the_record_hashes_all_shared_code(tmp_path):
    replay = Replay()
    output = tmp_path / "capture"
    with session(replay, output, tmp_path / "account"):
        pass
    shared = {
        path.relative_to(CORE).as_posix()
        for path in (CORE / "taktik/core/shared").rglob("*.py")
    }
    assert "taktik/core/shared/ui/geometry.py" in shared
    shared_lab = {
        "scripts/lab/pinned_capture.py",
        "scripts/lab/controller_reservations.py",
    }
    assert shared | shared_lab <= set(record(output)["source_sha256"])


def test_a_wrong_build_is_refused_before_the_session_is_handed_over(tmp_path):
    replay = Replay()
    replay.version_name = "2026.48.3"
    output = tmp_path / "capture"
    outcome = SessionOutcome()
    entered = []
    with (
        pytest.raises(reddit_error(), match="requires 2026.48.2"),
        session(replay, output, tmp_path / "account", outcome=outcome),
    ):
        entered.append(True)
    assert not entered
    assert record(output)["cleanup"]["status"] == "success"
    assert outcome.revision == record(output)["revision"]
    assert outcome.cleanup.status == Status.SUCCESS
    assert not list(output.glob("*.xml"))


def test_a_build_change_mid_capture_refuses_the_snapshot_and_stores_nothing(tmp_path):
    replay = Replay()
    output = tmp_path / "capture"
    with session(replay, output, tmp_path / "account") as capture:
        replay.version_code += 1
        with pytest.raises(reddit_error()):
            capture.snapshot("home")
        replay.version_code -= 1
        with pytest.raises(reddit_error(), match="close the session"):
            capture.snapshot("home")
    assert not list(output.glob("*.xml"))
    assert record(output)["steps"] == []


def test_an_account_held_elsewhere_is_refused_by_platform_name(tmp_path):
    lock = tmp_path / "account"
    connected = []
    outcome = SessionOutcome()
    with (
        exclusive(lock, "other owner"),
        pytest.raises(RuntimeError, match="^Reddit validation account is already"),
        session(
            Replay(),
            tmp_path / "capture",
            lock,
            connect=connected.append,
            outcome=outcome,
        ),
    ):
        pass
    assert not connected
    assert outcome == SessionOutcome()


@pytest.mark.parametrize("label", ["../home", "home screen", "", "home.xml"])
def test_a_label_that_is_not_a_plain_file_stem_is_refused(tmp_path, label):
    replay = Replay()
    output = tmp_path / "capture"
    with (
        session(replay, output, tmp_path / "account") as capture,
        pytest.raises(ValueError, match="plain file stems"),
    ):
        capture.snapshot(label)
    assert record(output)["steps"] == []
    assert sorted(path.name for path in output.iterdir()) == ["result.json"]


@pytest.mark.parametrize(
    "options", [{"seconds": 0}, {"seconds": float("inf")}, {"locks": []}]
)
def test_a_capture_needs_a_deadline_and_an_account_lock_before_connecting(
    tmp_path, options
):
    connected = []
    with (
        pytest.raises(ValueError),
        reddit_capture().capture_session(
            SERIAL,
            tmp_path / "capture",
            account_locks=options.get("locks", [tmp_path / "account"]),
            reservation_check=lambda _: None,
            seconds=options.get("seconds", 60),
            connect=connected.append,
        ),
    ):
        pass
    assert not connected
