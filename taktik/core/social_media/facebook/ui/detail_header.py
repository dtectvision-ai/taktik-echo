"""Native post-detail toolbar ownership, separate from authored Close labels."""

from taktik.core.shared.ui.geometry import (
    bounds,
    intersection,
    required_bounds,
    text_of,
)

from .models import DetailHeader
from .nodes import controls, native, visible


def toolbar_chain(header):
    chain = [header]
    for class_name in (
        "android.view.ViewGroup",
        "android.widget.LinearLayout",
        "android.widget.FrameLayout",
    ):
        parent = chain[-1].getparent()
        if parent is None or parent.get("class") != class_name:
            return ()
        chain.append(parent)
    return tuple(chain)


def toolbar_owner(chain, viewport):
    shell = chain[-1]
    owner = shell.getparent()
    if (
        owner is None
        or owner.get("class") != "android.widget.LinearLayout"
        or bounds(owner) != viewport
        or len(owner) != 2
        or owner[0] is not shell
        or owner[1].get("class") != "android.widget.FrameLayout"
        or not native(owner[1])
        or (shell_rect := bounds(shell)) is None
        or bounds(owner[1]) != (viewport[0], shell_rect[3], *viewport[2:])
    ):
        return False
    return all(
        node.get("class")
        in {"android.widget.FrameLayout", "android.widget.LinearLayout"}
        and node.get("scrollable") == "false"
        and node.get("clickable") == "false"
        and not text_of(node)
        and bounds(node) is not None
        and intersection(bounds(node), viewport) == viewport
        for node in shell.iterancestors("node")
    )


def close_target(header, chain, viewport, overlays):
    if len(header) != 3 or not toolbar_owner(chain, viewport):
        return None
    close, title, search = header
    if (
        text_of(close) != "Close"
        or text_of(search) != "Search"
        or not text_of(title).endswith("’s post")
        or len(title) != 1
        or len(title[0])
        or text_of(title[0]) != text_of(title)[:-7]
    ):
        return None
    for node in header.iter("node"):
        if not native(node) or not visible(node, viewport, overlays):
            return None
        button = node in (close, search)
        if (
            node.get("class")
            != ("android.widget.Button" if button else "android.view.ViewGroup")
            or node.get("clickable") != ("true" if button else "false")
            or node.get("enabled") != "true"
        ):
            return None
    for button in (close, search):
        if len(button) != 1 or len(button[0]) or text_of(button[0]):
            return None
    rect = required_bounds(header)
    for node in chain[1:]:
        if (
            len(node) != 1
            or not native(node)
            or bounds(node) != rect
            or text_of(node)
            or node.get("clickable") != ("true" if node is chain[-1] else "false")
        ):
            return None
    left, middle, right = map(required_bounds, (close, title, search))
    if (
        rect[:3] != viewport[:3]
        or not 0 < rect[3] - rect[1] < (rect[2] - rect[0]) * 0.25
        or left[1::2] != right[1::2]
        or not rect[0]
        <= left[0]
        < left[2]
        <= middle[0]
        < middle[2]
        <= right[0]
        < right[2]
        <= rect[2]
        or middle[1::2] != rect[1::2]
        or not rect[1] <= left[1] < left[3] <= rect[3]
    ):
        return None
    targets = [c for c in controls(header, viewport, overlays) if c.label == "Close"]
    return targets[0] if len(targets) == 1 and targets[0].bounds == left else None


def detail_header(window, viewport, overlays):
    candidates = []
    for header in window.iter("node"):
        if header.get("class") != "android.view.ViewGroup" or any(
            parent.get("class") == "androidx.recyclerview.widget.RecyclerView"
            for parent in header.iterancestors()
        ):
            continue
        chain = toolbar_chain(header)
        if not chain or not any(
            text_of(child) == "Close" or text_of(child).endswith("’s post")
            for child in header
        ):
            continue
        candidates.append((header, chain))
    if not candidates:
        return None
    if len(candidates) != 1:
        return DetailHeader("", None)
    header, chain = candidates[0]
    titles = [text_of(child) for child in header if text_of(child).endswith("’s post")]
    title = titles[0] if len(titles) == 1 else ""
    return DetailHeader(
        title, bounds(header), close_target(header, chain, viewport, overlays)
    )
