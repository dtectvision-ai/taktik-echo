"""The steps the Reddit device runs share: the keyboard step, sending Reddit away, how the log
names a post, and the round trips of the engagement run, which the soak plays too.

A round trip changes the account's vote, save, membership or feed only to end on the state it
started from, and snapshots each state on the way.
"""

import hashlib
from contextlib import contextmanager

from scripts.eval.device_run import StepFailed, expect
from taktik.core.shared.device.apps import APPS
from taktik.core.social_media.reddit.services.browsing import engagement as engagements
from taktik.core.social_media.reddit.services.browsing.version import Refusal

REDDIT = APPS["reddit"]
MEDIA = {"image", "album", "video"}


def select_keyboard(run):
    """The first step of a workflow that enters text."""
    # Selected before any field is focused; the session's cleanup gives the phone its own back.
    run.step("keyboard", lambda: run.phone.select_keyboard().require())


def send_reddit_away(phone, command, value, cause):
    """Send Reddit away with one phone command, then check that another app is in front."""
    phone.command(command, value).require()
    phone.wait(REDDIT["stop_wait"], purpose="readiness")
    foreground = phone.foreground_app().package
    expect(
        foreground != REDDIT["package"],
        f"Reddit is still in front after {cause}.",
        foreground=foreground,
    )
    return {"foreground": foreground}


def logged_post(observation):
    """A post as the log names it: by a hash of its key, with no text."""
    return {
        "post": hashlib.sha256(observation.source_key.encode()).hexdigest()[:12],
        "media_type": observation.media_type,
        "skipped": [
            gap["item"] for gap in observation.post_context.get("navigation_gaps", [])
        ],
    }


VOTES = {"up": "up", "down": "down", "none": None}


def vote_round_trip(run, reddit):
    """From the vote the post shows, through the two others and back, then the other way round:
    each of the six transitions once, after a vote that already matches."""
    observation = reddit.observe()
    first = observation.post_context.get("vote")
    expect(first in VOTES, "The post shows no vote to start from.", vote=first)
    reddit.set_vote(observation, VOTES[first])
    expect(shown_vote(reddit) == first, "A matching vote changed the vote.")
    one, two = (state for state in VOTES if state != first)
    states = [first]
    transitions = enumerate((one, two, first, two, one, first), start=1)
    voted(run, reddit, states, *next(transitions))
    with refusals_fail("vote"):
        for number, state in transitions:
            voted(run, reddit, states, number, state)
    return {**logged_post(observation), "states": states, "no_op": first}


def voted(run, reddit, states, number, state):
    reddit.set_vote(reddit.observe(), VOTES[state])
    states.append(shown_vote(reddit))
    run.capture.snapshot(f"vote-{number}-{state}")
    expect(states[-1] == state, f"The vote shows {states[-1]} after {state}.")


def shown_vote(reddit):
    return reddit.observe().post_context.get("vote")


def save_round_trip(run, reddit, name):
    """Save the post if it is not saved, else unsave it, do it again as a no-op, then restore,
    reading the state after the change and after the restoration."""
    observation = reddit.observe()
    with menu_snapshots(run, name):
        first = reddit.saved_state(observation)
        with refusals_fail(name):
            saved_once(reddit, observation, not first, name)
            changed = reddit.saved_state(observation)
            saved_once(reddit, observation, not first, name)
            saved_once(reddit, observation, first, name)
            last = reddit.saved_state(observation)
    states = [first, changed, last]
    expect(changed != first, "The save did not change the state.", states=states)
    expect(last == first, "The save state was not restored.", states=states)
    return {**logged_post(observation), "states": states}


def saved_once(reddit, observation, selected, name):
    result = reddit.set_saved(observation, selected)
    expect(not result.advanced, f"{name} came back to another post.")


MENU_STATES = {True: "saved", False: "unsaved", None: "neither"}


@contextmanager
def menu_snapshots(run, name):
    """Snapshot each post menu a save reads its state from, while the menu still shows."""
    saved_in = engagements.saved_in

    def read_then_snapshot(menu):
        state = saved_in(menu)
        run.capture.snapshot(f"{name}-menu-{MENU_STATES[state]}")
        return state

    engagements.saved_in = read_then_snapshot
    try:
        yield
    finally:
        engagements.saved_in = saved_in


def join_round_trip(run, reddit):
    """Join the post's community if the account has not, else leave it, do it again as a no-op,
    then restore the membership it had."""
    observation = reddit.observe()
    first = observation.post_context.get("joined")
    expect(first is not None, "The community shows no membership to start from.")
    change, restore = (
        (reddit.unfollow, reddit.follow) if first else (reddit.follow, reddit.unfollow)
    )
    states = [first]
    joined(run, reddit, observation, change, states)
    with refusals_fail("join"):
        expect(not change(observation).advanced, "join came back to another post.")
        joined(run, reddit, observation, restore, states)
    expect(
        states == [first, not first, first],
        "The membership was not restored.",
        states=states,
    )
    return {**logged_post(observation), "states": states}


def joined(run, reddit, observation, operation, states):
    expect(not operation(observation).advanced, "join came back to another post.")
    states.append(reddit.observe().post_context.get("joined"))
    run.capture.snapshot(f"join-{'joined' if states[-1] else 'left'}")


def hide_round_trip(run, reddit):
    """Hide the post with Show fewer posts like this, then bring it back with Undo."""
    observation = reddit.observe()
    expect(
        reddit.not_interested(observation).advanced, "The hidden post stayed selected."
    )
    with refusals_fail("not-interested"):
        successor = reddit.observe()
        run.capture.snapshot("not-interested-hidden")
        reddit.undo_feedback(successor)
        restored = reddit.observe()
    run.capture.snapshot("not-interested-restored")
    expect(
        restored.source_key == observation.source_key,
        "Undo did not bring the hidden post back.",
    )
    return {
        "hidden": logged_post(observation)["post"],
        "successor": logged_post(successor)["post"],
        "restored": logged_post(restored)["post"],
    }


@contextmanager
def refusals_fail(name):
    """Fail the step on a refusal once the round trip may have changed the account: passing on to
    the next post would leave the change behind."""
    try:
        yield
    except Refusal as refusal:
        raise StepFailed(
            f"{name} was refused after it may have changed the account: {refusal}",
            returned=refusal.returned,
        ) from refusal
