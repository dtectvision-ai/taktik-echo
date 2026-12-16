"""Who else might be driving a phone: device locks, persona-engine claims, host processes.

Standard library only, so the doctor runs before any virtualenv exists.
"""

import hashlib
import os
import sqlite3
from pathlib import Path

# Taktik's device_lock() locks one file per phone under /tmp, whatever TMPDIR says. A Taktik
# from before that fix (persona-engine vendors one) keys it on tempfile.gettempdir(), so a run
# of it under this TMPDIR locks a file there; both are checked.
LOCK_ROOT = Path("/tmp")

PERSONA_ENGINE_MARKERS = ("persona_engine", "taktik_workspace", "bin/persona-engine")


def device_lock_paths(serial):
    key = hashlib.sha256(serial.encode()).hexdigest()
    roots = {LOCK_ROOT, Path(os.environ.get("TMPDIR") or LOCK_ROOT)}
    return [root / f"taktik-devices-{os.getuid()}" / key for root in sorted(roots)]


def process_command(pid):
    try:
        raw = Path(f"/proc/{pid}/cmdline").read_bytes()
    except OSError:
        return "<exited>"
    return raw.replace(b"\0", b" ").decode(errors="replace").strip()


def lock_holders(path):
    """PIDs holding a flock on this file, read from /proc/locks without touching the lock."""
    try:
        inode = os.stat(path).st_ino
    except FileNotFoundError:
        return []
    holders = []
    for line in Path("/proc/locks").read_text().splitlines():
        fields = line.split()
        if "->" in fields:
            continue  # a waiter, not a holder
        if len(fields) >= 6 and fields[5].rsplit(":", 1)[-1] == str(inode):
            holders.append(int(fields[4]))
    return holders


def held_device_locks(serial):
    return [
        {"path": str(path), "pid": pid, "command": process_command(pid)}
        for path in device_lock_paths(serial)
        for pid in lock_holders(path)
    ]


def _open_readonly(database):
    db = sqlite3.connect(f"file:{database}?mode=ro", uri=True, timeout=5)
    db.row_factory = sqlite3.Row
    return db


def persona_engine_claims(serial, persona_engine):
    """Personas bound to this serial, whether enabled, active jobs, and held persona locks."""
    state = Path(persona_engine) / "state" / "personas"
    database = state / ".controller" / "control.sqlite3"
    if not database.exists():
        return {"database": None, "personas": []}
    db = _open_readonly(database)
    try:
        personas = []
        for row in db.execute(
            "SELECT name, enabled, detail FROM personas WHERE device = ?", (serial,)
        ):
            active = db.execute(
                "SELECT platform FROM jobs WHERE persona = ? AND status = 'active'",
                (row["name"],),
            ).fetchall()
            personas.append(
                {
                    "name": row["name"],
                    "enabled": bool(row["enabled"]),
                    "detail": row["detail"],
                    "active_jobs": [job["platform"] for job in active],
                    "lock_holders": lock_holders(state / ".locks" / row["name"]),
                }
            )
        return {"database": str(database), "personas": personas}
    finally:
        db.close()


def persona_accounts(serial, persona_engine):
    """The account names persona-engine expects on this phone, from its persona YAML."""
    accounts = {}
    for config in sorted((Path(persona_engine) / "configs" / "personas").glob("*.yaml")):
        text = config.read_text(errors="replace")
        if f"device: {serial}" not in text:
            continue
        in_accounts = False
        for line in text.splitlines():
            if line.startswith("accounts:"):
                in_accounts = True
            elif in_accounts and line.startswith("  ") and ":" in line:
                platform, name = line.strip().split(":", 1)
                accounts[platform] = f"{name.strip()} ({config.name})"
            else:
                in_accounts = False
    return accounts


def _other_processes():
    ignored = {os.getpid(), os.getppid()}
    for entry in Path("/proc").iterdir():
        if entry.name.isdigit() and int(entry.name) not in ignored:
            command = process_command(entry.name)
            # Our own wrappers name the serial too; the adb server is shared by design.
            if command and "verify-taktik-echo" not in command and not command.startswith("adb -L"):
                yield int(entry.name), command


def processes_naming(serial):
    return [
        {"pid": pid, "command": command[:300]}
        for pid, command in _other_processes()
        if serial in command
    ]


def persona_engine_processes():
    return [
        {"pid": pid, "command": command[:300]}
        for pid, command in _other_processes()
        if any(marker in command for marker in PERSONA_ENGINE_MARKERS)
    ]


def busy_reasons(serial, persona_engine):
    """Reasons to refuse driving this phone; empty means nobody else claims it."""
    reasons = [
        f"device lock {lock['path']} is held by pid {lock['pid']}: {lock['command']}"
        for lock in held_device_locks(serial)
        if lock["pid"] != os.getpid()
    ]
    for persona in persona_engine_claims(serial, persona_engine)["personas"]:
        name = persona["name"]
        if persona["enabled"]:
            reasons.append(
                f"persona-engine persona '{name}' is enabled on {serial}; "
                "its scheduler may start a session at any moment"
            )
        reasons += [
            f"persona-engine persona '{name}' has an active {platform} job"
            for platform in persona["active_jobs"]
        ]
        reasons += [
            f"persona-engine lock for '{name}' is held by pid {pid}: {process_command(pid)}"
            for pid in persona["lock_holders"]
        ]
    reasons += [
        f"pid {p['pid']} names this phone: {p['command']}" for p in processes_naming(serial)
    ]
    return reasons
