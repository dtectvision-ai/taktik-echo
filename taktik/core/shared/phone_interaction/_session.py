"""Session ownership, cancellation, diagnostics and the public interaction seam."""

import random
import time
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING, TypeVar, cast

from taktik.core.shared.behavior.session_state import BehaviorSessionState
from taktik.core.shared.device.app_inspection import ForegroundApp
from taktik.core.shared.telemetry.sink import emit_step

from ._reads import ReadsByKind

if TYPE_CHECKING:
    from ._tasks import TaskActivity

_Value = TypeVar("_Value")


class Status(str, Enum):
    SUCCESS = "success"
    FAILED = "failed"
    UNSUPPORTED = "unsupported"
    UNCERTAIN = "uncertain"

    def __str__(self):
        return self.value


@dataclass(frozen=True)
class Result:
    status: Status
    value: object = None
    detail: str = ""

    @classmethod
    def unsupported(cls, detail):
        return cls(Status.UNSUPPORTED, detail=detail)

    def require(self):
        if self.status != Status.SUCCESS:
            raise InteractionError(self.detail or self.status, result=self)
        return self.value


class InteractionError(RuntimeError):
    def __init__(self, message, *, result=None):
        super().__init__(message)
        self.result = result or Result(Status.FAILED, detail=message)

    @classmethod
    def unsupported(cls, message):
        """Refuse an operation that is unsupported here, with the message as detail."""
        return cls(message, result=Result.unsupported(message))


class InteractionCancelled(KeyboardInterrupt):
    """Escapes upstream recovery loops that catch Exception and retry."""


class SessionExpired(InteractionCancelled):
    pass


class ExecutionAborted(BaseException):
    """Carry an InteractionError through upstream catch-and-fallback handlers.

    A backend integration that drives legacy Taktik code raises it; the Phone
    operation running that code reports the carried error's result.
    """

    def __init__(self, error):
        self.error = error


class Phone(ReadsByKind):
    """One running device session, with one Taktik behavior state.

    Mutations return Result; callers must require success before proceeding.
    Reads raise InteractionError. Cancellation always raises, including in compositions.
    The private backend is the only owner of the raw device.
    """

    def __init__(self, backend, *, seed=None, clock=time.monotonic, sleep=time.sleep):
        self._backend = backend
        self._clock, self._sleep = clock, sleep
        self._rng = random.Random(seed)
        self._behavior = BehaviorSessionState(seed=seed)
        self._deadline = float("inf")
        self._cancelled = lambda: False
        self._cleaning = 0
        self._closed = False
        self._diagnostic = None
        backend.bind(self)

    @classmethod
    def connect(cls, serial, *, selector_platforms=(), **options):
        """Open the phone and match exactly the named platforms' selector catalogues to its apps.

        Each named platform is registered first (`PlatformBrowser.register_selector_catalogues`),
        or the connection fails with an error that names the platform nobody registered. None is
        named by default: a platform without catalogues has nothing to match.
        """
        from ._device import TaktikDevice

        backend = TaktikDevice.connect(serial, selector_platforms=selector_platforms)
        return cls(backend, **options)

    @property
    def selector_platforms(self):
        """The platforms whose selector catalogues the connection matched to this phone's apps."""
        return self._backend.selector_platforms

    def configure(self, *, deadline=None, cancelled=None, diagnostic=None):
        if deadline is not None:
            self._deadline = deadline
        if cancelled is not None:
            self._cancelled = cancelled
        if diagnostic is not None:
            self._diagnostic = diagnostic

    def reading_scale(self):
        """The session's attention multiplier for workflow-owned dwell planning."""
        self._check()
        return self._behavior.reading_scale(context="phone_viewing")

    def _check(self):
        if self._cleaning:
            return
        if self._closed:
            raise InteractionError("The phone session is closed.")
        if self._cancelled():
            raise InteractionCancelled("Phone session interrupted.")
        if self._clock() >= self._deadline:
            raise SessionExpired("Phone session deadline reached.")

    def _emit(self, action, **details):
        emit_step("phone", action=action, **details)
        if self._diagnostic:
            self._diagnostic(
                {"event": "phone_interaction", "action": action, **details}
            )

    def wait(self, seconds, *, purpose):
        if purpose not in {"pacing", "readiness", "viewing", "frame", "backoff"}:
            raise ValueError("A wait must declare its purpose.")
        self._check()
        remaining = max(0.0, float(seconds))
        while remaining > 0:
            self._check()
            chunk = min(remaining, 0.1)
            if not self._cleaning:
                chunk = min(chunk, max(0, self._deadline - self._clock()))
            self._sleep(chunk)
            remaining -= chunk
        self._check()

    @contextmanager
    def cleanup(self):
        """Permit narrowly scoped restoration even after cancellation or expiry."""
        self._cleaning += 1
        try:
            yield
        finally:
            self._cleaning -= 1

    def _run(self, action, operation):
        started = self._clock()
        try:
            self._check()
            value = operation()
            result = Result(Status.SUCCESS, value)
        except ExecutionAborted as abort:
            result = abort.error.result
        except InteractionError as error:
            result = error.result
        except NotImplementedError as error:
            result = Result.unsupported(str(error))
        except Exception as error:  # noqa: BLE001 - The interface reports transport uncertainty.
            result = Result(
                Status.UNCERTAIN, detail=f"{action}: {type(error).__name__}: {error}"
            )
        except KeyboardInterrupt:
            self._emit(action, status="cancelled", seconds=self._clock() - started)
            raise
        self._emit(
            action,
            status=result.status,
            seconds=self._clock() - started,
            detail=result.detail,
        )
        return result

    def _require(self, action: str, operation: Callable[[], _Value]) -> _Value:
        """The operation's value, or the InteractionError of its failed result."""
        return cast(_Value, self._run(action, operation).require())

    def _read(self, what: str) -> object:
        return self._require("read_" + what, lambda: self._backend.read(what))

    def foreground_app(self) -> ForegroundApp:
        """The app that owns the focused activity."""
        return self._require("read_app", self._backend.foreground_app)

    def foreground_task(self) -> tuple["TaskActivity", ...]:
        """The focused task in top-to-bottom order, verified on display 0."""
        return self._require("read_task", self._backend.foreground_task)

    def command(self, name, value=None):
        """Android back/home/enter, launch, stop, or a package-scoped VIEW intent.

        Launch takes a package, or a (package, activity) pair to start that activity.
        """
        return self._run(name, lambda: self._backend.command(name, value))

    def app_info(self, package):
        """Read current-user installation and version metadata without launching."""
        return self._run("app_info", lambda: self._backend.app_info(package)).require()

    def app_process(self, package) -> str | None:
        """The ID of the app's process, or None while it has none.

        A different ID means that the app closed and started again.
        """
        return self._require("read_process", lambda: self._backend.app_process(package))

    def record_app_exit(self, package, process):
        """Write to the diagnostics how Android says that process of the app ended."""
        ended = self._run("read_exit", lambda: self._backend.app_exit(package, process))
        self._emit("app_closed", package=package, detail=ended.value or "")

    def tap(self, target, *, exclude=(), kind="tap"):
        """Tap bounded geometry; kind is tap, immediate, long_press, or double_tap."""
        return self._run(kind, lambda: self._backend.tap(target, exclude, kind))

    def gesture(self, intent, direction, region, *, distance=None, exclude=()):
        """Finger direction; intent is scroll, flick, page, or horizontal.

        Distance is pixels along the movement axis. Page enforces pager reach;
        scroll tracks the finger without coast. Region excludes chrome and controls.
        """
        return self._run(
            intent,
            lambda: self._backend.gesture(intent, direction, region, distance, exclude),
        )

    def drag(self, start, end, *, region):
        """Precise displacement between bounded endpoints, with no momentum."""
        return self._run("drag", lambda: self._backend.drag(start, end, region))

    def select_keyboard(self):
        """Select Taktik Keyboard before a platform tap focuses a text field.

        Close restores the user's keyboard, as it does after text entry.
        """
        return self._run("keyboard_select", self._backend.select_keyboard)

    def enter_text(self, field, text, *, submit=None, expected_prefix=None, typos=True):
        """Focus a resource ID or scoped TextField, type and verify exactly.

        A callable submission resolves the current platform control after verification.
        No submission takes place after partial input, failed verification or cancellation.
        An expected prefix resumes a scoped TextField without clearing it, after
        bounded refocus and fresh prefix verification. Other callers still replace text.
        """
        options = {}
        if expected_prefix is not None:
            options["expected_prefix"] = expected_prefix
        if typos is not True:
            options["typos"] = typos
        return self._run(
            "text_entry",
            lambda: self._backend.enter_text(field, text, submit, **options),
        )

    def close(self, *, home=True):
        if self._closed:
            return Result(Status.SUCCESS)
        with self.cleanup():
            result = self._run("keyboard_restore", self._backend.close)
            home_result = self.command("home") if home else Result(Status.SUCCESS)
        if result.status == home_result.status == Status.SUCCESS:
            self._closed = True
        return result if result.status != Status.SUCCESS else home_result
