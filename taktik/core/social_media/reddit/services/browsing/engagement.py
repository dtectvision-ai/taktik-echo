"""Engagement with the selected Reddit post: its vote, its save, the membership of the community
that owns it, and Show fewer posts like this on Home, which `undo_feedback` takes back.

Each change is sent once and verified by bounded rereads; a state that already matches is a
verified no-op that sends no change. Once a change was sent, a failure to verify it is `uncertain`:
the change may have happened, so it is never repeated (docs/reddit-plan.md, "Action mapping").
"""

from contextlib import contextmanager
from functools import partial
from operator import attrgetter
from typing import NamedTuple

from taktik.core.shared.phone_interaction import InteractionError, Result, Status
from taktik.core.social_media.reddit.services.browsing.inspection import (
    VISITED,
    detail_of,
    open_detail,
    shown_target,
    visible,
    visible_whole,
    visit,
)
from taktik.core.social_media.reddit.services.browsing.version import (
    RedditError,
    Refusal,
)
from taktik.core.social_media.reddit.ui.labels import (
    ACCOUNT_PREFIX,
    LEAVE,
    POST_MENU,
    SAVE,
    SHOW_FEWER,
    UNSAVE,
)
from taktik.core.social_media.reddit.ui.votes import DOWN, NONE, UP, arrows, read_vote

DIRECTIONS = {"up": UP, "down": DOWN, None: NONE}
# On device a menu reopened at once after a save showed the old state, and one reopened seconds
# later the new one.
MENU_REOPENS = 3
REOPEN_SECONDS = 1.5
# A post on a user's profile belongs to no community to join.
USER_POST_REFUSES = frozenset({"follow", "unfollow"})
# The screens joining from a post's detail may leave open: the community and its sheet or dialog.
JOIN_VISITED = VISITED | {"subreddit", "sheet", "leave_dialog"}


class Hidden(NamedTuple):
    """A post Show fewer posts like this hid, and the post selected after the receipt left in its
    place, which keeps that receipt right above it."""

    key: str
    community: str
    successor: str


def refused_actions(feed, community):
    """The actions a post of `community` refuses for certain in `feed`."""
    if is_user_profile(community):
        return feed.refuses | USER_POST_REFUSES
    return feed.refuses


def is_user_profile(community):
    return (community or "").startswith(ACCOUNT_PREFIX)


@contextmanager
def mutation():
    """Any failure once the change was sent makes its outcome uncertain."""
    try:
        yield
    except Exception as error:
        if (
            isinstance(error, InteractionError)
            and error.result.status == Status.UNCERTAIN
        ):
            raise
        message = f"Reddit outcome is unverified; do not repeat it. {error}"
        raise RedditError(
            message, result=Result(Status.UNCERTAIN, detail=message)
        ) from error


def selected(app):
    """The screen and the selected post on it."""
    screen = app._snapshot()
    item = app._selection(screen)
    if item is None:
        raise RedditError("Reddit shows no selected post to engage with.")
    return screen, item


def on_screen(app, key, *, screen=None):
    """The screen and the post of `key` while the feed shows it, else None."""
    if screen is None:
        screen = app._snapshot()
    if not app.feed.shows(screen):
        return None
    item = next((i for i in screen.posts_within() if i.key == key), None)
    return (screen, item) if item is not None else None


# Votes


def set_vote(app, direction):
    """Set the selected post's vote to `direction`, `up`, `down` or None for no vote, read from
    a screenshot before and after the one tap a change needs."""
    wanted = DIRECTIONS[direction]
    with app._operation():
        app._require_valid()
        if not app.feed.shows_votes:
            raise Refusal(
                f"Reddit shows no vote control in its {app.feed.workflow} feed."
            )
        # A post's footer, and its vote control with it, is drawn only once it scrolls into view.
        screen, item = app._frame(*selected(app), vote_shown)
        if not vote_shown(screen, item):
            raise Refusal("Reddit does not show the whole vote control of the post.")
        state = steady_vote(app, screen, item)
        if state is None:
            raise Refusal("Reddit's vote control shows no vote that Taktik can read.")
        if state == wanted:
            return
        up, down = arrows(item.vote_bounds)
        # Clearing a vote taps the arrow of the vote it clears.
        arrow = wanted if wanted != NONE else state
        with mutation():
            app._press(up if arrow == UP else down)
            app._poll(partial(voted, app, item.key, wanted), "the Reddit vote")


def vote_shown(screen, item):
    """Whether the viewport shows the whole vote control of the post."""
    return visible_whole(item.vote_bounds, screen)


def shown_vote(app, screen, item):
    """The vote of a feed post whose whole vote control shows, `unknown` where none is read."""
    if not vote_shown(screen, item):
        return "unknown"
    return steady_vote(app, screen, item) or "unknown"


def steady_vote(app, screen, item):
    """The vote a screenshot of `screen` shows, or None where it shows none, or where the
    screenshot is of another size or was taken after the feed moved."""
    image = app.phone.read("screenshot")
    if image.size != screen.size or app._snapshot().layout() != screen.layout():
        return None
    return read_vote(image, item.vote_bounds)


def voted(app, key, wanted):
    """Close only the share suggestion. A rating prompt must clear before we can verify the
    vote on the same post. If it persists, leave the vote uncertain for recovery."""
    screen = app._snapshot()
    if screen.kind == "share_nudge":
        app._back()
        screen = app._left(screen)
    found = on_screen(app, key, screen=screen)
    if found is None or not vote_shown(*found):
        return False
    return steady_vote(app, *found) == wanted


# Saves


def saved_state(app):
    """Whether the selected post is saved, as its menu shows, and where browsing landed."""
    if not app.feed.long_press_menu:
        report = visit(app, open_detail, detail_menu_state)
        return report["saved"], report["returned"]
    with app._operation():
        app._require_valid()
        state = saved_in(feed_menu(app, *selected(app)))
        close_menu(app)
        return offered(state), "same_post"


def set_saved(app, selected_state):
    """Save or unsave in the menu a long press on a feed post's title opens, or where a long press
    opens none, in the Post menu of the post's detail. Where browsing landed: always the same post
    in a feed."""
    if not app.feed.long_press_menu:
        report = visit(
            app, open_detail, partial(save_in_detail, selected_state=selected_state)
        )
        return report["returned"]
    with app._operation():
        app._require_valid()
        screen, item = selected(app)
        menu = feed_menu(app, screen, item)
        state = saved_in(menu)
        if state is not None and state != selected_state:
            with mutation():
                app._tap(menu, SAVE if selected_state else UNSAVE)
                verify_saved(
                    app, partial(reopen_feed_menu, app, item.key), selected_state
                )
        close_menu(app)
        offered(state)
        return "same_post"


def feed_menu(app, screen, item):
    """The post's menu, opened by a long press on its title."""
    target = shown_target(app, screen, item, attrgetter("title_bounds"))
    if target is None:
        raise Refusal(
            "Reddit does not show the title whose long press opens the post menu."
        )
    app._hold(target)
    return app._settled(lambda s: s.kind == "post_menu", "the Reddit post menu")


def close_menu(app):
    app._back()
    app._settled(
        app.feed.shows, f"the Reddit {app.feed.workflow} feed after the post menu"
    )


def saved_in(menu):
    """Whether the post menu shows the post saved, or None where it offers neither Save nor
    Unsave."""
    if (SAVE in menu.controls) == (UNSAVE in menu.controls):
        return None
    return UNSAVE in menu.controls


def offered(state):
    """The save state a post menu showed, refused where it offered neither Save nor Unsave."""
    if state is None:
        raise Refusal("The Reddit post menu offers neither Save nor Unsave.")
    return state


def verify_saved(app, reopen, selected_state):
    """Reopen the post menu until it shows `selected_state`, and leave it open. A menu opened
    before Reddit's save request returns keeps the old state for as long as it stays open, so a
    stale one, or one that offers neither entry yet, is closed before the next reopen."""
    for attempt in range(MENU_REOPENS):
        if saved_in(reopen()) == selected_state:
            return
        app._back()
        if attempt + 1 < MENU_REOPENS:
            app.phone.wait(REOPEN_SECONDS, purpose="readiness")
    raise RedditError("The reopened Reddit post menu does not show the new save state.")


def reopen_feed_menu(app, key):
    found = app._poll(partial(on_screen, app, key), "the Reddit post after its menu")
    return feed_menu(app, *found)


def reopen_detail_menu(app):
    detail = app._settled(
        lambda s: s.kind == "post_detail", "the Reddit post detail after its menu"
    )
    return detail_menu(app, detail)


def detail_menu(app, detail):
    app._tap(detail, POST_MENU)
    return app._settled(lambda s: s.kind == "post_menu", "the Reddit post menu")


def detail_menu_state(app, screen, item):
    detail_of(screen, item.post)
    return {"saved": offered(saved_in(detail_menu(app, screen)))}


def save_in_detail(app, screen, item, *, selected_state):
    detail_of(screen, item.post)
    menu = detail_menu(app, screen)
    if offered(saved_in(menu)) != selected_state:
        with mutation():
            app._tap(menu, SAVE if selected_state else UNSAVE)
            verify_saved(app, partial(reopen_detail_menu, app), selected_state)
    return {"saved": selected_state}


# Memberships


def set_joined(app, selected_state):
    """Join or leave the community that owns the selected post: with the membership control of a
    feed that shows one, elsewhere in the community the post's detail opens. Where browsing
    landed."""
    if not app.feed.shows_membership:
        report = visit(
            app,
            open_owner_detail,
            partial(join_from_detail, selected_state=selected_state),
            leaving=JOIN_VISITED,
        )
        return report["returned"]
    with app._operation():
        app._require_valid()
        screen, item = selected(app)
        if change_membership(app, screen, selected_state):
            screen = app._settled(app.feed.shows, "the Reddit community feed")
        return app._land(screen, item.key)


def open_owner_detail(app, screen, item):
    """The detail of a post that belongs to a community; a post of a user's profile is refused."""
    if is_user_profile(item.post.community):
        raise Refusal("A post of a Reddit user's profile belongs to no community.")
    return open_detail(app, screen, item)


def join_from_detail(app, screen, item, *, selected_state):
    detail = detail_of(screen, item.post)
    target = visible(detail.community_target, screen)
    if target is None:
        raise Refusal("The Reddit post detail shows no community icon to open.")
    app._press(target)
    community = app._settled_past_sheet(
        lambda s: s.kind == "subreddit" and s.items, "the Reddit community"
    )
    if (community.community or "").casefold() != detail.community.casefold():
        raise RedditError("Reddit opened another community than the post's.")
    return {"changed": change_membership(app, community, selected_state)}


def change_membership(app, screen, selected_state):
    """Join or leave the community `screen` shows, and tell whether it changed anything."""
    shown = screen.membership
    if shown is None:
        raise Refusal("Reddit shows no Join or Leave control for the community.")
    if shown.joined == selected_state:
        return False
    with mutation():
        app._press(shown.bounds)
        if not selected_state:
            confirm_leave(app, screen.community)
        # A join opens a welcome sheet over the community.
        app._settled_past_sheet(
            partial(membership_shown, screen.community, selected_state),
            "the Reddit community membership",
        )
    return True


def confirm_leave(app, community):
    dialog = app._settled(lambda s: s.kind == "leave_dialog", "the Reddit leave dialog")
    if dialog.community.casefold() != community.casefold():
        raise RedditError("Reddit asks to leave another community.")
    app._tap(dialog, LEAVE)


def membership_shown(community, joined, screen):
    """Whether `screen` is the own feed of `community` and shows the membership `joined`."""
    shown = screen.membership
    return (
        screen.kind == "subreddit"
        and screen.community == community
        and shown is not None
        and shown.joined == joined
    )


# Show fewer posts like this


def not_interested(app):
    """Hide the selected Home post, select the post after the receipt it leaves, and tell what
    `undo_feedback` needs to find that receipt again."""
    with app._operation():
        app._require_valid()
        if "not_interested" in app.feed.refuses:
            raise Refusal("Reddit offers Show fewer posts like this on Home only.")
        screen, item = app._frame(*selected(app), title_shown)
        place = screen.items.index(item)
        menu = feed_menu(app, screen, item)
        if SHOW_FEWER not in menu.controls:
            close_menu(app)
            raise Refusal(
                "The Reddit post menu does not offer Show fewer posts like this."
            )
        community = item.post.community
        with mutation():
            app._tap(menu, SHOW_FEWER)
            screen = app._poll(
                partial(hidden, app, place, community), "the Reddit post hidden"
            )
        return Hidden(item.key, community, app._select_after(screen, place))


def title_shown(screen, item):
    """Framed as the post menu's long press frames it, so that the place of the post holds."""
    return visible_whole(item.title_bounds, screen)


def hidden(app, place, community):
    """The feed once a receipt of a post of `community` took the place `place` of its items, as a
    hidden post's receipt does without moving the feed."""
    screen = app._snapshot()
    if not app.feed.shows(screen) or place >= len(screen.items):
        return None
    item = screen.items[place]
    return screen if receipt_of(item, community, screen.feed_viewport[3]) else None


def receipt_of(item, community, bottom):
    """Whether the item is the receipt of a post of `community`. A receipt that reaches the
    bottom of the feed names no community: the row that names it is not drawn yet. Android clips
    bounds to the screen, so where the feed ends at the screen's bottom, a cut receipt ends there
    too."""
    if item.receipt is None:
        return False
    if item.receipt.community is None:
        return item.bounds[3] >= bottom
    return names(item.receipt, community)


def names(receipt, community):
    return (receipt.community or "").casefold() == community.casefold()


def receipt_above(screen, key):
    """The receipt drawn above the post of `key` with no other post between them, or None."""
    keys = [item.key for item in screen.items]
    if key not in keys:
        return None
    for item in reversed(screen.items[: keys.index(key)]):
        if item.kind == "post":
            return None
        if item.receipt is not None:
            return item.receipt
    return None


def undo_feedback(app, hidden_post):
    """Bring back `hidden_post` with the Undo of the receipt above its successor, and select it."""
    with app._operation():
        app._require_valid()
        if hidden_post is None:
            raise Refusal("No Reddit post was hidden to bring back.")
        screen = app._snapshot()
        receipt = (
            receipt_above(screen, hidden_post.successor)
            if app.feed.shows(screen)
            else None
        )
        if (
            receipt is None
            or not names(receipt, hidden_post.community)
            or not visible_whole(receipt.undo, screen)
        ):
            raise Refusal("Reddit does not show the Undo of the hidden post.")
        with mutation():
            app._press(receipt.undo)
            app._poll(
                partial(on_screen, app, hidden_post.key), "the hidden Reddit post back"
            )
        app._choose(hidden_post.key)
