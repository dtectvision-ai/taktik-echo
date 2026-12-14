"""Explicit bounded visits and captures, always rechecking the source on return."""

import io
import re
from dataclasses import replace

from taktik.core.shared.behavior.gesture_primitives import _minimum_controlled_travel
from taktik.core.shared.behavior.tap import free_tap_zone
from taktik.core.shared.ui.geometry import bounds, free_regions, intersection, text_of
from taktik.core.social_media.facebook.services.browsing.version import FacebookError
from taktik.core.social_media.facebook.ui.chrome.engagement_bar import is_comment_count
from taktik.core.social_media.facebook.ui.lengths import (
    bounds_tolerance,
    tap_region_minimum,
)
from taktik.core.social_media.facebook.ui.nodes import native, parse, visible
from taktik.core.social_media.facebook.ui.screen import read_screen

from .engagement import source_control, tap_source
from .inline_text import expanded_post, read_inline
from .navigation import header_floor, motion
from .text_reading import CaptionReading


def _return(app, source):
    app._back()
    _verify_return(app, source)


def _verify_return(app, source):
    current = app.observe()
    if current is None or current.content_key != source.content_key:
        raise FacebookError(
            "Facebook inspection did not restore its source occurrence."
        )


def _comments_close_header(screen, bounds):
    return (
        bounds[1] == screen.viewport[1] and bounds[3] - bounds[1] < screen.size[0] * 0.1
    )


def _return_from_comments(app, source, close_expected):
    screen = app._snapshot()
    if screen.kind != "comments":
        raise FacebookError("Facebook comment context changed before return.")
    if close_expected or screen.comments_close_present:
        target = screen.control("Close")
        if target is None or not _comments_close_header(screen, target.bounds):
            raise FacebookError.unsupported(
                "Missing or ambiguous native comments Close."
            )
        app._tap(screen, "Close")
    else:
        app._back()
    _verify_return(app, source)


def revealed_caption_date(source, expanded):
    before = source.context.get("caption_details")
    after = expanded.context.get("caption_details")
    if (
        not before
        or not after
        or before["publication_date"] is not None
        or after["publication_date"] is None
        or before.get("translation") != after.get("translation")
    ):
        return False
    original, current = before["bounds"], after["bounds"]
    return (
        current[0] == original[0]
        and current[2:] == original[2:]
        and current[1] < original[1]
    )


def read_shared_text(app, source, max_scrolls):
    current, scrolls = source, 0
    stop_reason = "scroll_limit"
    while not current.context["shared_post"]["caption_complete"]:
        if current.context["shared_post"]["caption_truncated"]:
            stop_reason = "expansion_unavailable"
            break
        if scrolls == max_scrolls:
            break
        screen = app._screen
        margin = current.author.bounds[1] - header_floor(screen)
        if margin < _minimum_controlled_travel(screen.size[1]):
            stop_reason = "source_header_limit"
            break
        app._gesture(screen, distance_limit=margin)
        after = app._context(app._snapshot(), reference=screen, scrolling=True)
        matches = [
            (index, post)
            for index, post in enumerate(after.posts)
            if post.navigation_key == source.navigation_key
            and post.content_key == source.content_key
            and post.observable
            and post.author is not None
        ]
        if len(matches) != 1 or motion(screen, after) is None:
            raise FacebookError("Shared text framing lost its outer source evidence.")
        app._select(after, matches[0][0])
        current = app.observe()
        scrolls += 1
    _verify_return(app, source)
    shared = current.context["shared_post"]
    return {
        "source_key": source.content_key,
        "text": shared["caption"],
        "text_complete": shared["caption_complete"],
        "original_text_complete": source.context["shared_post"]["caption_complete"],
        "accessibility_text": shared["accessibility_caption"],
        "author_display_name": shared["author_display_name"],
        "destination_display_name": shared["destination_display_name"],
        "metadata": shared["metadata"],
        "disclosures": list(shared["disclosures"]),
        "view": "visible_source",
        "scrolls": scrolls,
        "stop_reason": "complete" if shared["caption_complete"] else stop_reason,
    }


def read_more(app, *, max_scrolls=4, pause_at_inline_limit=False):
    if type(pause_at_inline_limit) is not bool:
        raise ValueError("Inline diagnostic checkpoint flag must be a bool.")
    if (
        not isinstance(max_scrolls, int)
        or isinstance(max_scrolls, bool)
        or not 0 <= max_scrolls <= 8
    ):
        raise ValueError("Text inspection requires 0-8 scrolls.")
    with app._operation():
        source = app.observe()
        if source is None:
            raise FacebookError.unsupported("Caption inspection requires a post.")
        if source.caption_complete is True:
            report = {
                "text": source.caption,
                "text_complete": True,
                "original_text_complete": True,
                "reading_viewports": 1,
                "text_exceeds_viewport": False,
            }
            if source.shared_identity:
                report["shared_post"] = read_shared_text(app, source, max_scrolls)
            return report
        if source.shared_identity:
            raise FacebookError.unsupported(
                "Shared-post caption expansion has no captured return layout."
            )
        if source.kind == "reel":
            target = source_control(
                source, lambda label: label == source.context.get("caption_target")
            )
            excluded = source.context.get("caption_exclusions")
            if (
                excluded is None
                or free_tap_zone(target.bounds, (*app._screen.overlays, *excluded))
                is None
            ):
                raise FacebookError.unsupported(
                    "The Reel caption has no safe expansion target."
                )
            tap_source(app, target, exclude=excluded)
            expanded = app._snapshot()
            app._context(expanded)
            matches = [
                (i, p)
                for i, p in enumerate(expanded.posts)
                if p.content_key == source.content_key
            ]
            if len(matches) != 1:
                raise FacebookError("Caption expansion changed the active Reel.")
            after = source_control(matches[0][1], lambda label: label == target.label)
            if after.bounds[3] - after.bounds[1] <= target.bounds[3] - target.bounds[
                1
            ] and not revealed_caption_date(source, matches[0][1]):
                raise FacebookError("Native Reel caption expansion was not verified.")
            app._select(expanded, matches[0][0])
            # Geometry proves expansion, but descriptions alone do not prove all lines rendered.
            return {
                "accessibility_text": source.context.get("accessibility_caption"),
                "text_complete": None,
                "original_text_complete": False,
                "expanded": True,
            }
        if app.workflow == "home" and source.context.get("caption_expansion_blocked"):
            raise FacebookError.unsupported(
                "The Home caption has no safe expansion target."
            )
        exact = [c for c in source.controls if c.label in {"more", "See more"}]
        target = (
            exact[0]
            if len(exact) == 1
            else source_control(
                source,
                lambda label: (
                    source.caption is not None
                    and label.startswith(source.caption)
                    and label.endswith("… more")
                ),
            )
        )
        if app.workflow == "home" and len(exact) != 1:
            region = source.context.get("caption_expansion_target")
            if region is None or intersection(region, target.bounds) != region:
                raise FacebookError.unsupported(
                    "The Home caption has no safe expansion target."
                )
            target = replace(target, bounds=region)
        tap_source(app, target)
        detail = app._wait(
            lambda s: (
                s.kind == "detail"
                or (app.workflow == "home" and expanded_post(s, source) is not None)
            ),
            "native post text",
        )
        if detail.kind != "detail":
            return read_inline(
                app,
                source,
                detail,
                max_scrolls,
                pause_at_inline_limit=pause_at_inline_limit,
            )
        if len(detail.posts) == 1:
            candidate = detail.posts[0]
            if (
                len(candidate.navigation_key) == 3
                and candidate.navigation_key[:2] == source.navigation_key[:2]
                and not candidate.navigation_key[2]
                and candidate.context.get("shared_post") is None
            ):
                raise FacebookError.unsupported("Native detail caption is unavailable.")
        candidates = [
            p
            for p in detail.posts
            if p.author_display_name == source.author_display_name
            and source.caption
            and p.navigation_key
            and "\n".join(p.navigation_key[2]).startswith(source.caption)
        ]
        if len(candidates) != 1:
            raise FacebookError("Native detail does not match the selected outer post.")
        main = candidates[0]
        body = main.navigation_key[2]
        reading, scrolls, displacement = CaptionReading(body), 0, 0
        stop_reason = "scroll_limit"
        has_more = any(c.label in {"more", "See more"} for c in main.controls) or any(
            re.search(r"(?:…|\.\.\.)\s*(?:more|See more)$", text) for text in body
        )
        while True:
            reading.observe(detail, main, displacement)
            complete = (
                len(body) == len(set(body))
                and set(body) <= reading.readable
                and not has_more
            )
            if complete:
                stop_reason = "complete"
                break
            if scrolls == max_scrolls:
                break
            app._gesture(detail)
            after = app._snapshot()
            scrolls += 1
            if after.kind != "detail":
                raise FacebookError("Native text inspection lost the detail page.")
            matching = [
                p
                for p in after.posts
                if p.navigation_key
                and p.navigation_key[0] == source.author_display_name
                and p.navigation_key[2] == body
            ]
            movement = motion(detail, after)
            if len(matching) != 1 or movement is None:
                stop_reason = "unverified_continuation"
                break
            displacement += movement
            detail, main = after, matching[0]
        report = {
            "text": "\n".join(text for text in body if text in reading.readable),
            "accessibility_text": "\n".join(body),
            "text_complete": complete,
            "original_text_complete": source.caption_complete,
            "expanded": True,
            "scrolls": scrolls,
            "reading_viewports": reading.viewports if complete else None,
            "text_exceeds_viewport": reading.exceeds_viewport if complete else None,
            "stop_reason": stop_reason,
        }
        _return(app, source)
        return report


def visit_profile(app):
    with app._operation():
        source = app.observe()
        profile = open_profile(app, source)
        report = {
            "author_display_name": profile.display_name,
            "author_profile_url": profile.profile_url,
            "text": [s.text for s in profile.spans if s.visible],
            "complete": False,
        }
        _return(app, source)
        return report


def open_profile(app, source):
    if source is None or source.author is None:
        raise FacebookError.unsupported(
            "No safe author control; story avatars are excluded."
        )
    current = app.observe()
    if current is None or current.content_key != source.content_key:
        raise FacebookError("The source changed before opening its author profile.")
    if current.author is None:
        raise FacebookError.unsupported(
            "The selected author control is no longer available."
        )
    excluded = [
        control.bounds
        for control in current.controls
        if (control.label, control.bounds)
        != (current.author.label, current.author.bounds)
        and control.label not in {"Reels tab details", "Tap to show video controls"}
    ]
    covers = (*app._screen.overlays, *excluded)
    minimum = tap_region_minimum(app._screen.size)
    if not list(free_regions(current.author.bounds, covers, minimum)):
        raise FacebookError.unsupported(
            "The selected author control is covered by other controls."
        )
    tap_source(app, current.author, exclude=excluded)
    profile = app._wait(lambda s: s.kind == "profile", "author profile")
    if profile.display_name != source.author_display_name:
        raise FacebookError("Native profile header does not match the selected author.")
    return profile


def frame_album(app, source, media):
    screen = app._screen
    if app.workflow != "home" or not source.context.get("album_count"):
        raise FacebookError.unsupported("Media framing requires a native Home album.")
    if source.author is None:
        raise FacebookError.unsupported(
            "Media framing requires the retained source author."
        )
    crop = intersection(media.bounds, screen.viewport)
    if crop == media.bounds:
        return source, 0, None
    if crop is None or not media.visible or crop[:3] != media.bounds[:3]:
        raise FacebookError.unsupported(
            "Media framing requires a bottom-clipped native index."
        )
    margin = source.author.bounds[1] - header_floor(screen)
    if margin < _minimum_controlled_travel(screen.size[1]):
        raise FacebookError.unsupported(
            "Media framing cannot retain the source header."
        )
    app._gesture(screen, distance_limit=margin)
    after = app._context(app._snapshot(), reference=screen, scrolling=True)
    movement = motion(screen, after)
    matches = [
        (index, post)
        for index, post in enumerate(after.posts)
        if post.content_key == source.content_key
        and post.navigation_key == source.navigation_key
        and post.observable
        and post.author is not None
        and post.author_display_name == source.author_display_name
    ]
    if (
        len(matches) != 1
        or movement is None
        or movement >= -bounds_tolerance(screen.size)
    ):
        raise FacebookError("Media framing lost its source or native movement.")
    index, current = matches[0]
    indices = [item for item in current.media if item.index == media.index]
    displacement = current.author.bounds[1] - source.author.bounds[1]
    # The landmark mean must identify one integral source translation uniquely.
    if (
        abs(displacement - movement) >= 0.5
        or current.author.bounds
        != (
            source.author.bounds[0],
            source.author.bounds[1] + displacement,
            source.author.bounds[2],
            source.author.bounds[3] + displacement,
        )
        or current.author.bounds[1] < header_floor(after)
        or len(indices) != 1
        or (indices[0].total, indices[0].kind) != (media.total, media.kind)
        or current.context.get("album_count") != source.context.get("album_count")
        or not indices[0].visible
        or indices[0].bounds[:3]
        != (media.bounds[0], media.bounds[1] + displacement, media.bounds[2])
    ):
        raise FacebookError("Media framing changed its author or native indices.")
    app._select(after, index)
    return app.observe(), 1, movement


def indexed_media(source, index):
    matches = (
        [
            m
            for i, m in enumerate(source.media)
            if (m.index if m.index is not None else i) == index
        ]
        if source is not None
        else []
    )
    if source is None or len(matches) != 1:
        raise FacebookError.unsupported(
            "The requested native media index is unavailable."
        )
    if any(
        a.bounds == b.bounds
        for i, a in enumerate(source.media)
        for b in source.media[i + 1 :]
    ):
        raise FacebookError.unsupported("Album media geometry is ambiguous.")
    return matches[0]


def frame_media(app, *, index=0):
    if not isinstance(index, int) or isinstance(index, bool) or index < 0:
        raise ValueError("Media framing requires a nonnegative integer index.")
    with app._operation():
        source = app.observe()
        media = indexed_media(source, index)
        source, scrolls, movement = frame_album(app, source, media)
        media = indexed_media(source, index)
        crop = intersection(media.bounds, app._screen.viewport)
        if not media.visible or crop is None:
            raise FacebookError.unsupported("The framed native media is not visible.")
        return {
            "source_key": source.content_key,
            "index": index,
            "crop": crop,
            "partial": crop != media.bounds,
            "total": media.total,
            "framing_scrolls": scrolls,
            "framing_movement": movement,
        }


def inspect_media(app, *, index=0, frame_count=1, interval=1.0, max_scrolls=0):
    if (
        not isinstance(index, int)
        or isinstance(index, bool)
        or index < 0
        or not isinstance(frame_count, int)
        or isinstance(frame_count, bool)
        or not 1 <= frame_count <= 8
        or not 0 <= interval <= 30
        or not isinstance(max_scrolls, int)
        or isinstance(max_scrolls, bool)
        or not 0 <= max_scrolls <= 1
    ):
        raise ValueError(
            "Media inspection requires an index, 1-8 frames, a 0-30 second interval "
            "and 0-1 framing scrolls."
        )
    with app._operation():
        source = app.observe()
        media = indexed_media(source, index)
        scrolls, movement = 0, None
        if max_scrolls:
            source, scrolls, movement = frame_album(app, source, media)
            media = indexed_media(source, index)
        crop = intersection(media.bounds, app._screen.viewport)
        if not media.visible or crop is None:
            raise FacebookError.unsupported("The media is not visibly capturable.")

        def verify_media():
            current = app.observe()
            if (
                current.media != source.media
                or intersection(media.bounds, app._screen.viewport) != crop
            ):
                raise FacebookError(
                    "Media visibility or geometry changed during capture."
                )

        frames = []
        for number in range(frame_count):
            if number:
                app.phone.wait(interval, purpose="frame")
            verify_media()
            screenshot = app.phone.read("screenshot")
            verify_media()
            if screenshot.size != app._screen.size:
                raise FacebookError("Screenshot dimensions changed during capture.")
            buffer = io.BytesIO()
            screenshot.crop(crop).save(buffer, format="PNG")
            frames.append(buffer.getvalue())
        return {
            "source_key": source.content_key,
            "index": index,
            "frames": frames,
            "crop": crop,
            "partial": crop != media.bounds,
            "total": media.total,
            "view": "visible_source",
            "framing_scrolls": scrolls,
            "framing_movement": movement,
            "framing_requested": max_scrolls,
        }


def _comment_control(source):
    """The comment count, never a Comment button that only opens the composer."""
    return source_control(source, is_comment_count)


def _entry_header(source, screen):
    if (
        source.author is None
        or not source.observable
        or not source.navigation_key
        or source.shared_identity
        or source.context.get("shared_post")
        or source.kind != "post"
        or len(source.media) != 1
        or source.media[0].kind != "image"
        or source.context.get("album_count")
        or any(intersection(source.bounds, cover) for cover in screen.overlays)
        or screen.clipboard_text is not None
        or source.author.bounds[1] < header_floor(screen)
    ):
        raise FacebookError.unsupported(
            "Comment entry framing requires an uncovered Home photo header."
        )
    labels = (
        source.navigation_key[0],
        *source.navigation_key[1],
        *source.navigation_key[2],
    )
    spans = [s for s in source.navigation_spans if s.text in labels]
    if (
        not source.navigation_key[1]
        or len(source.navigation_key[2]) != 1
        or len(spans) != len(labels)
        or len({s.text for s in spans}) != len(labels)
        or any(
            not s.visible or intersection(s.bounds, screen.viewport) != s.bounds
            for s in spans
        )
    ):
        raise FacebookError.unsupported(
            "Comment entry framing requires complete source header evidence."
        )
    return tuple(spans)


def _frame_comment_entry(app, source):
    screen = app._screen
    if app.workflow != "home" or source.bounds[3] <= screen.viewport[3]:
        raise FacebookError.unsupported(
            "Comment entry framing requires a bottom-clipped Home source."
        )
    header = _entry_header(source, screen)
    margin = source.author.bounds[1] - header_floor(screen)
    if margin < _minimum_controlled_travel(screen.size[1]):
        raise FacebookError.unsupported(
            "Comment entry framing cannot retain the source header."
        )
    app._gesture(screen, distance_limit=margin)
    after = app._context(app._snapshot(), reference=screen, scrolling=True)
    movement = motion(screen, after)
    matches = [
        (index, post)
        for index, post in enumerate(after.posts)
        if post.content_key == source.content_key
    ]
    if (
        len(matches) != 1
        or movement is None
        or movement >= -bounds_tolerance(screen.size)
    ):
        raise FacebookError("Comment entry framing lost its source or native movement.")
    index, current = matches[0]
    current_header = _entry_header(current, after)
    displacement = current.author.bounds[1] - source.author.bounds[1]
    if (
        current.navigation_key != source.navigation_key
        or abs(displacement - movement) >= 0.5
        or current.bounds[:3]
        != (source.bounds[0], source.bounds[1] + displacement, source.bounds[2])
        or len(header) != len(current_header)
        or any(
            old.text != new.text
            or new.bounds
            != (
                old.bounds[0],
                old.bounds[1] + displacement,
                old.bounds[2],
                old.bounds[3] + displacement,
            )
            for old, new in zip(header, current_header)
        )
    ):
        raise FacebookError("Comment entry framing changed its source header geometry.")
    app._select(after, index)
    return current, movement


def _labelled(node, label):
    """The node carries the label itself or, wordless, through its descendants' one text."""
    if text_of(node):
        return text_of(node) == label
    return {text_of(n) for n in node.iterdescendants("node")} - {""} == {label}


def _fresh_comment_entry(app, source):
    app.guard.check()
    raw, size = app._read_in_front()
    screen = app._context(read_screen(raw, size))
    matches = [
        (i, p)
        for i, p in enumerate(screen.posts)
        if p.content_key == source.content_key
    ]
    if (
        len(matches) != 1
        or any(intersection(source.bounds, cover) for cover in screen.overlays)
        or screen.clipboard_text is not None
    ):
        raise FacebookError.unsupported(
            "Comments entry source is obscured or ambiguous."
        )
    index, current = matches[0]
    if (
        not current.observable
        or current.bounds != source.bounds
        or current.navigation_key != source.navigation_key
        or current.author != source.author
        or current.navigation_spans != source.navigation_spans
    ):
        raise FacebookError("Comments entry source changed before input.")
    target = _comment_control(current)
    if target != _comment_control(source):
        raise FacebookError("Comments entry control changed before input.")
    root = parse(raw)
    nodes = (
        [
            node
            for node in root.iter("node")
            if _labelled(node, target.label)
            and bounds(node) == target.bounds
            and node.get("clickable") == "true"
            and native(node)
            and visible(node, screen.viewport, screen.overlays)
        ]
        if root is not None
        else []
    )
    if root is None or len(nodes) != 1:
        raise FacebookError.unsupported(
            "Comments entry requires one fully exposed native source control."
        )
    owner_path = {nodes[0], *nodes[0].iterancestors("node")}
    if any(
        node not in owner_path
        and any(
            node.get(role) == "true"
            for role in ("clickable", "checkable", "long-clickable")
        )
        and native(node)
        and intersection(bounds(node), target.bounds)
        for node in root.iter("node")
    ):
        raise FacebookError.unsupported(
            "Comments entry is covered by a competing native action."
        )
    app._select(screen, index)
    return current, target


def _comment_entry_ready(source, screen):
    if not any(is_comment_count(c.label) for c in source.controls):
        return False
    target = _comment_control(source)
    spans = [span for span in source.spans if span.text == target.label]
    if len(spans) != 1:
        raise FacebookError.unsupported(
            "Comment entry requires unambiguous native control geometry."
        )
    span = spans[0]
    # The count is the control's own label on one layout and its child's text on another.
    if span.visible and intersection(span.bounds, target.bounds) == span.bounds:
        return True
    if (
        not span.visible
        and span.bounds[3] > screen.viewport[3]
        and span.bounds[:3] == target.bounds[:3]
        and intersection(span.bounds, screen.viewport) == target.bounds
    ):
        return False
    raise FacebookError.unsupported(
        "Comment entry control is covered or has unsupported clipping."
    )


def _comments_entry(app, source, max_scrolls):
    movements = []
    while not _comment_entry_ready(source, app._screen):
        if len(movements) == max_scrolls:
            raise FacebookError.unsupported(
                "No source Comment within the entry framing limit."
            )
        source, movement = _frame_comment_entry(app, source)
        movements.append(movement)
    source, target = _fresh_comment_entry(app, source)
    return source, target, movements


def inspect_thread(app, *, max_posts=10, max_scrolls=4, max_entry_scrolls=0):
    if (
        not isinstance(max_posts, int)
        or isinstance(max_posts, bool)
        or not 1 <= max_posts <= 100
        or not isinstance(max_scrolls, int)
        or isinstance(max_scrolls, bool)
        or not 0 <= max_scrolls <= 8
        or not isinstance(max_entry_scrolls, int)
        or isinstance(max_entry_scrolls, bool)
        or not 0 <= max_entry_scrolls <= 8
    ):
        raise ValueError(
            "Comment inspection requires 1-100 posts, 0-8 comment scrolls and 0-8 entry scrolls."
        )
    with app._operation():
        source = app.observe()
        if source is None:
            raise FacebookError.unsupported("No selected post to inspect.")
        movements = []
        if max_entry_scrolls:
            source, target, movements = _comments_entry(app, source, max_entry_scrolls)
        else:
            target = _comment_control(source)
        tap_source(app, target)
        screen = app._wait(lambda s: s.kind == "comments", "selected post comments")
        close_expected = screen.comments_close_present
        posts, seen, scrolls = [], set(), 0
        stop_reason = "scroll_limit"
        while True:
            for post in screen.posts:
                if post.content_key not in seen:
                    seen.add(post.content_key)
                    posts.append(
                        {
                            "author_display_name": post.author_display_name,
                            "text": post.caption,
                            "text_complete": post.caption_complete,
                        }
                    )
                if len(posts) == max_posts:
                    stop_reason = "post_limit"
                    break
            if len(posts) == max_posts or scrolls == max_scrolls:
                break
            app._gesture(screen)
            after = app._snapshot()
            scrolls += 1
            if after.kind != "comments":
                raise FacebookError(
                    "Facebook comment context changed during inspection."
                )
            close_expected = close_expected or after.comments_close_present
            if motion(screen, after) is None:
                stop_reason = "no_progress"
                break
            screen = after
        _return_from_comments(app, source, close_expected)
        return {
            "source_key": source.content_key,
            "comments": posts,
            "scrolls": scrolls,
            "complete": False,
            "stop_reason": stop_reason,
            "main_author": source.author_display_name,
            **(
                {
                    "entry_scrolls": len(movements),
                    "entry_movements": movements,
                    "entry_requested": max_entry_scrolls,
                }
                if max_entry_scrolls
                else {}
            ),
        }
