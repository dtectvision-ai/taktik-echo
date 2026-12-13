"""Captured inline Reel tail landmarks for navigation without post attribution."""

import re

from taktik.core.shared.ui.geometry import (
    bounds,
    intersection,
    required_bounds,
    text_of,
)

from .lengths import bounds_tolerance, rect_size
from .models import NavigationModule, Span
from .nodes import native, visible


def reel_footer_signature(footer, *, compact_reactions=False):
    if len(footer) != 5:
        return None
    labels = tuple(text_of(button) for button in footer)
    if (
        labels[0] != "Like button. Double tap and hold to react to the comment."
        or not re.fullmatch(r"Comment, \d+ comments?", labels[1])
        or labels[2:]
        != (
            "Share button. Double tap to share the post.",
            "Save post",
            "React",
        )
    ):
        return None
    for node in footer.iter("node"):
        if not native(node) or node.get("enabled") != "true":
            return None
        if node in footer:
            if (
                node.get("class") != "android.widget.Button"
                or node.get("clickable") != "true"
            ):
                return None
        elif (
            node.get("class") != "android.view.ViewGroup"
            or node.get("clickable") != "false"
        ):
            return None
    counts = []
    for index, button in enumerate(list(footer)[:3]):
        count_pattern = (
            r"\d+(?:\.\d+)?K|\d+" if compact_reactions and index == 0 else r"\d+"
        )
        if (
            len(button) != 1
            or len(button[0])
            or not re.fullmatch(count_pattern, text_of(button[0]))
        ):
            return None
        counts.append(text_of(button[0]))
    if (
        len(footer[3])
        or len(footer[4]) != 1
        or len(footer[4][0])
        or text_of(footer[4][0])
    ):
        return None
    if labels[1] != f"Comment, {counts[1]} comment" + ("" if counts[1] == "1" else "s"):
        return None
    rect = required_bounds(footer)
    if any(required_bounds(button)[1::2] != rect[1::2] for button in footer) or any(
        required_bounds(left)[2] > required_bounds(right)[0]
        for left, right in zip(footer, list(footer)[1:])
    ):
        return None
    return labels, tuple(counts)


def reel_tail(row, body, viewport, overlays):
    targets = []
    for label in (
        "Reel",
        "Unmute sound",
        "Share button. Double tap to share the post.",
    ):
        matches = [node for node in row.iter("node") if text_of(node) == label]
        if len(matches) != 1:
            return None
        targets.append(matches[0])
    media, sound, share = targets
    if any(
        node.get("class") != "android.widget.Button"
        or node.get("clickable") != "true"
        or not native(node)
        for node in targets
    ):
        return None
    footer = share.getparent()
    signature = reel_footer_signature(footer)
    if signature is None:
        return None
    wrapper = footer
    for clickable in ("true", "false"):
        wrapper = wrapper.getparent()
        if wrapper is None or len(wrapper) != 1:
            return None
        if (
            wrapper.get("class") != "android.view.ViewGroup"
            or wrapper.get("clickable") != clickable
            or bounds(wrapper) != bounds(footer)
            or not native(wrapper)
        ):
            return None
    content = wrapper.getparent()
    if content is None or not 2 <= len(content) <= 4 or content[-1] is not wrapper:
        return None
    surface = content[-2]
    if media not in surface.iterdescendants() or sound not in surface.iterdescendants():
        return None
    containers = []
    for parent in content.iterancestors():
        containers.append(parent)
        if parent is row:
            break
    if (
        not containers
        or containers[-1] is not row
        or any(
            node.get("class") != "android.view.ViewGroup"
            or node.get("clickable") != "false"
            or not native(node)
            for node in (content, surface, *containers)
        )
    ):
        return None
    if any(len(node) != 1 for node in containers):
        return None
    if body is None and any(
        text_of(node) for part in list(content)[:-2] for node in part.iter("node")
    ):
        return None
    media_rect, sound_rect, footer_rect = map(required_bounds, (media, sound, footer))
    if (
        not visible(media, viewport, overlays)
        or not visible(sound, viewport, overlays)
        or not visible(footer, viewport, overlays)
        or intersection(sound_rect, media_rect) != sound_rect
        or not 0
        <= footer_rect[1] - media_rect[3]
        <= bounds_tolerance(rect_size(viewport))
        or media_rect[0::2] != required_bounds(row)[0::2]
        or required_bounds(surface)[0:3] != media_rect[0:3]
        or required_bounds(surface)[3] != footer_rect[1]
    ):
        return None
    owner = None
    if body is not None:
        owner = (body.key[1], (body.owner[0], *body.owner[1]) if body.owner else ())
    # Playback and footer are separate native blocks; neither supplies attribution.
    return NavigationModule(
        (
            "reel_tail",
            signature,
            media_rect[2] - sound_rect[2],
            media_rect[3] - sound_rect[3],
        ),
        (
            Span("Reel", media_rect, True),
            Span("Unmute sound", sound_rect, True),
            Span("Reel footer", footer_rect, True),
        ),
        owner=owner,
    )


def retained_modules(before, after, kind, span_count):
    """Yield the key and span pairs of each `kind` module shown once on both screens.

    Every span stays visible and keeps its columns, so only its vertical move is left to verify.
    """
    if (
        before.viewport is None
        or before.viewport != after.viewport
        or before.overlays != after.overlays
        or before.size != after.size
    ):
        return
    for previous in before.navigation_modules:
        if previous.key[0] != kind:
            continue
        matches = [m for m in after.navigation_modules if m.key == previous.key]
        if len(matches) != 1:
            continue
        if len(previous.spans) != span_count or len(matches[0].spans) != span_count:
            continue
        pairs = list(zip(previous.spans, matches[0].spans))
        if all(
            old.visible and new.visible and old.bounds[0::2] == new.bounds[0::2]
            for old, new in pairs
        ):
            yield previous.key, pairs
