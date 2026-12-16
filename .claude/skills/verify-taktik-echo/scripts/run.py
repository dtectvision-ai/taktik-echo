#!/usr/bin/env python3
"""Summarize one evidence run, either a drive.py run or a persona-engine persona run.

    run.py 20261214T142554Z-<serial>-facebook-home
    run.py RUN --steps            # each gesture or tap and the hierarchy read that followed it
    run.py RUN --posts            # per read: shared-post headers, stage and tile count
    run.py --latest [facebook]    # the newest run under either evidence root
    run.py --find-sha SHA         # the capture with this sha256, or fixture:NAME's source capture

RUN is a run directory or its name under either evidence root. The summary shows passed, the
last error line, cleanup, still_different, the action census and the checkpoints with their app.
"""

import argparse
import hashlib
import json
import sys

from lxml import etree

import evidence


def last_line(text):
    lines = [line for line in (text or "").splitlines() if line.strip()]
    return lines[-1] if lines else None


def summary(run):
    record = evidence.result(run)
    persona = evidence.is_persona(run)
    print(f"run: {run}")
    if persona:
        print(
            f"kind: persona run {record.get('persona')} on {record.get('platform')}, taktik pin {str(record.get('taktik_pin'))[:9]}"
        )
    else:
        print(
            f"kind: drive run {record.get('platform')} {record.get('workflow')}, advances {record.get('advances')}"
        )
    print(
        f"revision: {str(record.get('revision'))[:9]} on {record.get('branch')}, dirty paths {record.get('dirty_paths', '?')}"
    )
    print(f"passed: {record.get('passed')}")
    print(f"error: {last_line(record.get('error'))}")
    if persona:
        log = (
            (run / "command.log").read_text(encoding="utf-8", errors="replace")
            if (run / "command.log").exists()
            else ""
        )
        failures = [
            line for line in log.splitlines() if "fail" in line.lower() or "error" in line.lower()
        ]
        print(f"exit code: {record.get('exit_code')}, violations: {record.get('violations')}")
        print(f"last failure in command.log: {failures[-1] if failures else None}")
    print(f"cleanup: {record.get('cleanup')}")
    print(f"still_different: {record.get('still_different')}")
    print(f"action census: {record.get('action_census')}")
    if persona:
        print(f"device census: {record.get('device_census')}")
    else:
        hierarchies = sum(1 for read in record.get("reads", []) if read.get("file"))
        print(
            f"reads: {hierarchies} hierarchies, inputs: {len(record.get('inputs', []))}, observations: {len(record.get('observations', []))}"
        )
        for checkpoint in record.get("checkpoints", []):
            print(
                f"  {checkpoint['png'][:2]} {checkpoint['label']:14} {checkpoint.get('app', '(app not recorded)')}"
            )
        return
    captures = evidence.checkpoints(run)
    print(
        f"phone captures: {len(captures)}, {captures[0][1] if captures else '-'} .. {captures[-1][1] if captures else '-'}"
    )


def short(value):
    try:
        return f"{float(value):g}"
    except ValueError:
        return value[:20]


def steps(run):
    if evidence.is_persona(run):
        for _, stem, png, xml in evidence.checkpoints(run):
            print(
                f"{stem}{'' if xml.exists() else ' (no xml)'}{'' if png.exists() else ' (no png)'}"
            )
        return
    record = evidence.result(run)
    reads = [read for read in record["reads"] if read.get("file")]
    for entry in record["inputs"]:
        if entry["call"] not in {"gesture", "tap", "drag", "command"}:
            continue
        after = next((read["file"] for read in reads if read["at"] > entry["at"]), None)
        extra = " ".join(f"{k}={short(v)}" for k, v in entry["kwargs"].items() if k != "exclude")
        print(
            f"{entry['call']:8} {' '.join(a.strip(chr(39)) for a in entry['args'])} {extra} [{entry['status']}] -> {after}"
        )


def post_digest(path):
    """Shared-post headers ('A ▶ B' rows), the stage they show, and unlabeled image tiles."""
    root = etree.parse(str(path)).getroot()
    nodes = list(root.iter("node"))
    label = [(n, n.get("content-desc") or n.get("text") or "") for n in nodes]
    headers = [(n, text) for n, text in label if "▶" in text]
    if not headers and not any(text == "Buy" for _, text in label):
        return None
    recycler = root.xpath('.//node[@class="androidx.recyclerview.widget.RecyclerView"]')
    top = recycler[0].get("bounds").split(",")[1].split("]")[0] if recycler else None
    held = any(
        text.endswith("profile picture") and n.get("bounds").split(",")[1].split("]")[0] == top
        for n, text in label
    )
    tiles = sum(
        1
        for n, text in label
        if n.get("class") == "android.widget.ImageView"
        and n.get("clickable") == "true"
        and not text
    )
    stage = "both headers" if len(headers) >= 2 else "outer name gone" if headers else "tail only"
    stage += ", top held" if held else ""
    names = [
        f"{n.get('bounds').split('][')[0]}] {text.replace(chr(0x200E), '').replace(chr(0xFE0E), '').strip()[:28]}"
        for n, text in headers[:2]
    ]
    return stage, tiles, names


def posts(run):
    files = (
        sorted((run / "phone").glob("*.xml"))
        if evidence.is_persona(run)
        else sorted((run / "reads").glob("*.xml"))
    )
    stages = []
    for path in files:
        digest = post_digest(path)
        if digest:
            stage, tiles, names = digest
            stages.append(stage)
            print(f"{path.name}: {stage}; tiles {tiles}; headers {names}")
    print(f"stages: {sorted(set(stages))}")


def find_sha(sha):
    if sha.startswith("fixture:"):
        fixture = evidence.dump(sha)
        sha = json.loads((fixture.parent / "manifest.json").read_text())["files"][fixture.name][
            "source_sha256"
        ]
        print(f"{fixture.name} source_sha256 {sha}")
    found = [
        path
        for root in evidence.roots()
        if root.is_dir()
        for path in sorted(root.rglob("*.xml"))
        if hashlib.sha256(path.read_bytes()).hexdigest() == sha
    ]
    for path in found:
        print(path)
    return 0 if found else 1


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("run", nargs="?", help="run directory or its name under an evidence root")
    parser.add_argument("--steps", action="store_true")
    parser.add_argument("--posts", action="store_true")
    parser.add_argument(
        "--latest", nargs="?", const="", metavar="PLATFORM", help="use the newest run"
    )
    parser.add_argument("--find-sha", metavar="SHA")
    args = parser.parse_args()
    if args.find_sha:
        return find_sha(args.find_sha)
    if args.latest is not None:
        found = evidence.runs(args.latest or None)
        if not found:
            raise SystemExit(f"No runs under {evidence.roots()}")
        run = found[-1]
    elif args.run:
        run = evidence.run_dir(args.run)
    else:
        parser.error("give RUN, --latest or --find-sha")
    if args.steps:
        steps(run)
    elif args.posts:
        posts(run)
    else:
        summary(run)
    return 0


if __name__ == "__main__":
    sys.exit(main())
