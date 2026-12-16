"""Where the checkout, its sibling persona-engine, and durable evidence live."""

import os
import subprocess
from pathlib import Path

CHECKOUT = Path(__file__).resolve().parents[4]


def main_checkout():
    """The primary clone, even when this skill runs from a .claude/worktrees/<name> worktree."""
    common = subprocess.check_output(
        ["git", "-C", str(CHECKOUT), "rev-parse", "--path-format=absolute", "--git-common-dir"],
        text=True,
    ).strip()
    return Path(common).parent


def persona_engine_dir():
    override = os.environ.get("PERSONA_ENGINE_DIR")
    return Path(override) if override else main_checkout().parent / "persona-engine"


def evidence_root():
    # .claude/proofs/ is in .gitignore, so real-account screenshots stay local.
    return main_checkout() / ".claude" / "proofs" / "device"
