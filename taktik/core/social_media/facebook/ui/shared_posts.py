"""Separate the captured inset share from its outer post and action owner."""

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
from .models import Span
from .nodes import native, visible

TILED_SHARE = 0.95


@dataclass(frozen=True)
class SharedPost:
    scope: _Element
    author: str
    destination: str
    metadata: str
    caption_nodes: tuple
    viewport: tuple
    overlays: tuple

    @property
    def identity(self):
        return self.author, self.destination, self.metadata

    @property
    def body(self):
        return tuple(text_of(node) for node in self.caption_nodes)

    @property
    def scroll_bounds(self):
        for owner in self.scope.iterancestors():
            if owner.get("class") == "androidx.recyclerview.widget.RecyclerView":
                return (
                    bounds(owner)
                    if owner.get("scrollable") == "true" and native(owner)
                    else None
                )
        return None

    @property
    def gesture_exclusions(self):
        surfaces = image_tile_surfaces(self.scope)
        excluded = []
        for node in self.scope.iter("node"):
            if node.get("clickable") != "true" or node in surfaces:
                continue
            owners = (node, *node.iterancestors())
            if any(owner.get("visible-to-user") == "false" for owner in owners):
                continue
            rect = bounds(node)
            for owner in owners:
                if owner.tag == "hierarchy":
                    continue
                if bounds(owner) is None or owner.get("package") != PACKAGE:
                    return (self.viewport,)
                if rect is None:
                    break
                rect = intersection(rect, bounds(owner))
            if bounds(node) is None:
                return (self.viewport,)
            clipped = intersection(rect, self.viewport) if rect else None
            if clipped:
                excluded.append(clipped)
        return tuple(excluded)

    @property
    def context(self):
        readable = tuple(
            node
            for node in self.caption_nodes
            if visible(node, self.viewport, self.overlays)
            and self.viewport[1] < required_bounds(node)[1]
            and required_bounds(node)[3] < self.viewport[3]
        )
        truncated = any(
            re.search(r"(?:…|\.\.\.)\s*(?:more|See more)$", text) for text in self.body
        ) or any(
            text_of(node) in {"more", "See more"} for node in self.scope.iter("node")
        )
        return {
            "author_display_name": self.author,
            "author_profile_url": None,
            "destination_display_name": self.destination,
            "destination_url": None,
            "native_post_id": None,
            "post_url": None,
            "metadata": self.metadata,
            "metadata_complete": all(
                visible(node, self.viewport, self.overlays)
                and required_bounds(node)[3] < self.viewport[3]
                for node in self.scope[0]
                if text_of(node) == self.metadata
            ),
            "audience": self.metadata.split("Shared with: ", 1)[1],
            "disclosures": ["AI content"]
            if self.metadata.startswith("AI content•")
            else [],
            "accessibility_caption": "\n".join(self.body) or None,
            "caption": "\n".join(text_of(node) for node in readable) or None,
            "caption_truncated": truncated,
            "caption_complete": bool(self.caption_nodes)
            and len(readable) == len(self.caption_nodes)
            and not truncated
            and required_bounds(self.scope)[3] < self.viewport[3],
        }


def attribution(header):
    """The native profile control disambiguates author from destination."""
    pictures = [
        node
        for node in header
        if node.get("class") == "android.widget.ImageView"
        and text_of(node).endswith(" profile picture")
    ]
    rows = [
        node
        for node in header
        if len(node) == 2
        and all(child.get("class") == "android.widget.Button" for child in node)
    ]
    metadata = [node for node in header if "Shared with: " in text_of(node)]
    if len(pictures) != 1 or len(rows) != 1 or len(metadata) != 1:
        raise ValueError("ambiguous shared-post attribution")
    picture, row, meta = pictures[0], rows[0], metadata[0]
    author, destination = row
    if (
        header.get("class") != "android.view.ViewGroup"
        or header.get("clickable") != "true"
        or text_of(header)
        or row.get("class") != "android.view.ViewGroup"
        or row.get("clickable") != "false"
        or meta.get("class") != "android.view.ViewGroup"
        or meta.get("clickable") != "false"
        or not all(
            native(node) for node in (header, picture, row, author, destination, meta)
        )
        or any(
            node.get("clickable") != "true" for node in (picture, author, destination)
        )
        or text_of(picture) != text_of(author) + " profile picture"
        or not text_of(author)
        or not text_of(destination)
        or required_bounds(picture)[2] > required_bounds(author)[0]
        or required_bounds(author)[2] >= required_bounds(destination)[0]
        or required_bounds(author)[1::2] != required_bounds(destination)[1::2]
        or required_bounds(meta)[1] < required_bounds(row)[3]
        or required_bounds(meta)[0] != required_bounds(author)[0]
    ):
        raise ValueError("unverified shared-post attribution geometry")
    return author, destination, meta


def unavailable_shared_exclusions(card, viewport):
    for node in card.iter("node"):
        if any(
            owner.get("visible-to-user") == "false"
            for owner in (node, *node.iterancestors())
        ):
            continue
        if bounds(node) is None or node.get("package") != PACKAGE:
            return (viewport,)
    rect = intersection(bounds(card), viewport)
    return (rect,) if rect else ()


def image_tile_surfaces(scope):
    """Only an anonymous preview made wholly of image tiles offers an embedded drag surface."""
    inset = required_bounds(scope)
    result = []
    for row in scope.iter("node"):
        if (
            not len(row)
            or row.get("class") != "android.view.ViewGroup"
            or row.get("clickable") != "false"
            or text_of(row)
            or not native(row)
        ):
            continue
        images = []
        for cell in row:
            if (
                len(cell) != 1
                or cell.get("class") != "android.view.ViewGroup"
                or cell.get("clickable") != "false"
                or text_of(cell)
                or cell[0].get("class") != "android.widget.ImageView"
                or cell[0].get("clickable") != "true"
                or len(cell[0])
                or text_of(cell[0])
                or not native(cell[0])
            ):
                break
            images.append(cell[0])
        if len(images) != len(row):
            continue
        outer = required_bounds(row)
        if outer[0::2] != inset[0::2]:
            continue
        rects = [required_bounds(image) for image in images]
        width, height = outer[2] - outer[0], outer[3] - outer[1]
        # Captured single images, pairs and collages fill the preview but for thin separators.
        if (
            all(
                intersection(rect, outer) == rect
                and rect[2] - rect[0] >= width / 4
                and rect[3] - rect[1] >= height / 4
                for rect in rects
            )
            and not any(
                intersection(a, b) for i, a in enumerate(rects) for b in rects[i + 1 :]
            )
            and sum((r[2] - r[0]) * (r[3] - r[1]) for r in rects)
            >= width * height * TILED_SHARE
        ):
            result.extend(images)
    return tuple(result)


def shared_layout(card, header, viewport, overlays):
    candidates = [
        node
        for node in card.iter("node")
        if node is not header
        and header not in node.iterancestors()
        and (
            any(text_of(child).endswith(" profile picture") for child in node)
            or (
                any("Shared with: " in text_of(child) for child in node)
                and any(
                    grandchild.get("class") == "android.widget.Button"
                    for child in node
                    for grandchild in child
                )
            )
        )
    ]
    if not candidates:
        return None
    if len(candidates) != 1:
        raise ValueError("ambiguous nested shared owners")
    inner_header = candidates[0]
    inset = inner_header.getparent()
    wrapper = inset.getparent()
    if (
        wrapper.getparent() is not card
        or len(wrapper) != 1
        or inset[0] is not inner_header
        or len(inner_header) != 3
        or any(
            node.get("class") != "android.view.ViewGroup"
            or node.get("clickable") != "false"
            or not native(node)
            for node in (card, wrapper, inset)
        )
        or not required_bounds(card)[0]
        < required_bounds(inset)[0]
        < required_bounds(inset)[2]
        < required_bounds(card)[2]
        or required_bounds(wrapper)[1] != required_bounds(inset)[1]
        or required_bounds(inset)[1] != required_bounds(inner_header)[1]
        or required_bounds(wrapper)[1] < required_bounds(header)[3]
    ):
        raise ValueError("unverified nested shared ownership")
    outer_author, _, _ = attribution(header)
    author, destination, metadata = attribution(inner_header)
    options = [node for node in header if text_of(node).startswith("More options for ")]
    if (
        len(options) != 1
        or text_of(options[0])
        not in {
            f"More options for {text_of(outer_author)}’s post",
            f"More options for {text_of(outer_author)}'s post",
        }
        or not native(options[0])
    ):
        raise ValueError("unverified outer shared-post owner")
    body = tuple(
        node
        for part in list(inset)[1:]
        for node in part.iter("node")
        if node.get("class") == "android.view.ViewGroup"
        and node.get("clickable") == "true"
        and node.get("text") == node.get("content-desc")
        and text_of(node)
        and not any(text_of(child) == text_of(node) for child in node.iterdescendants())
    )
    if any(not native(node) for node in body):
        raise ValueError("unverified embedded shared text")
    return SharedPost(
        inset,
        text_of(author),
        text_of(destination),
        text_of(metadata),
        body,
        viewport,
        tuple(overlays),
    )


def shared_evidence(shared):
    return tuple(
        Span(
            text_of(node),
            required_bounds(node),
            visible(node, shared.viewport, shared.overlays),
        )
        for node in shared.scope[0].iter("node")
        if node.get("class") == "android.widget.Button" and native(node)
    )


def compatible_shared(previous, current, *, scrolling=False):
    before, after = (
        previous.context.get("shared_post"),
        current.context.get("shared_post"),
    )
    if before is None or after is None:
        return before is after
    old, new = before.get("accessibility_caption"), after.get("accessibility_caption")
    return old == new or (scrolling and old is None and new is not None)
