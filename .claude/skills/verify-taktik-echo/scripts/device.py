"""Read-only adb queries about one phone, addressed by serial. Standard library only."""

import re
import subprocess

TAKTIK_KEYBOARD_PACKAGE = "com.alexal1.adbkeyboard"
TAKTIK_KEYBOARD_IME = "com.alexal1.adbkeyboard/.AdbIME"

PLATFORM_PACKAGES = {
    "instagram": "com.instagram.android",
    "tiktok": "com.zhiliaoapp.musically",
    "x": "com.twitter.android",
    "facebook": "com.facebook.katana",
}


class AdbError(RuntimeError):
    pass


def adb(*args, serial=None, timeout=20):
    command = ["adb", *(["-s", serial] if serial else []), *args]
    try:
        completed = subprocess.run(
            command, check=False, capture_output=True, text=True, timeout=timeout
        )
    except FileNotFoundError as error:
        raise AdbError("adb is not on PATH.") from error
    except subprocess.TimeoutExpired as error:
        raise AdbError(f"{' '.join(command)} timed out after {timeout}s.") from error
    if completed.returncode != 0:
        raise AdbError(
            f"{' '.join(command)} failed: {completed.stderr.strip() or completed.stdout.strip()}"
        )
    return completed.stdout


def shell(serial, *args):
    return adb("shell", *args, serial=serial)


def attached_devices():
    """Every serial adb knows, with its state (device, unauthorized, offline, ...)."""
    devices = []
    for line in adb("devices", "-l").splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2:
            details = dict(p.split(":", 1) for p in parts[2:] if ":" in p)
            devices.append({"serial": parts[0], "state": parts[1], **details})
    return devices


def device_state(serial):
    for device in attached_devices():
        if device["serial"] == serial:
            return device["state"]
    return "absent"


def wakefulness(serial):
    match = re.search(r"mWakefulness=(\w+)", shell(serial, "dumpsys", "power"))
    return match.group(1) if match else "unknown"


def keyguard_showing(serial):
    window = shell(serial, "dumpsys", "window")
    showing = re.search(r"isKeyguardShowing=(\w+)", window)
    dreaming = re.search(r"mDreamingLockscreen=(\w+)", window)
    return any(m and m.group(1) == "true" for m in (showing, dreaming))


def foreground_package(serial):
    window = shell(serial, "dumpsys", "window")
    match = re.search(r"mCurrentFocus=Window\{\S+ \S+ ([^/}\s]+)", window)
    return match.group(1) if match else "unknown"


def installed_version(serial, package):
    """(versionName, versionCode) or None when the package is absent for the current user."""
    if f"package:{package}" not in shell(serial, "pm", "list", "packages", package).split():
        return None
    dump = shell(serial, "dumpsys", "package", package)
    name = re.search(r"versionName=(\S+)", dump)
    code = re.search(r"versionCode=(\d+)", dump)
    return (name.group(1) if name else "?", int(code.group(1)) if code else 0)


def is_running(serial, package):
    try:
        return bool(shell(serial, "pidof", package).strip())
    except AdbError:
        # pidof exits 1 when nothing matches.
        return False


def enabled_imes(serial):
    return shell(serial, "ime", "list", "-s").split()


def default_ime(serial):
    return shell(serial, "settings", "get", "secure", "default_input_method").strip()


def locale(serial):
    return shell(serial, "getprop", "persist.sys.locale").strip()


def screen_size(serial):
    return shell(serial, "wm", "size").strip().splitlines()[-1].split(":")[-1].strip()


def model(serial):
    return shell(serial, "getprop", "ro.product.model").strip()


def android_release(serial):
    return shell(serial, "getprop", "ro.build.version.release").strip()


def snapshot(serial, packages):
    """The state a run must hand back: foreground, keyboard, and which apps were alive."""
    return {
        "foreground": foreground_package(serial),
        "default_ime": default_ime(serial),
        "wakefulness": wakefulness(serial),
        "running": {p: is_running(serial, p) for p in packages},
    }
