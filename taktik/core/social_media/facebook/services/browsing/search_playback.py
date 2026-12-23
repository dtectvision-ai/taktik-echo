"""A bounded visit to a selected Facebook search Reel."""

from PIL import ImageChops

from taktik.core.shared.phone_interaction import Result, Status
from taktik.core.shared.ui.geometry import intersection

from .version import FacebookError


def _matches(source, player):
    if source.author_display_name != player.author_display_name:
        return False
    caption = " ".join((source.caption or "").replace("\u2060", "").split())
    actual = " ".join((player.caption or "").split())
    if caption.endswith("…"):
        # A preview is cut at a byte: a letter cut in half shows as "?" before the ellipsis.
        prefix = caption[:-1].strip().rstrip("?")
        return bool(prefix) and actual.startswith(prefix)
    return bool(caption) and actual == caption


def _sample(app, player):
    # Ignore the progress bar, side controls, author and caption.
    x, y, right, bottom = player.bounds
    dx, dy = (right - x) // 5, (bottom - y) // 4
    image = app.phone.read("screenshot")
    if image.size != app._screen.size:
        raise FacebookError("Facebook player screenshot changed dimensions.")
    return (
        image.crop((x + dx, y + dy, right - dx, bottom - dy))
        .convert("L")
        .resize((64, 64))
    )


def _moved(before, after):
    # Require a visible change across at least 2% of the interior, not a few noisy pixels.
    return sum(ImageChops.difference(before, after).histogram()[12:]) >= 82


def _visit(app, source, target, seconds):
    app.phone.tap(target).require()
    opened = app._wait_settled(
        lambda s: s.kind == "search_player", "opened search Reel"
    )
    refusal = _verify_playback(app, source, opened, seconds)
    # A recognized player can be closed even when its caption or author
    # cannot prove playback. Never skip until the same tile is back in place.
    app._back()
    app._wait(
        lambda s: s.kind == "search_results" and app._matches_context(s),
        "original search",
    )
    app.observe()
    return refusal


def _verify_playback(app, source, opened, seconds):
    (player,) = opened.posts
    if (
        not _matches(source, player)
        or sum(_matches(post, player) for post in app._screen.posts) != 1
    ):
        return "Cannot attribute the player to the selected search Reel."

    def verify():
        current = app._snapshot()
        if (
            current.kind != "search_player"
            or current.posts != opened.posts
            or current.size != opened.size
        ):
            raise FacebookError("The selected search Reel changed during viewing.")

    first = _sample(app, player)
    app.phone.wait(0.5, purpose="viewing")
    verify()
    middle = _sample(app, player)
    app.phone.wait(0.5, purpose="viewing")
    verify()
    last = _sample(app, player)
    moving = _moved(first, middle) and _moved(middle, last)
    verify()
    while moving and seconds > 0:
        chunk = min(seconds, 5)
        app.phone.wait(chunk, purpose="viewing")
        verify()
        seconds -= chunk
    return None if moving else "Search Reel motion was not confirmed."


def watch(app, seconds):
    if not 0 <= seconds <= 300:
        raise ValueError("Invalid viewing duration.")
    with app._operation():
        source = app.observe()
        if (
            source is None
            or source.kind != "reel_result"
            or source.scroll_surface is None
            or len(source.media) != 1
            or not source.controls
            or not source.media[0].visible
            or app._screen.overlays
        ):
            raise FacebookError.unsupported("No visible search Reel to open.")
        x, y, right, bottom = source.media[0].bounds
        dx, dy = (right - x) // 4, (bottom - y) // 4
        target = (x + dx, y + dy, right - dx, bottom - dy)
        if (
            intersection(target, app._screen.viewport) != target
            or intersection(target, source.bounds) != target
        ):
            raise FacebookError.unsupported("Search Reel is clipped.")
        hits = [
            control
            for control in app._screen.controls
            if intersection(control.bounds, target)
        ]
        if (
            len(hits) != 1
            or hits[0].label != source.scroll_surface.label
            or hits[0].bounds != source.scroll_surface.bounds
        ):
            raise FacebookError.unsupported("Search Reel tap is ambiguous.")
        app.guard.check()
        try:
            refusal = _visit(app, source, target, seconds)
            app.guard.check()
        except Exception as error:
            message = f"Facebook search Reel visit unconfirmed. {error}"
            raise FacebookError(
                message, result=Result(Status.UNCERTAIN, detail=message)
            ) from error
    # The input outcome is known and the original item is back in front.
    # Decline credit without invalidating the verified browsing session.
    if refusal is not None:
        raise FacebookError.unsupported(refusal)
