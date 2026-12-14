"""Owned capture sessions of a pinned app build; device-specific orchestration stays local.

A platform names its app once (`PinnedApp`): the version guard that refuses any other build, and
its own sources. Every capture record carries the hashes of those sources, of all shared code and
of this module, so an edit to any of them shows in the record.
"""

import hashlib
import json
import math
import re
import subprocess
import time
from contextlib import ExitStack, contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path

from taktik.core.shared.phone_interaction import Phone, Result, Status
from taktik.core.shared.phone_interaction.locks import device_lock, exclusive
from taktik.core.shared.phone_interaction.pinned_build import PinnedBuildGuard

ROOT = Path(__file__).resolve().parents[2]
#: How often a read or an event writes the record. Writing it whole at each of them grew with the
#: run: a soak re-encoded everything it had recorded for every new line. A step and the end of the
#: session still write it at once.
SAVE_INTERVAL_S = 1.0
#: The whole shared tree rather than a list of the modules in use, which falls behind as soon as a
#: platform starts to use another shared helper.
SHARED_SOURCES = (
    "taktik/core/shared",
    "scripts/lab/pinned_capture.py",
    "scripts/lab/controller_reservations.py",
)


@dataclass(frozen=True)
class PinnedApp:
    guard: type[PinnedBuildGuard]
    sources: tuple[str, ...]


@dataclass
class SessionOutcome:
    """What a capture session hands back to its caller, also when it refused the build.

    Both stay None when the session ended before it connected.
    """

    revision: str | None = None
    cleanup: Result | None = None


def cleanup_record(cleanup):
    return {"status": str(cleanup.status), "detail": cleanup.detail}


class Capture:
    def __init__(self, phone, output, app):
        self.phone = phone
        self.output = Path(output)
        self.output.mkdir(parents=True, exist_ok=False)
        self.guard = app.guard(phone)
        self.record = {
            "revision": subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
            ).strip(),
            "steps": [],
            "events": [],
            "reads": [],
            "visual_review": "pending",
            "cleanup": None,
            "source_sha256": source_hashes(app.sources + SHARED_SOURCES),
        }
        self._saved_at = -math.inf
        self._read, self._foreground_app = phone.read, phone.foreground_app
        phone.read, phone.foreground_app = self.read, self.foreground_app

    def read(self, what):
        value = self._read(what)
        entry = {"kind": what}
        if what in {"hierarchy", "screen_reader_hierarchy"}:
            name = f"read-{len(self.record['reads']):05}-{what}.xml"
            (self.output / name).write_text(value, encoding="utf-8")
            entry["file"] = name
        elif what == "size":
            entry["value"] = value
        self._record_read(entry)
        return value

    def foreground_app(self):
        value = self._foreground_app()
        self._record_read({"kind": "app", "value": asdict(value)})
        return value

    def _record_read(self, entry):
        self.record["reads"].append(entry)
        self._save_soon()

    def _save_soon(self):
        if time.monotonic() - self._saved_at >= SAVE_INTERVAL_S:
            self.save()

    def save(self):
        self._saved_at = time.monotonic()
        (self.output / "result.json").write_text(
            json.dumps(self.record, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    def diagnostic(self, event):
        self.record["events"].append({"at": time.monotonic(), **event})
        self._save_soon()

    def snapshot(self, label, *, native=False):
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", label):
            raise ValueError("Capture labels must be plain file stems.")
        info = self.guard.check()
        size = self.phone.read("size")
        xml = self.phone.read("screen_reader_hierarchy" if native else "hierarchy")
        stem = f"{len(self.record['steps']):03}-{label}"
        (self.output / (stem + ".xml")).write_text(xml, encoding="utf-8")
        self.phone.read("screenshot").save(self.output / (stem + ".png"))
        self.record["steps"].append(
            {
                "label": label,
                "stem": stem,
                "size": size,
                "app": asdict(info),
                "native": native,
            }
        )
        self.save()
        return stem


def source_hashes(sources):
    paths = []
    for source in sources:
        path = ROOT / source
        paths.extend(path.rglob("*.py") if path.is_dir() else [path])
    return {
        str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(paths)
    }


@contextmanager
def capture_session(
    serial,
    output,
    *,
    app,
    account_locks,
    reservation_check,
    seconds,
    cancelled=lambda: False,
    connect=Phone.connect,
    outcome=None,
):
    """Keep locks until checked cleanup, including on cancellation and refusal."""
    outcome = SessionOutcome() if outcome is None else outcome
    if not math.isfinite(seconds) or seconds <= 0 or not account_locks:
        raise ValueError(
            "A capture requires a deadline and existing account coordination."
        )
    with ExitStack() as locks:
        for path in account_locks:
            locks.enter_context(
                exclusive(path, f"{app.guard.display_name} validation account")
            )
        locks.enter_context(device_lock(serial))
        reservation_check(serial)
        phone = connect(serial)
        capture = None
        failure = None
        try:
            capture = Capture(phone, output, app)
            outcome.revision = capture.record["revision"]
            phone.configure(
                deadline=time.monotonic() + seconds,
                cancelled=cancelled,
                diagnostic=capture.diagnostic,
            )
            capture.guard.check()
            yield capture
        except BaseException as error:
            failure = error
            if capture:
                capture.record["error"] = f"{type(error).__name__}: {error}"
            raise
        finally:
            cleanup = phone.close()
            outcome.cleanup = cleanup
            if capture:
                capture.record["cleanup"] = cleanup_record(cleanup)
                capture.save()
            if cleanup.status != Status.SUCCESS:
                if failure is None:
                    cleanup.require()
                else:
                    # Any exception, even an interruption, carries it; no exception type declares it.
                    failure.cleanup_result = cleanup  # pyright: ignore[reportAttributeAccessIssue]
