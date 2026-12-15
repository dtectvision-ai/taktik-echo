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


PROFILE_ACTIONS = {
    "Follow",
    "Following",
    "Message",
    "Subscribe",
    "Add friend",
    "Add Friend",
    "Friends",
}


def _profile_list(node):
    """The list whose first cell, the profile header with its picture, holds the node."""
    ancestors = list(node.iterancestors())
    lists = [
        n
        for n in ancestors
        if n.get("class") == "androidx.recyclerview.widget.RecyclerView"
    ]
    if len(lists) != 1 or not len(lists[0]) or lists[0][0] not in ancestors:
        return None
    header = lists[0][0]
    if not any(text_of(n).startswith("Profile picture") for n in header.iter("node")):
        return None
    return lists[0]


def _action_row(cells, viewport, overlays):
    """The first of a profile's top cells whose controls are all profile actions."""
    for cell in cells[:3]:
        candidates = controls(cell, viewport, overlays)
        if candidates and all(c.label in PROFILE_ACTIONS for c in candidates):
            return cell
    return None


def _below_action_row(node, viewport, overlays):
    """In the profile's posts: its list shows the action row in a cell above the node's."""
    ancestors = list(node.iterancestors())
    for lst in ancestors:
        if lst.get("class") != "androidx.recyclerview.widget.RecyclerView":
            continue
        cells = list(lst)
        row = _action_row(cells, viewport, overlays)
        own = [i for i, cell in enumerate(cells) if cell in ancestors]
        return row is not None and own[0] > cells.index(row)
    return False


def profile_names(window, viewport, overlays):
    """Name buttons in the profile header; a post by the same author further down is not one."""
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
            and not _below_action_row(node, viewport, overlays)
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
    # The action row follows the header directly, or after a biography when the profile has one.
    profile = _profile_list(names[0])
    cells = list(profile)[:3] if profile is not None else []
    row = _action_row(cells, viewport, overlays)
    if row is None:
        return ()
    above = cells[: cells.index(row) + 1]
    rects = [rect for n in above if (rect := bounds(n)) is not None]
    tolerance = bounds_tolerance(rect_size(viewport))
    if len(rects) != len(above) or any(
        abs(a[3] - b[1]) > tolerance for a, b in pairwise(rects)
    ):
        return ()
    return controls(row, viewport, overlays)
