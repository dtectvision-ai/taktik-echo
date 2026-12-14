"""Read captured in-place Home expansion, then verify native collapse."""

import re
from dataclasses import replace

from taktik.core.shared.ui.geometry import intersection
from taktik.core.social_media.facebook.services.browsing.version import FacebookError

from .inline_checkpoint import InlineCaptionLimit
from .inline_return import revealed_photo_return
from .navigation import header_clearance, motion


def same_inline_header(source, candidate):
    before, after = source.navigation_key[:2], candidate.navigation_key[:2]
    if before == after:
        return True
    if len(before) != 2 or len(after) != 2 or before[0] != after[0]:
        return False
    if len(before[1]) != 1 or len(after[1]) != 1:
        return False
    pattern = r"([1-9]|[1-5][0-9])([mh])(•Shared with: .+)"
    old, new = re.fullmatch(pattern, before[1][0]), re.fullmatch(pattern, after[1][0])
    return (
        old is not None
        and new is not None
        and old[2] == new[2]
        and old[3] == new[3]
        and int(new[1]) <= {"m": 59, "h": 23}[new[2]]
        and int(new[1]) == int(old[1]) + 1
    )


def expanded_post(screen, source):
    if screen.kind not in {"home", "feed"} or not source.caption:
        return None
    matches = [
        p
        for p in screen.posts
        if p.author is not None
        and same_inline_header(source, p)
        and len(p.navigation_key[2]) == 1
        and p.navigation_key[2] != source.navigation_key[2]
        and p.navigation_key[2][0].startswith(source.caption)
        and not any(c.label in {"more", "See more"} for c in p.controls)
    ]
    return matches[0] if len(matches) == 1 else None


def _author_top(post):
    if post.author is None:
        raise FacebookError("Inline text traversal lost its source author.")
    return post.author.bounds[1]


def read_inline(app, source, screen, max_scrolls, *, pause_at_inline_limit=False):
    main = expanded_post(screen, source)
    if main is None or app.workflow != "home" or main.bounds[:2] != source.bounds[:2]:
        raise FacebookError("Inline expansion moved away from its source header.")
    screen = replace(screen, kind="home")
    body, scrolls, displacement = main.navigation_key[2][0], 0, 0
    reason = "scroll_limit"
    while main.caption_complete is not True:
        if scrolls == max_scrolls:
            break
        top = max(
            [screen.viewport[1]]
            + [
                r[3]
                for r in screen.overlays
                if r[0] <= screen.viewport[0]
                and r[2] >= screen.viewport[2]
                and r[1] <= screen.viewport[1]
            ]
        )
        limit = _author_top(main) - top - header_clearance(screen)
        if limit < screen.size[1] * 0.04:
            reason = "unverified_continuation"
            break
        app._gesture(screen, distance_limit=limit)
        after = app._snapshot()
        scrolls += 1
        candidate = expanded_post(after, source)
        movement = motion(screen, after)
        if (
            candidate is None
            or candidate.navigation_key[2] != (body,)
            or not same_inline_header(main, candidate)
            or movement is None
        ):
            raise FacebookError("Inline text traversal lost its source evidence.")
        screen, main = replace(after, kind="home"), candidate
        displacement += movement

    complete = main.caption_complete is True
    if complete:
        reason = "complete"
    fresh = app._snapshot()
    current = expanded_post(fresh, source)
    if current is None or current != main:
        raise FacebookError("Expanded caption changed before native collapse.")
    if pause_at_inline_limit and reason == "unverified_continuation":
        app.guard.check()
        raise InlineCaptionLimit(
            app, source, current, fresh, scrolls, displacement, max_scrolls
        )
    controls = [c for c in current.controls if c.label == body]
    if len(controls) != 1:
        raise FacebookError("No unique native expanded-caption collapse target.")
    target = controls[0]
    region = current.context.get("caption_collapse_target")
    if region is None:
        raise FacebookError.unsupported(
            "No safe native expanded-caption collapse target."
        )
    if intersection(region, target.bounds) != region:
        raise FacebookError("No safe native expanded-caption collapse target.")
    exclusions = [*fresh.overlays]
    exclusions.extend(
        c.bounds
        for c in current.controls
        if c != target and intersection(c.bounds, target.bounds)
    )
    app.guard.check()
    app.phone.tap(region, exclude=exclusions).require()
    app.phone.wait(0.3, purpose="readiness")
    restored = app._wait(
        lambda s: (
            s.kind in {"home", "feed"}
            and (
                (
                    (source.media or not main.media)
                    and any(p.content_key == source.content_key for p in s.posts)
                )
                or revealed_photo_return(s, source, main, displacement) is not None
            )
        ),
        "original collapsed caption",
    )
    matches = [
        (i, p)
        for i, p in enumerate(restored.posts)
        if (source.media or not main.media)
        and p.content_key == source.content_key
        and same_inline_header(source, p)
        and same_inline_header(main, p)
        and p.observable
        and p.bounds[:2] == main.bounds[:2]
    ]
    revealed = revealed_photo_return(restored, source, main, displacement)
    if not matches and revealed is not None:
        matches = [(revealed, restored.posts[revealed])]
    if len(matches) != 1:
        raise FacebookError("Inline collapse did not restore the selected occurrence.")
    app._select(replace(restored, kind="home"), matches[0][0])
    report = {
        "text": main.caption if complete else "",
        "accessibility_text": body,
        "text_complete": complete,
        "original_text_complete": source.caption_complete,
        "expanded": True,
        "scrolls": scrolls,
        "reading_viewports": 1 if complete else None,
        "text_exceeds_viewport": False if complete else None,
        "stop_reason": reason,
    }
    returned = matches[0][1]
    if returned.content_key != source.content_key:
        report["source_continuity"] = {
            "before": source.content_key,
            "after": returned.content_key,
            "basis": "inline_photo_revealed",
        }
    return report
