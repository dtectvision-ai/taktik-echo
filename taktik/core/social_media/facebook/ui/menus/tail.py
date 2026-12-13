"""Native bottom-edge menu evidence used only while waiting for sheet clearance."""

from dataclasses import replace

from taktik.core.shared.ui.geometry import bounds, required_bounds, text_of

from ..constants import PACKAGE
from ..nodes import visible
from .labels import inert_label


def tail_at_edge(screen):
    return bool(
        screen.viewport
        and screen.controls
        and screen.controls[-1].label == "More options "
        and screen.controls[-1].bounds[3] == screen.viewport[3]
    )


def _blank(node, viewport):
    return (
        inert_label(node)
        and not text_of(node)
        and not len(node)
        and node.get("package") == PACKAGE
        and node.get("enabled") == "true"
        and visible(node, viewport)
    )


def tail_clipped(window, controls, spans, labels, viewport, overlays):
    if (
        overlays
        or len(controls) != 6
        or [c.label for c in controls]
        != [
            "Close",
            "Interested ",
            "Not interested ",
            "Save post ",
            "Report photo ",
            "More options ",
        ]
    ):
        return None
    tail = controls[-1]
    nodes = [n for n in window.iter("node") if text_of(n) == tail.label]
    if len(nodes) != 1:
        return None
    node = nodes[0]
    group = node.getparent()
    listing = group.getparent() if group is not None else None
    if (
        bounds(node) != tail.bounds
        or node.get("class") != "android.widget.Button"
        or node.get("clickable") != "true"
        or node.get("selected") != "false"
        or group is None
        or len(group) not in {2, 3}
        or group[1] is not node
        or not inert_label(group)
        or text_of(group)
        or any(not _blank(n, viewport) for n in group if n is not node)
        or listing is None
        or listing.get("class") != "androidx.recyclerview.widget.RecyclerView"
        or (
            listing[-1] is not group
            and not (
                len(listing) >= 2
                and listing[-2] is group
                and _blank(listing[-1], viewport)
            )
        )
        or not visible(node, viewport)
        or not visible(group, viewport)
        or any(
            n.get("package") != PACKAGE
            or n.get("enabled") != "true"
            or n.get("visible-to-user") != "true"
            for n in (node, *node.iterancestors("node"))
        )
    ):
        return None
    heights = {c.bounds[3] - c.bounds[1] for c in controls[1:-1]}
    if len(heights) != 1:
        return None
    height = heights.pop()
    if (
        not len(node)
        and len(group) == 2
        and listing[-1] is group
        and tail.bounds[3]
        == required_bounds(group)[3]
        == required_bounds(listing)[3]
        == viewport[3]
        and 0 < tail.bounds[3] - tail.bounds[1] < height
    ):
        return True
    if (
        len(node) == 1
        and len(group) == 3
        and listing[-1] is not group
        and tail.bounds[3] < viewport[3]
        and tail.bounds[3] - tail.bounds[1] == height
        and sum(
            label.control_index == len(controls) - 1
            and label.span_index == len(spans) - 1
            and spans[-1].visible
            and spans[-1].text == tail.label.strip()
            for label in labels
        )
        == 1
    ):
        return False
    return None


def translated_tail(before, after):
    """Compare known prefixes; only the evidenced bottom row may become exposed."""
    if before.menu_tail_clipped is not True or after.menu_tail_clipped is None:
        return None
    if len(before.controls) != len(after.controls) or any(
        not s.visible for s in (*before.spans, *after.spans)
    ):
        return None
    old, new = before.controls[-1], after.controls[-1]
    if (old.label, old.selected) != (new.label, new.selected):
        return None
    distance = after.controls[0].bounds[1] - before.controls[0].bounds[1]
    if distance > 0 or new.bounds[:3] != (
        old.bounds[0],
        old.bounds[1] + distance,
        old.bounds[2],
    ):
        return None
    for left, right in zip(before.controls[:-1], after.controls[:-1]):
        if tuple(b - a for a, b in zip(left.bounds, right.bounds)) != (
            0,
            distance,
            0,
            distance,
        ):
            return None
    if before.spans[-1].text != old.label or before.spans[-1].bounds != old.bounds:
        return None
    suffix = 1 if after.menu_tail_clipped else 2
    owner = after.spans[-suffix]
    if owner.text != new.label or owner.bounds != new.bounds:
        return None
    if not after.menu_tail_clipped:
        labels = [
            label
            for label in after.menu_labels
            if label.control_index == len(after.controls) - 1
        ]
        if (
            len(labels) != 1
            or labels[0].span_index != len(after.spans) - 1
            or after.spans[-1].text != new.label.strip()
        ):
            return None
    return (
        replace(
            before,
            controls=before.controls[:-1],
            spans=before.spans[:-1],
            menu_tail_clipped=None,
        ),
        replace(
            after,
            controls=after.controls[:-1],
            spans=after.spans[:-suffix],
            menu_tail_clipped=None,
        ),
    )
