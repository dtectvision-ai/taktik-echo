"""App-inspection primitives: is it installed, which app is in front, which version.

The app in front is read through the connected device (its `shell` and uiautomator2's
`app_current`); the install and version checks run adb by serial (`run_adb_shell_process`).
They sit next to the app lifecycle that reads them (`app_manager.py`); the standalone CLI
reads the version here to apply the selector version overrides.
"""

import re
from dataclasses import dataclass
from typing import Any

from loguru import logger

from taktik.core.shared.device.adb import run_adb_shell_process

#: The version of each platform's app this process last read on its phone, by platform ("instagram").
_versions_read: dict[str, str] = {}

WINDOW_DISPLAYS_COMMAND = ["dumpsys", "window", "displays"]
_WINDOW_DISPLAYS_TIMEOUT_S = 10

# Every display prints its own focused activity, and Taktik acts on display 0.
# Its section ends at the next display or the next window manager section. Some
# vendors wrap long display lines without indent, so indentation cannot end it.
_DEFAULT_DISPLAY = re.compile(
    r"^[ \t]*Display: mDisplayId=0\b.*?"
    r"(?=^[ \t]*Display: mDisplayId=|^WINDOW MANAGER |\Z)",
    re.MULTILINE | re.DOTALL,
)
# Android 13 closes the record's brace before the task id and Android 16 after
# it, so the activity name ends at whichever comes first.
_FOCUSED_ACTIVITY = re.compile(
    r"^\s*mFocusedApp=ActivityRecord\{\S+ \S+ (?P<package>[^\s/}]+)/(?P<activity>[^\s}]+)",
    re.MULTILINE,
)


@dataclass(frozen=True)
class ForegroundApp:
    """The app in front, as `current_app` and `Phone.foreground_app()` return it.

    `activity` is always the fully qualified class name, also when Android prints
    it in the short `.Name` form that is relative to the package.
    """

    package: str
    activity: str

    def __post_init__(self):
        if not all(isinstance(name, str) and name for name in (self.package, self.activity)):
            raise ValueError(f"No app is named by {self.package!r} and {self.activity!r}.")
        if self.activity.startswith("."):
            object.__setattr__(self, "activity", self.package + self.activity)


def current_app(device: Any) -> ForegroundApp:
    """The app that owns the focused activity.

    uiautomator2's `app_current()` answers only when `dumpsys window displays` names no focused
    activity on display 0, or cannot be read. On Android 13 and later it follows task order and can
    name the launcher while another app has focus. Raises what `app_current()` raises,
    NotImplementedError for a device without it, and ValueError for an answer that names no app.

    Cost on a Pixel: ~90 ms for the dump, ~530 ms when it falls back (the dump, then ~440 ms for
    `app_current()`, about twice a `dump_hierarchy`).
    """
    return focused_app(_window_displays(device)) or _library_app(device)


def _library_app(device: Any) -> ForegroundApp:
    if not callable(getattr(device, "app_current", None)):
        raise NotImplementedError("Device does not support app_current.")
    answer = device.app_current()
    try:
        return ForegroundApp(answer["package"], answer["activity"])
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError(f"The library named no foreground app: {answer!r}") from error


def focused_app(window_displays: str) -> ForegroundApp | None:
    """Display 0's focused activity in `dumpsys window displays`, as a ForegroundApp.

    None when the dump has no display 0 or it prints `mFocusedApp=null`.
    """
    display = _DEFAULT_DISPLAY.search(window_displays)
    focused = display and _FOCUSED_ACTIVITY.search(display.group())
    return ForegroundApp(**focused.groupdict()) if focused else None


def _window_displays(device: Any) -> str:
    """The text of `dumpsys window displays`, or "" when the device cannot give it."""
    if not callable(getattr(device, "shell", None)):
        return ""
    try:
        reply = device.shell(WINDOW_DISPLAYS_COMMAND, timeout=_WINDOW_DISPLAYS_TIMEOUT_S)
        return reply.output if reply.exit_code == 0 else ""
    except Exception as exc:  # noqa: BLE001 -- the library read answers instead
        logger.debug(f"dumpsys window displays unreadable: {exc}")
        return ""


def foreground_app(device: Any) -> ForegroundApp | None:
    """The app in front as `current_app` reads it, or None when it cannot be read.

    `None` is "unknown", with the same rule as `foreground_package`.
    """
    if device is None:
        return None
    try:
        return current_app(device)
    except Exception as exc:  # noqa: BLE001 -- a diagnostic must never end a run
        logger.debug(f"Foreground app unreadable: {exc}")
        return None


def foreground_package(device: Any) -> str | None:
    """Which package is on screen right now, or None when the question cannot be answered.

    `None` means "unknown", never "another app": the device may be disconnected, asleep, or the
    call may simply have failed. Callers must not conclude anything from it -- the whole point of
    reading the foreground is to tell "I am elsewhere" from "I did not find my button", and an
    unreadable device tells neither.
    """
    app = foreground_app(device)
    return app.package if app else None


def foreground_activity(device: Any) -> str | None:
    """Which activity (its class name) is on screen right now, or None when it cannot be read.

    The same reading as `foreground_package`, the same rule: `None` is "unknown", never "another
    screen". A platform reads it to name a screen without reading a word of it (Instagram's account
    check is its own activity, whatever the phone's language).
    """
    app = foreground_app(device)
    return app.activity if app else None


def is_app_running(device: Any, package_name: str, platform: str) -> bool:
    """Is THIS package in the foreground right now?

    The exact question, for a caller that knows which package it drives — the active Instagram
    clone, for instance. `is_platform_foreground` answers the looser one.
    """
    if device is None:
        return False
    try:
        return current_app(device).package == package_name
    except Exception as exc:  # noqa: BLE001 -- an unreadable phone is not running the app
        logger.warning(f"Could not check if {platform} is running: {exc}")
        return False


def is_platform_foreground(device: Any, platform: str) -> bool:
    """Is ANY of this platform's apps in the foreground — official build, variant, or clone?

    The looser question, for a caller that does not care WHICH TikTok is open. Comparing against
    one constant was the mistake this replaces: `com.zhiliaoapp.musically` is one of four shipping
    TikTok packages, and no Taktik clone matches any of them.

    Callers that DO care — anything driving one specific clone — want `is_app_running` with the
    package they hold. The two questions are different, and a single function answering both by
    guessing would answer neither.
    """
    from taktik.core.clone.packages.package_map import belongs_to_platform

    return belongs_to_platform(foreground_package(device), platform)


def is_package_installed(device_id: str, package_name: str) -> bool:
    """Is the package REALLY installed for the current user?

    `dumpsys package` still prints the package record (versionName included) for an app that is
    NOT installed: a system app whose updates were removed, `pm uninstall -k`, an app installed on
    another Android profile, a disabled package. `pm list packages --user 0` lists what is actually
    installed. The comparison is an EXACT line match: `pm list packages` filters by SUBSTRING, so a
    clone-only device would otherwise look like it had the official app.
    """
    try:
        result = run_adb_shell_process(
            device_id,
            ["pm", "list", "packages", "--user", "0", package_name],
            text=True,
            timeout=10,
        )
        installed = {
            line.strip().replace("package:", "").strip()
            for line in (result.stdout or "").splitlines()
        }
        return package_name in installed
    except Exception as exc:  # noqa: BLE001 -- an unanswered check reads as not installed
        logger.warning(
            f"[AppService] Failed to check if {package_name} is installed: {exc}"
        )
        return False


def app_version_read(platform: str) -> str:
    """The version of `platform`'s app this process last read (`get_installed_app_version`, which
    every connection goes through), or "" when it read none: unknown, never a guessed version."""
    return _versions_read.get(platform.lower(), "")


def get_installed_app_version(
    device_id: str, package_name: str, platform: str
) -> str | None:
    """Detect the installed app version via ADB dumpsys.

    Returns None when the app is not installed — the version alone cannot answer that (see
    is_package_installed): dumpsys happily reports a version for an uninstalled package.
    """
    if not is_package_installed(device_id, package_name):
        logger.info(f"[AppService] {platform} is not installed on {device_id}")
        return None
    try:
        result = run_adb_shell_process(
            device_id,
            ["dumpsys", "package", package_name],
            text=True,
            timeout=10,
        )
        for line in result.stdout.splitlines():
            line = line.strip()
            if line.startswith("versionName="):
                version = line.split("=", 1)[1].strip()
                logger.info(f"[AppService] {platform} installed version: {version}")
                _versions_read[platform.lower()] = version
                return version
        logger.warning(
            f"[AppService] versionName not found in dumpsys output for {package_name}"
        )
        return None
    except Exception as exc:  # noqa: BLE001 -- an unread version is unknown, never guessed
        logger.warning(f"[AppService] Failed to detect app version: {exc}")
        return None
