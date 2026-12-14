"""`Phone.foreground_app()` names the app that owns the focused activity."""

from unittest.mock import Mock

import pytest
from unit.shared.device.window_displays import (
    ANDROID_13,
    FACEBOOK_LOGIN,
    NOTHING_FOCUSED,
    WindowDisplaysPhone,
)
from unit.shared.phone_interaction.focused_activity import FocusedShell, focused_dump

from taktik.core.shared.device.app_inspection import current_app, focused_app
from taktik.core.shared.phone_interaction import (
    ForegroundApp,
    InteractionError,
    Phone,
    Status,
    _device,
)
from taktik.core.shared.phone_interaction._device import TaktikDevice

FACEBOOK = ForegroundApp(**FACEBOOK_LOGIN)
# The launcher as the library names it, in Android's short activity form.
LAUNCHER = ForegroundApp("example.home", "example.home.HomeActivity")


def test_platform_code_reads_the_focused_app_through_the_phone(proof_flow):
    flow = proof_flow("foreground-app-from-focused-activity", actor="Platform code")
    raw = flow.spy(
        WindowDisplaysPhone(ANDROID_13), "Android device (fake)", "shell", "app_current"
    )
    device = flow.spy(TaktikDevice(raw, "fixture"), "TaktikDevice", "foreground_app")
    phone = flow.spy(Phone(device), "Phone", "foreground_app")
    # TaktikDevice calls `current_app` by the name it imported, so the spy goes there.
    flow.spy(_device, "App inspection", "current_app")

    assert flow.record_outcome(phone.foreground_app()) == FACEBOOK
    assert raw.app_current_calls == 0


def test_the_focused_app_wins_over_an_app_that_is_only_last_in_task_order():
    raw = WindowDisplaysPhone(ANDROID_13)

    assert Phone(TaktikDevice(raw, "fixture")).foreground_app() == FACEBOOK
    assert raw.app_current_calls == 0


@pytest.mark.parametrize(
    "dump", [ANDROID_13, NOTHING_FOCUSED], ids=["focused", "library-answer"]
)
def test_the_phone_read_is_the_device_layer_read(dump):
    phone = Phone(TaktikDevice(WindowDisplaysPhone(dump), "fixture"))

    assert phone.foreground_app() == current_app(WindowDisplaysPhone(dump))


@pytest.mark.parametrize(
    "dump", [NOTHING_FOCUSED, None], ids=["nothing-focused", "transport-error"]
)
def test_without_a_focused_activity_the_library_answer_is_used(dump):
    raw = WindowDisplaysPhone(dump)

    assert Phone(TaktikDevice(raw, "fixture")).foreground_app() == LAUNCHER
    assert raw.app_current_calls == 1


def test_a_device_without_an_app_read_answers_from_the_dump():
    raw = Mock(spec=["shell"])
    raw.shell.side_effect = WindowDisplaysPhone(ANDROID_13).shell

    assert Phone(TaktikDevice(raw, "fixture")).foreground_app() == FACEBOOK


def test_a_library_failure_is_an_uncertain_read():
    raw = WindowDisplaysPhone(NOTHING_FOCUSED)
    raw.app_current = Mock(side_effect=RuntimeError("Couldn't get focused app"))

    with pytest.raises(InteractionError) as raised:
        Phone(TaktikDevice(raw, "fixture")).foreground_app()

    assert raised.value.result.status == Status.UNCERTAIN


def test_a_device_without_an_app_read_or_a_focused_activity_is_unsupported():
    raw = Mock(spec=["shell"])
    raw.shell.side_effect = WindowDisplaysPhone(NOTHING_FOCUSED).shell

    with pytest.raises(InteractionError) as raised:
        Phone(TaktikDevice(raw, "fixture")).foreground_app()

    assert raised.value.result.status == Status.UNSUPPORTED


def test_a_library_answer_that_names_no_activity_is_a_failed_read():
    raw = WindowDisplaysPhone(NOTHING_FOCUSED)
    raw.app_current = Mock(return_value={"package": "example.home"})

    with pytest.raises(InteractionError, match="foreground app") as raised:
        Phone(TaktikDevice(raw, "fixture")).foreground_app()

    assert raised.value.result.status == Status.FAILED


@pytest.mark.parametrize(
    "activity",
    ["com.twitter.app.main.MainActivity", "example.other.Activity"],
    ids=["same-package", "another-package"],
)
def test_a_fully_qualified_activity_is_kept_as_android_printed_it(activity):
    assert ForegroundApp("com.twitter.android", activity).activity == activity


def test_a_short_activity_name_is_expanded_against_the_package():
    assert ForegroundApp("com.facebook.katana", ".LoginActivity") == FACEBOOK


def test_the_fake_phones_focus_answer_names_its_package():
    assert focused_app(focused_dump("com.example.app")) == ForegroundApp(
        "com.example.app", "com.example.app.MainActivity"
    )


class FocusedOnly(FocusedShell):
    def foreground(self):
        return "com.example.app"


def test_the_fake_phones_shell_fails_the_test_on_any_other_command():
    device = TaktikDevice(FocusedOnly(), "fixture")
    assert Phone(device).foreground_app().package == "com.example.app"
    with pytest.raises(pytest.fail.Exception, match="Unexpected Android command"):
        device.shell(["input", "keyevent", "BACK"])
