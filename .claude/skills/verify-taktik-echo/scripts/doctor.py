#!/usr/bin/env python3
"""Read-only answer to "is this phone worth driving right now?". Exit 0 only when it is.

doctor.py --list
doctor.py --serial <serial> --platform instagram [--platform tiktok ...]
"""

import argparse
import re
import subprocess
import sys
from pathlib import Path

import busy
import device
import paths

failures = []


def report(status, check, detail):
    if status == "FAIL":
        failures.append(check)
    print(f"{status:4}  {check}: {detail}")


def list_devices():
    devices = device.attached_devices()
    if not devices:
        print("No phone is attached. Plug one in and accept the USB debugging prompt.")
    for d in devices:
        claims = (
            busy.busy_reasons(d["serial"], paths.persona_engine_dir())
            if d["state"] == "device"
            else []
        )
        print(
            f"{d['serial']:20} {d['state']:13} model={d.get('model', '?'):12} "
            f"{'BUSY' if claims else 'free' if d['state'] == 'device' else '-'}"
        )
        for reason in claims:
            print(f"    {reason}")


def check_connection(serial):
    state = device.device_state(serial)
    hints = {
        "unauthorized": "unlock the phone and accept the 'Allow USB debugging' prompt",
        "offline": "replug the cable or run 'adb reconnect'",
        "absent": "not in 'adb devices'; run doctor.py --list",
    }
    if state != "device":
        report("FAIL", "connected", f"{serial} is {state}: {hints.get(state, 'adb cannot use it')}")
        return False
    report(
        "PASS",
        "connected",
        f"{serial} {device.model(serial)}, Android {device.android_release(serial)}, "
        f"{device.screen_size(serial)}",
    )
    return True


def check_awake_and_unlocked(serial):
    wake = device.wakefulness(serial)
    report("PASS" if wake == "Awake" else "FAIL", "awake", f"mWakefulness={wake}")
    locked = device.keyguard_showing(serial)
    report(
        "FAIL" if locked else "PASS",
        "unlocked",
        "keyguard is showing; unlock the phone by hand" if locked else "no keyguard",
    )


def check_locale(serial):
    value = device.locale(serial)
    report(
        "PASS" if value == "en-US" else "WARN",
        "locale",
        f"{value or 'unset'} (Taktik readers are captured on English UI; Facebook needs en-US)",
    )


def facebook_pin():
    constants = paths.CHECKOUT / "taktik/core/social_media/facebook/ui/constants.py"
    text = constants.read_text()
    name = re.search(r'VERSION_NAME = "([^"]+)"', text).group(1)
    code = int(re.search(r"VERSION_CODE = (\d+)", text).group(1))
    return name, code


def check_platform(serial, platform):
    package = device.PLATFORM_PACKAGES[platform]
    version = device.installed_version(serial, package)
    if version is None:
        report("FAIL", f"app {platform}", f"{package} is not installed")
        return
    detail = f"{package} {version[0]} ({version[1]})"
    if platform == "facebook" and version != facebook_pin():
        pinned = facebook_pin()
        report(
            "FAIL",
            f"app {platform}",
            f"{detail}; the build guard accepts only {pinned[0]} ({pinned[1]})",
        )
        return
    report("PASS", f"app {platform}", detail)


def check_keyboard(serial):
    installed = device.installed_version(serial, device.TAKTIK_KEYBOARD_PACKAGE)
    enabled = device.TAKTIK_KEYBOARD_IME in device.enabled_imes(serial)
    if not installed:
        report("FAIL", "taktik keyboard", f"{device.TAKTIK_KEYBOARD_PACKAGE} is not installed")
    else:
        report("PASS", "taktik keyboard", f"installed {installed[0]}, enabled={enabled}")
    current = device.default_ime(serial)
    left_selected = current == device.TAKTIK_KEYBOARD_IME
    report(
        "WARN" if left_selected else "PASS",
        "default keyboard",
        f"{current}"
        + (
            " - a session is running or did not restore the user's keyboard"
            if left_selected
            else ""
        ),
    )


def check_not_busy(serial, persona_engine):
    reasons = busy.busy_reasons(serial, persona_engine)
    for reason in reasons:
        report("FAIL", "not busy", reason)
    if not reasons:
        report(
            "PASS",
            "not busy",
            "no device lock holder, enabled persona, active job, or process naming it",
        )
    for persona in busy.persona_engine_claims(serial, persona_engine)["personas"]:
        report(
            "INFO",
            "persona-engine",
            f"persona '{persona['name']}' is bound here, enabled={persona['enabled']} ({persona['detail']})",
        )
    for platform, account in busy.persona_accounts(serial, persona_engine).items():
        report("INFO", "expected account", f"{platform}: {account}")
    for process in busy.persona_engine_processes():
        report("WARN", "persona-engine running", f"pid {process['pid']}: {process['command']}")
    foreground = device.foreground_package(serial)
    social = foreground in device.PLATFORM_PACKAGES.values()
    report(
        "WARN" if social else "PASS",
        "foreground",
        foreground
        + (" - a person or another run may be using it; look at the phone" if social else ""),
    )


def check_environment():
    python = paths.CHECKOUT / ".venv/bin/python"
    if not python.exists():
        report("FAIL", "venv", f"{python} is missing; run scripts/setup-env.sh")
        return
    origin = subprocess.run(
        [str(python), "-c", "import taktik; print(taktik.__file__)"],
        # Outside the checkout, as a script sees it: the current directory would mask the install.
        cwd="/",
        check=False,
        capture_output=True,
        text=True,
    ).stdout.strip()
    expected = str(paths.CHECKOUT / "taktik")
    if not origin.startswith(expected):
        report("FAIL", "venv", f"taktik imports from {origin or 'nowhere'}, not {expected}")
        return
    revision = subprocess.check_output(
        ["git", "-C", str(paths.CHECKOUT), "rev-parse", "--short", "HEAD"], text=True
    ).strip()
    branch = subprocess.check_output(
        ["git", "-C", str(paths.CHECKOUT), "branch", "--show-current"], text=True
    ).strip()
    report("PASS", "venv", f"taktik from this checkout, {branch or 'detached'} @ {revision}")


def check_selftest():
    """drive.py's journey on the Facebook fixture replay, so API drift fails here, not on a phone."""
    python = paths.CHECKOUT / ".venv/bin/python"
    completed = subprocess.run(
        [str(python), str(Path(__file__).with_name("selftest.py"))],
        check=False,
        capture_output=True,
        text=True,
    )
    if completed.returncode == 0:
        report("PASS", "selftest", "drive.py journey passes on the fixture replay")
        return
    lines = completed.stdout.strip().splitlines()
    failed = [line for line in lines if line.startswith("FAIL") or "Error" in line]
    report("FAIL", "selftest", "; ".join(failed[-2:] or lines[-1:]) + " (run selftest.py)")


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--list", action="store_true", help="list attached phones and whether each is busy"
    )
    parser.add_argument("--serial", help="the adb serial to check; never inferred")
    parser.add_argument(
        "--platform", action="append", choices=sorted(device.PLATFORM_PACKAGES), default=[]
    )
    args = parser.parse_args()
    if args.list:
        list_devices()
        return 0
    if not args.serial:
        parser.error("--serial is required; run with --list to see attached phones")
    try:
        check_environment()
        if "venv" not in failures:
            check_selftest()
        if check_connection(args.serial):
            check_awake_and_unlocked(args.serial)
            check_locale(args.serial)
            check_keyboard(args.serial)
            for platform in args.platform or ["instagram"]:
                check_platform(args.serial, platform)
            check_not_busy(args.serial, paths.persona_engine_dir())
    except device.AdbError as error:
        report("FAIL", "adb", str(error))
    print(f"\n{'NOT READY: ' + ', '.join(failures) if failures else 'READY'} ({args.serial})")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
