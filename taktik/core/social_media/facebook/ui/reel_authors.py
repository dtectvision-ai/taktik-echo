"""Native creator profile roles keep verification separate from audience."""

import re
from dataclasses import dataclass

from taktik.core.shared.ui.geometry import required_bounds, text_of

from .constants import PACKAGE
from .nodes import exposed


@dataclass(frozen=True)
class ReelAuthor:
    display_name: str
    audience: str | None = None
    verified: bool | None = None


def _native_button(node):
    return (
        node.get("class") == "android.widget.Button"
        and node.get("clickable") == "true"
        and exposed(node)
        and all(
            parent.get("package") == PACKAGE and parent.get("enabled") == "true"
            for parent in (node, *node.iterancestors("node"))
        )
    )


def _profile_owner(node, name):
    parent = node.getparent()
    if (
        parent is None
        or parent.get("class") != "android.view.ViewGroup"
        or parent.get("clickable") != "false"
        or text_of(parent)
        or not _native_button(node)
    ):
        return False
    avatars = [
        sibling for sibling in parent if text_of(sibling) == f"View {name}'s reels"
    ]
    if len(avatars) != 1 or not _native_button(avatars[0]):
        return False
    profile, avatar = required_bounds(node), required_bounds(avatars[0])
    return profile[0] >= avatar[2] and max(profile[1], avatar[1]) < min(
        profile[3], avatar[3]
    )


def read_reel_author(node):
    if node.get("clickable") != "true":
        return None
    label = text_of(node)
    match = re.fullmatch(r"(.+), Privacy setting (.+)\. View profile", label)
    if match and match[1].strip() and match[2].strip():
        return ReelAuthor(match[1], match[2])
    match = re.fullmatch(r"(.+), Verified\. View profile", label)
    if match and match[1].strip() and _profile_owner(node, match[1]):
        return ReelAuthor(match[1], verified=True)
    match = re.fullmatch(r"(.+)\. View profile", label)
    if match and match[1].strip() and _profile_owner(node, match[1]):
        return ReelAuthor(match[1])
    return None
