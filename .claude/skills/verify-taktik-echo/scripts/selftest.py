#!/usr/bin/env python3
"""Run drive.py's own journey against the Facebook fixture replay, with no phone. Exit 0 on pass.

    .venv/bin/python .claude/skills/verify-taktik-echo/scripts/selftest.py
    .venv/bin/python .claude/skills/verify-taktik-echo/scripts/selftest.py --drive /path/to/drive.py

It loads drive.py (this skill's, or --drive), installs its Recorder on the replay's real Phone, and
runs drive.journey: checkpoint, start, observe, advance, observe. It then checks that the run
recorded checkpoints with their app, hierarchy reads, inputs and two distinct observations.
Everything is written to a temporary directory that is removed afterwards. The doctor runs it,
so a drive.py that no longer matches the Phone API fails before any phone is touched.
"""

import argparse
import importlib.machinery
import importlib.util
import os
import sys
import tempfile
import traceback
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
ACCOUNT = "https://www.facebook.com/profile.php?id=100000000000001"


def load_drive(path):
    sys.path.insert(0, str(SCRIPTS))
    loader = importlib.machinery.SourceFileLoader("drive_under_test", str(path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def selftest(drive, checkout, run_dir):
    sys.path[:0] = [str(checkout), str(checkout / "tests")]
    import taktik
    import taktik.core.shared.device.facade as facade
    from loguru import logger
    from unit.social_media.facebook.replay import Replay, xml

    logger.remove()

    facade.time.sleep = lambda _: None
    print(f"taktik: {taktik.__file__}")
    replay = Replay()
    replay.screens["home"] = xml("home-image")
    replay.next_scroll = "home-image-advanced"
    args = argparse.Namespace(
        serial="facebook-replay",
        platform="facebook",
        workflow="home",
        target="",
        search_tab=None,
        account=ACCOUNT,
        display_name="Fixture Account",
        advances=1,
    )
    recorder = drive.Recorder(run_dir, drive.new_record(args, run_dir))
    recorder.install(replay.phone)
    drive.journey(replay.phone, recorder, args)
    recorder.summarize_inputs()
    record = recorder.record
    checks = {
        "checkpoints connected, started, advanced-1": [c["label"] for c in record["checkpoints"]]
        == ["connected", "started", "advanced-1"],
        "every checkpoint names the foreground app": all(
            c.get("app") for c in record["checkpoints"]
        ),
        "checkpoint files written": all(
            (run_dir / c[k]).exists() for c in record["checkpoints"] for k in ("png", "xml")
        ),
        "hierarchy reads written": any(r.get("file") for r in record["reads"])
        and all((run_dir / r["file"]).exists() for r in record["reads"] if r.get("file")),
        "inputs recorded": any(i["call"] == "gesture" for i in record["inputs"]),
        "two distinct observations": len(record["observations"]) == 2
        and record["observations"][0]["identity"] != record["observations"][1]["identity"],
        "action census has scroll": "scroll" in (record["action_census"] or {}),
    }
    for name, passed in checks.items():
        print(f"{'PASS' if passed else 'FAIL'}  {name}")
    return all(checks.values())


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--drive", type=Path, default=SCRIPTS / "drive.py", help="drive.py to test")
    parser.add_argument(
        "--checkout",
        type=Path,
        help="checkout whose taktik and fixtures to use (default: this one)",
    )
    args = parser.parse_args()
    drive = load_drive(args.drive.resolve())
    checkout = (args.checkout or drive.paths.CHECKOUT).resolve()
    with tempfile.TemporaryDirectory(prefix="verify-selftest-") as scratch:
        os.environ["TAKTIK_DATA_DIR"] = scratch
        try:
            passed = selftest(drive, checkout, Path(scratch) / "run")
        except Exception as error:
            print("".join(traceback.format_exception(error)).rstrip())
            passed = False
    print(f"\n{'SELFTEST PASSED' if passed else 'SELFTEST FAILED'}: {args.drive.resolve()}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
