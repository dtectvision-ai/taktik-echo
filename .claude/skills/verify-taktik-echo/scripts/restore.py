#!/usr/bin/env python3
"""Hand the phone back as a run found it. drive.py calls this itself; run it by hand after a crash.

    restore.py --run .claude/proofs/device/<run-id>

Only undoes what a browsing run can change: the foreground app, an app the run launched,
and the selected keyboard. It never clears data, uninstalls, or touches accounts.
"""

import argparse
import json
import sys
from pathlib import Path

import busy
import device
import paths

LAUNCHER_HINT = "launcher"


def go_home_if_found_home(serial, before):
    if LAUNCHER_HINT in before["foreground"] and LAUNCHER_HINT not in device.foreground_package(
        serial
    ):
        device.shell(serial, "input", "keyevent", "KEYCODE_HOME")


def stop_apps_the_run_started(serial, before):
    for package, was_running in before["running"].items():
        if not was_running and device.is_running(serial, package):
            # force-stop only ends the process; it keeps app data and the signed-in account.
            device.shell(serial, "am", "force-stop", package)


def restore_keyboard(serial, before):
    if device.default_ime(serial) != before["default_ime"]:
        device.shell(serial, "ime", "set", before["default_ime"])


def differences(before, after):
    keys = ("foreground", "default_ime", "running")
    return {k: {"before": before[k], "after": after[k]} for k in keys if before[k] != after[k]}


def restore(serial, before):
    """Restore, then report what still differs from the state before the run ({} means none)."""
    go_home_if_found_home(serial, before)
    stop_apps_the_run_started(serial, before)
    restore_keyboard(serial, before)
    after = device.snapshot(serial, list(before["running"]))
    return after, differences(before, after)


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--run", required=True, type=Path, help="evidence directory holding result.json"
    )
    args = parser.parse_args()
    record = json.loads((args.run / "result.json").read_text())
    reasons = busy.busy_reasons(record["serial"], paths.persona_engine_dir())
    if reasons:
        print("Refusing: another run owns this phone now.\n" + "\n".join(reasons))
        return 2
    after, remaining = restore(record["serial"], record["phone_before"])
    print(json.dumps({"phone_after": after, "still_different": remaining}, indent=2))
    return 1 if remaining else 0


if __name__ == "__main__":
    sys.exit(main())
