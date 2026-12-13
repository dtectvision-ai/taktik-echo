"""Engagement with the selected Reddit post: its vote, its save, the membership of the community
that owns it, and Show fewer posts like this on Home, which `undo_feedback` takes back.

Each change is sent once and verified by bounded rereads; a state that already matches is a
verified no-op that sends no change. Once a change was sent, a failure to verify it is `uncertain`:
the change may have happened, so it is never repeated (docs/reddit-plan.md, "Action mapping").
"""

from contextlib import contextmanager
from functools import partial
from operator import attrgetter

from taktik.core.shared.phone_interaction import InteractionError, Result, Status
from taktik.core.social_media.reddit.services.browsing.inspection import (
    VISITED,
    detail_of,
    open_detail,
    shown_target,
    visible,
    visit,
)
from taktik.core.social_media.reddit.services.browsing.version import (
    RedditError,
    Refusal,
)
from taktik.core.social_media.reddit.ui.labels import (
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
# Actions a post refuses for certain, before any input: a search result card shows no vote
# control and no media, Show fewer posts like this is a Home entry, and a post on a user's profile
# belongs to no community to join.
SEARCH_REFUSES = frozenset({"like", "downvote", "inspect", "not_interested"})
COMMUNITY_REFUSES = frozenset({"not_interested"})
USER_POST_REFUSES = frozenset({"follow", "unfollow"})
USER_PREFIXES = ("u/", "u_")
# The screens joining from a post's detail may leave open: the community and its sheet or dialog.
JOIN_VISITED = VISITED | {"subreddit", "sheet", "leave_dialog"}


def refused_actions(workflow, community):
    """The actions a post of `community` refuses for certain in `workflow`."""
    refused = {"search": SEARCH_REFUSES, "subreddit": COMMUNITY_REFUSES}.get(
        workflow, frozenset()
    )
    if is_user_profile(community):
        refused |= USER_POST_REFUSES
    return refused


def is_user_profile(community):
    return (community or "").startswith(USER_PREFIXES)


@contextmanager
def mutation(app):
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


def on_screen(app, key):
    """The screen and the post of `key` while the feed shows it, else None."""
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
        screen, item = selected(app)
        if item.vote_bounds is None:
            raise Refusal("Reddit shows no vote control for the selected post.")
        screen, item = app._frame(screen, item, vote_shown)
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
        with mutation(app):
            app._press(up if arrow == UP else down)
            app._poll(partial(voted, app, item.key, wanted), "the Reddit vote")


def vote_shown(screen, item):
    """Whether the viewport shows the whole vote control of the post."""
    rect = item.vote_bounds
    return rect is not None and visible(rect, screen) == rect


def shown_vote(app, screen, item):
    """The vote of a feed post whose whole vote control shows, `unknown` where none is read."""
    if not vote_shown(screen, item):
        return "unknown"
    return steady_vote(app, screen, item) or "unknown"


def steady_vote(app, screen, item):
    """The vote the screenshot shows, while the feed did not move since `screen` was read."""
    image = app.phone.read("screenshot")
    if image.size != screen.size:
        raise RedditError("The Reddit screenshot does not match the screen size.")
    if app._snapshot().layout() != screen.layout():
        return None
    return read_vote(image, item.vote_bounds)


def voted(app, key, wanted):
    """The vote verified once the feed shows the post again with `wanted`. A rating toast Reddit
    shows right after a vote covers the feed for a few seconds, so rereads wait it out."""
    found = on_screen(app, key)
    if found is None or not vote_shown(*found):
        return False
    return steady_vote(app, *found) == wanted


# Saves


def saved_state(app):
    """Whether the selected post is saved, as its menu shows, and where browsing landed."""
    if app.feed.workflow == "search":
        report = visit(app, open_detail, detail_menu_state)
        return report["saved"], report["returned"]
    with app._operation():
        app._require_valid()
        menu = feed_menu(app, *selected(app))
        state = saved_in(app, menu)
        close_menu(app)
        return state, "same_post"


def set_saved(app, selected_state):
    """Save or unsave in the menu a long press on a feed post's title opens, or in the Post menu
    of a search result's detail. Where browsing landed: always the same post in a feed."""
    if app.feed.workflow == "search":
        report = visit(
            app, open_detail, partial(save_in_detail, selected_state=selected_state)
        )
        return report["returned"]
    with app._operation():
        app._require_valid()
        screen, item = selected(app)
        menu = feed_menu(app, screen, item)
        state = saved_in(app, menu)
        if state != selected_state:
            with mutation(app):
                app._tap(menu, SAVE if selected_state else UNSAVE)
                verify_saved(
                    app, partial(reopen_feed_menu, app, item.key), selected_state
                )
        close_menu(app)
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


def saved_in(app, menu):
    """Whether the menu shows the post saved; a menu with neither entry is closed and refused."""
    if (SAVE in menu.controls) != (UNSAVE in menu.controls):
        return UNSAVE in menu.controls
    app._back()
    raise Refusal("The Reddit post menu offers neither Save nor Unsave.")


def verify_saved(app, reopen, selected_state):
    """Reopen the post menu until it shows `selected_state`, and leave it open. A menu opened
    before Reddit's save request returns keeps the old state for as long as it stays open, so a
    stale one is closed before the next reopen."""
    for attempt in range(MENU_REOPENS):
        menu = reopen()
        if saved_in(app, menu) == selected_state:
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
    return {"saved": saved_in(app, detail_menu(app, screen))}


def save_in_detail(app, screen, item, *, selected_state):
    detail_of(screen, item.post)
    menu = detail_menu(app, screen)
    if saved_in(app, menu) == selected_state:
        return {"saved": selected_state}
    with mutation(app):
        app._tap(menu, SAVE if selected_state else UNSAVE)
        verify_saved(app, partial(reopen_detail_menu, app), selected_state)
    return {"saved": selected_state}


# Memberships


def set_joined(app, selected_state):
    """Join or leave the community that owns the selected post: in its own feed with its
    membership control, elsewhere in the community the post's detail opens. Where browsing
    landed."""
    if app.feed.workflow != "subreddit":
        report = visit(
            app,
            open_detail,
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


def join_from_detail(app, screen, item, *, selected_state):
    detail = detail_of(screen, item.post)
    target = visible(detail.community_target, screen)
    if target is None:
        raise Refusal("The Reddit post detail shows no community icon to open.")
    app._press(target)
    community = community_page(app)
    if (community.community or "").casefold() != detail.community.casefold():
        raise RedditError("Reddit opened another community than the post's.")
    return {"changed": change_membership(app, community, selected_state)}


def community_page(app):
    """The community's own feed, once a sheet it opened with got one Back."""
    screen = app._settled(
        lambda s: s.kind == "sheet" or (s.kind == "subreddit" and s.items),
        "the Reddit community",
    )
    if screen.kind == "sheet":
        app._back()
        screen = app._settled(
            lambda s: s.kind == "subreddit" and s.items, "the Reddit community"
        )
    return screen


def change_membership(app, screen, selected_state):
    """Join or leave the community `screen` shows, and tell whether it changed anything."""
    shown = screen.membership
    if shown is None:
        raise Refusal("Reddit shows no Join or Leave control for the community.")
    if shown.joined == selected_state:
        return False
    with mutation(app):
        app._press(shown.bounds)
        if not selected_state:
            confirm_leave(app, screen.community)
        app._poll(
            membership_check(app, screen.community, selected_state),
            "the Reddit community membership",
        )
    return True


def confirm_leave(app, community):
    dialog = app._settled(lambda s: s.kind == "leave_dialog", "the Reddit leave dialog")
    if dialog.community.casefold() != community.casefold():
        raise RedditError("Reddit asks to leave another community.")
    app._tap(dialog, LEAVE)


def membership_check(app, community, selected_state):
    """A reread that accepts the community showing the wanted membership, and gives the welcome
    sheet a join opens one Back."""
    backed = False

    def check():
        nonlocal backed
        screen = app._snapshot()
        if screen.kind == "sheet" and not backed:
            app._back()
            backed = True
            return None
        shown = screen.membership
        return (
            screen.kind == "subreddit"
            and screen.community == community
            and shown is not None
            and shown.joined == selected_state
        )

    return check


# Show fewer posts like this


def not_interested(app):
    """Hide the selected Home post, then select the post after the receipt it leaves."""
    with app._operation():
        app._require_valid()
        if app.feed.workflow != "home":
            raise Refusal("Reddit offers Show fewer posts like this on Home only.")
        screen, item = selected(app)
        menu = feed_menu(app, screen, item)
        if SHOW_FEWER not in menu.controls:
            close_menu(app)
            raise Refusal(
                "The Reddit post menu does not offer Show fewer posts like this."
            )
        with mutation(app):
            app._tap(menu, SHOW_FEWER)
            screen = app._poll(
                partial(hidden, app, item.key, item.post.community),
                "the Reddit post hidden",
            )
        app._hidden = (item.key, item.post.community)
        app._select_after(screen, "hidden")


def hidden(app, key, community):
    """The feed once the post of `key` is gone and a receipt of its community shows."""
    screen = app._snapshot()
    if not app.feed.shows(screen) or key in {item.key for item in screen.items}:
        return None
    return screen if receipt_of(screen, community, shown=False) else None


def receipt_of(screen, community, *, shown=True):
    """The one receipt of a post of `community` hidden on the screen, with its Undo control on
    screen where `shown`."""
    receipts = [
        item.receipt
        for item in screen.items
        if item.kind == "hidden"
        and (item.receipt.community or "").casefold() == community.casefold()
        and (not shown or visible_whole(item.receipt.undo, screen))
    ]
    return receipts[0] if len(receipts) == 1 else None


def visible_whole(rect, screen):
    return rect is not None and visible(rect, screen) == rect


def undo_feedback(app):
    """Bring back the post `not_interested` hid with its receipt's Undo, and select it."""
    with app._operation():
        app._require_valid()
        if app._hidden is None:
            raise Refusal("No Reddit post was hidden to bring back.")
        key, community = app._hidden
        screen = app._snapshot()
        receipt = receipt_of(screen, community) if app.feed.shows(screen) else None
        if receipt is None:
            raise Refusal("Reddit does not show the Undo of the hidden post.")
        with mutation(app):
            app._press(receipt.undo)
            app._poll(partial(on_screen, app, key), "the hidden Reddit post back")
        app._hidden = None
        app._selected = key
        app._passed = (None, ())
