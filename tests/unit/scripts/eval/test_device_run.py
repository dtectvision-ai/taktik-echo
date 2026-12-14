"""Every device-run driver logs its steps one way: outcome, detail and a numbered screenshot."""

import pytest
from PIL import Image

from scripts.eval.device_run import DeviceRun, StepFailed, expect, keyboard_restored
from taktik.core.shared.input import taktik_keyboard as keyboard
from taktik.core.shared.phone_interaction import SessionExpired


class Screenshots:
    """A phone whose screen and hierarchy name what it shows now."""

    def __init__(self):
        self.shown = "feed"

    def read(self, what):
        if what == "hierarchy":
            return f"the {self.shown} hierarchy"
        assert what == "screenshot"
        return Image.new("RGB", (4, 4), FILLS[self.shown])


FILLS = {"feed": "white", "prompt": "red", "launcher": "black"}


class Expired:
    def read(self, what):
        raise SessionExpired("Phone session deadline reached.")


def device_run(tmp_path, phone=None):
    return DeviceRun(phone or Screenshots(), tmp_path, [])


def test_a_passed_step_keeps_the_detail_its_operation_returns(tmp_path):
    run = device_run(tmp_path)
    run.step("first", lambda: {"posts": 2})
    run.step("second", lambda: None)
    first, second = run.steps
    assert first["posts"] == 2 and first["status"] == "passed"
    assert second["status"] == "passed"
    assert [step["screenshot"] for step in run.steps] == [
        "step-01-first.png",
        "step-02-second.png",
    ]
    assert all((tmp_path / step["screenshot"]).is_file() for step in run.steps)


def test_a_failed_expectation_keeps_its_detail_and_ends_the_run(tmp_path):
    run = device_run(tmp_path)
    with pytest.raises(StepFailed):
        run.step("home", lambda: expect(False, "No post.", posts=0, polls=3))
    (entry,) = run.steps
    assert entry["status"] == "failed" and entry["error"] == "StepFailed: No post."
    assert entry["posts"] == 0 and entry["polls"] == 3
    assert entry["screenshot"] == "step-01-home.png"


def test_any_other_failure_is_logged_by_name_without_detail(tmp_path):
    def refuse():
        error = RuntimeError("The app refused.")
        error.detail = {"not": "logged"}
        raise error

    run = device_run(tmp_path)
    with pytest.raises(RuntimeError):
        run.step("launch", refuse)
    (entry,) = run.steps
    assert entry["error"] == "RuntimeError: The app refused." and "not" not in entry


def shows(run, path, screen):
    return (
        Image.open(path).getpixel((0, 0))
        == Image.new("RGB", (1, 1), FILLS[screen]).getpixel((0, 0))
        and (run.output / path.name.replace(".png", ".xml")).read_text()
        == f"the {screen} hierarchy"
    )


def test_a_failed_step_keeps_the_screen_and_hierarchy_it_failed_on(tmp_path):
    run = device_run(tmp_path)
    run.step("first", lambda: None)

    def failed():
        run.phone.shown = "prompt"
        raise RuntimeError("The profile did not load.")

    with pytest.raises(RuntimeError):
        run.step("r02-search-1", failed)

    entry = run.steps[-1]
    assert entry["failure_evidence"] == ["failure-02-r02-search-1.png"]
    assert shows(run, tmp_path / "failure-02-r02-search-1.png", "prompt")


def test_a_failure_kept_inside_a_step_shows_the_screen_before_its_recovery(tmp_path):
    run = device_run(tmp_path)

    def recovered_twice():
        for failing in ("prompt", "launcher"):
            run.phone.shown = failing
            run.keep_failure()
            run.phone.shown = "feed"
        return {"outcome": "recovered"}

    run.step("r01-home-2", recovered_twice)

    (entry,) = run.steps
    assert entry["failure_evidence"] == [
        "failure-01-r01-home-2.png",
        "failure-01-r01-home-2-2.png",
    ]
    assert shows(run, tmp_path / "failure-01-r01-home-2.png", "prompt")
    assert shows(run, tmp_path / "failure-01-r01-home-2-2.png", "launcher")
    assert entry["status"] == "passed"


def test_a_failure_the_ended_session_cannot_show_never_hides_the_step(tmp_path):
    run = device_run(tmp_path, phone=Expired())
    with pytest.raises(RuntimeError):
        run.step("stop", lambda: (_ for _ in ()).throw(RuntimeError("Gone.")))
    (entry,) = run.steps
    assert entry["failure_evidence"] == ["unavailable: SessionExpired"]
    assert entry["error"] == "RuntimeError: Gone."


def test_a_failure_whose_evidence_cannot_be_written_never_hides_the_step(tmp_path):
    run = device_run(tmp_path / "removed")
    with pytest.raises(RuntimeError):
        run.step("stop", lambda: (_ for _ in ()).throw(RuntimeError("Gone.")))
    (entry,) = run.steps
    assert entry["failure_evidence"] == ["unavailable: FileNotFoundError"]
    assert (entry["status"], entry["error"]) == ("failed", "RuntimeError: Gone.")


def test_a_failure_kept_outside_a_step_is_refused(tmp_path):
    with pytest.raises(RuntimeError):
        device_run(tmp_path).keep_failure()


def test_a_note_taken_during_a_step_is_kept_when_the_step_raises(tmp_path):
    def noted_then_failed():
        run.note(operation="vote")
        raise RuntimeError("The vote was not shown.")

    run = device_run(tmp_path)
    with pytest.raises(RuntimeError):
        run.step("post", noted_then_failed)
    (entry,) = run.steps
    assert entry["operation"] == "vote" and entry["status"] == "failed"


def test_a_note_and_the_returned_detail_are_both_kept(tmp_path):
    run = device_run(tmp_path)
    run.step("post", lambda: run.note(operation="watch") or {"outcome": "verified"})
    (entry,) = run.steps
    assert (entry["operation"], entry["outcome"]) == ("watch", "verified")


def test_a_note_outside_a_step_is_refused(tmp_path):
    with pytest.raises(RuntimeError):
        device_run(tmp_path).note(operation="watch")


def test_a_screenshot_the_ended_session_cannot_take_never_hides_the_step(tmp_path):
    run = device_run(tmp_path, phone=Expired())
    run.step("stop", lambda: {"foreground": "launcher"})
    (entry,) = run.steps
    assert entry["status"] == "passed"
    assert entry["screenshot"] == "unavailable: SessionExpired"


def test_the_log_outlives_a_run_that_ends_by_raising(tmp_path):
    steps = []
    with pytest.raises(StepFailed):
        DeviceRun(Screenshots(), tmp_path, steps).step(
            "stop", lambda: expect(False, "Still in front.")
        )
    assert [step["step"] for step in steps] == ["stop"]


@pytest.mark.parametrize(
    "initial,final,restored",
    [
        ("user/.Keyboard", "user/.Keyboard", True),
        ("user/.Keyboard", "com.example/.OtherKeyboard", False),
        (keyboard.TAKTIK_KEYBOARD_IME, keyboard.GBOARD_IME, True),
        (keyboard.TAKTIK_KEYBOARD_IME, keyboard.TAKTIK_KEYBOARD_IME, False),
    ],
)
def test_the_phone_gets_its_own_keyboard_back(initial, final, restored):
    assert keyboard_restored(initial, final) is restored
