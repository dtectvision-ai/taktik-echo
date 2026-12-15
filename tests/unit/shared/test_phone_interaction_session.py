import base64
import shlex
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from loguru import logger
from lxml import etree
from unit.paths import CORE
from unit.shared.phone_interaction.focused_activity import focused_dump
from unit.social_media.instagram.home_feed_capture import (
    HOME_FEED_WINDOW,
    home_feed_xml,
)

from taktik.core.compat.selectors import platforms
from taktik.core.shared.device.app_inspection import WINDOW_DISPLAYS_COMMAND
from taktik.core.shared.device.manager import DeviceManager
from taktik.core.shared.input import taktik_keyboard as keyboard
from taktik.core.shared.input.taktik_keyboard import (
    TAKTIK_KEYBOARD_IME,
    UIAUTOMATOR_IME,
)
from taktik.core.shared.phone_interaction import (
    InteractionCancelled,
    InteractionError,
    Phone,
    SessionExpired,
    Status,
    TextField,
)
from taktik.core.shared.phone_interaction._device import TaktikDevice

DEVICES = {}
ACTIVE_CLOCK = []


@pytest.fixture(autouse=True)
def keyboard_transport(monkeypatch):
    """Run the real Taktik helpers against the same device used by Phone."""
    DEVICES.clear()
    ACTIVE_CLOCK.clear()
    keyboard._original_ime.clear()

    def shell(serial, command):
        raw, clock = DEVICES[serial]
        ACTIVE_CLOCK[:] = [clock]
        if isinstance(command, str) and command.startswith("ime=$("):
            if raw.ime != TAKTIK_KEYBOARD_IME:
                return "NOT_ON_TAKTIK_KEYBOARD " + raw.ime
            command = (
                "am broadcast "
                + command.split("then am broadcast ", 1)[1].split("; else", 1)[0]
            )
        args = shlex.split(command) if isinstance(command, str) else command
        return raw.shell(args).output

    monkeypatch.setattr(keyboard, "run_adb_shell", shell)
    monkeypatch.setattr(
        "taktik.core.shared.device.facade.time", SimpleNamespace(sleep=lambda _: None)
    )
    monkeypatch.setattr(
        keyboard,
        "time",
        SimpleNamespace(
            time=lambda: ACTIVE_CLOCK[0](), sleep=lambda s: ACTIVE_CLOCK[0].sleep(s)
        ),
    )
    yield
    keyboard._original_ime.clear()


HOME_ACTIVITY = (
    "priority=0 preferredOrder=0 match=0x108000 specificIndex=-1 isDefault=true\n"
    "example.home/.HomeActivity"
)


class Clock:
    def __init__(self):
        self.now = 0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class Device:
    def __init__(self):
        self.window_size = Mock(return_value=(1080, 2340))
        self.long_click = Mock(side_effect=lambda *_: self.info.update(focused=True))
        self.click = Mock()
        self.double_click = Mock()
        self.swipe = Mock()
        self.swipe_points = Mock()
        self.press = Mock(side_effect=self._press)
        self.app_start = Mock()
        self.app_stop = Mock()
        self.foreground = Mock(return_value="example.app")
        self.ime = "user/.Keyboard"
        self.available = [self.ime, TAKTIK_KEYBOARD_IME]
        self.enabled = [self.ime]
        self.lost_text = False
        self.clear_works = True
        # None: dumpsys says nothing about binding, as before the bind-wait tests.
        self.binds_when_focused = None
        self.edits = []
        self.field_reads = 0
        self.info = {
            "className": "android.widget.EditText",
            "text": "old search",
            "focused": False,
            "bounds": {"left": 100, "top": 100, "right": 800, "bottom": 200},
        }
        self.shell = Mock(side_effect=self._shell)

    def __call__(self, **query):
        self.field_reads += 1
        return SimpleNamespace(count=1, info=self.info.copy(), set_text=self._set_text)

    def _set_text(self, text):
        self.edits.append(text)
        if self.lost_text or (not text and not self.clear_works):
            return False
        self.info["text"] = text

    def _press(self, key):
        if key == "home":
            self.foreground.return_value = "example.home"

    def _shell(self, args, **kwargs):
        answer = ""
        if args == WINDOW_DISPLAYS_COMMAND:
            answer = focused_dump(self.foreground())
        elif args[:3] == ["cmd", "package", "resolve-activity"]:
            answer = HOME_ACTIVITY
        elif args[:3] == ["settings", "get", "secure"]:
            answer = self.ime
        elif args[:2] == ["ime", "list"]:
            answer = "\n".join(self.available if "-a" in args else self.enabled)
        elif args[:2] == ["ime", "set"]:
            self.ime = args[2]
            answer = f"Input method {self.ime} selected for user #0"
        elif args[:2] == ["ime", "enable"]:
            if args[2] not in self.enabled:
                self.enabled.append(args[2])
        elif args[:2] == ["ime", "disable"]:
            self.enabled.remove(args[2])
        elif args[:2] == ["am", "broadcast"]:
            action = args[args.index("-a") + 1]
            if "CLEAR_TEXT" in action:
                if self.clear_works:
                    self.info["text"] = ""
            elif not self.lost_text:
                encoded = args[args.index("--es") + 2]
                self.info["text"] += base64.b64decode(encoded).decode()
            answer = "Broadcast completed: result=-1"
        elif args[:2] == ["input", "keyevent"]:
            self.info["text"] = self.info["text"][:-1]
        elif args[:2] == ["dumpsys", "input_method"]:
            answer = self._input_method_dump()
        return SimpleNamespace(output=answer, exit_code=0)

    def _input_method_dump(self):
        """Android 16 layout: Android binds a keyboard only to a focused field."""
        if self.binds_when_focused is None:
            return ""
        bound = self.binds_when_focused and self.info["focused"]
        flag = str(bound).lower()
        return (
            f"  mCurImeId={self.ime}\n  mHasMainConnection={flag}\n"
            f"  mBoundToMethod={flag}\n"
        )

    def commands(self):
        return [" ".join(call.args[0][:2]) for call in self.shell.call_args_list]

    def commands_beyond_the_foreground_read(self):
        return [
            " ".join(call.args[0][:2])
            for call in self.shell.call_args_list
            if call.args[0] != WINDOW_DISPLAYS_COMMAND
        ]


def session(seed=17):
    raw, clock = Device(), Clock()
    serial = f"test-device-{len(DEVICES)}"
    DEVICES[serial] = raw, clock
    phone = Phone(TaktikDevice(raw, serial), seed=seed, clock=clock, sleep=clock.sleep)
    return phone, raw, clock


def scoped_session():
    phone, raw, clock = session()
    root = etree.fromstring(b"""<hierarchy>
      <node package="example.app" enabled="true" bounds="[0,0][1080,2340]">
        <node package="example.app" enabled="true" resource-id="SearchQuery" bounds="[0,0][1080,2340]">
          <node package="example.app" enabled="true" focusable="true" class="android.widget.EditText" resource-id="" bounds="[100,100][800,200]"/>
        </node>
      </node>
    </hierarchy>""")
    field = root.xpath('.//*[@class="android.widget.EditText"]')[0]

    def hierarchy():
        field.set("text", raw.info["text"])
        field.set("focused", str(raw.info["focused"]).lower())
        return etree.tostring(root, encoding="unicode")

    raw.dump_hierarchy = Mock(side_effect=hierarchy)
    return phone, raw, clock, root, field, TextField("example.app", "SearchQuery")


@pytest.mark.parametrize("text", ["astronomy", "חתולים cats 🐈", "  two  spaces "])
def test_scoped_field_types_exactly_without_resource_id_and_restores_keyboard(text):
    phone, raw, _, _, field, locator = scoped_session()
    etree.SubElement(
        field, "node", attrib={"clickable": "true", "bounds": "[700,100][800,200]"}
    )
    phone.enter_text(locator, text, submit="enter").require()
    assert raw.info["text"] == text
    assert raw.field_reads == 0
    x, y, _ = raw.long_click.call_args.args
    assert 100 < x < 700 and 100 < y < 200
    raw.press.assert_called_once_with("enter")
    phone.close(home=False).require()
    assert raw.ime == "user/.Keyboard"


@pytest.mark.parametrize(
    "problem",
    [
        "duplicate",
        "wrong_scope",
        "missing_scope",
        "wrong_package",
        "foreign_child",
        "disabled",
        "hidden",
        "not_focusable",
        "password",
        "clipped",
        "overlay",
        "app_overlay",
    ],
)
def test_scoped_field_rejects_ambiguity_and_unsafe_targets_before_mutation(problem):
    from copy import deepcopy

    phone, raw, _, root, field, locator = scoped_session()
    if problem == "duplicate":
        field.getparent().append(deepcopy(field))
    elif problem == "wrong_scope":
        field.getparent().getparent().append(field)
    elif problem == "missing_scope":
        field.getparent().set("resource-id", "DifferentScreen")
    elif problem == "wrong_package":
        raw.foreground.return_value = "other.app"
    elif problem == "foreign_child":
        field.set("package", "other.app")
    elif problem == "disabled":
        field.set("enabled", "false")
    elif problem == "hidden":
        field.getparent().set("visible-to-user", "false")
    elif problem == "not_focusable":
        field.set("focusable", "false")
    elif problem == "password":
        field.set("password", "true")
    elif problem == "clipped":
        field.set("bounds", "[-1,100][800,200]")
    elif problem == "overlay":
        etree.SubElement(root, "node", package="other.app", bounds="[0,0][1080,500]")
    elif problem == "app_overlay":
        etree.SubElement(
            field.getparent(), "node", clickable="true", bounds="[100,100][800,200]"
        )
    result = phone.enter_text(locator, "astronomy", submit="enter")
    assert result.status == Status.FAILED
    raw.long_click.assert_not_called()
    raw.press.assert_not_called()
    assert raw.commands_beyond_the_foreground_read() == []


@pytest.mark.parametrize(
    "problem", ["focus", "duplicate", "scope", "foreground", "lost_text"]
)
def test_scoped_field_change_during_typing_prevents_submission_and_restores(problem):
    from copy import deepcopy

    phone, raw, clock, _, field, locator = scoped_session()
    original = clock.sleep
    changed = False

    def sleep(seconds):
        nonlocal changed
        original(seconds)
        if not changed and raw.info["text"] == "12345678":
            changed = True
            if problem == "focus":
                raw.info["focused"] = False
            elif problem == "duplicate":
                field.getparent().append(deepcopy(field))
            elif problem == "scope":
                field.getparent().set("resource-id", "DifferentScreen")
            elif problem == "foreground":
                raw.foreground.return_value = "other.app"
            elif problem == "lost_text":
                raw.lost_text = True

    clock.sleep = sleep
    result = phone.enter_text(locator, "1234567890123456", submit="enter")
    assert changed and result.status == Status.FAILED
    assert raw.info["text"] == "12345678"
    raw.press.assert_not_called()
    phone.close(home=False).require()
    assert raw.ime == "user/.Keyboard"


@pytest.mark.parametrize("timing", ["before_focus", "during_typing"])
@pytest.mark.parametrize("parent_bounds", ["[154,158][200,290]", "[0,0][0,0]"])
def test_captured_field_ancestor_clipping_prevents_input_and_submission(
    timing, parent_bounds
):
    phone, raw, clock = session()
    root = etree.fromstring(
        (
            CORE / "tests/unit/social_media/x/fixtures/search/search-standalone.xml"
        ).read_bytes()
    )
    field = root.xpath('.//*[@class="android.widget.EditText"]')[0]
    package = field.get("package")
    raw.foreground.return_value = package

    def hierarchy():
        field.set("text", raw.info["text"])
        field.set("focused", str(raw.info["focused"]).lower())
        return etree.tostring(root, encoding="unicode")

    raw.dump_hierarchy = Mock(side_effect=hierarchy)
    original_sleep = clock.sleep

    def sleep(seconds):
        original_sleep(seconds)
        if raw.info["text"] == "12345678":
            field.getparent().set("bounds", parent_bounds)

    if timing == "before_focus":
        field.getparent().set("bounds", parent_bounds)
    else:
        clock.sleep = sleep
    result = phone.enter_text(
        TextField(package, "SearchQuery"), "1234567890123456", submit="enter"
    )
    assert result.status == Status.FAILED
    raw.press.assert_not_called()
    if timing == "before_focus":
        raw.long_click.assert_not_called()
        assert raw.commands_beyond_the_foreground_read() == []
    else:
        assert raw.info["text"] == "12345678"
    phone.close(home=False).require()
    assert raw.ime == "user/.Keyboard"


@pytest.mark.parametrize("interrupt", ["cancel", "deadline"])
def test_scoped_typing_interruptions_do_not_submit_and_allow_cleanup(interrupt):
    phone, raw, _, _, _, locator = scoped_session()
    if interrupt == "cancel":
        phone.configure(cancelled=lambda: raw.info["text"] == "12345678")
    else:
        phone.configure(deadline=0.1)
    with pytest.raises(InteractionCancelled):
        phone.enter_text(locator, "1234567890123456", submit="enter")
    raw.press.assert_not_called()
    phone.close(home=False).require()
    assert raw.ime == "user/.Keyboard"


def test_scoped_field_transport_uncertainty_is_not_retried():
    phone, raw, _, _, _, locator = scoped_session()
    raw.long_click.side_effect = OSError("reply lost after tap")
    result = phone.enter_text(locator, "astronomy", submit="enter")
    assert result.status == Status.UNCERTAIN
    raw.long_click.assert_called_once()
    raw.press.assert_not_called()
    phone.close(home=False).require()
    assert raw.ime == "user/.Keyboard"


def test_foreground_change_during_scoped_field_read_prevents_keyboard_preparation():
    phone, raw, _, _, _, locator = scoped_session()
    raw.foreground.side_effect = ["example.app", "other.app"]
    result = phone.enter_text(locator, "astronomy", submit="enter")
    assert result.status == Status.FAILED
    raw.long_click.assert_not_called()
    raw.press.assert_not_called()
    assert raw.commands_beyond_the_foreground_read() == []


def test_focus_loss_after_final_character_prevents_submission():
    phone, raw, clock = session()
    original = clock.sleep

    def sleep(seconds):
        original(seconds)
        if raw.info["text"] == "123":
            raw.info["focused"] = False

    clock.sleep = sleep
    assert phone.enter_text("search", "123", submit="enter").status == Status.FAILED
    raw.press.assert_not_called()


def test_cancelled_before_action_is_diagnosed_and_cleanup_remains_available():
    phone, raw, _ = session()
    events = []
    phone.configure(cancelled=lambda: True, diagnostic=events.append)
    with pytest.raises(InteractionCancelled):
        phone.tap((100, 100, 200, 200))
    assert events[-1]["status"] == "cancelled"
    raw.long_click.assert_not_called()
    phone.close().require()
    raw.press.assert_called_once_with("home")


def test_taps_are_bounded_varied_and_exclude_overlapping_controls():
    phone, raw, _ = session()
    points = [
        phone.tap((100, 100, 300, 300), exclude=[(100, 230, 300, 300)]).require()
        for _ in range(80)
    ]
    assert len(set(points)) > 50
    assert all(100 < x < 300 and 100 < y < 230 for x, y in points)
    assert all(0.03 <= call.args[2] <= 0.12 for call in raw.long_click.call_args_list)
    assert (
        phone.tap((100, 100, 300, 300), exclude=[(0, 0, 500, 500)]).status
        == Status.FAILED
    )
    assert raw.long_click.call_count == 80
    raw.click.assert_not_called()


def test_long_press_double_tap_and_immediate_have_distinct_execution():
    phone, raw, _ = session()
    target = (100, 100, 300, 300)
    phone.tap(target, kind="long_press").require()
    assert raw.long_click.call_args.args[2] == 1.0
    phone.tap(target, kind="double_tap").require()
    raw.double_click.assert_called_once()
    assert not raw.double_click.call_args.kwargs
    phone.tap(target, kind="immediate").require()
    raw.click.assert_called_once()


def test_failed_tap_never_retries_as_a_center_click():
    phone, raw, _ = session()
    raw.long_click.side_effect = OSError("disconnected after down")
    result = phone.tap((100, 100, 300, 300))
    assert result.status == Status.UNCERTAIN
    with pytest.raises(InteractionError):
        result.require()
    raw.long_click.assert_called_once()
    raw.click.assert_not_called()


def test_missing_contact_capability_is_explicit_and_never_falls_back():
    phone, raw, _ = session()
    raw.long_click = None
    assert phone.tap((100, 100, 300, 300)).status == Status.UNSUPPORTED
    raw.click.assert_not_called()


@pytest.mark.parametrize("height", [800, 1506, 2500])
def test_pager_flick_reaches_threshold_inside_image_and_clear_of_controls(height):
    phone, raw, _ = session()
    raw.window_size.return_value = (1440, 3216)
    region = (50, 160, 1100, 160 + height)
    for _ in range(30):
        phone.gesture("page", "up", region).require()
        sx, sy, ex, ey = raw.swipe.call_args.args
        assert 50 < sx < 1100 and 50 < ex < 1100
        assert 160 <= ey < sy < 160 + height
        assert 0.57 * height - 2 <= sy - ey <= 0.60 * height + 2
        assert 0.045 <= raw.swipe.call_args.kwargs["duration"] <= 0.11
    raw.swipe_points.assert_not_called()


def test_horizontal_paging_is_distinct_and_uses_the_usable_image_band():
    phone, raw, _ = session()
    for _ in range(30):
        phone.gesture("horizontal", "left", (0, 136, 900, 1500)).require()
        sx, sy, ex, ey = raw.swipe.call_args.args
        assert sx - ex > 900 * 0.55
        assert 136 < sy < 1500 and 136 < ey < 1500
        assert abs(sy - ey) < 50
        assert raw.swipe.call_args.kwargs["duration"] >= 0.16


def test_precise_drag_preserves_requested_displacement_and_does_not_fling():
    phone, raw, _ = session()
    for _ in range(10):
        phone.drag(
            (400, 1400, 500, 1440), (400, 1100, 500, 1140), region=(0, 500, 1000, 1800)
        ).require()
        path = raw.swipe_points.call_args.args[0]
        assert path[0][1] - path[-1][1] == 300
        assert path[0][0] == path[-1][0]
        assert len(path) >= 3
    raw.swipe.assert_not_called()


@pytest.mark.parametrize("step_cost", [0.0045, 0.012, 0.060])
@pytest.mark.parametrize("direction", ["up", "down"])
def test_short_controlled_scroll_stops_before_releasing(
    monkeypatch, step_cost, direction
):
    from taktik.core.shared.behavior import gesture_primitives as gestures

    phone, raw, _ = session()
    path = [[137, 1485], [100, 856]]
    if direction == "down":
        path.reverse()
    monkeypatch.setattr(
        gestures,
        "sample_swipe",
        lambda *a, **kw: ([[x, y - 567] for x, y in path], 0.2018204323),
    )
    phone._backend._transport()._taktik_device_step_s = step_cost

    phone.gesture("scroll", direction, (0, 567, 176, 2230), distance=629).require()

    raw.swipe_points.assert_called_once()
    points, per_segment = raw.swipe_points.call_args.args
    assert points[0] == path[0] and points[-1] == path[-1]
    assert all(0 <= x < 176 and 567 <= y < 2230 for x, y in points)
    stationary = 0
    for point in reversed(points[:-1]):
        if point != points[-1]:
            break
        stationary += 1
    # UiAutomator injects steps - 1 moves and sleeps 5 ms per move.
    minimum_hold = stationary * (int(per_segment / 0.005) - 1) * 0.005
    assert minimum_hold >= 0.15, (stationary, minimum_hold)
    raw.swipe.assert_not_called()


def test_uncertain_controlled_scroll_is_never_replayed():
    phone, raw, _ = session()
    raw.swipe_points.side_effect = OSError("injected, reply lost")

    result = phone.gesture("scroll", "up", (0, 567, 176, 2230), distance=629)

    assert result.status == Status.UNCERTAIN
    raw.swipe_points.assert_called_once()
    raw.swipe.assert_not_called()


def test_uncertain_path_injection_is_not_repeated_with_a_fallback():
    phone, raw, _ = session()
    raw.swipe_points.side_effect = OSError("reply lost")
    result = phone.drag(
        (400, 1400, 500, 1440), (400, 1100, 500, 1140), region=(0, 500, 1000, 1800)
    )
    assert result.status == Status.UNCERTAIN
    raw.swipe_points.assert_called_once()
    raw.swipe.assert_not_called()


def test_seeds_replay_without_sharing_behavior_between_devices():
    first, _, _ = session()
    second, _, _ = session()
    assert (
        first.tap((100, 100, 300, 300)).require()
        == second.tap((100, 100, 300, 300)).require()
    )
    first.gesture("page", "up", (0, 100, 800, 1800)).require()
    assert len(first._behavior.gesture_history) == 2
    assert len(second._behavior.gesture_history) == 1
    first.enter_text("search", "hi").require()
    assert len(first._behavior.gesture_history) == 3  # The field focus tap.
    assert len(second._behavior.gesture_history) == 1


@pytest.mark.parametrize(
    "text", ["חתולים cats", "  two  spaces ", "cat 🐈 👩🏽‍🔧", "a\nb"]
)
def test_keyboard_clears_types_exact_unicode_and_restores(text):
    phone, raw, _ = session()
    phone.enter_text("search", text, submit="enter").require()
    assert raw.info["text"] == text
    raw.press.assert_called_once_with("enter")
    phone.close().require()
    assert raw.ime == "user/.Keyboard"
    assert raw.ime in raw.enabled


@pytest.mark.parametrize("problem", ["lost_text", "clear_works"])
def test_partial_or_uncleared_input_is_never_submitted(problem):
    phone, raw, _ = session()
    setattr(raw, problem, problem == "lost_text")
    result = phone.enter_text("search", "cats", submit="enter")
    assert result.status == Status.FAILED
    raw.press.assert_not_called()
    phone.close(home=False).require()
    assert raw.ime == "user/.Keyboard"


def test_cancellation_during_typing_drains_chunk_before_cleanup():
    phone, raw, clock = session()
    phone.configure(cancelled=lambda: len(raw.info["text"]) == 8)
    with pytest.raises(InteractionCancelled):
        phone.enter_text("search", "1234567890123456", submit="enter")
    assert raw.info["text"] == "12345678"
    assert clock.now >= 0.4 + keyboard.typing_seconds("12345678") + 0.15
    raw.press.assert_not_called()
    phone.close().require()
    assert raw.ime == "user/.Keyboard"
    raw.press.assert_called_once_with("home")


def test_deadline_interrupts_readiness_and_prevents_next_touch():
    phone, raw, clock = session()
    phone.configure(deadline=0.25)
    with pytest.raises(SessionExpired):
        phone.wait(10, purpose="readiness")
    assert clock() == pytest.approx(0.25)
    with pytest.raises(SessionExpired):
        phone.tap((100, 100, 300, 300))
    raw.long_click.assert_not_called()
    phone.close().require()


def test_diagnostics_report_failures_without_recording_search_text():
    phone, _, _ = session()
    diagnostic = Mock()
    phone.configure(diagnostic=diagnostic)
    phone.enter_text("search", "private text", submit="enter").require()
    assert "private text" not in repr(diagnostic.call_args_list)
    assert any(
        c.args[0]["action"] == "text_verified" for c in diagnostic.call_args_list
    )


def test_excluded_region_cannot_shorten_a_pager_below_its_advancement_threshold():
    phone, raw, _ = session()
    result = phone.gesture(
        "page", "up", (0, 100, 900, 1900), exclude=[(0, 1000, 900, 1900)]
    )
    assert result.status == Status.FAILED
    raw.swipe.assert_not_called()


def test_home_framing_integration_uses_the_session_and_propagates_uncertain_gesture():
    from taktik.core.social_media.instagram.services.browsing.framing import HomeScroll

    phone, raw, _ = session()
    raw.window_size.return_value = HOME_FEED_WINDOW
    # The framed post's button row is below the screen, so showing it takes a gesture.
    raw.dump_hierarchy = Mock(return_value=home_feed_xml())
    scroll = HomeScroll(phone)
    identity = scroll.framed_post_identity()
    assert identity
    raw.swipe_points.side_effect = OSError("injected, reply lost")
    with pytest.raises(InteractionError) as error:
        scroll.show_framed_post_row_of(identity, "like")
    assert error.value.result.status == Status.UNCERTAIN
    raw.swipe_points.assert_called_once()
    raw.swipe.assert_not_called()
    assert scroll._engine.behavior_state is phone._behavior


def test_home_recovery_resolves_bounds_then_uses_shared_tap():
    from taktik.core.social_media.instagram.services.browsing.framing import HomeScroll

    phone, raw, _ = session()
    raw.dump_hierarchy = Mock(
        return_value='<hierarchy><node text="Back" bounds="[20,100][120,200]"/></hierarchy>'
    )
    scroll = HomeScroll(phone)
    assert scroll._engine._tap_xpath('//*[@text="Back"]')
    x, y, duration = raw.long_click.call_args.args
    assert 20 < x < 120 and 100 < y < 200
    assert duration < 0.12
    raw.click.assert_not_called()


def test_home_read_failure_cannot_fall_through_to_a_recovery_swipe():
    from taktik.core.social_media.instagram.services.browsing.framing import HomeScroll

    phone, raw, _ = session()
    raw.dump_hierarchy = Mock(side_effect=OSError("read disconnected"))
    with pytest.raises(InteractionError) as error:
        HomeScroll(phone).scroll_feed_to_next_post()
    assert error.value.result.status == Status.UNCERTAIN
    raw.swipe.assert_not_called()
    raw.swipe_points.assert_not_called()


def test_home_requested_viewing_uses_session_clock_and_viewing_wait():
    from taktik.core.social_media.instagram.services.browsing.framing import HomeScroll

    phone, raw, clock = session()
    raw.dump_hierarchy = Mock(return_value="<hierarchy />")
    phone.wait = Mock(wraps=phone.wait)
    elapsed = HomeScroll(phone).human_reading_pause(
        dwell_s=2, read_captions=False, browse_carousels=False
    )
    assert elapsed == 2
    assert clock.now == pytest.approx(2)
    phone.wait.assert_called_once_with(2, purpose="viewing")


@pytest.mark.parametrize("available", [[], [UIAUTOMATOR_IME]])
def test_missing_taktik_keyboard_fails_before_touching_the_app(available):
    phone, raw, _ = session()
    raw.available = [raw.ime, *available]
    result = phone.enter_text("search", "cats", submit="enter")
    assert result.status == Status.FAILED
    assert "Taktik Keyboard is required" in result.detail
    raw.long_click.assert_not_called()
    raw.press.assert_not_called()
    assert raw.edits == []
    assert raw.ime == "user/.Keyboard"


def test_chunks_use_real_taktik_pacing_without_per_character_field_reads():
    phone, raw, clock = session()
    phone.enter_text("search", "123456789012345678901234", submit="enter").require()
    broadcasts = [
        call.args[0]
        for call in raw.shell.call_args_list
        if call.args[0][:2] == ["am", "broadcast"] and "ADB_INPUT_B64" in call.args[0]
    ]
    assert len(broadcasts) == 3
    assert all(args[args.index("delay_mean") + 1] == "80" for args in broadcasts)
    assert all(args[args.index("delay_deviation") + 1] == "30" for args in broadcasts)
    assert raw.field_reads <= 7
    assert raw.edits == []
    assert clock.now >= 3 * (keyboard.typing_seconds("12345678") + 0.15)


def test_taktik_typos_are_enabled_and_corrected_before_submission():
    phone, raw, _ = session(seed=1)
    query = "abcdefghijklmnopqrstuvwxyz" * 2
    phone.enter_text("search", query, submit="enter").require()
    assert any(
        call.args[0][:2] == ["input", "keyevent"] for call in raw.shell.call_args_list
    )
    assert raw.info["text"] == query
    raw.press.assert_called_once_with("enter")


def test_os_interrupt_drains_pending_input_before_restoring_keyboard():
    phone, raw, clock = session()
    original = clock.sleep

    def interrupt_wait(seconds):
        if raw.info["text"] == "12345678":
            raise KeyboardInterrupt
        original(seconds)

    clock.sleep = interrupt_wait
    with pytest.raises(KeyboardInterrupt):
        phone.enter_text("search", "1234567890123456", submit="enter")
    assert clock.now >= 0.4 + keyboard.typing_seconds("12345678") + 0.3
    assert raw.info["text"] == "12345678"
    raw.press.assert_not_called()
    phone.close().require()
    assert raw.ime == "user/.Keyboard"


def test_final_verification_rejects_whitespace_normalization():
    phone, raw, _ = session()
    original = raw._shell

    def normalize(args, **kwargs):
        result = original(args, **kwargs)
        if "ADB_INPUT_B64" in args:
            raw.info["text"] = " ".join(raw.info["text"].split())
        return result

    raw.shell.side_effect = normalize
    assert phone.enter_text("search", "a  b", submit="enter").status == Status.FAILED
    raw.press.assert_not_called()


def test_keyboard_preflight_prevents_connecting_an_unprepared_phone(monkeypatch):
    phone, raw, _ = session()
    raw.available = [raw.ime]
    manager = Mock()
    monkeypatch.setattr("taktik.core.shared.device.manager.DeviceManager", manager)
    with pytest.raises(InteractionError, match="Taktik Keyboard is required"):
        Phone.connect(phone._backend.serial)
    manager.assert_not_called()


@pytest.fixture
def connectable(monkeypatch):
    """A phone ready to connect, its device manager recorded, and no platform registered."""
    phone, raw, _ = session()
    manager = Mock()
    manager.return_value.device = raw
    monkeypatch.setattr("taktik.core.shared.device.manager.DeviceManager", manager)
    monkeypatch.setattr(platforms, "_LOADERS", {})
    monkeypatch.setattr(platforms, "_LOADED", {})
    return phone._backend.serial, manager


def test_connecting_a_phone_registers_no_platform_and_patches_none_by_default(
    connectable,
):
    serial, manager = connectable

    connected = Phone.connect(serial)

    assert platforms._LOADERS == {}
    manager.return_value.connect.assert_called_once_with(selector_platforms=())
    assert connected.selector_platforms == ()


def test_a_phone_patches_exactly_the_registered_platforms_it_names(connectable):
    serial, manager = connectable
    platforms.register_platform(
        "sample", lambda: platforms.PlatformSelectors(domains={"feed": object()})
    )

    connected = Phone.connect(serial, selector_platforms=["sample"])

    manager.return_value.connect.assert_called_once_with(selector_platforms=("sample",))
    assert connected.selector_platforms == ("sample",)


def test_a_named_platform_nobody_registered_fails_the_connection_with_its_name(
    monkeypatch, warnings
):
    phone, raw, _ = session()
    monkeypatch.setattr(platforms, "_LOADERS", {})
    monkeypatch.setattr(DeviceManager, "_connect_u2", lambda manager: raw)

    with pytest.raises(
        InteractionError, match="No selector catalogue registered for 'sample'"
    ) as refused:
        Phone.connect(phone._backend.serial, selector_platforms=("sample",))

    assert isinstance(refused.value.__cause__, platforms.PlatformNotRegistered)
    assert any(
        "No selector catalogue registered for 'sample'" in line for line in warnings
    )


def home_screen_session(foreground):
    phone, raw, _ = session()
    # uiautomator answers False to a Home press that causes no window update.
    raw.press = Mock(return_value=False)
    raw.foreground.return_value = foreground
    return phone, raw


def test_a_launch_of_a_package_starts_it_through_its_launcher_entry():
    phone, raw, _ = session()
    phone.command("launch", "example.app").require()
    raw.app_start.assert_called_once_with("example.app")


@pytest.mark.parametrize(
    "target", [("example.app", "launcher.default"), ["example.app", "launcher.default"]]
)
def test_a_launch_with_an_activity_starts_that_activity(target):
    phone, raw, _ = session()
    phone.command("launch", target).require()
    raw.app_start.assert_called_once_with("example.app", "launcher.default")


def test_a_launch_of_anything_but_a_package_or_a_pair_starts_nothing():
    phone, raw, _ = session()
    result = phone.command("launch", ("example.app", "launcher.default", "extra"))
    assert result.status != Status.SUCCESS
    raw.app_start.assert_not_called()


def test_a_stop_stops_the_package():
    phone, raw, _ = session()
    phone.command("stop", "example.app").require()
    raw.app_stop.assert_called_once_with("example.app")


def test_close_on_the_home_screen_verifies_the_launcher_in_front():
    phone, raw = home_screen_session(foreground="example.home")
    result = phone.close()
    assert result.status == Status.SUCCESS, result.detail
    raw.press.assert_called_once_with("home")


def test_rejected_home_away_from_the_launcher_stays_uncertain():
    phone, _ = home_screen_session(foreground="example.app")
    result = phone.close()
    assert result.status == Status.UNCERTAIN
    assert "rejected" in result.detail


def test_close_fails_when_home_never_brings_the_launcher_in_front():
    phone, raw, _ = session()
    # uiautomator accepts the press, but the app stays in front.
    raw.press = Mock(return_value=True)
    result = phone.close()
    assert result.status == Status.FAILED
    assert raw.foreground() == "example.app"


@pytest.mark.parametrize("in_front", ["example.home", "example.app"])
def test_close_leaves_the_launcher_in_front_after_a_cancelled_launch_lands(in_front):
    """A launch cut off on the host by cancellation still reaches the phone, here during
    close: while a Home press is rejected over the launcher a stop left in front, or just
    after a press that brought the launcher over the app."""
    phone, raw, clock = session()
    front, landing = [in_front], []

    def foreground():
        if landing and clock.now >= landing[0]:
            landing.clear()
            front[0] = "example.app"
        return front[0]

    def press(key):
        # uiautomator waits for a window change and rejects the press when none comes.
        if foreground() == "example.home":
            clock.sleep(1.4)
            return False
        front[0] = "example.home"

    def launch(package):
        landing.append(clock.now + 0.5)
        raise KeyboardInterrupt

    raw.foreground.side_effect = foreground
    raw.press.side_effect = press
    raw.app_start.side_effect = launch
    with pytest.raises(KeyboardInterrupt):
        phone.command("launch", "example.app")
    result = phone.close()
    assert result.status == Status.SUCCESS, result.detail
    assert not landing
    clock.sleep(1)
    assert foreground() == "example.home"


def test_keyboard_is_selected_before_a_platform_focuses_a_field_and_restored_on_close():
    phone, raw, _ = session()
    assert phone.select_keyboard().status == Status.SUCCESS
    assert raw.ime == TAKTIK_KEYBOARD_IME
    raw.long_click.assert_not_called()
    phone.tap((100, 100, 800, 200)).require()
    assert raw.ime == TAKTIK_KEYBOARD_IME
    assert phone.close().status == Status.SUCCESS
    assert raw.ime == "user/.Keyboard"


def test_text_entry_after_keyboard_selection_still_restores_the_user_keyboard():
    phone, raw, _ = session()
    phone.select_keyboard().require()
    assert phone.enter_text("search", "cats").status == Status.SUCCESS
    assert raw.info["text"] == "cats"
    phone.close().require()
    assert raw.ime == "user/.Keyboard"


@pytest.fixture
def warnings():
    messages = []
    sink = logger.add(messages.append, level="WARNING", format="{message}")
    yield messages
    logger.remove(sink)


def test_keyboard_selection_with_no_focused_field_neither_waits_nor_warns(warnings):
    phone, raw, clock = session()
    raw.binds_when_focused = True
    phone.select_keyboard().require()
    assert raw.ime == TAKTIK_KEYBOARD_IME
    assert "dumpsys input_method" not in raw.commands()
    assert clock.now == 0
    assert warnings == []


def test_text_entry_after_selection_waits_for_binding_before_the_first_text(warnings):
    phone, raw, _ = session()
    raw.binds_when_focused = True
    phone.select_keyboard().require()
    phone.enter_text("search", "cats").require()
    commands = raw.commands()
    first_text = commands.index("am broadcast")
    assert "dumpsys input_method" in commands[:first_text]
    assert raw.info["text"] == "cats"
    assert warnings == []


def test_a_keyboard_that_never_binds_to_the_focused_field_warns_once(warnings):
    phone, raw, _ = session()
    raw.binds_when_focused = False
    phone.select_keyboard().require()
    assert warnings == []
    phone.enter_text("search", "cats").require()
    assert [m for m in warnings if "not bound" in m] and len(warnings) == 1
    assert raw.info["text"] == "cats"


@pytest.mark.parametrize("available", [[], [UIAUTOMATOR_IME]])
def test_keyboard_selection_without_taktik_keyboard_keeps_the_user_keyboard(available):
    phone, raw, _ = session()
    raw.available = [raw.ime, *available]
    result = phone.select_keyboard()
    assert result.status == Status.FAILED
    assert "Taktik Keyboard is required" in result.detail
    assert raw.ime == "user/.Keyboard"
    assert phone.close().status == Status.SUCCESS
    assert raw.ime == "user/.Keyboard"


def test_a_back_that_only_hides_the_keyboard_succeeds():
    phone, raw, _ = session()
    # uiautomator answers False when Back changes no window content within a
    # second, as when it only hides the keyboard over TikTok's search page.
    raw.press = Mock(return_value=False)
    result = phone.command("back")
    assert result.status == Status.SUCCESS, result.detail
    raw.press.assert_called_once_with("back")


def test_a_back_the_transport_failed_stays_uncertain():
    phone, raw, _ = session()
    raw.press = Mock(side_effect=OSError("adb connection reset"))
    result = phone.command("back")
    assert result.status == Status.UNCERTAIN
