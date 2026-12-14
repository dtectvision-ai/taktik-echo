"""The one driver of every Reddit device run: the foundation run of milestone 1, the Home run of
milestone 2, the community and search run of milestone 3, the inspection run of milestone 4, the
engagement run of milestone 5, and the mixed soak of milestone 6.

A run owns the phone through one capture session of the pinned build
(`scripts/lab/reddit_capture.py`) and plays one workflow as named steps. Every step is logged with
its outcome and a screenshot. The first failed step ends the run as failed: no later step runs,
the Home snapshot included. After the session, the run checks its cleanup, the phone's keyboard
and the released locks, and writes `run.json` next to the capture record.

The log names no account and holds no post text; screenshots and hierarchies show real posts and
stay in the run folder, under ignored local storage. The inspection run also snapshots each screen
a visit read, right before the visit leaves it, and keeps the media frames it captured there.
The engagement run changes the account's votes, saves, memberships and feed only in round trips
that end on the state they started from, and snapshots each state on the way. The soak
(`scripts/eval/reddit_soak.py`) browses the community, the search and Home in turn for an hour,
with one inspection or round trip on each post, and `scripts/eval/reddit_coverage.py` evaluates its
log into `run.json` as `soak`.

Device-specific values come from the ignored local JSON file that
`scripts/lab/controller_reservations.LocalConfig` reads.

Run from the repository root:

    python -m scripts.eval.reddit_validation --config LOCAL.json --output RUN_FOLDER
    python -m scripts.eval.reddit_validation --config LOCAL.json --workflow home --output RUN_FOLDER
    python -m scripts.eval.reddit_validation --config LOCAL.json --workflow subreddit-search \
        --community cats --query cats --output RUN_FOLDER
    python -m scripts.eval.reddit_validation --config LOCAL.json --workflow inspection \
        --community cats --query cats --output RUN_FOLDER
    python -m scripts.eval.reddit_validation --config LOCAL.json --workflow engagement \
        --community cats --query "cat advice" --output RUN_FOLDER
    python -m scripts.eval.reddit_validation --config LOCAL.json --workflow soak \
        --community cats --query "cat advice" --seconds 5400 --output RUN_FOLDER
"""

import argparse
import json
import shutil
import time
from collections.abc import Callable
from contextlib import ExitStack, contextmanager
from functools import partial
from pathlib import Path
from typing import NamedTuple

from scripts.eval import reddit_coverage
from scripts.eval.device_run import (
    DeviceRun,
    default_keyboard,
    expect,
    keyboard_restored,
)
from scripts.eval.reddit_soak import SOAK, SOAK_POSTS, SOAK_SECONDS, Soak, soak
from scripts.eval.reddit_steps import (
    MEDIA,
    REDDIT,
    hide_round_trip,
    join_round_trip,
    logged_post,
    save_round_trip,
    select_keyboard,
    send_reddit_away,
    vote_round_trip,
)
from scripts.lab import reddit_capture
from scripts.lab.controller_reservations import LocalConfig, check_reservations
from scripts.lab.pinned_capture import SessionOutcome, cleanup_record
from taktik.core.shared.browsing import FeedEmpty
from taktik.core.shared.phone_interaction import ForegroundApp, Phone, Status
from taktik.core.shared.phone_interaction.host import device_details
from taktik.core.shared.phone_interaction.locks import device_lock, exclusive
from taktik.core.social_media.reddit.services.browsing import inspection as visits
from taktik.core.social_media.reddit.services.browsing.browser import RedditBrowser
from taktik.core.social_media.reddit.ui.screen import read_screen

HOME_POLLS = 40
POLL_SECONDS = 1.5
ADVANCES = 12
REPORTS = {
    "read-more": "text_inspection",
    "thread": "thread_inspection",
    "profile": "profile_inspection",
    "search-read-more": "text_inspection",
}
VIDEO_FRAMES = 3
FRAME_SECONDS = 1.0
# Budgets that reach past the first screens of a long thread, where its rarer rows show: rows of
# more replies and collapsed comments.
THREAD_POSTS = 60
THREAD_SCROLLS = 16
# A quoted made-up word: Reddit's search corrects a bare one into results.
EMPTY_QUERY = '"xqzvjkwpfhqzbt"'


class Targets(NamedTuple):
    """What the community and search run browses."""

    community: str = "cats"
    query: str = "cats"
    empty_query: str = EMPTY_QUERY


TARGETS = Targets()


class AdbHost:
    """Read-only adb questions asked outside the session."""

    def __init__(self):
        self.adb = shutil.which("adb")

    def device(self, serial):
        properties, app_version = device_details(self.adb, serial, REDDIT["package"])
        return {**properties, "app_version": app_version}

    def keyboard(self, serial):
        return default_keyboard(serial)


class RedditRun(DeviceRun):
    """The steps of one workflow on an open capture session."""

    def __init__(
        self,
        capture,
        steps,
        *,
        account=None,
        advances=ADVANCES,
        targets=TARGETS,
        soak=SOAK,
    ):
        super().__init__(capture.phone, capture.output, steps)
        self.capture = capture
        self.account = account
        self.advances = advances
        self.targets = targets
        self.soak = soak


def launch_reddit(phone):
    phone.command("launch", (REDDIT["package"], REDDIT["activity"])).require()
    return {"activity": REDDIT["activity"]}


def home_posts(phone):
    screen = read_screen(phone.read("hierarchy"), phone.read("size"))
    return sum(item.kind == "post" for item in screen.items)


def home_state(phone):
    app = phone.foreground_app()
    in_front = app == ForegroundApp(REDDIT["package"], REDDIT["activity"])
    posts = home_posts(phone) if in_front else 0
    return {"foreground": app.package, "posts": posts}


def wait_for_home(phone):
    """Home is ready once Reddit's launcher activity is in front and its feed shows a post."""
    state = home_state(phone)
    polls = 1
    while not state["posts"] and polls < HOME_POLLS:
        phone.wait(POLL_SECONDS, purpose="readiness")
        state = home_state(phone)
        polls += 1
    state["polls"] = polls
    expect(state["posts"], f"Home showed no post within {HOME_POLLS} polls.", **state)
    return state


def snapshot_home(capture):
    return {"stem": capture.snapshot("home")}


def foundation(run):
    """From a stopped app to the Home feed, read-only: no tap, no gesture, no text."""
    run.step(
        "stop",
        lambda: send_reddit_away(run.phone, "stop", REDDIT["package"], "the stop"),
    )
    run.step("launch", lambda: launch_reddit(run.phone))
    run.step("home", lambda: wait_for_home(run.phone))
    run.step("snapshot", lambda: snapshot_home(run.capture))


def home(run):
    """Verify the account, browse the For You feed read-only, then recover after leaving it."""
    reddit = RedditBrowser(run.phone, {"home"})
    run.step("start", lambda: reddit.start(run.account, "home"))
    run.step("observe", lambda: logged_post(reddit.observe()))
    for number in range(1, run.advances + 1):
        run.step(f"advance-{number}", lambda: advanced(reddit))
    run.step(
        "leave",
        lambda: send_reddit_away(run.phone, "home", None, "the Home key"),
    )
    run.step("recover", lambda: recovered(reddit))


def advanced(reddit):
    reddit.advance()
    return logged_post(reddit.observe())


def recovered(reddit):
    reddit.recover()
    return logged_post(reddit.observe())


def subreddit_search(run):
    """Browse a community, then a search, read-only; recover the search after leaving Reddit, find
    a search empty, and end on Home, each feed reached by a transition."""
    reddit = RedditBrowser(run.phone, {"home", "search", "subreddit"})
    targets = run.targets
    select_keyboard(run)
    run.step("start", lambda: started(reddit, run.account, targets.community))
    browse(run, reddit, "advance")
    run.step("search", lambda: transitioned(reddit, "search", targets.query))
    browse(run, reddit, "search-advance")
    run.step(
        "leave",
        lambda: send_reddit_away(run.phone, "home", None, "the Home key"),
    )
    run.step("recover", lambda: recovered(reddit))
    run.step("empty-search", lambda: found_nothing(reddit, targets.empty_query))
    run.step("home", lambda: transitioned(reddit, "home"))


def browse(run, reddit, name):
    for number in range(1, run.advances + 1):
        run.step(f"{name}-{number}", lambda: advanced(reddit))


def started(reddit, account, community):
    reddit.start(account, "subreddit", community)
    return logged_post(reddit.observe())


def transitioned(reddit, workflow, target=""):
    reddit.transition(workflow, target)
    return logged_post(reddit.observe())


def found_nothing(reddit, query):
    """A search that finds nothing has no post to observe and none to advance to."""
    reddit.transition("search", query)
    return {"observe": empty(reddit.observe), "advance": empty(reddit.advance)}


def empty(operation):
    try:
        operation()
    except FeedEmpty:
        return "empty"
    expect(False, "The search showed a post where it should have found nothing.")


def inspection(run):
    """Inspect a post of a community, the first result of a search, then posts with media on
    Home, read-only: the full body, the comments, the author's profile and the copied link of the
    community's post, the full body of the result, frames of the first post with media, then of
    the next video post within the advances. Each visit must come back to the post it started from.
    """
    reddit = RedditBrowser(run.phone, {"home", "search", "subreddit"})
    select_keyboard(run)
    run.step("start", lambda: started(reddit, run.account, run.targets.community))
    for name, inspect, summary in (
        ("read-more", reddit.read_more, read_summary),
        (
            "thread",
            partial(
                reddit.inspect_thread,
                max_posts=THREAD_POSTS,
                max_scrolls=THREAD_SCROLLS,
            ),
            thread_summary,
        ),
        ("profile", reddit.visit_profile, profile_summary),
        ("copy-link", reddit.copy_link, link_summary),
    ):
        run.step(name, partial(inspected, run, name, reddit, inspect, summary))
    run.step("search", lambda: transitioned(reddit, "search", run.targets.query))
    run.step("search-read-more", lambda: result_read(run, reddit))
    run.step("home", lambda: transitioned(reddit, "home"))
    run.step("media", lambda: media_inspected(run, reddit))
    run.step("video", lambda: video_inspected(run, reddit))


def inspected(run, name, reddit, inspect, summary):
    """One visit from the selected post, which must come back to it and retain what it read."""
    observation = reddit.observe()
    with visit_snapshots(run, name):
        report = inspect(observation)
    returned = report.returned if name == "copy-link" else report["returned"]
    expect(returned == "same_post", f"{name} came back to {returned}.")
    later = reddit.observe()
    return {
        **logged_post(later),
        "retained": retained(later, name),
        **summary(report, observation),
    }


def retained(observation, name):
    if name == "copy-link":
        return observation.post_url is not None
    return REPORTS[name] in observation.post_context


@contextmanager
def visit_snapshots(run, name):
    """Snapshot the screen each visit read, right before the visit leaves it."""
    leave = visits.leave

    def snapshot_then_leave(app, source_key, *leaving):
        run.capture.snapshot(f"{name}-visit")
        return leave(app, source_key, *leaving)

    visits.leave = snapshot_then_leave
    try:
        yield
    finally:
        visits.leave = leave


def read_summary(report, observation):
    return {
        "feed_caption": observation.caption_type,
        "paragraphs": len(report["body"].split("\n")) if report["body"] else 0,
        "complete": report["complete"],
        "scrolls": report["scrolls"],
    }


def thread_summary(report, observation):
    kinds = [entry["kind"] for entry in report["comments"]]
    return {
        "entries": {kind: kinds.count(kind) for kind in sorted(set(kinds))},
        "depths": sorted({entry["depth"] for entry in report["comments"]} - {None}),
        "partial_comments": report["partial_comments"],
        "stopped": report["stopped"],
        "scrolls": report["scrolls"],
    }


def profile_summary(report, observation):
    shown = ("display_name", "karma", "contributions", "account_age", "active_in")
    return {
        "author_matched": report["username"].casefold()
        == observation.username.casefold(),
        "highlights": [name for name in shown if report[name]],
    }


def link_summary(link, observation):
    return {"link": "comments" if link.native_post_id else "share"}


def result_read(run, reddit):
    """The full body of the search's first result; a result that opens the media viewer instead
    of its detail is refused, and must come back to the result too."""
    try:
        report = inspected(
            run, "search-read-more", reddit, reddit.read_more, read_summary
        )
    except visits.Refusal as refusal:
        expect(
            refusal.returned == "same_post",
            f"search-read-more came back to {refusal.returned}.",
        )
        return {**logged_post(reddit.observe()), "refused": str(refusal)}
    return {**report, "refused": None}


def media_inspected(run, reddit):
    """Advance to a post with media within the run's advances, then capture its frames."""
    observation, advances = advanced_to(
        run, reddit, MEDIA, observation=reddit.observe()
    )
    expect(observation is not None, f"No post with media in {advances} advances.")
    return {**media_frames(run, reddit, observation, "media"), "advances": advances}


def video_inspected(run, reddit):
    """Advance to the next video post within the run's advances, its search budget, then capture
    its frames; a run that finds none records the video as not encountered."""
    observation, advances = advanced_to(run, reddit, {"video"})
    if observation is None:
        return {"encountered": False, "advances": advances}
    return {
        **media_frames(run, reddit, observation, "video"),
        "advances": advances,
        "encountered": True,
    }


def advanced_to(run, reddit, media_types, *, observation=None):
    """The first post with one of `media_types`, from `observation` on or else from the next post,
    within the run's advances, or None; and the advances made."""
    advances = 0
    while observation is None or observation.media_type not in media_types:
        if advances == run.advances:
            return None, advances
        reddit.advance()
        observation = reddit.observe()
        advances += 1
    return observation, advances


def media_frames(run, reddit, observation, name):
    """Frames of the post's media, saved next to the log; the visit must come back to the post."""
    with visit_snapshots(run, name):
        report = reddit.inspect(
            observation, frame_count=VIDEO_FRAMES, interval=FRAME_SECONDS
        )
    expect(
        report["returned"] == "same_post", f"{name} came back to {report['returned']}."
    )
    for number, frame in enumerate(report["frames"], start=1):
        (run.output / f"{name}-frame-{number}.jpg").write_bytes(frame)
    return {
        **logged_post(observation),
        "viewer_media": report["media_type"],
        "frames": len(reddit.observe().frames),
        "partial": report["partial"],
    }


def engagement(run):
    """Round trips that each end on the state they started from: on a community's post its vote
    through all six transitions, its save and the community's membership, each with a no-op; on a
    search result its save; on Home Show fewer posts like this and its undo. A post that refuses
    a round trip before any change is passed for the next one, within the run's advances."""
    reddit = RedditBrowser(run.phone, {"home", "search", "subreddit"})
    select_keyboard(run)
    run.step("start", lambda: started(reddit, run.account, run.targets.community))
    run.step("vote", lambda: vote_round_trip(run, reddit))
    run.step("save", lambda: save_round_trip(run, reddit, "save"))
    run.step("join", lambda: join_round_trip(run, reddit))
    run.step("search", lambda: transitioned(reddit, "search", run.targets.query))
    run.step(
        "search-save",
        lambda: on_a_post_that_offers(
            run, reddit, partial(save_round_trip, run, reddit, "search-save")
        ),
    )
    run.step("home", lambda: transitioned(reddit, "home"))
    run.step(
        "not-interested",
        lambda: on_a_post_that_offers(
            run, reddit, partial(hide_round_trip, run, reddit)
        ),
    )


def on_a_post_that_offers(run, reddit, round_trip):
    """The round trip on the first post, from the selected one on, that does not refuse it before
    any change, within the run's advances; the refusals are logged."""
    refused = []
    while True:
        try:
            return {**round_trip(), "refused": refused}
        except visits.Refusal as refusal:
            expect(
                refusal.returned == "same_post",
                f"A refused round trip came back to {refusal.returned}.",
            )
            if len(refused) == run.advances:
                raise
            refused.append(str(refusal))
            reddit.advance()


class Workflow(NamedTuple):
    """A workflow's steps, whether they verify the account, and the judge of its record, whose
    report the record keeps under the workflow's name and which the run must pass too."""

    play: Callable
    needs_account: bool = True
    judge: Callable | None = None


def judge_soak(record, soak):
    return reddit_coverage.evaluate(record, minimum_seconds=soak.seconds)


WORKFLOWS = {
    "foundation": Workflow(foundation, needs_account=False),
    "home": Workflow(home),
    "subreddit-search": Workflow(subreddit_search),
    "inspection": Workflow(inspection),
    "engagement": Workflow(engagement),
    "soak": Workflow(soak, judge=judge_soak),
}


def locks_released(config):
    """Nobody holds the run's locks, taken in the capture session's order.

    A lock that another process took after the session, such as a controller job's device lock,
    also reads as not released.
    """
    try:
        with ExitStack() as locks:
            for path in config.account_locks:
                locks.enter_context(exclusive(path, "Reddit validation account"))
            locks.enter_context(device_lock(config.serial))
    except RuntimeError:
        return False
    return True


def play_session(
    config,
    workflow,
    output,
    outcome,
    *,
    seconds,
    connect,
    advances=ADVANCES,
    targets=TARGETS,
    soak=SOAK,
):
    """The logged steps, and the error that ended the run, if any."""
    steps = []
    try:
        with reddit_capture.capture_session(
            config.serial,
            output,
            account_locks=config.account_locks,
            reservation_check=partial(
                check_reservations, databases=config.reservation_databases
            ),
            seconds=seconds,
            connect=connect,
            outcome=outcome,
        ) as capture:
            workflow(
                RedditRun(
                    capture,
                    steps,
                    account=config.account,
                    advances=advances,
                    targets=targets,
                    soak=soak,
                )
            )
    # KeyboardInterrupt also covers SESSION_ENDED, a cancelled or expired session.
    except (Exception, KeyboardInterrupt) as error:  # noqa: BLE001 - the log names it
        return steps, f"{type(error).__name__}: {error}"
    return steps, None


def session_checks(config, host, keyboard_before, cleanup):
    """What must hold once the session is over, whatever its steps did."""
    return {
        "cleanup": cleanup is not None and cleanup.status == Status.SUCCESS,
        "keyboard_restored": keyboard_restored(
            keyboard_before, host.keyboard(config.serial)
        ),
        "locks_released": locks_released(config),
    }


def validate(
    config,
    workflow_name,
    output,
    *,
    seconds,
    host=None,
    connect=Phone.connect,
    advances=ADVANCES,
    targets=TARGETS,
    soak=SOAK,
):
    output = Path(output)
    if output.exists():
        raise FileExistsError(f"{output} holds an earlier run; name a new run folder.")
    host = host or AdbHost()
    began = time.monotonic()
    workflow = WORKFLOWS[workflow_name]
    record = {"workflow": workflow_name, "device": host.device(config.serial)}
    keyboard_before = host.keyboard(config.serial)
    outcome = SessionOutcome()
    if workflow.needs_account and not config.account:
        steps, failure = [], "The local configuration names no account to verify."
    else:
        steps, failure = play_session(
            config,
            workflow.play,
            output,
            outcome,
            seconds=seconds,
            connect=connect,
            advances=advances,
            targets=targets,
            soak=soak,
        )
    checks = session_checks(config, host, keyboard_before, outcome.cleanup)
    passed = failure is None and all(checks.values())
    record.update(
        revision=outcome.revision,
        seconds=round(time.monotonic() - began, 1),
        steps=steps,
        failure=failure,
        cleanup_result=cleanup_record(outcome.cleanup) if outcome.cleanup else None,
        **checks,
    )
    if workflow.judge is not None:
        report = record[workflow_name] = workflow.judge(record, soak)
        passed = passed and report["passed"]
    record["status"] = "passed" if passed else "failed"
    output.mkdir(parents=True, exist_ok=True)
    (output / "run.json").write_text(json.dumps(record, indent=2) + "\n")
    return record


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--config", required=True, help="The ignored local JSON file.")
    parser.add_argument("--workflow", choices=sorted(WORKFLOWS), default="foundation")
    parser.add_argument(
        "--output",
        required=True,
        help="A new run folder, such as tests/smoke/reddit-plan/1-foundation/run-05.",
    )
    parser.add_argument("--seconds", type=int, default=300)
    parser.add_argument("--advances", type=int, default=ADVANCES)
    parser.add_argument("--community", default=TARGETS.community)
    parser.add_argument("--query", default=TARGETS.query)
    parser.add_argument("--empty-query", default=TARGETS.empty_query)
    parser.add_argument(
        "--soak-seconds",
        type=int,
        default=SOAK_SECONDS,
        help="How long the soak browses; give --seconds room for its last rotation.",
    )
    parser.add_argument("--soak-posts", type=int, default=SOAK_POSTS)
    args = parser.parse_args()
    record = validate(
        LocalConfig.load(args.config),
        args.workflow,
        args.output,
        seconds=args.seconds,
        advances=args.advances,
        targets=Targets(args.community, args.query, args.empty_query),
        soak=Soak(args.soak_seconds, args.soak_posts),
    )
    for step in record["steps"]:
        print(step["status"], step["step"])
    if record["failure"]:
        print(record["failure"])
    print(record["status"])
    raise SystemExit(record["status"] != "passed")


if __name__ == "__main__":
    main()
