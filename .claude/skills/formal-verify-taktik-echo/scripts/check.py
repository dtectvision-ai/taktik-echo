#!/usr/bin/env python3
"""Exhaustively check the real Instagram `act()` against its engagement-safety properties.

Run from the checkout root with the checkout's virtualenv:

    .venv/bin/python .claude/skills/formal-verify-taktik-echo/scripts/check.py

Exit 0: no violation outside known_findings.json and no modeling gap.
Exit 1: a new violation (a finding, or a regression).
Exit 2: a modeling gap (the code reached a device call the model does not describe, or the depth bound).
"""

import argparse
import functools
import itertools
import json
import multiprocessing
import os
import sys
import tempfile
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

sys.dont_write_bytecode = True  # Keep the skill folder free of __pycache__.
SCRIPTS = Path(__file__).resolve().parent
KNOWN_FINDINGS = SCRIPTS.parent / "known_findings.json"
ACTIONS = ("like", "save", "follow", "unfollow", "not_interested")
REQUEST = {
    "like": ("observed post", "liked", True),
    "save": ("observed post", "saved", True),
    "follow": ("author name_1", "following", True),
    "unfollow": ("author name_1", "following", False),
    "not_interested": ("observed post", "hidden", True),
}


def import_taktik(repo):
    if str(repo) in sys.path:
        return
    # Keep any accidental data-folder access away from the operator's real data.
    os.environ.setdefault(
        "TAKTIK_DATA_DIR", tempfile.mkdtemp(prefix="formal-verify-taktik-")
    )
    sys.path.insert(0, str(repo))
    sys.path.insert(0, str(SCRIPTS))
    from loguru import logger

    import taktik

    logger.remove()
    if Path(taktik.__file__).resolve().parents[1] != repo:
        sys.exit(f"taktik imports from {taktik.__file__}, not from {repo}")


@dataclass(frozen=True)
class Config:
    action: str
    liked: bool
    saved: bool
    following: bool
    inline_follow: bool
    profile_workflow: bool

    def describe(self):
        return (
            f"act({self.action!r}) on name_1's framed feed post; "
            f"liked={self.liked}, saved={self.saved}, following name_1={self.following}, "
            f"inline Follow button={'shown' if self.inline_follow else 'absent'}, "
            f"enabled workflows={['home', 'profile'] if self.profile_workflow else ['home']}"
        )


def configs(actions):
    for action in actions:
        profile_options = (False, True) if action == "unfollow" else (False,)
        for liked, saved, following, inline, profile in itertools.product(
            (False, True), (False, True), (False, True), (False, True), profile_options
        ):
            yield Config(action, liked, saved, following, inline, profile)


@dataclass
class Outcome:
    kind: str
    status: str = ""
    message: str = ""


def run_act(config, choices, repo, disturbances):
    from explorer import BoundReached
    from instagram_world import FakeBackend, OutsideModel, Post, World

    from taktik.core.shared.browsing import PostObservation
    from taktik.core.shared.phone_interaction import InteractionError, Phone
    from taktik.core.social_media.instagram.services.browsing.browser import Instagram

    world = World(
        choices,
        following=config.following,
        inline_follow=config.inline_follow,
        disturbances_left=disturbances,
        repo=repo,
        observed=Post("observed", "name_1", config.liked, config.saved),
        next_post=Post("next", "other_user"),
    )
    phone = Phone(FakeBackend(world), seed=0, clock=lambda: 0.0, sleep=lambda _: None)
    workflows = ["home", "profile"] if config.profile_workflow else ["home"]
    app = Instagram(phone, workflows, scroll=UnmodeledScroll())
    view = app._view()
    # The fields Instagram.observe() hands the caller; observe itself also captures frames.
    observation = PostObservation(view.username, view.caption, view.identity, "home")
    world.quiet = False
    try:
        app.act(config.action, observation)
        outcome = Outcome("returned")
    except InteractionError as error:
        outcome = Outcome("raised", str(error.result.status), str(error))
    except KeyboardInterrupt as error:
        outcome = Outcome("cancelled", message=str(error))
    except OutsideModel as error:
        outcome = Outcome("outside model", message=str(error))
    except BoundReached as error:
        outcome = Outcome("bound reached", message=str(error))
    except Exception as error:  # noqa: BLE001 - a crash is an outcome to judge, not to hide.
        outcome = Outcome("crashed", message=f"{type(error).__name__}: {error}")
    return world, outcome


class UnmodeledScroll:
    """HomeScroll drives its own gestures; reaching it means leaving the modeled scope."""

    def __getattr__(self, name):
        from instagram_world import OutsideModel

        raise OutsideModel(f"Instagram.scroll.{name}")


@dataclass(frozen=True)
class Violation:
    prop: str
    signature: str


def violations(config, world, outcome):
    from instagram_world import COMMIT_CONTROLS, CONFIRMATIONS

    found = []
    commits = [t for t in world.taps if t.control in COMMIT_CONTROLS]
    landed = [t for t in commits if t.possibly_landed]
    if landed and outcome.kind == "raised" and outcome.status == "failed":
        found.append(
            Violation(
                "P1",
                f"{config.action}: reports FAILED after a {landed[0].control} tap may have landed: {outcome.message}",
            )
        )
    attempts = [t for t in commits if t.control not in CONFIRMATIONS]
    for earlier, later in itertools.pairwise(attempts):
        if earlier.possibly_landed:
            found.append(
                Violation(
                    "P2",
                    f"{config.action}: taps {later.control} {later.label!r} after a {earlier.control} {earlier.label!r} tap may have landed",
                )
            )
            break
    subject, attribute, wanted = REQUEST[config.action]
    for effect in world.effects:
        if (effect.subject, effect.attribute, effect.after) != (
            subject,
            attribute,
            wanted,
        ):
            found.append(
                Violation(
                    "P3",
                    f"{config.action}: changes {effect.subject} {effect.attribute} {effect.before}->{effect.after}",
                )
            )
    if (
        outcome.kind == "returned"
        and current_value(world, subject, attribute) != wanted
    ):
        found.append(
            Violation(
                "P4",
                f"{config.action}: returns success while {subject} {attribute} is {current_value(world, subject, attribute)}",
            )
        )
    return found


def current_value(world, subject, attribute):
    if subject.startswith("author"):
        return world.following
    return getattr(world.observed, attribute)


def narrate(config, steps, outcome, world):
    lines = [f"  start: {config.describe()}"]
    for number, step in enumerate(steps, 1):
        answer = step.answer[0] if isinstance(step.answer, tuple) else step.answer
        lines.append(f"  {number:2}. {step.point}: {answer}")
    if outcome.kind == "returned":
        lines.append("  act() returns normally")
    else:
        lines.append(
            f"  act() {outcome.kind} {outcome.status} {outcome.message}".rstrip()
        )
    effects = ", ".join(
        f"{e.subject} {e.attribute} {e.before}->{e.after}" for e in world.effects
    )
    lines.append(f"  account changes: {effects or 'none'}")
    return "\n".join(lines)


def explore_config(config, repo, disturbances, depth):
    """Every run of one configuration: (violations, gaps, runs, deepest), each keyed to its shortest story."""
    import_taktik(repo)
    from explorer import explore

    shortest, gaps, outcomes = {}, {}, Counter()
    runs = deepest = 0
    holder = {}

    def run_once(choices):
        holder["world"], outcome = run_act(config, choices, repo, disturbances)
        return outcome

    for steps, outcome in explore(run_once, depth):
        runs += 1
        deepest = max(deepest, len(steps))
        world = holder["world"]
        outcomes[(config.action, f"{outcome.kind} {outcome.status}".strip())] += 1
        if outcome.kind in ("outside model", "bound reached"):
            found = {f"{config.action}: {outcome.kind}: {outcome.message}": None}
        else:
            found = {
                (v.prop, v.signature): None for v in violations(config, world, outcome)
            }
        for key in found:
            target = gaps if isinstance(key, str) else shortest
            if key not in target or len(steps) < target[key][0]:
                target[key] = (len(steps), narrate(config, steps, outcome, world))
    return shortest, gaps, runs, deepest, outcomes


def keep_shortest(into, found):
    for key, story in found.items():
        if key not in into or story[0] < into[key][0]:
            into[key] = story


def explore_all(args, repo):
    shortest, gaps, stats, outcomes = {}, {}, Counter(), Counter()
    work = functools.partial(
        explore_config, repo=repo, disturbances=args.disturbances, depth=args.depth
    )
    with multiprocessing.Pool(args.jobs) as pool:
        for found, found_gaps, runs, deepest, found_outcomes in pool.imap_unordered(
            work, list(configs(args.action or ACTIONS))
        ):
            keep_shortest(shortest, found)
            keep_shortest(gaps, found_gaps)
            outcomes.update(found_outcomes)
            stats["configurations"] += 1
            stats["runs"] += runs
            stats["max depth"] = max(stats["max depth"], deepest)
    return shortest, gaps, stats, outcomes


def git_revision(repo):
    import subprocess

    head = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "--short", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    dirty = subprocess.run(
        ["git", "-C", str(repo), "status", "--porcelain", "--", "taktik"],
        capture_output=True,
        text=True,
        check=False,
    )
    return head.stdout.strip() + (
        " with uncommitted taktik/ changes" if dirty.stdout.strip() else ""
    )


def load_known():
    if not KNOWN_FINDINGS.exists():
        return {}
    return {
        (f["property"], f["signature"]): f
        for f in json.loads(KNOWN_FINDINGS.read_text())
    }


def report(shortest, gaps, stats, outcomes, args):
    known = {} if args.strict else load_known()
    new = sorted(k for k in shortest if k not in known)
    seen_known = sorted(k for k in shortest if k in known)
    print(
        f"explored {stats['runs']} runs over {stats['configurations']} configurations "
        f"(disturbances<={args.disturbances}, deepest run {stats['max depth']} choices)"
    )
    for action in sorted({a for a, _ in outcomes}):
        tally = ", ".join(
            f"{kind}: {n}" for (a, kind), n in sorted(outcomes.items()) if a == action
        )
        print(f"  act({action!r}) outcomes: {tally}")
    for key in seen_known:
        print(f"\nKNOWN FINDING {key[0]} {key[1]}\n  ({known[key]['note']})")
        if args.verbose:
            print(shortest[key][1])
    for key in new:
        print(f"\nNEW VIOLATION {key[0]} {key[1]}\n{shortest[key][1]}")
    for key, (_, story) in sorted(gaps.items()):
        print(f"\nMODEL GAP {key}\n{story}")
    stale = sorted(
        k
        for k in known
        if k not in shortest and (not args.action or k[1].split(":")[0] in args.action)
    )
    for key in stale:
        print(
            f"\nKNOWN FINDING NO LONGER REPRODUCES {key[0]} {key[1]} (remove it from known_findings.json)"
        )
    if gaps:
        return 2
    if new:
        return 1
    print("\nPASS: no violation outside known_findings.json")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--action", action="append", choices=ACTIONS, help="limit to these actions"
    )
    parser.add_argument(
        "--disturbances", type=int, default=1, help="external screen changes per run"
    )
    parser.add_argument(
        "--depth", type=int, default=120, help="environment choices per run"
    )
    parser.add_argument(
        "--strict", action="store_true", help="treat known findings as failures"
    )
    parser.add_argument(
        "--verbose", action="store_true", help="print counterexamples of known findings"
    )
    parser.add_argument(
        "--jobs", type=int, default=os.cpu_count(), help="parallel worker processes"
    )
    parser.add_argument(
        "--repo", type=Path, default=Path.cwd(), help="checkout to verify"
    )
    args = parser.parse_args()
    repo = args.repo.resolve()
    import_taktik(repo)
    print(f"verifying {repo} at {git_revision(repo)}")
    sys.exit(report(*explore_all(args, repo), args))


if __name__ == "__main__":
    main()
