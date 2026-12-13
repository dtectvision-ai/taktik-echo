"""Compact native profile toolbar identity without inferring relationship controls."""

from itertools import pairwise

from taktik.core.shared.ui.geometry import bounds, required_bounds, text_of

from .constants import PACKAGE
from .nodes import visible


def _native(node, viewport, overlays):
    return visible(node, viewport, overlays) and all(
        ancestor.get("package") == PACKAGE and ancestor.get("enabled") == "true"
        for ancestor in (node, *node.iterancestors("node"))
    )


def _passive(node):
    return all(
        node.get(flag) == "false"
        for flag in ("clickable", "long-clickable", "scrollable")
    )


def _partition(owner, children):
    outer = bounds(owner)
    rects = [rect for child in children if (rect := bounds(child)) is not None]
    return (
        outer is not None
        and len(rects) == len(children)
        and rects[0][0] == outer[0]
        and rects[-1][2] == outer[2]
        and all(rect[1] == outer[1] and rect[3] == outer[3] for rect in rects)
        and all(left[2] == right[0] for left, right in pairwise(rects))
    )


def _is_toolbar(bar, viewport, overlays):
    if (
        len(bar) != 3
        or bar.get("class") != "android.widget.LinearLayout"
        or text_of(bar)
        or not _passive(bar)
        or not _native(bar, viewport, overlays)
        or not _partition(bar, bar)
    ):
        return False
    rect = required_bounds(bar)
    width = viewport[2] - viewport[0]
    return (
        rect[0] == viewport[0]
        and rect[2] == viewport[2]
        and rect[1] <= viewport[1] + width * 0.25
        and rect[3] - rect[1] <= width * 0.25
    )


def _title_box(bar, viewport, overlays):
    if not _is_toolbar(bar, viewport, overlays):
        return None
    back, title_box, actions = bar
    if (
        title_box.get("class") != "android.widget.FrameLayout"
        or actions.get("class") != "android.widget.LinearLayout"
        or len(actions) != 2
        or text_of(actions)
        or not _passive(actions)
        or not _partition(actions, actions)
    ):
        return None
    for node, label, kind in (
        (back, "Back", "android.widget.ImageView"),
        (actions[0], "Search", "android.widget.ImageView"),
        (actions[1], "More profile settings", "android.widget.Button"),
    ):
        if (
            text_of(node) != label
            or node.get("class") != kind
            or node.get("clickable") != "true"
            or len(node)
            or not _native(node, viewport, overlays)
        ):
            return None
    return title_box


def _title(title_box, viewport, overlays):
    names = []
    for node in title_box.iter("node"):
        if (
            node.get("class")
            not in {"android.widget.FrameLayout", "android.view.ViewGroup"}
            or not _passive(node)
            or not _native(node, viewport, overlays)
        ):
            return None
        label = text_of(node)
        if not label:
            continue
        if (
            len(node)
            or node.get("class") != "android.view.ViewGroup"
            or node.get("text") != node.get("content-desc")
            or len(label.strip()) <= 1
        ):
            return None
        names.append(label)
    return names[0] if len(names) == 1 else None


def toolbar_profile_name(window, viewport, overlays):
    if viewport is None:
        return None
    names = []
    for node in window.iter("node"):
        title_box = _title_box(node, viewport, overlays)
        if title_box is None:
            continue
        name = _title(title_box, viewport, overlays)
        if name is not None:
            names.append(name)
    return names[0] if len(names) == 1 else None
