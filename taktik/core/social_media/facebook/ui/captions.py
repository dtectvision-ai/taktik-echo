"""Native Reel caption targets and metadata, independent of text completeness."""

import re

from taktik.core.shared.ui.geometry import (
    bounds,
    free_regions,
    intersection,
    required_bounds,
    screen_length,
    text_of,
)

from .constants import PACKAGE
from .lengths import rect_size
from .nodes import exposed, uncovered_part, visible

CAPTION_TAP_BAND = 0.0296

PUBLICATION_DATE = re.compile(
    r"(?:January|February|March|April|May|June|July|August|September|October|"
    r"November|December) (?:[1-9]|[12][0-9]|3[01])(?:, [0-9]{4})?"
    r"|[1-9][0-9]* (?:minute|hour|day|week|month|year)s? ago"
)


def inline_collapse_target(window, caption, viewport, overlays):
    return _inline_caption_target(window, caption, viewport, overlays)


def inline_expansion_target(window, caption, viewport, overlays):
    more = [node for node in caption if text_of(node) in {"more", "See more"}]
    expansion = None
    if len(more) == 1:
        node = more[0]
        if (
            node.get("class") == "android.widget.Button"
            and node.get("package") == PACKAGE
            and node.get("enabled") == "true"
            and node.get("clickable") == "true"
            and node.get("visible-to-user") != "false"
            and not len(node)
        ):
            expansion = node
    return _inline_caption_target(
        window, caption, viewport, overlays, expansion=expansion
    )


def _inline_caption_target(window, caption, viewport, overlays, *, expansion=None):
    if (
        caption.get("clickable") != "true"
        or caption.get("enabled") != "true"
        or not uncovered_part(caption, viewport, overlays)
    ):
        return None
    caption_rect = required_bounds(caption)
    rect = intersection(caption_rect, viewport)
    if rect is None:
        return None
    ancestors = set(caption.iterancestors())
    descendants = set(caption.iterdescendants("node"))
    competitors = []
    for node in window.iter("node"):
        if node is caption or node in ancestors or node.get("clickable") != "true":
            continue
        other = bounds(node)
        if other is None:
            return None
        if node is expansion:
            # This owned control has the same expansion intent as the parent.
            if intersection(caption_rect, other) is None:
                return None
            continue
        if node in descendants and (
            not exposed(node)
            or node.get("enabled") != "true"
            or intersection(caption_rect, other) != other
        ):
            return None
        if node in descendants or intersection(rect, other):
            competitors.append(node)
    if competitors:
        body = text_of(caption)
        lines = body.splitlines()
        if not lines or not lines[0].strip() or rect[1] != caption_rect[1]:
            return None
        if any(
            not text_of(node)
            or body.find(text_of(node)) <= 0
            or not body[: body.find(text_of(node))].strip()
            for node in competitors
        ):
            return None
        # Native link hit areas can extend upward into lower leading text rows.
        rect = rect[:3] + (
            min(rect[3], *(required_bounds(node)[1] for node in competitors)),
        )
    band_height = screen_length(rect_size(viewport), CAPTION_TAP_BAND)
    if rect[3] - rect[1] < band_height or intersection(rect, viewport) != rect:
        return None
    if not competitors:
        return rect
    band = rect[:3] + (rect[1] + band_height,)
    # Native links can also receive taps above their declared first row.
    columns = [
        (required_bounds(n)[0], band[1], required_bounds(n)[2], band[3])
        for n in competitors
    ]
    regions = (
        area
        for area in free_regions(band, [*columns, *overlays], band_height)
        if area[1] == band[1] and area[3] == band[3]
    )
    return max(regions, key=lambda area: area[2] - area[0], default=None)


def _caption_node(card, target):
    if target is None:
        return None
    candidates = [
        node
        for node in card.iter("node")
        if node.get("class") == "android.widget.Button"
        and text_of(node) == target.label
        and bounds(node) == target.bounds
    ]
    return candidates[0] if len(candidates) == 1 else None


def reel_caption_exclusions(window, card, target):
    caption = _caption_node(card, target)
    if caption is None:
        return None
    ancestors = set(caption.iterancestors())
    excluded = []
    for node in window.iter("node"):
        if node is caption or node in ancestors or node.get("clickable") != "true":
            continue
        rect = bounds(node)
        if rect is None:
            return None
        if (
            node.get("class") == "android.widget.FrameLayout"
            and text_of(node) == "Tap to show video controls"
            and rect == bounds(card)
            and not len(node)
            and card in node.iterancestors()
        ):
            continue
        if intersection(rect, target.bounds):
            excluded.append(rect)
    return tuple(excluded)


def reel_caption_details(card, target, viewport, overlays):
    caption = _caption_node(card, target)
    if caption is None:
        return None
    group = caption.getparent()
    if (
        group.get("class") != "android.view.ViewGroup"
        or group.get("package") != PACKAGE
        or group.get("clickable") != "false"
        or group.get("enabled") != "true"
        or text_of(group)
        or any(
            ancestor.get("package") != PACKAGE or ancestor.get("enabled") != "true"
            for ancestor in group.iterancestors("node")
        )
        or not visible(group, viewport, overlays)
        or len(group) not in {1, 2, 3}
        or group[0] is not caption
    ):
        return None
    siblings = list(group)[1:]
    translation = None
    if siblings and siblings[-1].get("class") == "android.widget.Button":
        translation = _reel_translation(siblings.pop(), group, viewport, overlays)
        if translation is None:
            return None
    if len(siblings) > 1:
        return None
    publication_date = None
    bottom = target.bounds[3]
    if siblings:
        date = siblings[0]
        label = text_of(date)
        if (
            date.get("class") != "android.view.ViewGroup"
            or date.get("package") != PACKAGE
            or date.get("clickable") != "false"
            or date.get("enabled") != "true"
            or len(date)
            or date.get("text") != label
            or date.get("content-desc") != label
            or PUBLICATION_DATE.fullmatch(label) is None
            or not visible(date, viewport, overlays)
            or required_bounds(date)[1] < target.bounds[3]
            or intersection(bounds(date), bounds(group)) != bounds(date)
        ):
            return None
        publication_date = label
        bottom = required_bounds(date)[3]
    if translation and translation["bounds"][1] < bottom:
        return None
    return {
        "bounds": bounds(group),
        "publication_date": publication_date,
        "translation": translation,
    }


def _reel_translation(node, group, viewport, overlays):
    if (
        node.get("package") != PACKAGE
        or node.get("clickable") != "true"
        or node.get("enabled") != "true"
        or node.get("text") != ""
        or node.get("content-desc") != "Translated with Meta AI"
        or len(node) != 1
        or not visible(node, viewport, overlays)
        or intersection(bounds(node), bounds(group)) != bounds(node)
    ):
        return None
    child = node[0]
    if (
        child.get("class") != "android.view.ViewGroup"
        or child.get("package") != PACKAGE
        or child.get("clickable") != "false"
        or child.get("enabled") != "true"
        or child.get("text") != "Translated with AI"
        or child.get("content-desc") != "Translated with AI"
        or len(child)
        or not visible(child, viewport, overlays)
        or intersection(bounds(child), bounds(node)) != bounds(child)
    ):
        return None
    return {"bounds": required_bounds(node), "text_bounds": required_bounds(child)}
