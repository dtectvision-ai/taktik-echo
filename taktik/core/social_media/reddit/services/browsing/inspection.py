"""Inspections of the selected Reddit post that visit another screen and come back: its post
detail for the full body, the comments and the author's profile, and the media viewer for frames.

A visit succeeds once its content is read. It then leaves each visited screen through its native
Back control, or the system Back command where none shows, and reads the screen it lands on: the
source post selected again, another post selected, or a screen that is no feed, after which the
next call needs `recover()`.
"""

import io
from functools import partial
from operator import attrgetter

from taktik.core.shared.ui.geometry import intersection
from taktik.core.social_media.reddit.services.browsing.version import (
    RedditError,
    Refusal,
)
from taktik.core.social_media.reddit.ui.detail import (
    Comment,
    MoreReplies,
    placed_replies,
)
from taktik.core.social_media.reddit.ui.posts import SEPARATOR
from taktik.core.social_media.reddit.ui.screen import VISITS

# The screens a visit may leave open: the visits themselves, the post menu and the viewer.
VISITED = VISITS | {"post_menu", "media_viewer"}
# Back closes the age gate onto the profile behind it, which then failed to load and reads unknown.
PROFILE_VISITED = VISITED | {"age_gate", "unknown"}
# Share of the screen left above a comment that a scroll brings to the top, so that it does not
# start exactly on the top edge.
COMMENT_LEAD = 0.02
FRAME_BOX = (1024, 1024)
FRAME_QUALITY = 80


def visit(app, open_, read, *, leaving=VISITED):
    """Open a visit from the selected post with `open_`, read it with `read`, and come back
    through the screens of `leaving`.

    The report gains `returned`: `same_post`, `other_post` or `off_feed`. A refusal found before
    any input sends none; one found after the visit opened comes back first. Either keeps browsing
    valid when it lands on a feed.
    """
    with app._operation():
        app._require_valid()
        screen = app._snapshot()
        item = app._selection(screen)
        if item is None:
            raise RedditError("Reddit shows no selected post to inspect.")
        opened = open_(app, screen, item)
        try:
            report = read(app, opened, item)
        except Refusal as refusal:
            refusal.returned = leave(app, item.key, leaving)
            raise
        return {**report, "returned": leave(app, item.key, leaving)}


def leave(app, source_key, leaving=VISITED):
    """Leave every visited screen, then tell where browsing landed. A failure to leave keeps what
    the visit read: browsing landed on no feed then, and needs `recover()`."""
    try:
        screen = app._leave(app._snapshot(), leaving)
    except RedditError:
        screen = None
    return app._land(screen, source_key)


def visible(rect, screen):
    """The part of `rect` the screen's viewport shows, or None."""
    return intersection(rect, screen.viewport) if rect is not None else None


def visible_whole(rect, screen):
    return rect is not None and visible(rect, screen) == rect


def shown_target(app, screen, item, target_of):
    """The part of `target_of(item)` the viewport shows, once the post is scrolled up until the
    target shows whole, as a target the bottom bar cuts to a sliver is too thin to tap; None for
    a post that draws no such target."""
    if target_of(item) is None:
        return None
    screen, item = app._frame(screen, item, lambda s, i: visible_whole(target_of(i), s))
    return visible(target_of(item), screen)


def open_detail(app, screen, item):
    target = shown_target(app, screen, item, attrgetter("title_bounds"))
    if target is None:
        raise Refusal("Reddit does not show the title that opens the post detail.")
    app._press(target)
    previous = None

    def ready(current):
        nonlocal previous
        if current.kind != "post_detail":
            previous = None
            return current.kind == "media_viewer"
        detail = current.detail
        if detail.title:
            return True
        # A fully rendered but unidentifiable detail can be left safely. Give
        # an arriving title another read before refusing the inspection.
        settled = detail == previous
        previous = detail
        return settled and bool(
            detail.community and (detail.paragraphs or detail.body_ended)
        )

    return app._settled(ready, "the Reddit post detail")


def detail_of(screen, post):
    """The detail the screen opened for `post`."""
    if screen.kind != "post_detail":
        raise Refusal("Reddit opens the media viewer for this post, not its detail.")
    detail = screen.detail
    if not detail.title:
        raise Refusal("Reddit shows no unique title for this post detail.")
    if not names_post(detail, post):
        raise RedditError("Reddit opened the detail of another post.")
    return detail


def names_post(detail, post):
    """Whether a detail shows `post`: its community, its author where the feed named one, and
    its title, which the feed text starts with even where the feed split title and body unsure."""
    shown = post.title + (SEPARATOR + post.body if post.body else "")
    return (
        (detail.community or "").casefold() == post.community.casefold()
        and (not post.author or detail.author == post.author)
        and (
            shown.startswith(detail.title)
            if post.body or post.split_ambiguous
            else post.title == detail.title
        )
    )


def read_more(app, *, max_scrolls):
    return visit(app, open_detail, partial(read_body, max_scrolls=max_scrolls))


def read_body(app, screen, item, *, max_scrolls):
    detail = detail_of(screen, item.post)
    found = list(detail.paragraphs)
    scrolls = 0
    while not screen.detail.body_ended and scrolls < max_scrolls:
        moved = scroll(app, screen)
        scrolls += 1
        if moved.detail == screen.detail:
            break
        screen = moved
        found = merged(found, screen.detail.paragraphs)
    return {
        "title": detail.title,
        "flair": detail.flair,
        "body": "\n".join(found),
        "complete": screen.detail.body_ended,
        "scrolls": scrolls,
    }


def merged(seen, shown, key=lambda value: value):
    """`seen` followed by what `shown` adds: `shown` starts with the longest tail of `seen` it
    repeats, as each scroll moves less than a screen."""
    seen_keys, shown_keys = [key(v) for v in seen], [key(v) for v in shown]
    overlap = next(
        (
            size
            for size in range(min(len(seen), len(shown)), 0, -1)
            if seen_keys[-size:] == shown_keys[:size]
        ),
        0,
    )
    repeated = [
        fuller(older, newer)
        for older, newer in zip(seen[len(seen) - overlap :], shown[:overlap])
    ]
    return [*seen[: len(seen) - overlap], *repeated, *shown[overlap:]]


def fuller(older, newer):
    """The newer copy of an item two screens show, unless only the older one is a whole comment."""
    if isinstance(older, Comment) and older.complete and not newer.complete:
        return older
    return newer


def scroll(app, screen, travel=None):
    """The post detail after scrolling it up by `travel`, by as far as one gesture may go when
    None."""
    app._scroll_up(screen, travel)
    return app._settled(lambda s: s.kind == "post_detail", "the Reddit post detail")


def inspect_thread(app, *, max_posts, max_scrolls):
    return visit(
        app,
        open_detail,
        partial(read_thread, max_posts=max_posts, max_scrolls=max_scrolls),
    )


def read_thread(app, screen, item, *, max_posts, max_scrolls):
    """Read comments down the detail until `max_posts` comments, `max_scrolls` scrolls or the end
    of what the detail loaded. Collapsed comments and rows of more replies are reported as such,
    never expanded, and the report never claims to cover the whole thread."""
    detail = detail_of(screen, item.post)
    rows = list(screen.detail.rows)
    scrolls = 0
    stopped = "end"
    while comments_in(rows) < max_posts:
        if scrolls == max_scrolls:
            stopped = "max_scrolls"
            break
        moved = scroll(app, screen, thread_travel(screen))
        scrolls += 1
        if moved.detail == screen.detail:
            break
        screen = moved
        rows = merged(rows, screen.detail.rows, attrgetter("key"))
    else:
        stopped = "max_posts"
    # One screen may show too few comments to place a row of more replies that another placed.
    entries = [thread_entry(row) for row in placed_replies(rows) if row.complete]
    return {
        "title": detail.title,
        "comments": within(entries, max_posts),
        "partial_comments": sum(not row.complete for row in rows),
        "scrolls": scrolls,
        "stopped": stopped,
    }


def comments_in(rows):
    return sum(isinstance(row, Comment) and row.complete for row in rows)


def thread_travel(screen):
    """How far to scroll so that the first comment the screen cuts starts at the top, where its
    whole body shows if it fits; None scrolls as far as a gesture may."""
    pending = next((row for row in screen.detail.rows if not row.complete), None)
    lead = screen.size[1] * COMMENT_LEAD
    top = screen.viewport[1]
    if pending is None or pending.top - top <= lead:
        return None
    return pending.top - top - lead


def thread_entry(row):
    if isinstance(row, MoreReplies):
        return {
            "kind": "more_replies",
            "count": row.count,
            "label": row.label,
            "depth": row.depth,
        }
    if row.collapsed:
        return {
            "kind": "collapsed",
            "author": row.author,
            "depth": row.depth,
            "age": row.age,
        }
    return {
        "kind": "comment",
        "author": row.author,
        "depth": row.depth,
        "age": row.age,
        "score": row.score,
        "score_label": row.score_label,
        "body": row.body,
    }


def within(entries, max_posts):
    """The entries up to the `max_posts`th comment, collapsed ones included."""
    kept, comments = [], 0
    for entry in entries:
        if entry["kind"] != "more_replies":
            if comments == max_posts:
                break
            comments += 1
        kept.append(entry)
    return kept


def visit_profile(app):
    return visit(app, open_detail, read_profile, leaving=PROFILE_VISITED)


def read_profile(app, screen, item):
    detail = detail_of(screen, item.post)
    target = visible(detail.author_target, screen)
    if detail.author is None or target is None:
        raise Refusal("The Reddit post detail names no author to visit.")
    app._press(target)
    shown = app._settled(
        lambda s: s.kind in ("user_profile", "age_gate"), "the author's Reddit profile"
    )
    if shown.kind == "age_gate":
        raise Refusal("Reddit asks for a birthday before the author's profile.")
    profile = shown.user
    if profile.username is None:
        raise Refusal(
            "The Reddit profile shows no username to check against the author."
        )
    if profile.username.casefold() != detail.author.casefold():
        raise RedditError("Reddit opened the profile of another user.")
    return {
        "username": profile.username,
        "display_name": profile.display_name,
        "karma": profile.karma,
        "contributions": profile.contributions,
        "account_age": profile.account_age,
        "active_in": profile.active_in,
    }


def inspect_media(app, *, frame_count, interval):
    return visit(
        app,
        open_viewer,
        partial(read_media, frame_count=frame_count, interval=interval),
    )


def open_viewer(app, screen, item):
    target = shown_target(app, screen, item, lambda item: upper_part(item.media_bounds))
    if target is None:
        raise Refusal("The selected Reddit post shows no media that opens the viewer.")
    app._press(target)
    opened = app._settled(
        lambda s: s.kind in ("media_viewer", "post_detail"), "the Reddit media viewer"
    )
    return at_rest(app, opened) if opened.kind == "media_viewer" else opened


def upper_part(rect):
    """The top quarter of the media `rect`, where a tap opens the viewer. A video that played to its
    end, as the feed shows one after its viewer was left, draws a replay control over the middle,
    which takes the taps there and opens nothing."""
    if rect is None:
        return None
    left, top, right, bottom = rect
    return (left, top, right, top + (bottom - top) // 4)


def at_rest(app, screen):
    """The viewer once two reads in a row show it the same. It slides in from the right, and a
    frame cropped by a read taken during the slide would show the wrong part of the screen. Its
    overlays are not waited for: when they hide depends on a timer of Reddit."""
    previous = screen.viewer

    def unmoved():
        nonlocal previous
        current = app._snapshot()
        if current.kind == "media_viewer" and current.viewer == previous:
            return current
        previous = current.viewer
        return None

    return app._poll(unmoved, "the Reddit media viewer at rest")


def read_media(app, screen, item, *, frame_count, interval):
    if screen.kind != "media_viewer":
        raise Refusal("Reddit opens the post detail for this media, not the viewer.")
    viewer = screen.viewer
    shown = item.post.title + (SEPARATOR + item.post.body if item.post.body else "")
    if viewer.title is not None and not shown.startswith(viewer.title):
        raise RedditError("Reddit opened the media of another post.")
    if viewer.capture is None:
        raise RedditError("The Reddit media viewer shows no content to capture.")
    count = frame_count if viewer.media == "video" else 1
    frames = capture(app, viewer.capture, count, interval)
    return {
        "media_type": viewer.media,
        "title": viewer.title,
        "body": viewer.body,
        "author": viewer.author,
        "frames": frames,
        # Overlays still covered part of the content when the viewer was read.
        "partial": viewer.capture != viewer.content,
    }


def capture(app, area, count, interval):
    """JPEG frames of `area` of the viewer, `interval` seconds apart."""
    frames = []
    for index in range(count):
        if index:
            app.phone.wait(interval, purpose="frame")
        frames.append(jpeg(app, area))
    return frames


def jpeg(app, area):
    image = app.phone.read("screenshot")
    if image.size != tuple(app.phone.read("size")):
        raise RedditError("The Reddit screenshot does not match the screen size.")
    frame = image.crop(area).convert("RGB")
    frame.thumbnail(FRAME_BOX)
    encoded = io.BytesIO()
    frame.save(encoded, format="JPEG", quality=FRAME_QUALITY)
    return encoded.getvalue()
