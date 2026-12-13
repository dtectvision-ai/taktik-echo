"""`device_lock(serial)` gives one phone to one process at a time, whatever their environment."""

import os
import subprocess
import sys
import uuid

from unit.paths import CORE

_HOLD = """
import sys
from taktik.core.shared.phone_interaction.locks import device_lock
with device_lock(sys.argv[1]):
    print("held", flush=True)
    sys.stdin.read()
"""

_TAKE = """
import sys
from taktik.core.shared.phone_interaction.locks import device_lock
try:
    with device_lock(sys.argv[1]):
        print("acquired")
except RuntimeError:
    print("busy")
"""


def _environment(temporary_folder):
    return dict(
        os.environ,
        PYTHONPATH=str(CORE),
        PYTHONDONTWRITEBYTECODE="1",
        TMPDIR=str(temporary_folder),
    )


def test_a_process_with_another_temporary_folder_finds_the_phone_in_use(tmp_path):
    """The lock lived under `tempfile.gettempdir()`: an agent run with its own TMPDIR locked another
    file than persona-engine, and both could drive the same phone at once."""
    serial = f"fixture-{uuid.uuid4().hex}"
    first, second = tmp_path / "first", tmp_path / "second"
    first.mkdir()
    second.mkdir()

    holder = subprocess.Popen(
        [sys.executable, "-c", _HOLD, serial],
        env=_environment(first),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        assert holder.stdout.readline() == "held\n"
        other = subprocess.run(
            [sys.executable, "-c", _TAKE, serial],
            check=False,
            env=_environment(second),
            capture_output=True,
            text=True,
            timeout=60,
        )
    finally:
        holder.communicate(timeout=60)

    assert other.stdout == "busy\n", other.stderr
