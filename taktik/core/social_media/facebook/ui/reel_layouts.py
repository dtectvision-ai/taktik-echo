"""Native video and single-photo surfaces within the dedicated Reels pager."""

import re
from dataclasses import dataclass

from lxml.etree import _Element

from taktik.core.shared.ui.geometry import (
    bounds,
    intersection,
    required_bounds,
    text_of,
)

from .constants import PACKAGE
from .nodes import controls, exposed, uncovered_part, visible
from .reel_authors import read_reel_author


@dataclass(frozen=True)
class ReelLayout:
    node: _Element
    caption: str
    media_kind: str
    media_visible: bool


def _native(node):
    return exposed(node) and all(
        parent.get("package") == PACKAGE and parent.get("enabled") == "true"
        for parent in (node, *node.iterancestors("node"))
    )


def _competing_photo(photo, viewport):
    if any(
        node.get("visible-to-user") == "false"
        for node in (photo, *photo.iterancestors("node"))
    ):
        return False
    rect = bounds(photo)
    if rect is None or rect[2] <= rect[0] or rect[3] <= rect[1]:
        return True
    return intersection(rect, viewport) is not None


def _photo_card(photo, viewport, overlays):
    if (
        not _native(photo)
        or photo.get("clickable") != "false"
        or len(photo) != 1
        or len(photo[0])
        or photo[0].get("class") != "android.view.ViewGroup"
        or photo[0].get("clickable") != "false"
        or text_of(photo[0])
        or bounds(photo[0]) != bounds(photo)
        or not _native(photo[0])
        or not uncovered_part(photo, viewport, overlays)
    ):
        return None
    cards = [
        node
        for node in photo.iterancestors("node")
        if node.getparent().get("class") == "androidx.recyclerview.widget.RecyclerView"
    ]
    if len(cards) != 1:
        return None
    card = cards[0]
    rect = bounds(card)
    if (
        not _native(card)
        or rect is None
        or card.get("class") != "android.view.ViewGroup"
        or card.get("clickable") != "false"
        or text_of(card)
        or rect != bounds(photo)
        or rect[0] != viewport[0]
        or rect[2:] != viewport[2:]
        or rect[1] > viewport[1]
        or card.getparent().get("scrollable") != "true"
    ):
        return None
    return card


def _photo_metadata_role(node, viewport, overlays):
    if not _native(node) or not visible(node, viewport, overlays):
        return False
    if node.get("class") == "android.widget.Button":
        return bool(text_of(node))
    while (
        node.get("class") == "android.view.ViewGroup"
        and not text_of(node)
        and len(node) == 1
    ):
        node = node[0]
        if not _native(node) or not visible(node, viewport, overlays):
            return False
    return node.get("class") == "android.widget.Button" and text_of(node).startswith(
        "New for you"
    )


def _photo_caption_order(metadata, caption_group, viewport, overlays):
    roles = [node for node in metadata if node is not caption_group]
    if not roles or not all(
        _photo_metadata_role(node, viewport, overlays) for node in roles
    ):
        return False
    counters = [
        child
        for node in roles
        for child in node.iter("node")
        if text_of(child).startswith("New for you")
        or re.search(r"\b\d+ of \d+\b", text_of(child))
    ]
    if counters and (
        sum(node.get("class") == "android.widget.Button" for node in counters) != 1
        or any(
            text_of(node) != "New for you • 1 of 1"
            or not _native(node)
            or not visible(node, viewport, overlays)
            for node in counters
        )
    ):
        return False
    return required_bounds(caption_group)[1] >= max(
        required_bounds(node)[3] for node in roles
    )


def _photo_caption(card, viewport, overlays):
    authors = [
        (node, details)
        for node in card.iter("node")
        if node.get("class") == "android.widget.Button"
        and (details := read_reel_author(node)) is not None
    ]
    if len(authors) != 1:
        return None
    author, details = authors[0]
    if not _native(author) or not visible(author, viewport, overlays):
        return None
    name = details.display_name
    metadata = author.getparent()
    if (
        not _native(metadata)
        or metadata.get("class") != "android.view.ViewGroup"
        or text_of(metadata)
        or metadata.get("clickable") != "false"
    ):
        return None
    avatars = [
        node
        for node in metadata
        if node.get("class") == "android.widget.Button"
        and text_of(node) == f"View {name}'s reels"
    ]
    if (
        len(avatars) != 1
        or not _native(avatars[0])
        or not visible(avatars[0], viewport, overlays)
    ):
        return None
    candidates = []
    for group in metadata:
        if (
            group.get("class") != "android.view.ViewGroup"
            or group.get("clickable") != "false"
            or text_of(group)
            or len(group) != 1
        ):
            continue
        caption = group[0]
        if (
            caption.get("class") == "android.widget.Button"
            and text_of(caption)
            and _native(caption)
            and visible(caption, viewport, overlays)
            and _photo_caption_order(metadata, group, viewport, overlays)
        ):
            candidates.append(caption)
    if len(candidates) != 1:
        return None
    rail = [
        c
        for c in controls(card, viewport, overlays)
        if c.bounds[0] >= required_bounds(metadata)[2]
    ]
    if sum(re.fullmatch(r"[\d.,KMB]+ comments", c.label) is not None for c in rail) > 1:
        return None
    for pattern in (r"Share(?:, .+)?", r"More options"):
        if sum(re.fullmatch(pattern, c.label) is not None for c in rail) != 1:
            return None
    return text_of(candidates[0])


def reel_layouts(window, viewport, overlays):
    result = []
    for card in window.xpath('.//*[@content-desc="Reels tab details"]'):
        players = card.xpath(
            './/*[@class="android.widget.FrameLayout" and @content-desc="Tap to show video controls"]'
        )
        media_visible = (
            len(players) == 1
            and not len(players[0])
            and bounds(players[0]) == bounds(card)
            and uncovered_part(players[0], viewport, overlays)
        )
        result.append(
            ReelLayout(card, text_of(card.getparent()), "reel", media_visible)
        )
    photos = window.xpath(
        './/*[@class="android.widget.ImageView" and @content-desc="Photo"]'
    )
    if result and any(_competing_photo(photo, viewport) for photo in photos):
        return []
    if len(photos) == 1:
        card = _photo_card(photos[0], viewport, overlays)
        if card is not None:
            caption = _photo_caption(card, viewport, overlays)
            if caption is not None:
                result.append(ReelLayout(card, caption, "image", True))
    return result
