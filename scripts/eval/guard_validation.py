"""Bounded physical run of the content comparison guard: observe, a restored Like, advance.

Every step is logged with its outcome and a screenshot, so a pull request can show the run.
The log holds hashes of post keys, never post text.
Screenshots, and the screen hierarchy of a failed step, show real posts and stay next to it on disk.
"""

import argparse
import json
import shutil
import time
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
from importlib import import_module
from pathlib import Path

from scripts.eval.device_run import (
    SESSION_ENDED,
    DeviceRun,
    StepFailed,
    default_keyboard,
    expect,
    keyboard_restored,
)
from taktik.core.shared.browsing import PlatformError, PostObservation
from taktik.core.shared.input import taktik_keyboard as keyboard
from taktik.core.shared.phone_interaction import Phone, Status
from taktik.core.shared.phone_interaction.host import device_details
from taktik.core.shared.phone_interaction.locks import device_lock


@dataclass(frozen=True)
class Platform:
    browser: str
    package: str
    liked: Callable
    unlike: Callable


def _x_unlike(browser, observation):
    # XBrowser has no public unlike; the navigator acts on the post the guard just confirmed.
    browser._current(observation)
    browser.browser.set_liked(False)


def _facebook_liked(observation):
    # Any other reaction is neither: the run passes over a post it could not restore.
    return {"none": False, "like": True}.get(observation.post_context.get("reaction"))


PLATFORMS = {
    "x": Platform(
        browser="taktik.core.social_media.x.services.browsing:XBrowser",
        package="com.twitter.android",
        liked=lambda observation: observation.post_context["engagement"]["liked"],
        unlike=_x_unlike,
    ),
    "facebook": Platform(
        browser="taktik.core.social_media.facebook.services.browsing:FacebookBrowser",
        package="com.facebook.katana",
        liked=_facebook_liked,
        unlike=lambda browser, observation: browser.set_liked(observation, False),
    ),
}


def post_key(observation):
    return sha256(observation.source_key.encode()).hexdigest()[:12]


class GuardRun(DeviceRun):
    """One pass over the guard contract on a started phone session.

    Each step settles on the posts that later steps act on: the observed, selected and liked post.
    """

    observed_post: PostObservation
    selected_post: PostObservation
    liked_post: PostObservation

    def __init__(self, browser, phone, platform, output, *, candidates=8, seek=4):
        super().__init__(phone, output, [])
        self.browser = browser
        self.platform = platform
        self.candidates = candidates
        self.seek = seek
        self.like_may_remain = False
        self.earlier_decision_accepted = False
        self.failure = None

    def run(self, account, workflow, target="", **start_options):
        try:
            self.step(
                "start",
                lambda: self.browser.start(account, workflow, target, **start_options),
            )
            self.step("observe", self._observe)
            self.step("new_occurrence", self._find_observed_again)
            self.step("earlier_decision", self._like_through_earlier_decision)
            self.step("restore", self._restore)
            self.step("advance", self._advance)
            self.step("another_post", self._discard_stale_decision)
            self.step("current_decision", self._skip_current)
        except BaseException as error:  # noqa: BLE001 - the run log must name any stop
            self.failure = f"{type(error).__name__}: {error}"
            self._keep_failure_screen()

    @property
    def outcome(self):
        """`incomplete` when nothing went wrong but the observed post was not found again."""
        if self.failure or self.like_may_remain:
            return "failed"
        return "passed" if self.earlier_decision_accepted else "incomplete"

    def _keep_failure_screen(self):
        try:
            (self.output / "failure.xml").write_text(self.phone.read("hierarchy"))
        except (Exception, *SESSION_ENDED):  # noqa: BLE001 - diagnosis only
            return

    def _observe(self):
        self.observed_post, passed_over = self._unliked_post()
        return {
            "post": post_key(self.observed_post),
            "liked": False,
            "passed_over": passed_over,
        }

    def _unliked_post(self):
        """The first post whose Like is readable and off, and the posts passed over on the way."""
        passed_over = []
        for _ in range(self.candidates):
            observation = self.browser.observe()
            liked = self.platform.liked(observation)
            if liked is False:
                return observation, passed_over
            passed_over.append({"post": post_key(observation), "liked": liked})
            self.browser.advance()
        raise StepFailed(
            f"No unliked post within {self.candidates} posts.",
            passed_over=passed_over,
        )

    def _find_observed_again(self):
        """Recover, then look for the post observed before recovery in the new occurrence."""
        observed = self.observed_post
        self.browser.recover()
        current = self.browser.observe()
        expect(current.identity != observed.identity, "Recovery kept the occurrence.")
        advances = 0
        while current.source_key != observed.source_key and advances < self.seek:
            self.browser.advance()
            current = self.browser.observe()
            advances += 1
        self.selected_post = current
        return {
            "post": post_key(current),
            "same_content": current.source_key == observed.source_key,
            "advances_after_recovery": advances,
        }

    def _like_through_earlier_decision(self):
        """Like through the decision made before recovery, when its post is still selected."""
        accepted = self.selected_post.source_key == self.observed_post.source_key
        if accepted:
            target, outcome = self.observed_post, "accepted: the same post is selected"
        else:
            self._expect_discarded(self.observed_post, self.selected_post)
            target, _ = self._unliked_post()
            outcome = "discarded: another post is selected"
        # Set first: an uncertain outcome raises after the tap may have landed.
        self.like_may_remain = True
        result = self.browser.act("like", target)
        expect(not result.advanced, "The Like moved the feed.")
        after = self.browser.observe()
        expect(after.source_key == target.source_key, "The Like changed the post.")
        expect(self.platform.liked(after) is True, "The Like is not shown.")
        self.earlier_decision_accepted = accepted
        self.liked_post = target
        return {"post": post_key(target), "earlier_decision": outcome}

    def _restore(self):
        liked = self.liked_post
        self.platform.unlike(self.browser, liked)
        after = self.browser.observe()
        expect(after.source_key == liked.source_key, "Restoring changed the post.")
        expect(self.platform.liked(after) is False, "The Like is still shown.")
        self.like_may_remain = False
        return {"post": post_key(liked), "liked": False}

    def _advance(self):
        self.browser.advance()
        self.selected_post = self.browser.observe()
        expect(
            self.selected_post.source_key != self.liked_post.source_key,
            "Advancing kept the same post.",
        )
        return {"post": post_key(self.selected_post)}

    def _discard_stale_decision(self):
        self._expect_discarded(self.liked_post, self.selected_post)
        return {
            "decided_on": post_key(self.liked_post),
            "selected": post_key(self.selected_post),
        }

    def _expect_discarded(self, stale, current):
        before = self.platform.liked(current)
        may_remain, self.like_may_remain = self.like_may_remain, True
        try:
            self.browser.act("like", stale)
        except PlatformError as error:
            expected = str(self.browser._post_changed_error())
            expect(str(error) == expected, f"Refused for another reason: {error}")
        else:
            raise StepFailed("A decision about another post was performed.")
        # The guard refused before any input, so nothing new can be in place.
        self.like_may_remain = may_remain
        expect(self.browser.browsing_valid, "The discarded decision ended browsing.")
        after = self.browser.observe()
        expect(after.source_key == current.source_key, "The selected post changed.")
        expect(self.platform.liked(after) == before, "The Like state changed.")

    def _skip_current(self):
        observation = self.browser.observe()
        self.browser.act("skip", observation)
        return {"post": post_key(observation)}


@contextmanager
def taktik_keyboard(serial):
    """Select Taktik Keyboard before any field is focused; the phone gets its own back."""
    if not keyboard.activate_taktik_keyboard(serial):
        raise RuntimeError("Taktik Keyboard could not be selected.")
    try:
        yield
    finally:
        keyboard.restore_original_keyboard(serial)


def browser_class(platform):
    module, name = platform.browser.split(":")
    return getattr(import_module(module), name)


def device_record(args, platform):
    device, app_version = device_details(
        shutil.which("adb"), args.serial, platform.package
    )
    return {
        "platform": args.platform,
        "workflow": args.workflow,
        "search_tab": args.search_tab,
        "device": device,
        "app_version": app_version,
    }


def run_on_phone(args, platform, output):
    """The finished run, the screen size, and whether the session closed clean."""
    phone = Phone.connect(args.serial)
    try:
        phone.configure(deadline=time.monotonic() + args.seconds)
        size = list(phone.read("size"))
        browser = browser_class(platform)(phone, {args.workflow})
        run = GuardRun(
            browser,
            phone,
            platform,
            output,
            candidates=args.candidates,
            seek=args.seek,
        )
        options = {"search_tab": args.search_tab} if args.search_tab else {}
        run.run(args.account, args.workflow, args.target, **options)
    finally:
        closed = phone.close().status == Status.SUCCESS
    return run, size, closed


def validate(args):
    platform = PLATFORMS[args.platform]
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    record = device_record(args, platform)
    initial_keyboard = default_keyboard(args.serial)
    with device_lock(args.serial), taktik_keyboard(args.serial):
        if args.fresh_app:
            keyboard.run_adb_shell(args.serial, ["am", "force-stop", platform.package])
        run, size, closed = run_on_phone(args, platform, output)
    restored = keyboard_restored(initial_keyboard, default_keyboard(args.serial))
    record.update(
        fresh_app=args.fresh_app,
        size=size,
        steps=run.steps,
        failure=run.failure,
        like_may_remain=run.like_may_remain,
        cleanup=closed,
        keyboard_restored=restored,
        status=run.outcome if closed and restored else "failed",
    )
    (output / "run.json").write_text(json.dumps(record, indent=2) + "\n")
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", choices=sorted(PLATFORMS), required=True)
    parser.add_argument("--serial", required=True)
    parser.add_argument("--account", required=True)
    parser.add_argument("--workflow", required=True)
    parser.add_argument("--target", default="")
    parser.add_argument(
        "--search-tab",
        help="A result tab in stable order, so recovery lands on the observed post.",
    )
    parser.add_argument("--output", required=True)
    parser.add_argument("--seconds", type=int, default=600)
    parser.add_argument(
        "--candidates",
        type=int,
        default=8,
        help="Posts to try for one whose Like state is readable and off.",
    )
    parser.add_argument(
        "--seek",
        type=int,
        default=4,
        help="Advances after recovery to find the observed post again.",
    )
    parser.add_argument(
        "--fresh-app",
        action="store_true",
        help="Force-stop the app first, so the run does not inherit a scrolled feed.",
    )
    record = validate(parser.parse_args())
    for step in record["steps"]:
        print(step["status"], step["step"], step.get("error", ""))
    print(record["status"])
    raise SystemExit(record["status"] != "passed")


if __name__ == "__main__":
    main()
