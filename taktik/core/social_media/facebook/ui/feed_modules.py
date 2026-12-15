"""Native Home bodies and recommendation modules supply navigation, not attribution."""

import re

from taktik.core.shared.ui.geometry import (
    bounds,
    required_bounds,
    screen_length,
    text_of,
)

from .lengths import rect_size
from .models import NavigationModule, Span
from .nodes import native, uncovered_part, visible
from .reel_tail import reel_tail
from .shared_posts import shared_body
from .survey_tail import survey_tail

CAPTION_MEDIA_GAP = 0.1185
PLUS_TITLE_GAP = 0.0593


def named(row, label, class_name):
    return [
        node
        for node in row.iter("node")
        if text_of(node) == label and node.get("class") == class_name and native(node)
    ]


def evidence(nodes, viewport, overlays):
    return tuple(
        Span(text_of(node), required_bounds(node), visible(node, viewport, overlays))
        for node in nodes
    )


def body_feedback(row, viewport, overlays):
    titles = named(row, "Are you interested in this post?", "android.view.ViewGroup")
    if len(titles) != 1:
        return ()
    title = titles[0]
    wrapper = title.getparent()
    scope = wrapper.getparent()
    if (
        len(wrapper) != 1
        or len(title)
        or bounds(wrapper) != bounds(title)
        or scope.get("class") != "android.view.View"
        or scope.get("clickable") != "false"
        or len(scope) != 3
        or scope[0] is not wrapper
    ):
        return ()
    _, close, actions = scope
    if len(close) or len(actions) != 2:
        return ()
    buttons = (close, *actions)
    for button, label in zip(buttons, ("Close", "Interested", "Not interested")):
        if (
            button.get("class") != "android.widget.Button"
            or button.get("clickable") != "true"
            or text_of(button) != label
        ):
            return ()
        if button is not close and (
            len(button) != 1 or len(button[0]) or text_of(button[0]) != label
        ):
            return ()
    containers = []
    for parent in scope.iterancestors():
        containers.append(parent)
        if parent is row:
            break
    if not containers or containers[-1] is not row:
        return ()
    for node in (*scope.iter("node"), *containers):
        if not native(node) or node.get("enabled") != "true":
            return ()
        if (
            node is not scope
            and node not in buttons
            and (
                node.get("class") != "android.view.ViewGroup"
                or node.get("clickable") != "false"
            )
        ):
            return ()
    title_rect, close_rect = required_bounds(title), required_bounds(close)
    left, right = map(required_bounds, actions)
    if (
        title_rect[2] > close_rect[0]
        or not close_rect[1] <= title_rect[1] < title_rect[3] <= close_rect[3]
        or left[1] < max(title_rect[3], close_rect[3])
        or left[1::2] != right[1::2]
        or left[2] >= right[0]
        or not all(visible(node, viewport, overlays) for node in (title, *buttons))
    ):
        return ()
    # One anchor requires independent body movement, not a prompt-only reflow.
    return (title,)


def post_body(row, viewport, overlays):
    media = named(row, "Photo", "android.widget.ImageView") + named(
        row, "Reel", "android.widget.Button"
    )
    shares = named(
        row,
        "Share button. Double tap to share the post.",
        "android.widget.Button",
    )
    if len(media) != 1 or len(shares) != 1:
        return None
    surface = media[0]
    if required_bounds(shares[0])[1] < required_bounds(surface)[3]:
        return None
    caption_gap = screen_length(rect_size(viewport), CAPTION_MEDIA_GAP)
    captions = [
        node
        for node in row.iter("node")
        if node.get("class") == "android.view.ViewGroup"
        and node.get("clickable") == "true"
        and node.get("text") == node.get("content-desc")
        and text_of(node)
        and native(node)
        and 0 <= required_bounds(surface)[1] - required_bounds(node)[3] <= caption_gap
        and not any(text_of(child) == text_of(node) for child in node.iterdescendants())
        and not any(
            parent.get("class") == "android.widget.Button"
            for parent in node.iterancestors()
        )
    ]
    if len(captions) != 1:
        return None
    caption = captions[0]
    if required_bounds(caption)[3] != required_bounds(surface)[1]:
        translations = named(row, "See translation", "android.widget.Button")
        if (
            text_of(surface) != "Reel"
            or len(translations) != 1
            or not required_bounds(caption)[3]
            <= required_bounds(translations[0])[1]
            < required_bounds(translations[0])[3]
            <= required_bounds(surface)[1]
        ):
            return None
    owners = [
        (
            match[1],
            tuple(
                text_of(sibling)
                for sibling in node.getparent().iter("node")
                if "Shared with: " in text_of(sibling) and native(sibling)
            ),
        )
        for node in row.iter("node")
        if node.get("class") == "android.widget.Button"
        and node.get("clickable") == "true"
        and native(node)
        and (match := re.fullmatch(r"More options for (.+)[’']s post", text_of(node)))
    ]
    if len(owners) > 1:
        return None
    return NavigationModule(
        ("post_body", text_of(caption), text_of(surface)),
        evidence(
            (caption, surface, *body_feedback(row, viewport, overlays)),
            viewport,
            overlays,
        ),
        text_anchors=(text_of(caption),),
        owner=owners[0] if owners else None,
    )


def plus_title_present(node, viewport, overlays):
    if visible(node, viewport, overlays):
        return True
    if not uncovered_part(node, viewport, overlays):
        return False
    left, top, right, bottom = required_bounds(node)
    # Partial native identification supplies navigation context, not readable text.
    return (
        viewport[0] <= left < right <= viewport[2]
        and viewport[1] <= top < viewport[3] < bottom
    )


def recommendation(row, viewport, overlays):
    if any(
        text_of(node).startswith("More options for ")
        and text_of(node) != "More options for this post"
        for node in row.iter("node")
    ):
        return None
    options = named(row, "See more options for this post", "android.widget.Button")
    hides = named(row, "Hide", "android.widget.Button")
    if len(options) != 1 or len(hides) != 1:
        return None
    option, hide = options[0], hides[0]
    if (
        option.get("clickable") != "true"
        or required_bounds(option)[2] > required_bounds(hide)[0]
        or not required_bounds(option)[1]
        <= required_bounds(hide)[1]
        < required_bounds(hide)[3]
        <= required_bounds(option)[3]
    ):
        return None
    promotion = verified_badge_promotion(row, option, hide, viewport, overlays)
    if promotion is not None:
        return promotion
    titles = named(row, "Do more with Meta AI", "android.view.ViewGroup")
    if len(titles) == 1:
        title = titles[0]
        if (
            visible(title, viewport, overlays)
            and required_bounds(title)[2] <= required_bounds(option)[0]
            and required_bounds(option)[1]
            <= required_bounds(title)[1]
            < required_bounds(title)[3]
            <= required_bounds(option)[3]
        ):
            return NavigationModule(
                ("meta_ai_header", text_of(title)),
                evidence((title, option, hide), viewport, overlays),
            )
    threads = threads_promotion(row, option, viewport, overlays)
    if threads is not None:
        return NavigationModule(
            ("threads_promotion", text_of(threads)),
            evidence((threads, option, hide), viewport, overlays),
            text_anchors=(text_of(threads),),
        )
    reels = named(row, "Reel", "android.widget.Button")
    titles = [
        node
        for node in row.iter("node")
        if node.get("class") == "android.view.ViewGroup"
        and re.fullmatch(r".+, upgrade to Facebook Plus", text_of(node))
        and native(node)
        and plus_title_present(node, viewport, overlays)
    ]
    if len(reels) != 1 or len(titles) != 1:
        return None
    title, reel = titles[0], reels[0]
    title_gap = screen_length(rect_size(viewport), PLUS_TITLE_GAP)
    if (
        reel.get("clickable") != "true"
        or required_bounds(reel)[1] < required_bounds(option)[3]
        or not 0 <= required_bounds(title)[1] - required_bounds(reel)[3] <= title_gap
    ):
        return None
    return NavigationModule(
        ("facebook_plus", text_of(title)),
        evidence((title, option, hide), viewport, overlays),
        text_anchors=(text_of(title),),
    )


def threads_promotion(row, option, viewport, overlays):
    """The title of Facebook's Threads promotion, addressed to the account by its first name and
    on the header line left of the post options."""
    titles = [
        node
        for node in row.iter("node")
        if node.get("class") == "android.view.ViewGroup"
        and re.fullmatch(r".+, discover new threads", text_of(node))
        and native(node)
        and plus_title_present(node, viewport, overlays)
    ]
    if len(titles) != 1:
        return None
    title = titles[0]
    if not (
        required_bounds(title)[2] <= required_bounds(option)[0]
        and required_bounds(option)[1]
        <= required_bounds(title)[1]
        < required_bounds(title)[3]
        <= required_bounds(option)[3]
    ):
        return None
    return title


def verified_badge_promotion(row, option, hide, viewport, overlays):
    titles = named(row, "Get a verified badge", "android.view.ViewGroup")
    if len(titles) != 1 or not visible(titles[0], viewport, overlays):
        return None
    title = titles[0]
    details = title.getparent()
    container = details.getparent()
    if (
        len(details) != 2
        or details[0] is not title
        or len(container) != 3
        or container[1] is not details
    ):
        return None
    header, _, offer = container
    description = details[1]
    containers = []
    for parent in title.iterancestors():
        containers.append(parent)
        if parent is row:
            break
    if not containers or containers[-1] is not row:
        return None
    nodes = (header, title, description, *containers)
    if any(
        node.get("class") != "android.view.ViewGroup"
        or node.get("clickable") != "false"
        or not native(node)
        for node in nodes
    ):
        return None
    names = [
        node
        for node in header
        if text_of(node) and node.get("class") == "android.view.ViewGroup"
    ]
    if (
        len(names) != 1
        or not native(names[0])
        or names[0].get("clickable") != "false"
        or hide.get("clickable") != "true"
        or option not in header.iterdescendants()
        or text_of(description)
        != (
            "Profiles with a verified badge get more engagement on average. "
            "Try Meta Verified free for 1 month. Cancel any time."
        )
        or offer.get("class") != "android.widget.Button"
        or offer.get("clickable") != "true"
        or not native(offer)
        or not text_of(offer).startswith("Try for ")
        or not required_bounds(header)[3]
        <= required_bounds(title)[1]
        < required_bounds(title)[3]
        <= required_bounds(description)[1]
        < required_bounds(description)[3]
        <= required_bounds(offer)[1]
    ):
        return None
    return NavigationModule(
        ("meta_verified", text_of(names[0]), text_of(description), text_of(offer)),
        evidence((title, option, hide), viewport, overlays),
    )


def feed_modules(window, viewport, overlays):
    result = []
    for row in window.xpath(
        './/*[@class="androidx.recyclerview.widget.RecyclerView"]/node'
    ):
        if row.get("class") != "android.view.ViewGroup" or not native(row):
            continue
        body = post_body(row, viewport, overlays)
        for module in (
            body,
            reel_tail(row, body, viewport, overlays),
            survey_tail(row, body, viewport, overlays),
            recommendation(row, viewport, overlays),
            shared_body(row, viewport, overlays),
        ):
            if module is not None:
                result.append(module)
    return tuple(result)
