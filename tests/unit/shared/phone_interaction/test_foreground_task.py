"""Only a complete, visible task on the phone's focused display can identify its caller."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from unit.shared.phone_interaction.focused_activity import focused_dump

from taktik.core.shared.device.app_inspection import WINDOW_DISPLAYS_COMMAND
from taktik.core.shared.phone_interaction import (
    InteractionCancelled,
    InteractionError,
    Phone,
)
from taktik.core.shared.phone_interaction._device import TaktikDevice

STACK = """ACTIVITY MANAGER ACTIVITIES (dumpsys activity activities)
Display #0 (activities from top to bottom):
  * Task{abc123 #42 type=standard A=1234:example.app U=0 visible=true visibleRequested=true mode=fullscreen translucent=false sz=3}
    * Hist  #2: ActivityRecord{ab12 u0 example.other/example.dialog.Prompt t42}
      unrelated fields
    * Hist  #1: ActivityRecord{ab13 u0 example.app/example.app.Wrapper t42}
    * Hist  #0: ActivityRecord{ab14 u0 example.app/.Main t42}
"""
FOCUS = (
    focused_dump("example.other", "example.dialog.Prompt")
    .replace("125749387", "ab12")
    .replace("t117", "t42")
)


def phone_for(stack, *, after=FOCUS, code=0):
    focus = iter([FOCUS, after])

    def shell(args, timeout):
        if args == WINDOW_DISPLAYS_COMMAND:
            return SimpleNamespace(output=next(focus), exit_code=0)
        assert args == ["dumpsys", "activity", "activities"]
        assert 0 < timeout <= 4
        return SimpleNamespace(output=stack, exit_code=code)

    raw = SimpleNamespace(shell=Mock(side_effect=shell))
    return Phone(TaktikDevice(raw, "fixture"))


@pytest.mark.parametrize(
    "stack", [STACK, STACK.replace(" t42}", "} t42}")], ids=["android16", "android13"]
)
def test_visible_task_in_top_down_order(stack):
    records = phone_for(stack).foreground_task()
    assert isinstance(records, tuple)
    assert [(a.package, a.activity) for a in records] == [
        ("example.other", "example.dialog.Prompt"),
        ("example.app", "example.app.Wrapper"),
        ("example.app", "example.app.Main"),
    ]
    assert {a.task_id for a in records} == {42}
    assert {a.user_id for a in records} == {0}
    assert [a.record_id for a in records] == ["ab12", "ab13", "ab14"]
    with pytest.raises(AttributeError):
        records[0].package = "mutated"


def test_stop_at_next_task_or_display():
    for rest in (STACK.split("):\n", 1)[1], STACK.replace("Display #0", "Display #1")):
        assert (
            phone_for(STACK + rest).foreground_task()
            == phone_for(STACK).foreground_task()
        )


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("Display #0", "Display #1"),
        ("visible=true", "visible=false"),
        ("visibleRequested=true", "visibleRequested=false"),
        ("u0 example.app", "u10 example.app"),
        ("U=0", "U=1"),
        (" t42}", " t43}"),
        ("Hist  #1:", "Hist  #0:"),
        ("Hist  #2:", "Hist  #5:"),
        ("ab13", "ab12"),
        ("sz=3", "sz=4"),
        ("sz=3", "sz=2"),
        ("example.dialog.Prompt", "another.Activity"),
        ("    * Hist  #1:", "  * Task{def #43 visible=true}\n    * Hist  #1:"),
        ("    * Hist  #1:", "    * Hist  #1: malformed\n    * Hist  #1:"),
    ],
)
def test_ambiguous_or_unrelated_task_refuses(old, new):
    with pytest.raises(InteractionError):
        phone_for(STACK.replace(old, new)).foreground_task()


def test_activity_changed_during_read():
    with pytest.raises(InteractionError):
        phone_for(STACK, after=focused_dump("example.app")).foreground_task()


def test_failure_does_not_log_activity_dumps():
    phone = phone_for("sensitive fields", code=1)
    events = []
    phone.configure(diagnostic=events.append)
    with pytest.raises(InteractionError) as exc:
        phone.foreground_task()
    assert "sensitive fields" not in str(events) + str(exc.value)


def test_cancellation_aborts_before_the_task_read():
    phone = phone_for(STACK)
    phone.configure(cancelled=lambda: True)
    with pytest.raises(InteractionCancelled):
        phone.foreground_task()
