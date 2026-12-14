"""What the screens an inspection visits show besides the post detail: another user's profile and
the full-screen media viewer."""

from dataclasses import dataclass

from taktik.core.shared.ui.geometry import bounds, free_regions, intersection
from taktik.core.social_media.reddit.ui.labels import (
    ACCOUNT_PREFIX,
    VIEWER_BODY,
    VIEWER_MEDIA,
    VIEWER_TITLE,
)

USERNAME = "profile_username_text"
PROFILE_LOADED = "profile_details_loaded_content"
DISPLAY_NAME = "profile_name"
HIGHLIGHTS = {
    "karma": "profile_highlights_karma",
    "contributions": "profile_highlights_contributions",
    "account_age": "profile_highlights_age",
    "active_in": "profile_highlights_active_communities",
}
VIEWER_CONTENT = "content_video_view"
# Drawn over the content without being a control or a label: the gallery dots and the bar of the
# video player's controls.
UNLABELLED_OVERLAYS = {"gallery_indicator", "bottom_controls"}


@dataclass(frozen=True)
class UserProfile:
    """Another user's profile: the username without `u/`, None on a profile that shows no
    username line, the display name, and the highlights as their labels show them, such as
    "726,181 Karma"."""

    username: str | None
    display_name: str | None
    karma: str | None
    contributions: str | None
    account_age: str | None
    active_in: str | None


@dataclass(frozen=True)
class Viewer:
    """The media viewer: what its content shows and where, and the post its overlays name.

    `content` is the part of the content that no system bar covers, and `capture` the largest
    part of it that no overlay covers either, which frames show. The overlays hide a few seconds
    after the viewer opens, and the title, the body and the author go with them.
    """

    media: str | None
    content: tuple | None
    capture: tuple | None
    title: str | None
    body: str | None
    author: str | None


def read_user_profile(ids):
    shown = ids.get(USERNAME)
    username = (
        (shown.get("text") or "").removeprefix(ACCOUNT_PREFIX)
        if shown is not None
        else None
    )
    highlights = {
        name: ids[node].get("content-desc") or None if node in ids else None
        for name, node in HIGHLIGHTS.items()
    }
    display = ids.get(DISPLAY_NAME)
    return UserProfile(
        username=username,
        display_name=(display.get("text") or None) if display is not None else None,
        **highlights,
    )


def read_viewer(root, ids, system_bars):
    """The viewer, its content cleared of the `system_bars` drawn over it."""
    content = ids.get(VIEWER_CONTENT)
    media = VIEWER_MEDIA.fullmatch(
        content.get("content-desc") or "" if content is not None else ""
    )
    area = largest_free(bounds(content), system_bars) if content is not None else None
    descriptions = [n.get("content-desc") for n in root.iter("node")]
    return Viewer(
        media=media["kind"].lower() if media else None,
        content=area,
        capture=largest_free(area, overlays(root, area)) if area else None,
        title=prefixed(descriptions, VIEWER_TITLE),
        body=prefixed(descriptions, VIEWER_BODY),
        author=prefixed(descriptions, ACCOUNT_PREFIX),
    )


def overlays(root, area):
    """Where the viewer draws over `area`: every control and label, and the bars that are
    neither. A node spanning the whole area is the surface that takes taps, not an overlay."""
    return [
        rect
        for node in root.iter("node")
        if (
            node.get("clickable") == "true"
            or node.get("content-desc")
            or node.get("text")
            or node.get("resource-id") in UNLABELLED_OVERLAYS
        )
        and (rect := bounds(node)) is not None
        and intersection(rect, area) != area
    ]


def largest_free(area, covers):
    regions = free_regions(area, covers, 1)
    return max(regions, key=lambda r: (r[2] - r[0]) * (r[3] - r[1]), default=None)


def prefixed(descriptions, prefix):
    """The first description that starts with `prefix`, without it."""
    return next(
        (d.removeprefix(prefix) for d in descriptions if d and d.startswith(prefix)),
        None,
    )
