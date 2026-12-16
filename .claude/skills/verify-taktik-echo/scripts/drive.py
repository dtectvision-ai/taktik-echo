#!/usr/bin/env python3
"""Drive one read-only browsing journey through taktik-echo on a real phone and keep the evidence.

    .venv/bin/python .claude/skills/verify-taktik-echo/scripts/drive.py \
        --serial <serial> --platform instagram --account <handle> --workflow home --advances 1

It runs the doctor, takes Taktik's device lock, starts the platform browser exactly as
persona-engine does (account verification, then the workflow), observes posts, advances,
closes the Phone session, and restores the phone. It never calls act(): no like, follow,
save, comment, or feedback. Exit 0 means the journey passed and the phone was restored.
"""

import argparse
import json
import subprocess
import sys
import tempfile
import time
import traceback
from collections import Counter
from contextlib import ExitStack
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import busy
import device
import paths
import restore

SCRIPTS = Path(__file__).resolve().parent
RECORDED_CALLS = ("tap", "gesture", "drag", "command", "enter_text")


def app_name(app):
    return f"{app.package}/{app.activity}"


class Recorder:
    """Every read, input, and Phone diagnostic of one run, written as it happens."""

    def __init__(self, run_dir, record):
        self.run_dir = run_dir
        self.record = record
        (run_dir / "reads").mkdir(parents=True)
        self.save()

    def save(self):
        text = json.dumps(self.record, indent=2, ensure_ascii=False, default=str)
        (self.run_dir / "result.json").write_text(text + "\n", encoding="utf-8")

    def install(self, phone):
        original_read = phone.read

        def read(what):
            value = original_read(what)
            entry = {"at": time.monotonic(), "kind": what}
            if what in {"hierarchy", "screen_reader_hierarchy"}:
                name = f"reads/{len(self.record['reads']):04}-{what}.xml"
                (self.run_dir / name).write_text(value, encoding="utf-8")
                entry["file"] = name
            elif what == "size":
                entry["value"] = value
            self.record["reads"].append(entry)
            return value

        original_app = phone.foreground_app

        def foreground_app():
            app = original_app()
            self.record["reads"].append(
                {"at": time.monotonic(), "kind": "app", "value": app_name(app)}
            )
            return app

        phone.read = read
        phone.foreground_app = foreground_app
        for name in RECORDED_CALLS:
            setattr(phone, name, self._recorded(name, getattr(phone, name)))
        phone.configure(diagnostic=self.diagnostic)

    def _recorded(self, name, call):
        def recorded(*args, **kwargs):
            result = call(*args, **kwargs)
            self.record["inputs"].append(
                {
                    "at": time.monotonic(),
                    "call": name,
                    "args": [repr(a) for a in args],
                    "kwargs": {k: repr(v) for k, v in kwargs.items()},
                    "status": str(getattr(result, "status", "")),
                }
            )
            self.save()
            return result

        return recorded

    def diagnostic(self, event):
        self.record["events"].append({"at": time.monotonic(), **event})

    def summarize_inputs(self):
        """Every non-read Phone action by name: the census a reviewer checks for mutations."""
        actions = Counter(
            e["action"]
            for e in self.record["events"]
            if not e.get("action", "read_").startswith("read_")
        )
        self.record["action_census"] = dict(sorted(actions.items()))

    def checkpoint(self, phone, label):
        stem = f"{len(self.record['checkpoints']):02}-{label}"
        xml = phone.read("hierarchy")
        (self.run_dir / f"{stem}.xml").write_text(xml, encoding="utf-8")
        phone.read("screenshot").save(self.run_dir / f"{stem}.png")
        self.record["checkpoints"].append(
            {"label": label, "png": f"{stem}.png", "xml": f"{stem}.xml", "app": app_name(phone.foreground_app())}
        )
        self.save()

    def observation(self, observation):
        index = len(self.record["observations"])
        data = asdict(observation)
        frames = data.pop("frames")
        data["frames"] = []
        for number, frame in enumerate(frames):
            name = f"observation-{index}-frame-{number}.jpg"
            (self.run_dir / name).write_bytes(frame)
            data["frames"].append(name)
        self.record["observations"].append(data)
        self.save()


def browser_type(platform):
    if platform == "instagram":
        from taktik.core.social_media.instagram.services.browsing import Instagram as Browser
    elif platform == "tiktok":
        from taktik.core.social_media.tiktok.services.browsing import TikTok as Browser
    elif platform == "x":
        from taktik.core.social_media.x.services.browsing import XBrowser as Browser
    else:
        from taktik.core.social_media.facebook.services.browsing import FacebookBrowser as Browser
    return Browser


def open_browser(platform, phone, workflow):
    if platform == "instagram":
        from taktik.core.social_media.instagram.services.browsing import Instagram as Browser
    elif platform == "tiktok":
        from taktik.core.social_media.tiktok.services.browsing import TikTok as Browser
    elif platform == "x":
        from taktik.core.social_media.x.services.browsing import XBrowser as Browser
    else:
        from taktik.core.social_media.facebook.services.browsing import FacebookBrowser as Browser
    return Browser(phone, {workflow})


def expected_account(platform, account, display_name):
    if platform != "facebook":
        return account
    from taktik.core.social_media.facebook.services.browsing import FacebookAccount

    return FacebookAccount(account, display_name)


def run_doctor(serial, platform, run_dir):
    completed = subprocess.run(
        [sys.executable, str(SCRIPTS / "doctor.py"), "--serial", serial, "--platform", platform],
        check=False,
        capture_output=True,
        text=True,
    )
    (run_dir / "doctor.txt").write_text(completed.stdout + completed.stderr)
    print(completed.stdout, end="")
    return completed.returncode == 0


def git(*args):
    return subprocess.check_output(["git", "-C", str(paths.CHECKOUT), *args], text=True).strip()


def new_record(args, run_dir):
    return {
        "skill": "verify-taktik-echo",
        "serial": args.serial,
        "platform": args.platform,
        "workflow": args.workflow,
        "target": args.target,
        "search_tab": args.search_tab,
        "account": args.account,
        "advances": args.advances,
        "checkout": str(paths.CHECKOUT),
        "branch": git("branch", "--show-current"),
        "revision": git("rev-parse", "HEAD"),
        "dirty_paths": len(git("status", "--porcelain").splitlines()),
        "started": datetime.now(timezone.utc).isoformat(),
        "evidence": str(run_dir),
        "phone_before": None,
        "phone_after": None,
        "still_different": None,
        "checkpoints": [],
        "observations": [],
        "inputs": [],
        "events": [],
        "action_census": None,
        "reads": [],
        "cleanup": None,
        "error": None,
        "passed": False,
    }


def journey(phone, recorder, args):
    recorder.checkpoint(phone, "connected")
    browser = open_browser(args.platform, phone, args.workflow)
    tab = {"search_tab": args.search_tab} if args.search_tab else {}
    browser.start(
        expected_account(args.platform, args.account, args.display_name),
        args.workflow,
        args.target,
        **tab,
    )
    recorder.checkpoint(phone, "started")
    previous = browser.observe(1, 1.0)
    recorder.observation(previous)
    for step in range(args.advances):
        browser.advance()
        recorder.checkpoint(phone, f"advanced-{step + 1}")
        current = browser.observe(1, 1.0)
        recorder.observation(current)
        if current.identity == previous.identity:
            raise AssertionError("advance() returned the same post identity")
        previous = current


def close_phone(phone, recorder):
    from taktik.core.shared.phone_interaction import Status

    result = phone.close()
    recorder.record["cleanup"] = {"status": str(result.status), "detail": result.detail}
    return result.status == Status.SUCCESS


def drive(args, run_dir, recorder):
    # A checkout from before device_lock's fixed /tmp root keys the lock on
    # tempfile.gettempdir(); pin it so such a checkout locks the file busy.py checks.
    tempfile.tempdir = str(busy.LOCK_ROOT)
    from loguru import logger
    from taktik.core.shared.phone_interaction import Phone
    from taktik.core.shared.phone_interaction.locks import device_lock

    logger.add(run_dir / "taktik.log", level="DEBUG")
    packages = list(device.PLATFORM_PACKAGES.values())
    with ExitStack() as stack:
        stack.enter_context(device_lock(args.serial))
        reasons = busy.busy_reasons(args.serial, paths.persona_engine_dir())
        if reasons:
            raise RuntimeError("Phone became busy: " + "; ".join(reasons))
        before = recorder.record["phone_before"] = device.snapshot(args.serial, packages)
        recorder.save()
        browser_class = browser_type(args.platform)
        browser_class.register_selector_catalogues()
        phone = Phone.connect(args.serial, selector_platforms=browser_class.selector_platforms)
        phone.configure(deadline=time.monotonic() + args.seconds)
        recorder.install(phone)
        try:
            journey(phone, recorder, args)
            journey_passed = True
        except BaseException as error:
            recorder.record["error"] = "".join(traceback.format_exception(error))
            journey_passed = False
            if not isinstance(error, Exception):
                raise
        finally:
            closed = close_phone(phone, recorder)
            after, remaining = restore.restore(args.serial, before)
            recorder.record.update(phone_after=after, still_different=remaining)
            recorder.summarize_inputs()
            recorder.save()
        return journey_passed and closed and not remaining


def parse_args():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--serial", required=True, help="adb serial; never inferred")
    parser.add_argument("--platform", required=True, choices=sorted(device.PLATFORM_PACKAGES))
    parser.add_argument(
        "--account",
        required=True,
        help="expected signed-in handle (Facebook: canonical profile URL)",
    )
    parser.add_argument("--display-name", help="Facebook only: optional expected display name")
    parser.add_argument(
        "--workflow",
        required=True,
        help="home, reels, explore, search, profile, for_you, following",
    )
    parser.add_argument(
        "--target", default="", help="search query or profile handle for search/profile workflows"
    )
    parser.add_argument(
        "--search-tab", help="X: top or latest; Facebook: posts, reels, ... (search only)"
    )
    parser.add_argument(
        "--advances", type=int, default=1, help="verified scrolls to the next post (default 1)"
    )
    parser.add_argument("--seconds", type=float, default=240, help="Phone session deadline")
    return parser.parse_args()


def main():
    args = parse_args()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_dir = paths.evidence_root() / f"{stamp}-{args.serial}-{args.platform}-{args.workflow}"
    run_dir.mkdir(parents=True)
    recorder = Recorder(run_dir, new_record(args, run_dir))
    if not run_doctor(args.serial, args.platform, run_dir):
        recorder.record["error"] = "doctor refused; see doctor.txt"
        recorder.save()
        print(f"\nRefused by doctor. Evidence: {run_dir}")
        return 2
    passed = drive(args, run_dir, recorder)
    recorder.record["passed"] = passed
    recorder.record["finished"] = datetime.now(timezone.utc).isoformat()
    recorder.save()
    print(f"\n{'PASSED' if passed else 'FAILED'}: evidence in {run_dir}")
    if recorder.record["error"]:
        print(recorder.record["error"])
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
