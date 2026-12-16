#!/usr/bin/env python3
"""Run a pytest selection at one or more commits, each in a temporary detached worktree.

    atref.py a15c4f8e8 0bfc422a8 -- tests/unit/social_media/facebook/services/browsing/test_restart_collage.py
    atref.py main HEAD -- tests/unit/social_media/facebook -k shared

Each ref gets `git worktree add --detach` in a temporary directory outside the repo, runs the
primary checkout's .venv with that worktree first on sys.path, and is removed afterwards. Before
pytest it checks that taktik imports from the temporary worktree. It prints one summary line per
ref and the failing test ids verbatim. The checkout it is run from is never modified; this
replaces `git checkout <sha> -- taktik` and `git stash` red/green runs.
"""

import argparse
import os
import subprocess
import sys
import tempfile

import paths


def git(*args, **kwargs):
    return subprocess.run(
        ["git", "-C", str(paths.main_checkout()), *args],
        check=True,
        capture_output=True,
        text=True,
        **kwargs,
    )


def run_at(ref, pytest_args, python):
    sha = git("rev-parse", "--verify", f"{ref}^{{commit}}").stdout.strip()
    tree = tempfile.mkdtemp(prefix=f"atref-{sha[:9]}-")
    git("worktree", "add", "--detach", tree, sha)
    try:
        env = {**os.environ, "PYTHONPATH": tree, "PYTHONDONTWRITEBYTECODE": "1"}
        origin = subprocess.run(
            [python, "-c", "import taktik; print(taktik.__file__)"],
            cwd=tree,
            env=env,
            capture_output=True,
            text=True,
        ).stdout.strip()
        if not origin.startswith(tree + "/"):
            raise SystemExit(f"{ref}: taktik imports from {origin or 'nowhere'}, not {tree}")
        completed = subprocess.run(
            [
                python,
                "-m",
                "pytest",
                "-p",
                "no:cacheprovider",
                "-q",
                "-rfE",
                "--color=no",
                *pytest_args,
            ],
            cwd=tree,
            env=env,
            capture_output=True,
            text=True,
        )
    finally:
        subprocess.run(
            [
                "git",
                "-C",
                str(paths.main_checkout()),
                "worktree",
                "remove",
                "--force",
                tree,
            ],
            check=False,
        )
    lines = completed.stdout.splitlines()
    summary = next(
        (
            line.strip("= ")
            for line in reversed(lines)
            if " in " in line and ("passed" in line or "failed" in line or "error" in line)
        ),
        lines[-1] if lines else completed.stderr.strip(),
    )
    failures = [line for line in lines if line.startswith(("FAILED ", "ERROR "))]
    return sha, origin, completed.returncode, summary, failures


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "refs",
        nargs="+",
        help="commits, branches or tags, then -- and the pytest selection",
    )
    if "--" not in sys.argv:
        parser.parse_args()
        parser.error("separate the pytest selection with --")
    split = sys.argv.index("--")
    args = parser.parse_args(sys.argv[1:split])
    pytest_args = sys.argv[split + 1 :]
    python = str(paths.main_checkout() / ".venv/bin/python")
    worst = 0
    for ref in args.refs:
        sha, origin, code, summary, failures = run_at(ref, pytest_args, python)
        worst = max(worst, code)
        print(f"{ref} ({sha[:9]}): {summary}  [taktik from {origin}]")
        for failure in failures:
            print(f"  {failure}")
    return worst


if __name__ == "__main__":
    sys.exit(main())
