"""Read one visible Android task without returning or logging the full activity dump."""

import re
from dataclasses import dataclass

from taktik.core.shared.device.app_inspection import (
    WINDOW_DISPLAYS_COMMAND,
    ForegroundApp,
)

from ._session import InteractionError

# Android 13 closes the ActivityRecord before its task id. Android 16 closes it after.
_RECORD = re.compile(
    r"ActivityRecord\{([a-fA-F0-9]+) u(\d+) ([\w.]+)/([\w.$]+)\}? t(\d+)\}"
)


@dataclass(frozen=True)
class TaskActivity(ForegroundApp):
    """An activity instance, comparable across snapshots even if its class is reused."""

    task_id: int
    user_id: int
    record_id: str


def _record(line):
    match = _RECORD.fullmatch(line)
    if not match:
        raise InteractionError("Malformed Android activity record.")
    token, user, package, activity, task = match.groups()
    return TaskActivity(package, activity, int(task), int(user), token)


def _focus(dump):
    """Use only the primary display and require the focused window to agree."""
    display = re.search(
        r"(?ms)^[ \t]*Display: mDisplayId=0\b.*?(?=^[ \t]*Display: mDisplayId=|^WINDOW MANAGER |\Z)",
        dump,
    )
    if not display:
        raise InteractionError("Missing primary display.")
    activities = re.findall(r"(?m)^[ \t]*mFocusedApp=(.*)$", display.group())
    windows = re.findall(r"(?m)^[ \t]*mCurrentFocus=(.*)$", display.group())
    if len(activities) != 1 or len(windows) != 1:
        raise InteractionError("Ambiguous primary display focus.")
    app = _record(activities[0].strip())
    window = re.fullmatch(
        r"Window\{\S+ u(\d+) ([\w.]+)/([\w.$]+)\}", windows[0].strip()
    )
    if (
        not window
        or int(window[1]) != app.user_id
        or ForegroundApp(window[2], window[3])
        != ForegroundApp(app.package, app.activity)
    ):
        raise InteractionError("Another window has focus.")
    return app


def _stack(dump, focus):
    """Read the first task only. Missing history entries break caller attribution."""
    display = False
    count = None
    records = []
    for raw in dump.splitlines():
        line = raw.strip()
        if line.startswith("Display #"):
            if display:
                break
            display = line.startswith("Display #0 ")
        if not display:
            continue
        if line.startswith("* Task{"):
            if count is not None:
                break
            fields = line.rstrip("}").split()
            size = re.search(r"\bsz=(\d+)\b", line)
            if (
                f"#{focus.task_id}" not in fields
                or f"U={focus.user_id}" not in fields
                or "visible=true" not in fields
                or "visibleRequested=false" in fields
                or not size
            ):
                raise InteractionError("The focused Android task is not visible.")
            count = int(size[1])
            if not 1 <= count <= 128:
                raise InteractionError("Invalid Android task size.")
        elif line.startswith("* Hist"):
            entry = re.fullmatch(r"\* Hist\s+#(\d+): (.+)", line)
            if not entry or count is None or int(entry[1]) != count - 1 - len(records):
                raise InteractionError("Invalid Android task history.")
            record = _record(entry[2])
            if record.task_id != focus.task_id or record.user_id != focus.user_id:
                raise InteractionError("Mixed Android tasks or users.")
            records.append(record)
    if (
        not records
        or len(records) != count
        or records[0] != focus
        or len({row.record_id for row in records}) != count
    ):
        raise InteractionError("Incomplete or mismatched Android task.")
    return tuple(records)


def foreground_task(backend):
    def read(args):
        reply = backend._call("shell", args, timeout=3)
        if reply.exit_code or len(reply.output) > 8_000_000:
            raise InteractionError("Android task inspection failed.")
        return reply.output

    focus = _focus(read(WINDOW_DISPLAYS_COMMAND))
    records = _stack(read(["dumpsys", "activity", "activities"]), focus)
    if _focus(read(WINDOW_DISPLAYS_COMMAND)) != focus:
        raise InteractionError("Focus changed during task inspection.")
    return records
