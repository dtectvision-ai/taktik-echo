"""The step log every device-run driver keeps, and the keyboard check after its session.

A run plays named steps on one phone. Each step is logged with its outcome, its detail and a
screenshot `step-<n>-<name>.png` in the run folder, and the first failure is raised to the driver.
A failure also keeps the screen it left, before anything moves away from it, as
`failure-<n>-<name>.png` and its hierarchy as `failure-<n>-<name>.xml`, numbered on from `-2` for
each further failure kept in the same step.
"""

import time
from pathlib import Path

from taktik.core.shared.input import taktik_keyboard as keyboard
from taktik.core.shared.phone_interaction import InteractionCancelled, SessionExpired

# Neither is an Exception, and after one of them every further phone read raises it again.
SESSION_ENDED = (InteractionCancelled, SessionExpired)


class StepFailed(AssertionError):
    """The phone did not show what the step expects."""

    def __init__(self, message, **detail):
        super().__init__(message)
        self.detail = detail


def expect(condition, message, **detail):
    if not condition:
        raise StepFailed(message, **detail)


class DeviceRun:
    """Named steps on one phone, logged into `steps`.

    The caller owns `steps`, so the log outlives a run that ends by raising.
    """

    def __init__(self, phone, output, steps):
        self.phone = phone
        self.output = Path(output)
        self.steps = steps
        self._began = time.monotonic()
        self._current: dict | None = None

    def step(self, name, operation):
        """Run one step; its operation returns the detail the log keeps."""
        entry = {"step": name, "elapsed": round(time.monotonic() - self._began, 1)}
        self.steps.append(entry)
        self._current = entry
        try:
            entry.update(operation() or {}, status="passed")
        except BaseException as error:
            entry.update(
                error.detail if isinstance(error, StepFailed) else {},
                status="failed",
                error=f"{type(error).__name__}: {error}",
            )
            self.keep_failure()
            raise
        finally:
            self._current = None
            entry["screenshot"] = self._screenshot(len(self.steps), name)

    def note(self, **detail):
        """Log detail of the running step now, so that it is kept even when the step raises."""
        self._running().update(detail)

    def append_note(self, name, value):
        """Add `value` to the list the running step logs under `name`."""
        self._running().setdefault(name, []).append(value)

    def keep_failure(self):
        """Keep the screen and hierarchy of a failure of the running step as they are now, before
        anything recovers from it, and log their names under `failure_evidence`."""
        entry = self._running()
        kept = entry.setdefault("failure_evidence", [])
        stem = f"failure-{len(self.steps):02}-{entry['step']}"
        if kept:
            stem = f"{stem}-{len(kept) + 1}"
        try:
            screenshot = self.phone.read("screenshot")
            hierarchy = self.phone.read("hierarchy")
            screenshot.save(self.output / f"{stem}.png")
            (self.output / f"{stem}.xml").write_text(hierarchy, encoding="utf-8")
        except (Exception, *SESSION_ENDED) as error:  # noqa: BLE001 - never hides the failure
            kept.append(f"unavailable: {type(error).__name__}")
            return
        kept.append(f"{stem}.png")

    def _running(self):
        if self._current is None:
            raise RuntimeError("Only a running step keeps a note or a failure.")
        return self._current

    def _screenshot(self, number, name):
        filename = f"step-{number:02}-{name}.png"
        try:
            self.phone.read("screenshot").save(self.output / filename)
        except (Exception, *SESSION_ENDED) as error:  # noqa: BLE001 - never hides the step
            return f"unavailable: {type(error).__name__}"
        return filename


def default_keyboard(serial):
    return keyboard.run_adb_shell(
        serial, ["settings", "get", "secure", "default_input_method"]
    ).strip()


def keyboard_restored(initial, final):
    expected = keyboard.GBOARD_IME if initial in keyboard.ADB_IMES else initial
    return final == expected
