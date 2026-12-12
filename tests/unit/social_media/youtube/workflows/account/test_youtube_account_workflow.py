import time
from types import SimpleNamespace
from typing import ClassVar

import pytest
from uiautomator2.abstract import ShellResponse
from unit.shared.device.permission_prompts import (
    CAPTURED_DENY,
    CAPTURED_OWNER,
    CAPTURED_PROMPT,
    FIRST_ASK_DENY,
    FIXTURES,
    PromptOverAppPhone,
    prompt_variant,
)
from unit.shared.device.window_displays import (
    DISPLAY_0,
    HEADER,
    LAUNCHER,
    WindowDisplaysPhone,
)

from taktik.core.shared.device import app_inspection, permissions, snapshot
from taktik.core.social_media.youtube.workflows.account.account_workflow import (
    YouTubeAccountWorkflow,
)

YOUTUBE_INSTALLED = "package:com.google.android.youtube\n"

YOUTUBE_FOCUSED = (
    HEADER
    + DISPLAY_0
    + """  mCurrentFocus=Window{4c1a2e u0 com.google.android.youtube/com.google.android.apps.youtube.app.watchwhile.MainActivity}
  mFocusedApp=ActivityRecord{125749387 u0 com.google.android.youtube/com.google.android.apps.youtube.app.watchwhile.MainActivity t118}
"""
)
SHADE_OVER_YOUTUBE = (
    HEADER
    + DISPLAY_0
    + """  mCurrentFocus=Window{71a2c0 u0 NotificationShade}
  mFocusedApp=ActivityRecord{125749387 u0 com.google.android.youtube/com.google.android.apps.youtube.app.watchwhile.MainActivity t118}
"""
)
NOTIFICATION_PROMPT_OVER_YOUTUBE = (
    HEADER
    + DISPLAY_0
    + """  mCurrentFocus=Window{8e3b51f u0 com.google.android.permissioncontroller/com.android.permissioncontroller.permission.ui.GrantPermissionsActivity}
  mFocusedApp=ActivityRecord{230887113 u0 com.google.android.permissioncontroller/com.android.permissioncontroller.permission.ui.GrantPermissionsActivity t118}
"""
)
PLAY_UPDATE_SHEET = (FIXTURES / "android16_en_play_update_sheet.xml").read_text(encoding="utf-8")
PLAY_UPDATE_SHEET_X = (619, 708, 720, 809)
PLAY_UPDATE_SHEET_OVER_YOUTUBE = (
    HEADER
    + DISPLAY_0
    + """  mCurrentFocus=Window{5d2f0b1 u0 com.android.vending/.PlayCoreAcquisitionActivity}
  mFocusedApp=ActivityRecord{230887114 u0 com.android.vending/.PlayCoreAcquisitionActivity t118}
"""
)
YOUTUBE_ON_SECONDARY_DISPLAY = (
    HEADER
    + DISPLAY_0
    + """  mFocusedApp=ActivityRecord{169631791 u0 example.home/.HomeActivity t5}
  Display: mDisplayId=2
  mFocusedApp=ActivityRecord{4b7e0a1 u0 com.google.android.youtube/com.google.android.apps.youtube.app.watchwhile.MainActivity t9}
"""
)


@pytest.fixture(autouse=True)
def installed_packages(monkeypatch):
    """What `pm list packages` prints on the phone; a test sets `listing` to change it."""
    packages = SimpleNamespace(listing=YOUTUBE_INSTALLED)
    monkeypatch.setattr(
        app_inspection,
        "run_adb_shell_process",
        lambda _device_id, _args, **_kwargs: SimpleNamespace(stdout=packages.listing),
    )
    return packages


class FakeElement:
    def __init__(self, exists=False):
        self._exists = exists
        self.clicked = False

    def exists(self, timeout=0):
        return self._exists

    def click(self):
        self.clicked = True


class FakeDevice(WindowDisplaysPhone):
    """Records the launches and the workflow's own shell commands."""

    def __init__(self, dump=YOUTUBE_FOCUSED):
        super().__init__(dump)
        self.app_starts = []
        self.shell_calls = []
        self.query_calls = []

    def app_start(self, package_name, activity=None):
        self.app_starts.append((package_name, activity))

    def shell(self, command, timeout=60):
        if isinstance(command, list):
            return super().shell(command, timeout)
        self.shell_calls.append(command)
        return ShellResponse("", 0)

    def dump_hierarchy(self, compressed=False):
        return "<hierarchy />"

    def __call__(self, *args, **kwargs):
        self.query_calls.append((args, kwargs))
        return FakeElement(False)


class NotificationPromptPhone(PromptOverAppPhone, FakeDevice):
    """Opens YouTube behind Android's permission prompt; "Don't allow" closes it."""

    def __init__(self, prompt=CAPTURED_PROMPT, *, stuck=False):
        FakeDevice.__init__(self, NOTIFICATION_PROMPT_OVER_YOUTUBE)
        PromptOverAppPhone.__init__(self, prompt, FakeDevice.dump_hierarchy(self), stuck=stuck)

    def on_prompt_closed(self):
        self.dump = YOUTUBE_FOCUSED


class PlayUpdateSheetPhone(FakeDevice):
    """Opens YouTube behind Google Play's update sheet; a tap on its X closes it."""

    def __init__(self):
        super().__init__(PLAY_UPDATE_SHEET_OVER_YOUTUBE)
        self.sheet_open = True
        self.tapped = []

    def dump_hierarchy(self, compressed=False):
        return PLAY_UPDATE_SHEET if self.sheet_open else super().dump_hierarchy(compressed)

    def click(self, x, y):
        left, top, right, bottom = PLAY_UPDATE_SHEET_X
        on_the_x = left <= x < right and top <= y < bottom
        self.tapped.append("x" if on_the_x else (x, y))
        if on_the_x:
            self.sheet_open = False
            self.dump = YOUTUBE_FOCUSED


@pytest.fixture
def instant_clock(monkeypatch):
    """Answers the shared prompt step's reading pause and screen waits without real waiting."""
    clock = SimpleNamespace(now=0.0, perf_counter=time.perf_counter)
    clock.monotonic = lambda: clock.now
    clock.sleep = lambda seconds: setattr(clock, "now", clock.now + seconds)
    monkeypatch.setattr(permissions, "time", clock)
    monkeypatch.setattr(snapshot, "time", clock)
    return clock


class FakeNotifier:
    def __init__(self):
        self.statuses = []
        self.logs = []

    def status(self, status, message):
        self.statuses.append((status, message))

    def log(self, level, message):
        self.logs.append((level, message))


class FakeGmailWorkflow:
    calls: ClassVar[list] = []

    def __init__(self, device, device_id, notifier=None):
        self.device = device
        self.device_id = device_id
        self.notifier = notifier

    def ensure_account_added(self, email, password):
        self.calls.append((self.device, self.device_id, self.notifier, email, password))
        return {"success": True, "message": "ok"}


class FakeRepository:
    def __init__(self):
        self.upserts = []

    def upsert(self, email, device_id):
        self.upserts.append((email, device_id))
        return True


def test_youtube_account_login_ensures_google_account_and_persists():
    FakeGmailWorkflow.calls = []
    device = FakeDevice()
    notifier = FakeNotifier()
    repository = FakeRepository()
    workflow = YouTubeAccountWorkflow(
        device,
        "device-1",
        notifier=notifier,
        gmail_workflow_factory=FakeGmailWorkflow,
        account_repository=repository,
        sleeper=lambda _seconds: None,
    )

    result = workflow.login(email=" user@example.com ", password=" secret ")

    assert result["success"] is True
    assert result["workflow"] == "login"
    assert FakeGmailWorkflow.calls == [
        (device, "device-1", notifier, "user@example.com", "secret")
    ]
    assert repository.upserts == [("user@example.com", "device-1")]
    assert device.app_starts == [
        ("com.google.android.youtube", ".app.honeycomb.Shell$HomeActivity")
    ]


def test_youtube_account_login_rejects_missing_email_without_device_effects():
    device = FakeDevice()
    repository = FakeRepository()
    workflow = YouTubeAccountWorkflow(
        device,
        "device-1",
        account_repository=repository,
        sleeper=lambda _seconds: None,
    )

    result = workflow.login(email="   ")

    assert result == {
        "success": False,
        "message": "email is required for YouTube login",
        "error_type": "validation",
    }
    assert device.shell_calls == []
    assert device.app_starts == []
    assert repository.upserts == []


def test_youtube_account_login_reports_missing_youtube(installed_packages):
    installed_packages.listing = "package:com.google.android.youtube.tv\n"
    device = FakeDevice()

    result, _sleeps = _login(device)

    assert result["success"] is False
    assert result["error_type"] == "app_not_installed"
    assert device.app_starts == []


def test_youtube_account_logout_opens_android_account_settings():
    device = FakeDevice()
    workflow = YouTubeAccountWorkflow(device, "device-1", sleeper=lambda _seconds: None)

    result = workflow.logout(email="user@example.com")

    assert result == {
        "success": True,
        "workflow": "logout",
        "email": "user@example.com",
        "message": "Manage your account in Android Settings",
    }
    assert "am start -a android.settings.ACCOUNT_SYNC_SETTINGS" in device.shell_calls


def _login(device):
    sleeps = []
    workflow = YouTubeAccountWorkflow(
        device,
        "device-1",
        account_repository=FakeRepository(),
        sleeper=sleeps.append,
    )
    return workflow.login(email="user@example.com"), sleeps


def test_youtube_opens_when_display_0_focuses_it_while_app_current_names_the_launcher():
    device = FakeDevice(YOUTUBE_FOCUSED)
    assert device.app_current() == LAUNCHER

    result, _sleeps = _login(device)

    assert result["success"] is True


def test_youtube_opens_under_the_notification_shade():
    result, _sleeps = _login(FakeDevice(SHADE_OVER_YOUTUBE))

    assert result["success"] is True


def test_youtube_on_another_display_is_not_open_after_six_one_second_reads():
    result, sleeps = _login(FakeDevice(YOUTUBE_ON_SECONDARY_DISPLAY))

    assert result["success"] is False
    assert result["error_type"] == "launch_failed"
    assert result["message"].startswith("YouTube did not open")
    assert sleeps.count(1) == 6


@pytest.mark.parametrize(
    "prompt",
    [
        CAPTURED_PROMPT,
        prompt_variant(deny=FIRST_ASK_DENY),
        prompt_variant(owner="com.google.android.permissioncontroller", deny=FIRST_ASK_DENY),
    ],
    ids=["captured", "first_ask", "google_first_ask"],
)
def test_youtube_opens_after_declining_the_notification_prompt_in_front_of_it(
    prompt, instant_clock
):
    device = NotificationPromptPhone(prompt)

    result, sleeps = _login(device)

    assert result["success"] is True
    assert len(device.tapped) == 1 and ":id/permission_deny" in device.tapped[0]
    assert sleeps.count(1) == 1


def test_youtube_is_not_open_while_the_notification_prompt_stays_in_front(instant_clock):
    device = NotificationPromptPhone(stuck=True)

    result, sleeps = _login(device)

    assert result["error_type"] == "launch_failed"
    assert result["message"].startswith("YouTube did not open")
    assert device.tapped == [f"{CAPTURED_OWNER}:id/{CAPTURED_DENY}"] * 6
    assert sleeps.count(1) == 6


def test_youtube_opens_after_closing_google_plays_update_sheet_in_front_of_it(instant_clock):
    device = PlayUpdateSheetPhone()

    result, sleeps = _login(device)

    assert result["success"] is True
    assert device.tapped == ["x"]
    assert sleeps.count(1) == 1
