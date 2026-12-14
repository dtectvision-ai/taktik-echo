"""Post attribution from native header ownership, never from nearby comments."""

import re

from taktik.core.shared.ui.geometry import (
    bounds,
    intersection,
    required_bounds,
    text_of,
)

from .captions import (
    inline_collapse_target,
    inline_expansion_target,
    reel_caption_details,
    reel_caption_exclusions,
)
from .constants import PACKAGE
from .media import photo_sphere
from .models import Control, Media, Post, Span
from .nodes import controls, exposed, native, spans, uncovered_part, visible
from .reel_authors import read_reel_author
from .reel_layouts import reel_layouts
from .reel_readiness import clipped_reel_author, occluded_reel_author
from .shared_posts import (
    attribution,
    shared_evidence,
    shared_layout,
    unavailable_shared_exclusions,
)

LIKE_OFF = frozenset(
    {
        "Like button. Double tap and hold to react.",
        "Like button. Double tap and hold to react to the comment.",
    }
)
LIKE_ON = "Like button, pressed. Double tap and hold to change reaction."


def indexed_photo_node(node):
    if node.get("class") == "android.widget.Button":
        return True
    return (
        node.get("class") == "android.widget.ImageView"
        and node.get("clickable") == "true"
        and not len(node)
        and not any(
            parent.get("class") in {"android.widget.Button", "android.widget.ImageView"}
            for parent in node.iterancestors()
        )
        and native(node)
    )


def album_counter(node):
    match = re.fullmatch(r"\+(\d+)", text_of(node))
    return match is not None and (
        any(
            text_of(sibling) == f"{match[1]} more photos"
            and sibling.get("class") == "android.widget.ImageView"
            and bounds(sibling) == bounds(node)
            for sibling in node.getparent()
        )
        or unlabeled_collage_counter(node)
    )


def unlabeled_collage_counter(node):
    tile = node.getparent()
    collage = tile.getparent()
    if (
        collage is None
        or tile.get("class") != "android.view.ViewGroup"
        or tile.get("clickable") != "true"
        or text_of(tile)
        or len(tile) != 2
        or tile[1] is not node
        or node.get("class") != "android.view.ViewGroup"
        or node.get("clickable") != "false"
        or len(node)
        or node.get("text") != node.get("content-desc")
    ):
        return False
    image = tile[0]
    if (
        image.get("class") != "android.widget.ImageView"
        or image.get("clickable") != "false"
        or text_of(image)
        or len(image)
        or not bounds(node)
        or bounds(node) != bounds(image)
        or bounds(node) != bounds(tile)
        or collage.get("class") != "android.view.ViewGroup"
        or collage.get("clickable") != "false"
        or text_of(collage)
        or len(collage) < 3
    ):
        return False
    for member in collage:
        if member is tile:
            continue
        if (
            member.get("class") != "android.widget.ImageView"
            or member.get("clickable") != "true"
            or text_of(member)
            or len(member)
        ):
            return False
    if any(
        not native(member) or member.get("scrollable") != "false"
        for member in (collage, node, image, *collage)
    ):
        return False
    rectangles = [bounds(member) for member in collage]
    return not any(
        intersection(rectangle, other)
        for index, rectangle in enumerate(rectangles)
        for other in rectangles[index + 1 :]
    )


def clipped_interest_prompt(scope, title_rect, close_rect, action_slots):
    scroller = next(
        (node for node in scope.iterancestors() if node.get("scrollable") == "true"),
        None,
    )
    if (
        scroller is None
        or scroller.get("class") != "androidx.recyclerview.widget.RecyclerView"
        or required_bounds(scope)[3] != required_bounds(scroller)[3]
    ):
        return False
    bottom = required_bounds(scroller)[3]
    if not action_slots:
        return title_rect[3] == close_rect[3] == bottom
    for slot in action_slots:
        if len(slot) != 1 or len(slot[0]) or bounds(slot) != bounds(slot[0]):
            return False
        if any(
            node.get("class") != "android.view.ViewGroup"
            or node.get("clickable") != "false"
            or text_of(node)
            for node in (slot, slot[0])
        ):
            return False
    left, right = map(required_bounds, action_slots)
    return (
        left[1] >= max(title_rect[3], close_rect[3])
        and left[1::2] == right[1::2]
        and left[3] == bottom
        and left[2] < right[0]
    )


def wrapped_interest_prompt(scope):
    if (
        scope.get("class") != "android.view.ViewGroup"
        or len(scope) not in {2, 4}
        or any(
            parent.get("package") != PACKAGE or parent.get("enabled") == "false"
            for parent in scope.iterancestors()
            if parent.tag != "hierarchy"
        )
    ):
        return False
    title, close_slot, *action_slots = scope
    if (
        text_of(title) != "Are you interested in this post?"
        or title.get("class") != "android.view.ViewGroup"
        or len(title) != 1
        or text_of(title[0]) != text_of(title)
    ):
        return False
    buttons = [node for node in scope.iter("node") if node.get("clickable") == "true"]
    if len(buttons) not in {1, 1 + len(action_slots)}:
        return False
    expected = [("Close", "android.widget.Button", close_slot)]
    if len(buttons) > 1:
        expected.extend(
            (label, "android.view.ViewGroup", slot)
            for label, slot in zip(("Interested", "Not interested"), action_slots)
        )
    for button, (label, class_name, slot) in zip(buttons, expected):
        if (
            text_of(button) != label
            or button.get("class") != class_name
            or slot not in button.iterancestors()
        ):
            return False
    if any(
        node.get("package") != PACKAGE
        or node.get("enabled") != "true"
        or not exposed(node)
        for node in scope.iter("node")
    ):
        return False
    title_rect = required_bounds(title)
    close_rect = required_bounds(buttons[0])
    header_matches = (
        all(
            intersection(bounds(node), bounds(scope)) == bounds(node)
            for node in (title, *buttons)
        )
        and title_rect[2] <= close_rect[0]
        and close_rect[1] <= title_rect[1] < title_rect[3] <= close_rect[3]
    )
    if not header_matches:
        return False
    if len(buttons) == 1:
        return clipped_interest_prompt(scope, title_rect, close_rect, action_slots)
    interested_rect, uninterested_rect = map(required_bounds, buttons[1:])
    return (
        interested_rect[1] >= max(title_rect[3], close_rect[3])
        and interested_rect[1::2] == uninterested_rect[1::2]
        and interested_rect[2] < uninterested_rect[0]
    )


def interest_prompt(node, card):
    label = text_of(node)
    if label not in {
        "Are you interested in this post?",
        "Interested",
        "Not interested",
    }:
        return False
    for parent in node.iterancestors():
        if parent is card:
            break
        if wrapped_interest_prompt(parent):
            return True
        if label != "Are you interested in this post?":
            continue
        labels = {
            text_of(child)
            for child in parent.iter("node")
            if child.get("class") == "android.widget.Button"
        }
        if {"Close", "Interested", "Not interested"} <= labels:
            return True
        if (
            parent.getparent() is card
            and parent.get("class") == "android.view.View"
            and labels == {"Close"}
        ):
            close = next(
                child
                for child in parent.iter("node")
                if child.get("class") == "android.widget.Button"
            )
            title_rect, close_rect = bounds(node), bounds(close)
            if (
                close.getparent() is parent
                and close.get("clickable") == "true"
                and title_rect
                and close_rect
                and title_rect[2] <= close_rect[0]
                and close_rect[1] <= title_rect[1] < title_rect[3] <= close_rect[3]
            ):
                return True
    return False


def reaction_state(items):
    labels = [c.label for c in items]
    states = {"none"} if LIKE_OFF.intersection(labels) else set()
    for reaction in ("Like", "Love", "Care", "Haha", "Wow", "Sad", "Angry"):
        if (
            reaction + " button, pressed. Double tap and hold to change reaction."
            in labels
        ):
            states.add(reaction.lower())
    return next(iter(states)) if len(states) == 1 else None


def feed_posts(window, viewport, overlays):
    posts = []
    for options in window.iter("node"):
        match = re.fullmatch(r"More options for (.+)[’']s post", text_of(options))
        if match is None or options.get("clickable") != "true":
            continue
        header = options.getparent()
        if nested_options(options, header):
            continue
        card = header.getparent()
        detail_parts = [
            n
            for n in header
            if not text_of(n)
            and (part_rect := bounds(n))
            and part_rect[1] > required_bounds(options)[3]
        ]
        if detail_parts:
            card = header
        if bounds(card) is None:
            continue
        names = [
            n
            for n in header.iter("node")
            if text_of(n) == match[1]
            and n.get("class") == "android.widget.Button"
            and n.get("clickable") == "true"
        ]
        author = (
            Control(match[1], required_bounds(names[0]))
            if len(names) == 1 and visible(names[0], viewport, overlays)
            else None
        )
        children = list(card)
        if not children or (not detail_parts and children[0] is not header):
            continue
        try:
            embedded = shared_layout(card, header, viewport, overlays)
        except ValueError as error:
            posts.append(
                Post(
                    None,
                    None,
                    required_bounds(card),
                    context={
                        "shared_post": None,
                        "shared_post_unavailable": str(error),
                    },
                    embedded_exclusions=unavailable_shared_exclusions(card, viewport),
                )
            )
            continue
        evidence = spans(card, viewport, overlays)
        targets = controls(card, viewport, overlays)
        if embedded is not None:
            evidence = tuple(
                span
                for span in evidence
                if not intersection(span.bounds, bounds(embedded.scope))
            )
            targets = tuple(
                control
                for control in targets
                if not intersection(control.bounds, bounds(embedded.scope))
            )
        body = []
        media = []
        media_anchors = []
        shared = []
        for part in detail_parts or children[1:]:
            for node in part.iter("node"):
                if embedded is not None and (
                    node is embedded.scope or embedded.scope in node.iterancestors()
                ):
                    continue
                label = text_of(node)
                if photo_sphere(node):
                    media.append(
                        Media("image", required_bounds(node), description="360 photo")
                    )
                if (
                    (
                        node.get("class") == "android.view.ViewGroup"
                        and node.get("text")
                        and node.get("content-desc") == node.get("text")
                        and not any(text_of(c) == label for c in node.iterdescendants())
                        and not any(
                            parent.get("class") == "android.widget.Button"
                            for parent in node.iterancestors()
                        )
                    )
                    and label
                    not in {
                        "Rate this translation",
                        "See original",
                        "See translation",
                        "Sponsored",
                        "Paid partnership",
                    }
                    and not re.fullmatch(
                        r"[\d.,KMB]+(?: (?:comments|shares|reactions))?", label
                    )
                    and not album_counter(node)
                    and not interest_prompt(node, card)
                ):
                    body.append(node)
                member = re.fullmatch(r"Photo (\d+) of (\d+), expand photo", label)
                if (
                    member
                    and 1 <= int(member[1]) <= int(member[2])
                    and indexed_photo_node(node)
                    and bounds(node)
                    and exposed(node)
                ):
                    media.append(
                        Media(
                            "image",
                            required_bounds(node),
                            description=label,
                            visible=uncovered_part(node, viewport, overlays),
                            index=int(member[1]) - 1,
                            total=int(member[2]),
                        )
                    )
                    if uncovered_part(node, viewport, overlays):
                        media_anchors.append(Span(label, required_bounds(node), False))
                if (
                    label in {"Reel", "Play video", "Photo"}
                    and node.get("class")
                    in {"android.widget.Button", "android.widget.ImageView"}
                    and bounds(node)
                    and exposed(node)
                ):
                    media.append(
                        Media(
                            "reel"
                            if label == "Reel"
                            else "video"
                            if label == "Play video"
                            else "image",
                            required_bounds(node),
                            visible=uncovered_part(node, viewport, overlays),
                        )
                    )
                    if uncovered_part(node, viewport, overlays):
                        media_anchors.append(
                            Span(media[-1].kind, required_bounds(node), False)
                        )
                if label.startswith("More options for "):
                    shared.append(label)
        members = [m for m in media if m.index is not None]
        album_count = None
        if members:
            if len({m.total for m in members}) == 1 and len(
                {m.index for m in members}
            ) == len(members):
                album_count = members[0].total
                media = members
            else:
                media = []
        # Nested headers are separate attribution. Uncaptured shared layouts stay unavailable.
        readable = [
            n
            for n in body
            if visible(n, viewport, overlays)
            and required_bounds(n)[1] > viewport[1]
            and required_bounds(n)[3] < viewport[3]
        ]
        caption = "\n".join(text_of(n) for n in readable) if readable else None
        more = [c for c in targets if c.label in {"more", "See more"}]
        truncated = bool(
            caption and re.search(r"(?:…|\.\.\.)\s*(?:more|See more)$", caption)
        )
        if caption and (more or truncated):
            caption = re.sub(
                r"(?:…|\.\.\.)?\s*(?:more|See more)$", "", caption
            ).rstrip()
        complete = (
            len(readable) == len(body) and not more and not truncated if body else None
        )
        audience = [
            text_of(n).split("Shared with: ", 1)[1]
            for n in header.iter("node")
            if "Shared with: " in text_of(n)
        ]
        header_evidence = tuple(
            Span(text_of(n), evidence_rect, visible(n, viewport, overlays))
            for n in header.iter("node")
            if ("Shared with: " in text_of(n) or text_of(n) == match[1])
            and (evidence_rect := bounds(n))
            and exposed(n)
        )
        navigation_spans = (
            tuple(
                Span(text_of(n), required_bounds(n), visible(n, viewport, overlays))
                for n in header.iter("node")
                if ("Shared with: " in text_of(n) or text_of(n) == match[1])
                and uncovered_part(n, viewport, overlays)
            )
            + tuple(
                Span(text_of(n), required_bounds(n), visible(n, viewport, overlays))
                for n in body
                if uncovered_part(n, viewport, overlays)
            )
            + tuple(media_anchors)
        )
        metadata_key = tuple(
            s.text for s in header_evidence if "Shared with: " in s.text
        )
        shared_identity = ()
        shared_attribution = {}
        if embedded is not None:
            _, destination, metadata = attribution(header)
            shared_identity = (text_of(destination), *embedded.identity)
            metadata_key += (("shared", *shared_identity),)
            shared_attribution = {
                "destination_display_name": text_of(destination),
                "destination_url": None,
                "metadata": text_of(metadata),
            }
        navigation_key = (
            match[1],
            metadata_key,
            tuple(text_of(n) for n in body),
        )
        if embedded is not None:
            navigation_spans += shared_evidence(embedded)
        labels = [s.text for s in evidence]
        expansion = (
            inline_expansion_target(window, body[0], viewport, overlays)
            if len(body) == 1
            else None
        )
        context = {
            "album_count": album_count,
            "caption_collapse_target": inline_collapse_target(
                window, body[0], viewport, overlays
            )
            if len(body) == 1
            else None,
            "caption_expansion_target": expansion,
            "caption_expansion_blocked": len(body) == 1
            and body[0].get("clickable") == "true"
            and expansion is None,
            "audience": audience[0] if len(audience) == 1 else None,
            "translation": "translated" if "Rate this translation" in labels else None,
            "advertising": [
                value
                for value in labels
                if value == "Sponsored" or value.startswith("Paid partnership")
            ],
            "shared_post": embedded.context
            if embedded is not None
            else {"headers": shared}
            if shared
            else None,
            "reaction": reaction_state(targets),
        }
        context.update(shared_attribution)
        observable = (
            author is not None
            and not shared
            and (bool(readable) or (not body and any(m.visible for m in media)))
            and any(s.visible for s in evidence if s.text == match[1])
        )
        posts.append(
            Post(
                match[1] if author else None,
                caption,
                required_bounds(card),
                author,
                targets,
                tuple(media),
                evidence,
                complete,
                observable,
                context=context,
                navigation_key=navigation_key,
                navigation_spans=navigation_spans,
                shared_identity=shared_identity,
                embedded_exclusions=embedded.gesture_exclusions
                if embedded is not None
                else (),
                embedded_bounds=bounds(embedded.scope)
                if embedded is not None
                else None,
                shared_scroll_bounds=embedded.scroll_bounds
                if embedded is not None
                else None,
            )
        )
    return tuple(posts)


def nested_options(options, header):
    for ancestor in header.iterancestors():
        if ancestor.get("class") == "androidx.recyclerview.widget.RecyclerView":
            break
        for child in ancestor:
            if any(
                node is not options and text_of(node).startswith("More options for ")
                for node in child
            ):
                return True
    return False


def reel_posts(window, viewport, overlays):
    result = []
    for layout in reel_layouts(window, viewport, overlays):
        card = layout.node
        rect = bounds(card)
        if not rect or rect[3] - rect[1] < (viewport[3] - viewport[1]) * 0.6:
            continue
        targets = controls(card, viewport, overlays)
        authors = [
            (c, details)
            for node in card.iter("node")
            if bounds(node) and (details := read_reel_author(node)) is not None
            for c in targets
            if c.label == text_of(node)
            and intersection(bounds(node), c.bounds) == c.bounds
        ]
        pending = None
        occluded = None
        if not authors:
            pending = clipped_reel_author(card, targets, viewport, overlays)
            occluded = occluded_reel_author(card, viewport, overlays)
        if len(authors) > 1:
            continue
        author, creator = authors[0] if authors else (None, pending or occluded)
        if creator is None:
            continue
        media_visible = layout.media_visible
        description = layout.caption
        caption_targets = [
            c for c in targets if c.label == description and layout.media_kind == "reel"
        ]
        # Accessibility descriptions can contain lines that the video never rendered.
        context = {
            "accessibility_caption": description or None,
            "caption_visibility": "unverified" if description else "absent",
            "audience": creator.audience,
            "reaction": reaction_state(targets),
            "advertising": [
                c.label
                for c in targets
                if c.label == "Sponsored" or c.label.startswith("Paid partnership")
            ],
            "caption_target": caption_targets[0].label
            if len(caption_targets) == 1
            else None,
            "caption_exclusions": reel_caption_exclusions(
                window,
                card,
                caption_targets[0] if len(caption_targets) == 1 else None,
            ),
            "caption_details": reel_caption_details(
                card,
                caption_targets[0] if len(caption_targets) == 1 else None,
                viewport,
                overlays,
            ),
        }
        if pending is not None:
            context["author_layout_pending"] = True
        if creator.verified is not None:
            context["author_verified"] = creator.verified
        result.append(
            Post(
                creator.display_name,
                None,
                rect,
                author,
                targets,
                (
                    Media(
                        layout.media_kind,
                        rect,
                        description,
                        media_visible,
                    ),
                ),
                spans(card, viewport, overlays),
                None,
                media_visible and author is not None,
                "reel",
                context,
            )
        )
    return tuple(result)


def search_reels(window, viewport, overlays):
    result = []
    for node in window.iter("node"):
        match = re.fullmatch(
            r"Reel by (?P<author>.+?)(?:,verified)?,(?P<age>[^,]+) ago,(?P<likes>[^,]+) likes,Double-tap to watch",
            text_of(node),
        )
        if not match or node.get("clickable") != "true" or not bounds(node):
            continue
        evidence = spans(node, viewport, overlays)
        pictures = [n for n in node.iter("node") if text_of(n) == "Video" and bounds(n)]
        picture_rect = bounds(pictures[0]) if len(pictures) == 1 else None
        captions = [
            s
            for s in evidence
            if s.text != text_of(node)
            and s.text not in {match["author"], "Video", match["likes"]}
            and s.text.strip().removeprefix("Meta Verified account").strip()
            != match["age"]
            and s.bounds[1] >= (picture_rect[3] if picture_rect else viewport[3])
        ]
        if picture_rect is None or len(captions) != 1:
            continue
        caption = captions[0]
        target = Control("Open Reel", required_bounds(node))
        result.append(
            Post(
                match["author"],
                caption.text if caption.visible else None,
                required_bounds(node),
                controls=(target,) if visible(node, viewport, overlays) else (),
                media=(
                    Media(
                        "reel",
                        picture_rect,
                        visible=uncovered_part(pictures[0], viewport, overlays),
                    ),
                ),
                spans=evidence,
                caption_complete=False if "…" in caption.text else None,
                observable=caption.visible and visible(pictures[0], viewport, overlays),
                kind="reel_result",
                scroll_surface=Control(text_of(node), required_bounds(node)),
                context={"advertising": [], "reaction": None, "source": "search_reels"},
            )
        )
    return tuple(result)
