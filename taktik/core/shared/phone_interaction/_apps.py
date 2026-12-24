"""Installed application metadata read through the session's existing transport."""

import re
from dataclasses import dataclass

from ._session import InteractionError


@dataclass(frozen=True)
class AppInfo:
    package: str
    installed: bool
    version_name: str | None = None
    version_code: int | None = None


def app_info(backend, package):
    if not isinstance(package, str) or not re.fullmatch(
        r"[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)+", package
    ):
        raise ValueError("Expected an Android package name.")
    user = backend.shell(["am", "get-current-user"]).strip()
    if not user.isdecimal():
        raise InteractionError("Cannot determine the active Android user.")
    packages = backend.shell(["pm", "list", "packages", "--user", user, package])
    lines = packages.splitlines()
    if any(not line.startswith("package:") for line in lines):
        raise InteractionError("Cannot read installed applications for this user.")
    if "package:" + package not in lines:
        return AppInfo(package, False)
    dump = backend.shell(["dumpsys", "package", package])
    sections = re.findall(
        r"(?m)^  Package \[" + re.escape(package) + r"\].*\n((?:[ \t]+.*\n|\n)*)",
        dump + "\n",
    )
    if len(sections) != 1:
        raise InteractionError("Application metadata is missing or ambiguous.")
    section = sections[0]
    names = re.findall(r"(?m)^    versionName=(\S+)\s*$", section)
    codes = re.findall(r"(?m)^    versionCode=(\d+)(?:\s|$)", section)
    installed = re.findall(
        r"(?m)^    User " + user + r":.*\binstalled=(true|false)\b", section
    )
    if installed == ["false"]:
        return AppInfo(package, False)
    if (
        installed != ["true"]
        or len(names) != 1
        or len(codes) != 1
        or names[0] == "null"
    ):
        raise InteractionError("Application version metadata is unreadable.")
    return AppInfo(package, True, names[0], int(codes[0]))


def app_exit(backend, package, process):
    """Android's record of how the process ended, on one line, or None where it kept none.

    Android 11 and later keep the last records of each app, as
    `reason=4 (APP CRASH(EXCEPTION)) ... pss=1.9GB rss=1.7GB description=crash`.
    """
    records = backend.shell(["dumpsys", "activity", "exit-info", package])
    record = re.search(
        rf"\bpid={re.escape(process)} .*?\b(reason=.*?) state=", records, re.DOTALL
    )
    return " ".join(record[1].split()) if record else None
