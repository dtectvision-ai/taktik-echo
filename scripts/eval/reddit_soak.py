"""The mixed soak of Reddit milestone 6, the release gate of the whole platform: rotations over the
community, the search and Home, each browsing a few posts with one operation on each, for an hour
by default.

Each post takes the operation it offers that ran least so far, the first of `OPERATIONS` on a tie,
round trips first. `scripts/eval/reddit_validation.py` plays the soak as its `soak` workflow, and
`scripts/eval/reddit_coverage.py` evaluates its log.
"""

import time
from collections import Counter
from collections.abc import Callable
from functools import partial
from typing import NamedTuple

from scripts.eval.reddit_steps import (
    MEDIA,
    VOTES,
    hide_round_trip,
    join_round_trip,
    logged_post,
    save_round_trip,
    select_keyboard,
    send_reddit_away,
    vote_round_trip,
)
from taktik.core.shared.browsing import FeedEmpty
from taktik.core.shared.phone_interaction import InteractionError, Status
from taktik.core.social_media.reddit.services.browsing.browser import RedditBrowser
from taktik.core.social_media.reddit.services.browsing.version import Refusal

FEEDS = ("subreddit", "search", "home")
ROUND_TRIPS = {
    "vote": vote_round_trip,
    "save": partial(save_round_trip, name="save"),
    "join": join_round_trip,
    "not_interested": hide_round_trip,
}
VISITS = ("read_more", "inspect_thread", "inspect_profile", "inspect", "copy_link")
OPERATIONS = (*ROUND_TRIPS, *VISITS, "watch")
SOAK_SECONDS = 3600
# Posts the soak browses in a feed before it moves on to the next feed.
SOAK_POSTS = 6
# A round trip changes the account for a moment, so the soak runs each kind only a few times.
ROUND_TRIP_LIMIT = 3


class Soak(NamedTuple):
    """How long the soak browses, how many posts it browses in a feed, and in which feeds."""

    seconds: int = SOAK_SECONDS
    posts: int = SOAK_POSTS
    feeds: tuple[str, ...] = FEEDS
    clock: Callable[[], float] = time.monotonic


SOAK = Soak()


def soak(run):
    """Rotations over the community, the search and Home, each browsing a few posts with one
    operation each, until the soak lasted its duration; each rotation ends by leaving Reddit with
    the Home key and recovering. The last step counts the rotations and the seconds browsed."""
    reddit = RedditBrowser(run.phone, {"home", "search", "subreddit"})
    select_keyboard(run)
    play = SoakPlay(run, reddit)
    clock = run.soak.clock
    began = clock()
    rotations = 0
    while not rotations or clock() - began < run.soak.seconds:
        rotations += 1
        play.rotation(f"r{rotations:02}")
    run.step(
        "soak", lambda: {"rotations": rotations, "seconds": round(clock() - began, 1)}
    )


class SoakPlay:
    """The soak's browsing: which feed and post it is on, and how often each operation ran."""

    def __init__(self, run, reddit):
        self.run = run
        self.reddit = reddit
        self.attempts = Counter()
        self.started = False
        # Whether the selected post is one the soak has not browsed yet, so that it needs no
        # advance: after opening a feed, a recovery, or a visit that came back to another post.
        self.fresh = False
        self.ended = False

    def rotation(self, name):
        for feed in self.run.soak.feeds:
            self.browse_feed(name, feed)
        self.run.step(
            f"{name}-leave",
            lambda: send_reddit_away(self.run.phone, "home", None, "the Home key"),
        )
        self.run.step(f"{name}-recover", self.recovered)

    def browse_feed(self, name, feed):
        self.run.step(f"{name}-{feed}", lambda: self.opened(feed))
        for number in range(1, self.run.soak.posts + 1):
            self.run.step(f"{name}-{feed}-{number}", self.post)
            if self.ended:
                return

    def opened(self, feed):
        target = {
            "home": "",
            "search": self.run.targets.query,
            "subreddit": self.run.targets.community,
        }[feed]
        if self.started:
            self.recovering(lambda: self.reddit.transition(feed, target))
        else:
            self.reddit.start(self.run.account, feed, target)
            self.started = True
        self.fresh, self.ended = True, False
        return {"feed": feed}

    def recovered(self):
        self.reddit.recover()
        self.fresh = True
        return logged_post(self.reddit.observe())

    def post(self):
        """Advance to the next post unless one is fresh, observe it, and run on it the operation
        it offers that ran least so far."""
        try:
            if not self.fresh:
                self.recovering(self.reddit.advance)
            observation = self.recovering(self.reddit.observe) or self.reddit.observe()
        except FeedEmpty:
            self.ended = True
            return {"outcome": "empty"}
        self.fresh = False
        name = soak_operation(observation, self.attempts)
        self.attempts[name] += 1
        self.run.note(**soak_logged(observation), operation=name)
        if name in ROUND_TRIPS:
            return self.round_trip(name)
        return self.visited(name, observation)

    def visited(self, name, observation):
        try:
            returned = self.recovering(
                lambda: visit_returned(self.reddit, name, observation)
            )
        except Refusal as refusal:
            return self.landed("refused", refusal.returned)
        if returned is None:
            return {"outcome": "recovered"}
        return self.landed("verified", returned)

    def round_trip(self, name):
        """A round trip refused before its change changed nothing; any other failure of it ends
        the soak, as the account may be left changed."""
        try:
            detail = ROUND_TRIPS[name](self.run, self.reddit)
        except Refusal as refusal:
            return self.landed("refused", refusal.returned)
        return {**detail, "outcome": "verified"}

    def landed(self, outcome, returned):
        if returned == "other_post":
            self.fresh = True
        elif returned == "off_feed":
            self.recover_after("off_feed")
        return {"outcome": outcome, "returned": returned}

    def recovering(self, operation):
        """The operation's result, or None once browsing recovered from a failure that ended it.
        A refusal is the caller's to handle, and an uncertain outcome is never recovered from,
        since the change may have happened; a recovery that fails ends the soak."""
        try:
            return operation()
        except Refusal:
            raise
        except InteractionError as error:
            if error.result.status == Status.UNCERTAIN:
                raise
            # The type and status only: a message may name the community or the query.
            self.recover_after(f"{type(error).__name__}: {error.result.status.value}")
            return None

    def recover_after(self, cause):
        """Keep the failure's evidence, recover, and add `cause` to the step's `recovered_from`."""
        self.run.keep_failure()
        self.reddit.recover()
        self.fresh = True
        self.run.append_note("recovered_from", cause)


def soak_logged(observation):
    entry = {
        **logged_post(observation),
        "feed": observation.workflow,
        "caption_type": observation.caption_type,
    }
    if observation.post_context.get("title_split") == "ambiguous":
        entry["title_split"] = "ambiguous"
    return entry


def soak_operation(observation, attempts):
    """The operation the post offers that ran least so far, the first of `OPERATIONS` on a
    tie; a round trip runs at most `ROUND_TRIP_LIMIT` times."""
    offered = [
        name
        for name in OPERATIONS
        if offers(observation, name)
        and not (name in ROUND_TRIPS and attempts[name] >= ROUND_TRIP_LIMIT)
    ]
    return min(offered, key=lambda name: attempts[name])


def offers(observation, name):
    """Whether the post offers the operation, as far as its observation tells."""
    context = observation.post_context
    actions = set(context.get("available_actions", ()))
    rules = {
        "vote": "like" in actions and context.get("vote") in VOTES,
        "join": "follow" in actions and "joined" in context,
        "inspect": "inspect" in actions and observation.media_type in MEDIA,
        "copy_link": True,
        "watch": True,
    }
    return rules.get(name, name in actions)


def visit_returned(reddit, name, observation):
    """Where browsing landed after the visit `name` of the post, which watch never leaves."""
    if name == "watch":
        reddit.act("watch", observation)
        return "same_post"
    if name == "copy_link":
        return reddit.copy_link(observation).returned
    inspections = {
        "read_more": reddit.read_more,
        "inspect_thread": reddit.inspect_thread,
        "inspect_profile": reddit.visit_profile,
        "inspect": reddit.inspect,
    }
    return inspections[name](observation)["returned"]
