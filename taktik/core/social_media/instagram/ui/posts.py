"""Native Instagram observation and workflow-specific controls using Taktik."""

import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone

from taktik.core.shared.browsing import PlatformError
from taktik.core.shared.ui.geometry import bounds, nodes, required_bounds, text_of
from taktik.core.shared.ui.post_time import post_time_utc
from taktik.core.social_media.instagram.ui.selectors.shell.navigation import (
    NAVIGATION_SELECTORS,
)
from taktik.core.social_media.instagram.ui.selectors.surfaces.feed import (
    FEED_SCROLL_SELECTORS,
    FEED_SELECTORS,
)
from taktik.core.social_media.instagram.ui.selectors.surfaces.post.detail import (
    POST_SELECTORS,
)

UTC = timezone.utc

PACKAGE = "com.instagram.android"


NOT_FOLLOWING_LABELS = ("follow", "follow back")
FOLLOWING_LABEL = "following"
#: The post menu rows each action looks for.
MENU_ROWS = {
    "save": ("Save", "Saved", "Remove from saved"),
    "follow": ("Follow", "Following", "Requested"),
    "unfollow": ("Unfollow",),
    "not_interested": ("Not interested",),
}
#: The rows the reopened menu shows once the action took.
MENU_ROWS_AFTER = {
    "save": ("Saved", "Remove from saved"),
    "follow": ("Following", "Unfollow", "Requested"),
    "unfollow": ("Follow", "Follow back"),
}
#: The rows that show the action already done: the menu closes untouched.
MENU_ROWS_DONE = ("Saved", "Remove from saved", "Following", "Requested")


def speech_verb():
    """The regex alternation of the words between a reel's author and caption."""
    verbs = "|".join(map(re.escape, POST_SELECTORS.reel_caption_speech_verbs))
    return f"(?:{verbs})"


def caption_text(text, username):
    # The feed's text layout includes the author's handle before the caption.
    prefix = re.match(rf"^@?{re.escape(username)}\s+", text)
    return text[prefix.end() :] if prefix else text


@dataclass
class PostView:
    username: str
    caption: str
    identity: str
    crop: tuple
    reel: bool
    visible_text: list
    root: object = field(repr=False)
    like_count: int | None = None
    post_time: str | None = None


def read_post(root, width, height, *, captured_at=None):
    from taktik.core.social_media.instagram.actions.atomic.scroll.post_reading import (
        PostReadingMixin,
    )
    from taktik.core.social_media.instagram.ui.extractors import (
        username_from_author_header,
    )

    captured_at = captured_at or datetime.now(UTC)
    reader = PostReadingMixin()
    reader.screen_height = height
    window = reader.framed_post_context(root, recover_text=False)
    if window is not None:
        username = window["author"]
        crop = (
            0,
            max(0, window["header_bounds"][1]),
            width,
            min(height, window["window_bottom"]),
        )
        caption = window["caption_text"]
        identity = window["header_desc"]
        reel = False
    else:
        authors = nodes(
            root, POST_SELECTORS.reel_author_username_selectors, (0, 0, width, height)
        )
        if len(authors) != 1:
            raise PlatformError(
                "Cannot identify one current post author on this screen."
            )
        username = username_from_author_header(text_of(authors[0])) or ""
        crop = (0, 0, width, height)
        captions = nodes(root, POST_SELECTORS.reel_caption_selectors, crop)
        if not captions:
            captions = nodes(root, POST_SELECTORS.reel_caption_fallback_selectors, crop)
        caption = next((text_of(n) for n in captions if text_of(n).strip()), "")
        sheet_captions = nodes(
            root, POST_SELECTORS.reel_sheet_caption_selectors(username), crop
        )
        if sheet_captions:
            caption = re.sub(
                rf"^{re.escape(username)} {speech_verb()} ",
                "",
                text_of(sheet_captions[0]),
            )
        identity = "reel"
        reel = True
    if (
        not re.fullmatch(r"[A-Za-z0-9_.]{1,30}", username)
        or crop[3] - crop[1] < height * 0.2
    ):
        raise PlatformError(
            "The post is not sufficiently framed to attribute its content."
        )
    caption = caption_text(caption, username)
    visible = []
    for node in root.iter():
        rect = bounds(node)
        text = node.get("text", "")
        if (
            rect
            and crop[1] <= rect[1] < rect[3] <= crop[3]
            and text
            and text not in visible
        ):
            visible.append(text[:2000])
    signature = hashlib.sha256(
        (username + "\n" + identity + "\n" + caption).encode()
    ).hexdigest()
    like_count, post_time = read_metadata(root, crop, window, captured_at)
    return PostView(
        username,
        caption,
        signature,
        crop,
        reel,
        visible[:80],
        root,
        like_count,
        post_time,
    )


def is_ad(view):
    """Whether the label under the framed post's author says it is an ad.

    A caption can hold the same words, and the ad above or below has its own label.
    """
    label_id = f":id/{FEED_SCROLL_SELECTORS.secondary_label_id}"
    return any(
        node.get("resource-id", "").endswith(label_id)
        for selector in FEED_SELECTORS.sponsored_indicators
        for node in nodes(view.root, [selector], view.crop)
    )


def read_metadata(root, crop, window, captured_at):
    from taktik.core.social_media.instagram.ui.extractors import (
        count_from_counter_label,
        counter_shows,
        likes_from_media_label,
    )

    like_count = None
    for node in nodes(root, POST_SELECTORS.media_like_label, crop):
        like_count = likes_from_media_label(node.get("content-desc"))
        if like_count is not None:
            break
    labels = (
        text_of(node)
        for selector in [
            *POST_SELECTORS.like_count_selectors,
            *POST_SELECTORS.like_count_line,
        ]
        for node in nodes(root, [selector], crop)
    )
    counter = next(
        (
            label
            for label in labels
            # A facepile naming people is not a total like count.
            if not re.search(r"\b(?:others?|autres?)\b", label, re.IGNORECASE)
            and count_from_counter_label(label) is not None
        ),
        None,
    )
    # The media label can say 0 likes while the counter beside the heart shows 224.
    if counter is not None and (
        like_count is None or not counter_shows(counter, like_count)
    ):
        like_count = count_from_counter_label(counter)

    if window is not None:
        bottom = max(
            [rect[3] for rect, _ in window["captions"]]
            + [(window["buttons_bounds"] or window["header_bounds"])[3]]
        )
        date_nodes = nodes(root, POST_SELECTORS.text_views, crop)
        labels = [text_of(n) for n in date_nodes if required_bounds(n)[1] >= bottom]
    else:
        # Dates are separate elements in the reel caption or its expanded sheet.
        containers = nodes(root, POST_SELECTORS.reel_date_containers, crop)
        labels = []
        for container in containers:
            caption_bottom = max(
                [
                    node_rect[3]
                    for n in container.iter()
                    if (node_rect := bounds(n))
                    and re.search(rf" {speech_verb()} ", text_of(n))
                ]
                or [required_bounds(container)[1]]
            )
            labels.extend(
                text_of(n)
                for n in container.iter()
                if (node_rect := bounds(n))
                and node_rect[1] >= caption_bottom
                and not len(n)
            )
    for label in labels:
        result = post_time_utc(label, captured_at)
        if result:
            return like_count, result
    if window is not None:
        # Some layouts expose the date only at the end of the author's header.
        words = window["header_desc"].split()
        for start in range(1, len(words)):
            result = post_time_utc(" ".join(words[start:]), captured_at)
            if result:
                return like_count, result
    return like_count, None


def read_scrolled_post_time(root, reference, width, height, captured_at):
    headers = nodes(reference.root, POST_SELECTORS.header_selectors, reference.crop)
    if len(headers) != 1:
        return None
    header = text_of(headers[0])
    try:
        current = read_post(root, width, height, captured_at=captured_at)
    except PlatformError:
        current = None
    if current and not current.reel:
        current_headers = nodes(root, POST_SELECTORS.header_selectors, current.crop)
        if (
            len(current_headers) == 1
            and text_of(current_headers[0]) == header
            and current.username == reference.username
            and (not reference.caption or same_content(current, reference))
        ):
            return current.post_time

    # A short scroll can hide the header while leaving the same caption visible.
    captions = nodes(root, POST_SELECTORS.caption_layouts, (0, 0, width, height))
    matches = [
        node
        for node in captions
        if reference.caption
        and caption_text(text_of(node), reference.username) == reference.caption
    ]
    if len(matches) != 1:
        return None
    caption_top, caption_bottom = required_bounds(matches[0])[1::2]
    headers = nodes(root, POST_SELECTORS.header_selectors)
    above = [node for node in headers if required_bounds(node)[1] < caption_top]
    if (
        above
        and text_of(max(above, key=lambda node: required_bounds(node)[1])) != header
    ):
        return None
    bottom = min(
        [height]
        + [
            required_bounds(node)[1]
            for node in headers
            if required_bounds(node)[1] >= caption_top
        ]
        + [
            required_bounds(node)[1]
            for node in nodes(root, NAVIGATION_SELECTORS.bottom_bar)
        ]
        + [required_bounds(node)[3] for node in nodes(root, POST_SELECTORS.feed_list)]
    )
    for node in nodes(
        root, POST_SELECTORS.text_views, (0, caption_bottom, width, bottom)
    ):
        result = post_time_utc(text_of(node), captured_at)
        if result:
            return result
    return None


def same_content(view, observation, expanded=False):
    if view.username.casefold() != observation.username.casefold():
        return False
    if view.identity == observation.identity:
        return True
    if expanded:
        prefix = re.sub(
            r"(?:\s*(?:…|\.\.\.)?\s*(?:more|plus))?\s*$", "", observation.caption
        ).rstrip("…. \t\r\n")
        other = re.sub(
            r"(?:\s*(?:…|\.\.\.)?\s*(?:more|plus))?\s*$", "", view.caption
        ).rstrip("…. \t\r\n")
        return bool(prefix and other) and (
            view.caption.startswith(prefix) or observation.caption.startswith(other)
        )
    return False
