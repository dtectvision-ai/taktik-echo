"""Explicit Taktik backend. Raw device access never leaves this package."""

from types import SimpleNamespace
from typing import Any

import uiautomator2 as u2

from taktik.core.shared.behavior.tap import (
    free_tap_zone,
    sample_tap_point,
)
from taktik.core.shared.device.app_inspection import ForegroundApp, current_app
from taktik.core.shared.device.facade import BaseDeviceFacade

from ._autofill import turn_off_autofill
from ._in_front import read_in_front
from ._reads import ReadsByKind
from ._session import ExecutionAborted, InteractionError, Result, Status

# Home presses before Home gives up, and the reads, 0.3 s apart, that must all find the launcher
# in front after a press.
HOME_PRESSES = 3
LAUNCHER_READS = 3


def _launch_target(value):
    """A package, or exactly a (package, activity) pair."""
    if isinstance(value, str):
        return (value,)
    package, activity = value
    return package, activity


def _uncertain(name, error):
    return InteractionError(
        f"{name} execution is uncertain: {error}",
        result=Result(Status.UNCERTAIN, detail=f"{name}: {error}"),
    )


class Rejected(RuntimeError):
    """uiautomator answered False: the operation caused no window update."""


class TaktikDevice(ReadsByKind):
    def __init__(self, device, serial, selector_platforms=()):
        self._raw, self.serial = device, serial
        self.selector_platforms = tuple(selector_platforms)
        self._keyboard = None
        self._transport_instance = None
        self._facade_instance = None

    @classmethod
    def connect(cls, serial, *, selector_platforms):
        selector_platforms = tuple(selector_platforms)
        from ._keyboard import Keyboard

        Keyboard.require_installed(serial)
        turn_off_autofill(serial)

        from taktik.core.shared.device.manager import DeviceManager

        manager = DeviceManager(serial)
        try:
            connected = manager.connect(selector_platforms=selector_platforms)
        except Exception as error:
            raise InteractionError(
                f"Could not connect to the configured Android device: {error}"
            ) from error
        if not connected:
            raise InteractionError(
                "Could not connect to the configured Android device."
            )
        return cls(manager.device, serial, selector_platforms)

    def bind(self, phone):
        from ._gestures import Gestures

        self.phone = phone
        self._gestures = Gestures(self)

    def _call(self, method, *args, **kwargs) -> Any:
        self.phone._check()
        function = getattr(self._raw, method, None)
        if not callable(function):
            raise NotImplementedError(f"Device does not support {method}.")
        try:
            value = function(*args, **kwargs)
            if value is False:
                raise Rejected("Device rejected the operation.")
            return value
        except Exception as error:
            raise _uncertain(method, error) from error

    def _read(self, what: str) -> object:
        if what == "size":
            return self._call("window_size")
        if what == "hierarchy":
            return self._call("dump_hierarchy")
        if what == "screen_reader_hierarchy":
            from ._accessibility import read_hierarchy

            return read_hierarchy(self)
        if what == "screenshot":
            if isinstance(self._raw, u2.Device):
                from ._screenshots import screenshot

                return screenshot(self._raw, self.phone)
            return self._call("screenshot")
        if what == "clipboard":
            try:
                return self._raw.clipboard or ""
            except Exception as error:
                raise NotImplementedError(
                    "Android clipboard read is unavailable."
                ) from error
        raise NotImplementedError(f"Unknown phone read: {what}")

    def foreground_app(self) -> ForegroundApp:
        self.phone._check()
        try:
            return current_app(self._raw)
        except NotImplementedError:
            # Phone reports a device without app_current as unsupported, not uncertain.
            raise
        except ValueError as error:
            # The library answered, but named no app: the read failed, its outcome is known.
            raise InteractionError(str(error)) from error
        except Exception as error:
            raise _uncertain("app read", error) from error

    def foreground_task(self):
        from ._tasks import foreground_task

        return foreground_task(self)

    def command(self, name, value):
        if name == "home":
            return self._press_home()
        if name == "back":
            return self._press_back()
        if name == "enter":
            return self._call("press", name)
        if name == "launch":
            return self._call("app_start", *_launch_target(value))
        if name == "stop":
            return self._call("app_stop", value)
        if name == "open_url":
            package, url = value
            return self.shell(
                [
                    "am",
                    "start",
                    "-W",
                    "-a",
                    "android.intent.action.VIEW",
                    "-d",
                    url,
                    package,
                ]
            )
        raise NotImplementedError(f"Unknown Android command: {name}")

    def _press_back(self):
        try:
            self._facade().press_back()
        except ExecutionAborted as aborted:
            # uiautomator answers False when Back changes no window content within a
            # second, as when it only hides the keyboard over a search page. The key
            # still went in, and every caller reads the screen to see where it led.
            if not isinstance(aborted.error.__cause__, Rejected):
                raise

    def _press_home(self):
        """Leave the launcher in front: press Home until consecutive reads keep finding it there.

        uiautomator rejects a Home press that changes no window, which is what happens when the
        launcher is already in front. An app can also come in front after the press: a launch
        cut off on the host, as when a session is cancelled, can still reach the phone.
        """
        launcher = self._launcher_package()
        rejection = None
        for _ in range(HOME_PRESSES):
            try:
                self._facade().press_home()
                rejection = None
            except ExecutionAborted as rejected:
                rejection = rejected
            if self._launcher_stays_in_front(launcher):
                return
        if rejection is not None:
            raise rejection
        raise InteractionError("Home did not leave the launcher in front.")

    def _launcher_package(self):
        home_activity = self.shell(
            [
                "cmd",
                "package",
                "resolve-activity",
                "--brief",
                "-a",
                "android.intent.action.MAIN",
                "-c",
                "android.intent.category.HOME",
            ]
        )
        return home_activity.strip().splitlines()[-1].split("/")[0]

    def _launcher_stays_in_front(self, launcher):
        for _ in range(LAUNCHER_READS):
            self.phone.wait(0.3, purpose="readiness")
            if self.foreground_app().package != launcher:
                return False
        return True

    def app_info(self, package):
        from ._apps import app_info

        return app_info(self, package)

    def app_process(self, package):
        # pidof answers with exit code 1 while the app has no process.
        reply = self._call("shell", ["pidof", package], timeout=10)
        return reply.output.strip() or None

    def app_exit(self, package, process):
        from ._apps import app_exit

        return app_exit(self, package, process)

    def shell(self, args):
        reply = self._call("shell", args, timeout=10)
        if reply.exit_code != 0:
            raise InteractionError("Android command failed: " + reply.output.strip())
        return reply.output

    def zone(self, bounds, exclude=()):
        w, h = self.read("size")
        l, t, r, b = bounds
        clipped = (max(0, int(l)), max(0, int(t)), min(w, int(r)), min(h, int(b)))
        if clipped[0] >= clipped[2] or clipped[1] >= clipped[3]:
            raise InteractionError("Target has no usable on-screen area.")
        zone = free_tap_zone(clipped, exclude)
        if zone is None:
            raise InteractionError("Excluded controls leave no usable touch region.")
        return zone

    def beat(self, gesture):
        return self.phone._behavior.plan_directional_gesture(
            context="phone_" + gesture, gesture=gesture
        )

    def tap(self, target, exclude, kind):
        zone = self.zone(target, exclude)
        self.beat(kind)
        if kind in {"tap", "immediate"}:
            if kind == "tap" and not callable(getattr(self._raw, "long_click", None)):
                raise NotImplementedError(
                    "Variable-contact taps require long_click support."
                )
            point = self._facade().human_tap(
                zone, rng=self.phone._rng, quick=kind == "immediate"
            )
        elif kind == "long_press":
            point = sample_tap_point(zone, rng=self.phone._rng)
            self._facade().long_click(*point)
        elif kind == "double_tap":
            point = self._facade().human_double_tap(zone, rng=self.phone._rng)
        else:
            raise NotImplementedError("Unknown tap intent: " + kind)
        if point is None:
            raise InteractionError("Taktik could not execute the requested tap.")
        self.phone._emit(kind + "_geometry", point=point, bounds=zone)
        return point

    def _transport(self):
        if self._transport_instance is not None:
            return self._transport_instance
        backend = self

        class Transport:
            def get_screen_size(self):
                return backend.read("size")

            def __getattr__(self, name):
                if name not in {
                    "long_click",
                    "click",
                    "double_click",
                    "press",
                    "swipe",
                    "swipe_points",
                    "window_size",
                }:
                    raise AttributeError(name)

                def invoke(*args, **kwargs):
                    try:
                        return backend._call(name, *args, **kwargs)
                    except InteractionError as error:
                        raise ExecutionAborted(error) from error
                    except NotImplementedError as error:
                        raise ExecutionAborted(
                            InteractionError.unsupported(str(error))
                        ) from error

                return invoke

        self._transport_instance = Transport()
        return self._transport_instance

    def _facade(self):
        if self._facade_instance is None:
            self._facade_instance = BaseDeviceFacade(self._transport())
        return self._facade_instance

    def gesture(self, intent, direction, region, distance, exclude):
        region = self.zone(region)
        if distance is None:
            distance = (
                (region[2] - region[0]) * 0.65
                if intent == "horizontal"
                else (region[3] - region[1]) * (0.6 if intent == "page" else 0.4)
            )
        return self._gestures.perform(
            intent, direction, self.zone(region, exclude), distance
        )

    def drag(self, start, end, region):
        return self._gestures.drag(start, end, self.zone(region))

    def keyboard(self):
        from ._keyboard import Keyboard

        if self._keyboard is None:
            self._keyboard = Keyboard(self)
        return self._keyboard

    def select_keyboard(self):
        self.keyboard().prepare()

    def enter_text(self, field, text, submit, **options):
        return self.keyboard().enter(field, text, submit, **options)

    def field(self, resource_id):
        from ._fields import TextField, resolve_field

        self.phone._check()
        if isinstance(resource_id, TextField):
            hierarchy, size = read_in_front(self, resource_id.package)
            return resolve_field(hierarchy, size, resource_id)
        if not isinstance(resource_id, str) or not resource_id:
            raise InteractionError("Text entry requires a resource ID or TextField.")
        query = self._raw(resourceId=resource_id)
        if query.count != 1:
            raise InteractionError("The text field is missing or ambiguous.")
        return query.info

    def close(self):
        if self._keyboard:
            self._keyboard.restore()

    def gesture_host(self):
        from loguru import logger

        from taktik.core.shared.behavior.gesture_primitives import GestureMixin

        host = GestureMixin()
        host.device = SimpleNamespace(_device=self._transport())
        host.screen_width, host.screen_height = self.read("size")
        host.logger = logger
        host._interaction_rng = self.phone._rng
        host._interaction_clock = self.phone._clock
        host._interaction_sleep = lambda seconds: self.phone.wait(
            seconds, purpose="pacing"
        )
        return host
