"""Native Reel playback confirmation, separate from underlying post evidence."""

from taktik.core.shared.ui.geometry import (
    bounds,
    intersection,
    required_bounds,
    text_of,
)

from .constants import PACKAGE
from .models import Control, PlaybackPrompt
from .nodes import spans
from .reel_layouts import reel_layouts


def _authored_caption(node, layouts):
    for layout in layouts:
        if text_of(node) != layout.caption:
            continue
        if node is layout.node.getparent():
            return True
        if (
            node.get("class") == "android.widget.Button"
            and not len(node)
            and layout.node in node.iterancestors("node")
        ):
            return True
    return False


def _exposed_target(button):
    target = bounds(button)
    for node in (button, *button.iterancestors("node")):
        rect = bounds(node)
        if (
            node.get("package") != PACKAGE
            or node.get("visible-to-user") != "true"
            or node.get("enabled") != "true"
            or rect is None
            or target is None
            or intersection(target, rect) != target
        ):
            return False
        for sibling in node.getparent():
            if sibling is node or sibling.get("visible-to-user") == "false":
                continue
            sibling_rect = bounds(sibling)
            if sibling_rect is None:
                return False
            if intersection(target, sibling_rect):
                order = node.get("drawing-order", "")
                sibling_order = sibling.get("drawing-order", "")
                if (
                    not order.isdecimal()
                    or not sibling_order.isdecimal()
                    or int(sibling_order) >= int(order)
                ):
                    return False
    return True


def playback_prompt(window, viewport, overlays):
    labels = {"Are you still watching?", "Continue watching"}
    layouts = reel_layouts(window, viewport, overlays)
    candidates = [
        node
        for node in window.iter("node")
        if text_of(node) in labels and not _authored_caption(node, layouts)
    ]
    if not candidates:
        return None
    buttons = [
        node
        for node in candidates
        if text_of(node) == "Continue watching"
        and node.get("class") == "android.widget.Button"
    ]
    if len(buttons) != 1:
        raise ValueError("Ambiguous native playback confirmation.")
    button = buttons[0]
    panel = button.getparent()
    layer = panel.getparent()
    owner = layer.getparent() if layer is not None else None
    rect = bounds(panel)
    if (
        panel.get("class") != "android.view.ViewGroup"
        or panel.get("clickable") != "true"
        or len(panel) != 3
        or panel[1] is not button
        or text_of(panel[0]) != "Are you still watching?"
        or len(panel[0]) != 0
        or panel[0].get("clickable") != "false"
        or len(button) != 1
        or text_of(button[0]) != "Continue watching"
        or button[0].get("clickable") != "false"
        or len(button[0]) != 0
        or button.get("clickable") != "true"
        or len(panel[2]) != 1
        or panel[2].get("clickable") != "true"
        or text_of(panel[2][0]) != "Back"
        or panel[2][0].get("clickable") != "false"
        or len(panel[2][0]) != 0
        or layer is None
        or layer.get("class") != "android.widget.LinearLayout"
        or len(layer) != 1
        or owner is None
        or owner.get("class") != "android.widget.FrameLayout"
        or len(owner) != 2
        or owner[1] is not layer
        or rect is None
        or bounds(layer) != rect
        or bounds(button) is None
        or bounds(panel[0]) is None
        or bounds(panel[2]) is None
        or intersection(bounds(button), viewport) != bounds(button)
        or intersection(bounds(button), bounds(panel[0]))
        or intersection(bounds(button), bounds(panel[2]))
        or not _exposed_target(button)
        or any(
            parent.get("class") == "androidx.recyclerview.widget.RecyclerView"
            for parent in button.iterancestors("node")
        )
        or any(intersection(bounds(button), cover) for cover in overlays)
    ):
        raise ValueError("Unproved native playback confirmation target.")
    descendants = set(panel.iter("node"))
    if any(node not in descendants for node in candidates):
        raise ValueError("Duplicate native playback confirmation.")
    for node in descendants:
        node_rect = bounds(node)
        if (
            node.get("package") != PACKAGE
            or node.get("visible-to-user") != "true"
            or node.get("enabled") != "true"
            or node_rect is None
            or intersection(node_rect, rect) != node_rect
        ):
            raise ValueError("Unexposed native playback confirmation.")
    return PlaybackPrompt(
        rect,
        Control(
            "Continue watching",
            required_bounds(button),
            button.get("selected") == "true",
        ),
        spans(panel, viewport, overlays),
    )
