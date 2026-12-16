#!/usr/bin/env python3
"""Read hierarchy dumps with Taktik's own screen reader and print what it sees, offline.

    screen.py RUN:0062 RUN:0064                      # this checkout's working tree
    screen.py --ref 0bfc422a8 RUN:0062 RUN:0064      # the code at a commit
    screen.py --compare de6a0de2d 855196303 -- a.xml b.xml
    screen.py --json fixture:home-shared-tall-0

Dumps are paths, RUN:NNNN, RUN:NAME or fixture:NAME (see evidence.py). For each dump it prints
the kind, viewport, feed top, overlays, scroll regions, posts, navigation modules and the region
scroll_region would gesture in, or its refusal. For each consecutive pair it prints
landmark_motion, motion and shared_content_changed. The code always runs in a child process of
the checkout's .venv with the chosen taktik first on sys.path, and the path it ran is printed.
--ref code is extracted with git archive into ~/.cache/verify-taktik-echo/code/<sha>.
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import evidence
import paths

ABSENT = "absent at this ref"


def screen_size(xml):
    """Width and height of the dump's top-level windows."""
    from lxml import etree

    root = etree.fromstring(xml.encode())
    corners = [
        [int(v) for v in node.get("bounds").replace("][", ",").strip("[]").split(",")][2:]
        for node in root
        if node.get("bounds")
    ]
    return max(c[0] for c in corners), max(c[1] for c in corners)


def attempt(call, *args):
    try:
        return call(*args)
    except Exception as error:
        return f"{type(error).__name__}: {error}"


def facebook_reader():
    from taktik.core.social_media.facebook.services.browsing import navigation
    from taktik.core.social_media.facebook.ui.screen import read_screen

    def read(xml, size):
        screen = read_screen(xml, size)
        posts = [
            {
                "author": post.author_display_name,
                "observable": getattr(post, "observable", ABSENT),
                "shared": bool(getattr(post, "shared_identity", None)),
                "navigation_key": list(post.navigation_key[:2])
                if getattr(post, "navigation_key", None)
                else None,
                "bounds": post.bounds,
                "author_bounds": post.author.bounds if post.author else None,
                "inset": getattr(post, "embedded_bounds", ABSENT),
                "container": getattr(post, "shared_scroll_bounds", ABSENT),
            }
            for post in screen.posts
        ]
        modules = [
            {
                "key": list(module.key[:2]),
                "owner": module.owner,
                "spans": [[span.text[:24], span.bounds] for span in module.spans],
            }
            for module in getattr(screen, "navigation_modules", [])
        ]
        try:
            scroll = {"region": navigation.scroll_region(screen)[0]}
        except Exception as error:
            scroll = {"refused": f"{type(error).__name__}: {error}"}
        reading = {
            "kind": screen.kind,
            "viewport": screen.viewport,
            "feed_top": attempt(navigation.feed_top, screen) if screen.viewport else None,
            "overlays": screen.overlays,
            "scroll_regions": screen.scroll_regions,
            "posts": posts,
            "modules": modules,
            "scroll": scroll,
        }
        return screen, reading

    def pair(before, after):
        return {
            name: attempt(getattr(navigation, name), before, after)
            if hasattr(navigation, name)
            else ABSENT
            for name in ("landmark_motion", "motion", "shared_content_changed")
        }

    return read, pair


READERS = {"facebook": facebook_reader}


def analyze(files, platform):
    """Runs inside the child process, with the requested taktik first on sys.path."""
    import taktik

    read, pair = READERS[platform]()
    dumps, screens = [], []
    for file in files:
        xml = Path(file).read_text(encoding="utf-8")
        try:
            screen, reading = read(xml, screen_size(xml))
        except Exception as error:
            screen, reading = None, {"unreadable": f"{type(error).__name__}: {error}"}
        dumps.append({"file": file, **reading})
        screens.append(screen)
    pairs = [
        {
            "from": dumps[i]["file"],
            "to": dumps[i + 1]["file"],
            **(
                pair(screens[i], screens[i + 1])
                if screens[i] and screens[i + 1]
                else dict.fromkeys(
                    ("landmark_motion", "motion", "shared_content_changed"),
                    "unreadable",
                )
            ),
        }
        for i in range(len(dumps) - 1)
    ]
    return {"code": taktik.__file__, "dumps": dumps, "pairs": pairs}


def code_at(ref):
    """(directory holding taktik/ at ref, commit sha), extracted once per sha outside the repo."""
    repo = paths.main_checkout()
    sha = subprocess.check_output(
        ["git", "-C", str(repo), "rev-parse", "--verify", f"{ref}^{{commit}}"],
        text=True,
    ).strip()
    cache = (
        Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
        / "verify-taktik-echo"
        / "code"
    )
    target = cache / sha
    if not (target / "taktik").is_dir():
        cache.mkdir(parents=True, exist_ok=True)
        staging = Path(tempfile.mkdtemp(dir=cache))
        archive = subprocess.Popen(
            ["git", "-C", str(repo), "archive", sha, "taktik"], stdout=subprocess.PIPE
        )
        subprocess.run(["tar", "-x", "-C", str(staging)], stdin=archive.stdout, check=True)
        if archive.wait():
            raise SystemExit(f"git archive {sha} taktik failed")
        staging.rename(target)
    return target, sha


def evaluate(ref, files, platform):
    code, sha = (paths.CHECKOUT, "working tree") if ref is None else code_at(ref)
    python = paths.main_checkout() / ".venv/bin/python"
    output = subprocess.run(
        [
            str(python),
            __file__,
            "--code",
            str(code),
            "--platform",
            platform,
            *map(str, files),
        ],
        check=True,
        capture_output=True,
        text=True,
        cwd="/",
    ).stdout
    data = json.loads(output)
    if not data["code"].startswith(str(code) + "/"):
        raise SystemExit(f"{ref or 'working tree'} ran {data['code']}, not code under {code}")
    return {"ref": ref or "working tree", "sha": sha, **data}


def fmt(value):
    if isinstance(value, list) and len(value) == 4 and all(isinstance(v, int) for v in value):
        return "(" + ", ".join(map(str, value)) + ")"
    if isinstance(value, list):
        return "[" + ", ".join(fmt(v) for v in value) + "]"
    return str(value)


def scroll_verdict(dump):
    if "unreadable" in dump:
        return f"unreadable: {dump['unreadable']}"
    scroll = dump["scroll"]
    return (
        f"region {fmt(scroll['region'])}" if "region" in scroll else f"refuses: {scroll['refused']}"
    )


def print_full(result):
    print(
        f"code: {result['code']} ({result['ref']}{'' if result['sha'] == result['ref'] else ' = ' + result['sha']})"
    )
    for dump in result["dumps"]:
        print(f"\n{Path(dump['file']).name}")
        if "unreadable" in dump:
            print(f"  unreadable: {dump['unreadable']}")
            continue
        for key in ("kind", "viewport", "feed_top", "overlays", "scroll_regions"):
            print(f"  {key}: {fmt(dump[key])}")
        for post in dump["posts"]:
            print(
                f"  post {post['author']!r} observable={post['observable']} shared={post['shared']} "
                f"nav={post['navigation_key']} bounds={fmt(post['bounds'])} author={fmt(post['author_bounds'])} "
                f"inset={fmt(post['inset'])} container={fmt(post['container'])}"
            )
        for module in dump["modules"]:
            spans = ", ".join(f"{text!r} {fmt(bounds)}" for text, bounds in module["spans"][:4])
            print(f"  module {module['key']} owner={module['owner']} spans: {spans}")
        print(f"  scroll: {scroll_verdict(dump)}")
    for pair in result["pairs"]:
        print(
            f"\n{Path(pair['from']).name} -> {Path(pair['to']).name}: landmark_motion={pair['landmark_motion']} "
            f"motion={pair['motion']} shared_content_changed={pair['shared_content_changed']}"
        )


def print_verdicts(results):
    for result in results:
        print(
            f"code: {result['code']} ({result['ref']}{'' if result['sha'] == result['ref'] else ' = ' + result['sha']})"
        )
    for index, dump in enumerate(results[0]["dumps"]):
        for result in results:
            print(
                f"{result['ref']:>12}  {Path(dump['file']).name}: {scroll_verdict(result['dumps'][index])}"
            )
    for index, pair in enumerate(results[0]["pairs"]):
        for result in results:
            other = result["pairs"][index]
            print(
                f"{result['ref']:>12}  {Path(pair['from']).name} -> {Path(pair['to']).name}: "
                f"motion={other.get('motion')} landmark_motion={other.get('landmark_motion')}"
            )


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("dumps", nargs="+", help="path, RUN:NNNN, RUN:NAME or fixture:NAME")
    parser.add_argument("--platform", default="facebook", choices=sorted(READERS))
    which = parser.add_mutually_exclusive_group()
    which.add_argument(
        "--ref",
        help="evaluate with the code at this git ref instead of the working tree",
    )
    which.add_argument(
        "--compare", nargs="+", metavar="REF", help="one verdict line per dump per ref"
    )
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    parser.add_argument("--code", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.code:
        sys.path.insert(0, args.code)
        print(json.dumps(analyze(args.dumps, args.platform), default=str, ensure_ascii=False))
        return 0
    files = [evidence.dump(ref) for ref in args.dumps]
    results = [evaluate(ref, files, args.platform) for ref in (args.compare or [args.ref])]
    if args.json:
        print(json.dumps(results if args.compare else results[0], indent=2, ensure_ascii=False))
    elif args.compare:
        print_verdicts(results)
    else:
        print_full(results[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
