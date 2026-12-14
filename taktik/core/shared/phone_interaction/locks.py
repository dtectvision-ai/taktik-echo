"""OS-owned locks survive neither process crashes nor device reassignment."""

import hashlib
import os
import sys
from contextlib import contextmanager
from pathlib import Path

if sys.platform != "win32":
    import fcntl

POSIX_ONLY = "Device locks use POSIX flock: run the device scripts on Linux or macOS."

# Fixed, not tempfile.gettempdir(): a process with its own TMPDIR must find the lock another
# process holds on the same phone.
DEVICE_LOCK_ROOT = Path("/tmp")


@contextmanager
def exclusive(path, description):
    if sys.platform == "win32":
        raise NotImplementedError(POSIX_ONLY)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise RuntimeError(f"{description} is already in use.") from error
        try:
            yield
        finally:
            fcntl.flock(stream, fcntl.LOCK_UN)


@contextmanager
def device_lock(serial):
    if sys.platform == "win32":
        raise NotImplementedError(POSIX_ONLY)
    lock_dir = DEVICE_LOCK_ROOT / f"taktik-devices-{os.getuid()}"
    lock_dir.mkdir(mode=0o700, exist_ok=True)
    key = hashlib.sha256(serial.encode()).hexdigest()
    with exclusive(lock_dir / key, f"Device {serial}"):
        yield
