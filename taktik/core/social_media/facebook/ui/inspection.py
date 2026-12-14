"""Bounded profile and comment evidence, separate from feed post attribution."""

import re
from itertools import pairwise

from taktik.core.shared.ui.geometry import bounds, text_of

from .lengths import bounds_tolerance, rect_size
from .models import Post
from .nodes import controls, spans, visible
from .profile_headers import toolbar_profile_name


def comments_close_present(window, viewport, size):
    for node in window.iter("node"):
        if text_of(node) != "Close" or node.get("class") != "android.widget.Button":
            continue
        header = node.getparent()
        if header is None:
            continue
        rect = bounds(header)
        if (
            rect is not None
            and header.get("class") == "android.view.ViewGroup"
            and header.get("clickable") == "false"
            and not text_of(header)
            and (rect[0], rect[1], rect[2]) == viewport[:3]
            and 0 < rect[3] - rect[1] < size[0] * 0.25
        ):
            return True
    return False


def comments(window, viewport, overlays):
    result = []
    for avatar in window.iter("node"):
        label = text_of(avatar)
        match = re.fullmatch(r"(.+) profile picture(?:, unseen story)?", label)
        if avatar.get("class") != "android.widget.ImageView" or match is None:
            continue
        name = match[1]
        # Inside the avatar's row the author is the clickable button with the avatar's name and
        # the body the one passive text button, side by side or nested in a bubble.
        group = avatar.getparent()
        authors = [
            n
            for n in group.iterdescendants("node")
            if n.get("class") == "android.widget.Button"
            and n.get("clickable") == "true"
            and text_of(n) == name
        ]
        bodies = [
            n
            for n in group.iterdescendants()
            if n.get("class") == "android.widget.Button"
            and n.get("clickable") == "false"
            and text_of(n)
            and n not in authors
        ]
        group_rect = bounds(group)
        if len(authors) != 1 or len(bodies) != 1 or not group_rect:
            continue
        body = bodies[0]
        if (
            not visible(authors[0], viewport, overlays)
            or not visible(body, viewport, overlays)
            or group_rect[3] >= viewport[3]
        ):
            continue
        result.append(
            Post(
                name,
                text_of(body),
                group_rect,
                spans=spans(group, viewport, overlays),
                caption_complete=None,
                observable=True,
                kind="comment",
            )
        )
    return tuple(result)


def profile_names(window, viewport, overlays):
    candidates = []
    for node in window.iter("node"):
        if (
            node.get("class") != "android.widget.Button"
            or not node.get("text")
            or not visible(node, viewport, overlays)
        ):
            continue
        parent = node.getparent()
        if (
            re.fullmatch(re.escape(node.get("text")) + r"\s*", text_of(parent))
            and len(node.get("text").strip()) > 1
        ):
            candidates.append(node)
    return candidates


def profile_name(window, viewport, overlays):
    names = profile_names(window, viewport, overlays)
    toolbar = toolbar_profile_name(window, viewport, overlays)
    if not names:
        return toolbar
    if len(names) != 1 or toolbar not in {None, names[0].get("text")}:
        return None
    return names[0].get("text")


def profile_actions(window, viewport, overlays):
    names = profile_names(window, viewport, overlays)
    if len(names) != 1:
        return ()
    ancestors = list(names[0].iterancestors())
    lists = [
        n
        for n in ancestors
        if n.get("class") == "androidx.recyclerview.widget.RecyclerView"
    ]
    if len(lists) != 1:
        return ()
    cells = list(lists[0])
    if len(cells) < 3 or cells[0] not in ancestors:
        return ()
    header, biography, action_row = cells[:3]
    if not any(text_of(n).startswith("Profile picture") for n in header.iter("node")):
        return ()
    rects = [
        rect for n in (header, biography, action_row) if (rect := bounds(n)) is not None
    ]
    tolerance = bounds_tolerance(rect_size(viewport))
    if len(rects) != 3 or any(abs(a[3] - b[1]) > tolerance for a, b in pairwise(rects)):
        return ()
    candidates = controls(action_row, viewport, overlays)
    allowed = {
        "Follow",
        "Following",
        "Message",
        "Subscribe",
        "Add friend",
        "Add Friend",
        "Friends",
    }
    if not candidates or any(c.label not in allowed for c in candidates):
        return ()
    return candidates
