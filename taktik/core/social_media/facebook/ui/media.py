"""Recognize native media surfaces without treating arbitrary paint layers as content."""

import re

from taktik.core.shared.ui.geometry import bounds, intersection, screen_length, text_of
from taktik.core.social_media.facebook.ui.constants import PACKAGE
from taktik.core.social_media.facebook.ui.lengths import (
    BOUNDS_ROUNDING,
    BOUNDS_TOLERANCE,
)

PANORAMA_INSET_MIN_WIDTH = 0.0222


def heading_indicator(node, surface):
    rect = bounds(node)
    if (
        node.get("class") != "android.widget.FrameLayout"
        or text_of(node)
        or node.get("clickable") != "true"
        or node.get("enabled") != "true"
        or node.get("package") != PACKAGE
        or node.get("visible-to-user") == "false"
        or rect is None
        or intersection(rect, surface) != rect
        or rect[2] - rect[0] > (surface[2] - surface[0]) * 0.25
        or len(node) != 2
    ):
        return False
    return all(
        child.get("class") == "android.view.View"
        and text_of(child) == label
        and child.get("package") == PACKAGE
        and child.get("enabled") == "true"
        and child.get("visible-to-user") != "false"
        and child.get("clickable") == clickable
        and bounds(child) == rect
        and not len(child)
        for child, label, clickable in zip(
            node, ("Heading indicator button", ""), ("true", "false")
        )
    )


def photo_sphere_heading(node):
    wrapper = node.getparent()
    if wrapper is None:
        return False
    surface = wrapper.getparent()
    return (
        surface is not None
        and photo_sphere(surface)
        and wrapper is surface[-1]
        and len(wrapper) == 1
        and wrapper[0] is node
        and heading_indicator(node, bounds(surface))
    )


def surface_length(surface, share, *, at_least=1):
    # A panorama surface is often clipped vertically, so only its width tracks the screen.
    return screen_length((surface[2] - surface[0],), share, at_least=at_least)


def panorama_inset(node, surface):
    rect = bounds(node)
    return (
        node.get("class") == "android.view.View"
        and not text_of(node)
        and node.get("package") == PACKAGE
        and node.get("enabled") == "true"
        and node.get("visible-to-user") != "false"
        and node.get("clickable") == "false"
        and node.get("focusable") == "false"
        and not len(node)
        and rect is not None
        and intersection(rect, surface) == rect
        and surface_length(surface, PANORAMA_INSET_MIN_WIDTH)
        <= rect[2] - rect[0]
        <= (surface[2] - surface[0]) * 0.25
        and rect[3] - rect[1] <= rect[2] - rect[0]
        and abs((rect[0] + rect[2]) - (surface[0] + surface[2]))
        <= surface_length(surface, BOUNDS_TOLERANCE, at_least=BOUNDS_ROUNDING)
    )


def photo_sphere(node):
    if (
        node.get("class") != "android.widget.FrameLayout"
        or node.get("package") != PACKAGE
        or node.get("clickable") != "true"
        or node.get("enabled") != "true"
        or text_of(node)
        or (rect := bounds(node)) is None
    ):
        return False
    for owner in (node, *node.iterancestors()):
        if owner.tag == "hierarchy":
            continue
        outer = bounds(owner)
        if (
            owner.get("package") != PACKAGE
            or owner.get("visible-to-user") == "false"
            or outer is None
            or intersection(rect, outer) != rect
        ):
            return False
    if len(node) < 3:
        return False
    inset = panorama_inset(node[-1], rect)
    layers = list(node)[:-1] if inset else list(node)
    renderers = tuple(child.get("class") for child in layers[1:-1])
    if (
        layers[0].get("class") != "android.view.View"
        or text_of(layers[0]) != "360 photo"
        or layers[-1].get("class") != "android.widget.RelativeLayout"
        or any(text_of(child) for child in layers[1:])
        or renderers
        not in {
            ("android.widget.FrameLayout",),
            ("android.widget.ImageView", "android.widget.FrameLayout"),
            ("android.widget.FrameLayout", "android.view.View"),
            (
                "android.widget.ImageView",
                "android.widget.FrameLayout",
                "android.view.View",
            ),
        }
    ):
        return False
    if any(
        child.get("package") != PACKAGE
        or child.get("visible-to-user") == "false"
        or child.get("enabled") != "true"
        or child.get("clickable") != "false"
        or bounds(child) != bounds(node)
        for child in layers
    ):
        return False
    if any(len(child) for child in layers[:-1]):
        return False
    if len(layers[-1]) and (
        inset or len(layers[-1]) != 1 or not heading_indicator(layers[-1][0], rect)
    ):
        return False
    wrapper = node.getparent()
    card = wrapper.getparent() if wrapper is not None else None
    if (
        wrapper is None
        or wrapper.get("class") != "android.view.ViewGroup"
        or len(wrapper) != 1
        or card is None
        or len(card) < 2
    ):
        return False
    options = [
        child
        for child in card[0].iter("node")
        if re.fullmatch(r"More options for (.+)[’']s post", text_of(child))
    ]
    if options:
        return (
            len(options) == 1
            and options[0].get("class") == "android.widget.Button"
            and options[0].get("package") == PACKAGE
            and options[0].get("clickable") == "true"
            and options[0].get("enabled") == "true"
            and options[0].get("visible-to-user") != "false"
            and card[0] is not wrapper
            and (header := bounds(card[0])) is not None
            and rect[1] >= header[3]
        )
    row = card
    while (
        row.getparent() is not None
        and row.getparent().get("class") == "android.view.ViewGroup"
        and len(row.getparent()) == 1
    ):
        row = row.getparent()
    if (
        card.get("class") != "android.view.ViewGroup"
        or row.getparent() is None
        or row.getparent().get("class") != "androidx.recyclerview.widget.RecyclerView"
    ):
        return False
    shares = [
        child
        for child in card.iter("node")
        if text_of(child) == "Share button. Double tap to share the post."
    ]
    if len(shares) != 1:
        return False
    share = shares[0]
    footer = bounds(share)
    return (
        share.get("class") == "android.widget.Button"
        and share.get("clickable") == "true"
        and share.get("enabled") == "true"
        and footer is not None
        and footer[1] >= rect[3]
        and all(
            parent.get("package") == PACKAGE
            and parent.get("visible-to-user") != "false"
            and bounds(parent) is not None
            and intersection(footer, bounds(parent)) == footer
            for parent in (share, *share.iterancestors())
            if parent.tag != "hierarchy"
        )
    )
