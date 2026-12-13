"""Captured interest survey and independent Reel landmarks supply only motion."""

from itertools import pairwise

from taktik.core.shared.ui.geometry import (
    bounds,
    intersection,
    required_bounds,
    text_of,
)

from .lengths import bounds_tolerance, rect_size
from .models import NavigationModule, Span
from .nodes import native, visible
from .reel_tail import reel_footer_signature, retained_modules

TITLE = "How much does the post above match your interests?"
DETAIL = "This helps us personalize your experience."
ANSWERS = ("A great deal", "A lot", "A moderate amount", "A little", "Not at all")


def passive(node):
    return (
        node.get("class") == "android.view.ViewGroup"
        and node.get("clickable") == "false"
        and node.get("long-clickable") == "false"
        and node.get("enabled") == "true"
        and native(node)
    )


def wrapped_label(node, label):
    return (
        passive(node)
        and text_of(node) == label
        and len(node) == 1
        and passive(node[0])
        and not len(node[0])
        and text_of(node[0]) == label
        and bounds(node) == bounds(node[0])
    )


def survey_scope(row, viewport, overlays):
    titles = [n for n in row.iter("node") if text_of(n) == TITLE and len(n) == 1]
    if len(titles) != 1:
        return None
    title = titles[0]
    scope = title.getparent()
    if not passive(scope) or not 5 <= len(scope) <= 7 or scope[0] is not title:
        return None
    description, *buttons = list(scope)[1:]
    if not wrapped_label(title, TITLE) or not wrapped_label(description, DETAIL):
        return None
    if not all(visible(n, viewport, overlays) for n in (title, description)):
        return None
    nodes = (title, description, *buttons)
    rectangles = [rect for rect in map(bounds, nodes) if rect is not None]
    if len(rectangles) != len(nodes):
        return None
    if any(a[3] > b[1] for a, b in pairwise(rectangles)):
        return None
    window = next(
        parent
        for parent in row.iterancestors()
        if parent.getparent() is not None and parent.getparent().tag == "hierarchy"
    )
    edge = required_bounds(window)[3]
    height = required_bounds(buttons[0])[3] - required_bounds(buttons[0])[1]
    for index, button in enumerate(buttons):
        rect = required_bounds(button)
        if (
            button.get("class") != "android.widget.Button"
            or button.get("clickable") != "true"
            or button.get("long-clickable") != "false"
            or button.get("enabled") != "true"
            or not native(button)
            or text_of(button) != ANSWERS[index]
            or rect[0::2] != required_bounds(title)[0::2]
        ):
            return None
        clipped = (
            index == len(buttons) - 1 and rect[3] == edge and rect[3] - rect[1] < height
        )
        if not clipped and rect[3] - rect[1] != height:
            return None
        if len(button) == 0 and clipped:
            continue
        if (
            len(button) != 1
            or len(button[0])
            or not passive(button[0])
            or text_of(button[0]) != ANSWERS[index]
        ):
            return None
    gap = required_bounds(buttons[1])[1] - required_bounds(buttons[0])[3]
    if gap <= 0 or any(
        required_bounds(b)[1] - required_bounds(a)[3] != gap
        for a, b in pairwise(buttons)
    ):
        return None
    if len(buttons) < len(ANSWERS) and (
        required_bounds(scope)[3] != edge
        or required_bounds(buttons[-1])[3] + gap < edge
    ):
        return None
    return scope, title


def owned_blocks(scope, row):
    wrapper = scope
    for _ in range(2):
        wrapper = wrapper.getparent()
        if (
            wrapper is None
            or not passive(wrapper)
            or len(wrapper) != 1
            or bounds(wrapper) != bounds(scope)
        ):
            return None
    card = wrapper.getparent()
    if card is None or not passive(card) or len(card) != 2 or card[1] is not wrapper:
        return None
    body = card[0]
    if not passive(body) or required_bounds(body)[3] != required_bounds(scope)[1]:
        return None
    current = card
    while current is not row:
        current = current.getparent()
        if current is None or not passive(current) or len(current) != 1:
            return None
    return body


def playback_landmark(body, media, viewport, overlays):
    labels = [n for n in body.iter("node") if text_of(n) == "Watch again"]
    if len(labels) != 1:
        return None
    button = labels[0].getparent()
    group = button.getparent()
    if (
        group.get("class") != "android.view.ViewGroup"
        or group.get("clickable") != "true"
        or not native(group)
        or bounds(group) != bounds(media)
        or len(group) != 3
        or group[1] is not button
    ):
        return None
    for item, label in zip(group, ("Go to Reels", "Watch again", "Share")):
        if (
            item.get("class") != "android.widget.Button"
            or item.get("clickable") != "true"
            or item.get("long-clickable") != "false"
            or not native(item)
            or len(item) != 2
            or not all(passive(child) and not len(child) for child in item)
            or text_of(item[0])
            or text_of(item[1]) != label
            or not visible(item, viewport, overlays)
        ):
            return None
    if any(
        required_bounds(a)[2] > required_bounds(b)[0]
        for a, b in zip(group, list(group)[1:])
    ):
        return None
    if len({required_bounds(item)[1::2] for item in group}) != 1:
        return None
    if intersection(bounds(button), bounds(media)) != bounds(button):
        return None
    return button


def survey_tail(row, body_module, viewport, overlays):
    found = survey_scope(row, viewport, overlays)
    if found is None:
        return None
    scope, title = found
    body = owned_blocks(scope, row)
    if body is None:
        return None
    media = [n for n in body.iter("node") if text_of(n) == "Reel"]
    shares = [
        n
        for n in body.iter("node")
        if text_of(n) == "Share button. Double tap to share the post."
    ]
    if len(media) != 1 or len(shares) != 1:
        return None
    media = media[0]
    footer = shares[0].getparent()
    signature = reel_footer_signature(footer, compact_reactions=True)
    if signature is None:
        return None
    if (
        media.get("class") != "android.widget.Button"
        or media.get("clickable") != "true"
        or not native(media)
        or not visible(media, viewport, overlays)
        or not visible(footer, viewport, overlays)
        or required_bounds(footer)[3] != required_bounds(scope)[1]
        or not 0
        <= required_bounds(footer)[1] - required_bounds(media)[3]
        <= bounds_tolerance(rect_size(viewport))
    ):
        return None
    playback = playback_landmark(body, media, viewport, overlays)
    if playback is None:
        return None
    owner = None
    if body_module is not None:
        owner = (
            body_module.key[1],
            (body_module.owner[0], *body_module.owner[1]) if body_module.owner else (),
        )
    return NavigationModule(
        ("survey_tail", signature),
        tuple(
            Span(label, required_bounds(node), True)
            for label, node in (
                ("Reel", media),
                ("Reel playback", playback),
                ("Reel footer", footer),
                (TITLE, title),
            )
        ),
        owner=owner,
    )


def moving_survey_tails(before, after, edge):
    tolerance = bounds_tolerance(before.size)
    verified = set()
    for key, pairs in retained_modules(before, after, "survey_tail", 4):
        shift = pairs[2][1].bounds[1] - pairs[2][0].bounds[1]
        if shift >= -tolerance or any(
            abs(new.bounds[coordinate] - old.bounds[coordinate] - shift) > tolerance
            for old, new in pairs[1:]
            for coordinate in (1, 3)
        ):
            continue
        old, new = pairs[0]
        if (
            abs(new.bounds[3] - old.bounds[3] - shift) > tolerance
            or abs(new.bounds[1] - max(edge, old.bounds[1] + shift)) > tolerance
        ):
            continue
        verified.add(key)
    return verified
