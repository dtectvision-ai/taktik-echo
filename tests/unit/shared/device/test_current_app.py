"""Every foreground read names the app that owns the focused activity.

uiautomator2's `app_current()` follows task order on Android 13 and 16 and can name the launcher
while another app has focus, so it only answers when the window dump names no focused activity.
"""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from unit.shared.device.window_displays import (
    ANDROID_13,
    ANDROID_16,
    EXTRA_SECTION_AFTER_DISPLAY_0,
    FACEBOOK_LOGIN,
    LAUNCHER,
    NO_DISPLAY_HEADER,
    NOTHING_FOCUSED,
    SECONDARY_DISPLAY_FIRST,
    SECONDARY_DISPLAY_ONLY_FOCUSED,
    SHADE_OVER_APP,
    UNINDENTED_WRAP,
    WindowDisplaysPhone,
)

from taktik.core.shared.device.app_inspection import (
    ForegroundApp,
    current_app,
    focused_app,
    foreground_activity,
    foreground_app,
    foreground_package,
    is_app_running,
)
from taktik.core.shared.device.facade import BaseDeviceFacade

FACEBOOK = ForegroundApp(**FACEBOOK_LOGIN)
# The launcher as the library names it, with its short activity form expanded.
LAUNCHER_APP = ForegroundApp("example.home", "example.home.HomeActivity")


@pytest.mark.parametrize(
    "dump,app",
    [
        (ANDROID_13, FACEBOOK),
        (
            ANDROID_16,
            ForegroundApp("com.twitter.android", "com.twitter.app.main.MainActivity"),
        ),
        (
            UNINDENTED_WRAP,
            ForegroundApp("com.android.launcher", "com.android.launcher.Launcher"),
        ),
        (SHADE_OVER_APP, FACEBOOK),
        (SECONDARY_DISPLAY_FIRST, FACEBOOK),
    ],
    ids=[
        "android-13",
        "android-16",
        "unindented-wrapped-display-line",
        "system-window-over-the-app",
        "secondary-display-first",
    ],
)
def test_the_focused_activity_names_the_app_in_front(dump, app):
    phone = WindowDisplaysPhone(dump)

    assert current_app(phone) == app
    assert phone.app_current_calls == 0


@pytest.mark.parametrize(
    "dump,exit_code",
    [
        (SECONDARY_DISPLAY_ONLY_FOCUSED, 0),
        (EXTRA_SECTION_AFTER_DISPLAY_0, 0),
        (NOTHING_FOCUSED, 0),
        (NO_DISPLAY_HEADER, 0),
        ("", 0),
        ("Can't find service: window", 1),
        (None, 0),
    ],
    ids=[
        "only-a-secondary-display-focused",
        "section-after-display-0",
        "nothing-focused",
        "no-display-0",
        "empty-dump",
        "command-failed",
        "transport-error",
    ],
)
def test_without_a_focused_activity_the_library_answer_is_used(dump, exit_code):
    phone = WindowDisplaysPhone(dump, exit_code)

    assert current_app(phone) == LAUNCHER_APP
    assert phone.app_current_calls == 1


def test_a_device_without_a_shell_uses_the_library_answer():
    assert current_app(SimpleNamespace(app_current=lambda: LAUNCHER)) == LAUNCHER_APP


def test_a_shell_that_gives_no_command_reply_uses_the_library_answer():
    device = SimpleNamespace(
        shell=lambda *_args, **_kwargs: "not a ShellResponse",
        app_current=lambda: LAUNCHER,
    )

    assert current_app(device) == LAUNCHER_APP


@pytest.mark.parametrize(
    "answer",
    [
        {"package": "example.home"},
        {"package": "example.home", "activity": ""},
        {"package": None, "activity": ".HomeActivity"},
        None,
        "example.home/.HomeActivity",
    ],
    ids=["no-activity", "empty-activity", "no-package", "nothing", "not-a-dict"],
)
def test_a_library_answer_that_names_no_app_is_rejected(answer):
    phone = WindowDisplaysPhone(NOTHING_FOCUSED)
    phone.app_current = lambda: answer

    with pytest.raises(ValueError, match="named no foreground app"):
        current_app(phone)
    assert foreground_app(phone) is None
    assert not is_app_running(phone, "example.home", "launcher")


def test_a_device_without_a_library_read_or_a_focused_activity_is_unsupported():
    device = SimpleNamespace(
        shell=WindowDisplaysPhone(NOTHING_FOCUSED).shell,
    )

    with pytest.raises(NotImplementedError):
        current_app(device)


def test_an_activity_outside_its_package_keeps_its_full_name():
    dump = (
        "  Display: mDisplayId=0\n"
        "  mFocusedApp=ActivityRecord{1 u0 com.example.app/org.lib.ShareActivity t2}\n"
    )

    assert focused_app(dump) == ForegroundApp(
        "com.example.app", "org.lib.ShareActivity"
    )


@pytest.mark.parametrize(
    "package, activity",
    [("example.home", ""), ("", ".HomeActivity"), (None, ".HomeActivity"), ("example.home", None)],
    ids=["empty-activity", "empty-package", "no-package", "no-activity"],
)
def test_a_foreground_app_needs_a_package_and_an_activity_name(package, activity):
    with pytest.raises(ValueError, match="No app is named"):
        ForegroundApp(package, activity)


def test_a_library_failure_without_a_focused_activity_is_raised():
    phone = WindowDisplaysPhone(NOTHING_FOCUSED)
    phone.app_current = Mock(side_effect=RuntimeError("Couldn't get focused app"))

    with pytest.raises(RuntimeError, match="focused app"):
        current_app(phone)


def test_the_package_and_activity_reads_name_the_focused_app():
    phone = WindowDisplaysPhone(ANDROID_13)

    assert foreground_package(phone) == "com.facebook.katana"
    assert foreground_activity(phone) == "com.facebook.katana.LoginActivity"
    assert phone.app_current_calls == 0


def test_an_unreadable_foreground_is_unknown():
    phone = WindowDisplaysPhone(NOTHING_FOCUSED)
    phone.app_current = Mock(side_effect=RuntimeError("Couldn't get focused app"))

    assert foreground_app(phone) is None
    assert foreground_package(phone) is None
    assert foreground_activity(phone) is None


def test_no_device_is_an_unknown_foreground():
    assert foreground_app(None) is None


def test_the_running_app_is_the_focused_one_not_the_last_in_task_order():
    phone = WindowDisplaysPhone(ANDROID_13)

    assert is_app_running(phone, "com.facebook.katana", "facebook")
    assert not is_app_running(phone, LAUNCHER["package"], "launcher")


def test_the_facade_health_names_the_focused_app():
    health = BaseDeviceFacade(WindowDisplaysPhone(ANDROID_13)).verify_device_health()

    assert health["current_app"] == "com.facebook.katana"


def test_a_read_through_the_facade_names_the_focused_app():
    assert foreground_package(BaseDeviceFacade(WindowDisplaysPhone(ANDROID_13))) == (
        "com.facebook.katana"
    )
