"""The coverage evaluator of a Reddit soak: the gates a soak must pass, and what it reached.

The gates are those of the Reddit plan's whole-platform release: the soak browsed for its
duration, one hour by default, it stopped nowhere it could not handle, its session cleaned up,
gave the phone its keyboard back and released its locks, and no round trip was left with the
account possibly changed. What the soak reached (its feeds, media types, skipped items and the
outcome of each operation) is reported and gates nothing, as rare content may not show in an hour.

It reads the `run.json` of a soak run of `scripts/eval/reddit_validation.py`:

    python -m scripts.eval.reddit_coverage RUN_FOLDER/run.json
"""

import argparse
import json
from collections import Counter
from pathlib import Path

SOAK_SECONDS = 3600
FEEDS = ("home", "search", "subreddit")
MEDIA_TYPES = ("text", "image", "album", "video", "link")
VISITS = ("read_more", "inspect_thread", "inspect_profile", "inspect", "copy_link")
ROUND_TRIPS = ("vote", "save", "join", "not_interested")
OPERATIONS = (*ROUND_TRIPS, *VISITS, "watch")
SESSION_CHECKS = ("cleanup", "keyboard_restored", "locks_released")


def evaluate(record, *, minimum_seconds=SOAK_SECONDS):
    """The soak's verdict on its gates, and the coverage it reached."""
    steps = record["steps"]
    posts = [step for step in steps if "operation" in step]
    soak = next((step for step in steps if step["step"] == "soak"), {})
    gates = {
        "duration": soak.get("seconds", 0) >= minimum_seconds,
        "no_unhandled_stop": record["failure"] is None,
        **{check: bool(record[check]) for check in SESSION_CHECKS},
        "no_pending_mutation": not any(map(left_pending, posts)),
    }
    coverage = coverage_of(steps, posts, soak)
    return {
        "passed": all(gates.values()),
        "minimum_seconds": minimum_seconds,
        "gates": gates,
        "coverage": coverage,
        "not_reached": not_reached(posts),
    }


def left_pending(post):
    """A round trip that did not end may have left the account changed."""
    return post["operation"] in ROUND_TRIPS and post["status"] != "passed"


def coverage_of(steps, posts, soak):
    return {
        "rotations": soak.get("rotations", 0),
        "posts": dict(Counter(post["feed"] for post in posts)),
        "media_types": dict(Counter(post["media_type"] for post in posts)),
        "caption_types": dict(Counter(post["caption_type"] for post in posts)),
        "skipped": dict(Counter(kind for post in posts for kind in post["skipped"])),
        "operations": {
            name: dict(
                Counter(
                    post.get("outcome", post["status"])
                    for post in posts
                    if post["operation"] == name
                )
            )
            for name in OPERATIONS
        },
        "recoveries": {
            "after_failure": sum("recovered_from" in step for step in steps),
            "planned": sum(
                step["step"].endswith("-recover") and step["status"] == "passed"
                for step in steps
            ),
        },
        "visits_landing_elsewhere": sum(
            post.get("returned") in {"other_post", "off_feed"} for post in posts
        ),
        "ambiguous_titles": sum(
            post.get("title_split") == "ambiguous" for post in posts
        ),
    }


def not_reached(posts):
    """What no post of the soak showed or verified, named `<kind>:<value>`."""
    verified = {
        post["operation"] for post in posts if post.get("outcome") == "verified"
    }
    shown = {
        "feed": {post["feed"] for post in posts},
        "media": {post["media_type"] for post in posts},
        "operation": verified,
    }
    wanted = {"feed": FEEDS, "media": MEDIA_TYPES, "operation": OPERATIONS}
    return [
        f"{kind}:{value}"
        for kind, values in wanted.items()
        for value in values
        if value not in shown[kind]
    ]


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("run_log", type=Path, help="The run.json of a soak run.")
    parser.add_argument("--minimum-seconds", type=int, default=SOAK_SECONDS)
    args = parser.parse_args()
    record = json.loads(args.run_log.read_text(encoding="utf-8"))
    report = evaluate(record, minimum_seconds=args.minimum_seconds)
    print(json.dumps(report, indent=2))
    raise SystemExit(not report["passed"])


if __name__ == "__main__":
    main()
