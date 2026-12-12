"""What the screens an inspection visits show besides the post detail: another user's profile and
the full-screen media viewer."""

from dataclasses import dataclass

from taktik.core.shared.ui.geometry import bounds
from taktik.core.social_media.reddit.ui.labels import (
    ACCOUNT_PREFIX,
    VIEWER_BODY,
    VIEWER_MEDIA,
    VIEWER_TITLE,
)

USERNAME = "profile_username_text"
DISPLAY_NAME = "profile_name"
HIGHLIGHTS = {
    "karma": "profile_highlights_karma",
    "contributions": "profile_highlights_contributions",
    "account_age": "profile_highlights_age",
    "active_in": "profile_highlights_active_communities",
}
VIEWER_CONTENT = "content_video_view"


@dataclass(frozen=True)
class UserProfile:
    """Another user's profile: the username without `u/`, the display name, and the highlights
    as their labels show them, such as "726,181 Karma"."""

    username: str
    display_name: str | None
    karma: str | None
    contributions: str | None
    account_age: str | None
    active_in: str | None


@dataclass(frozen=True)
class Viewer:
    """The media viewer: what its content shows and where, and the post its overlays name.

    The overlays hide a few seconds after the viewer opens, and the title, the body and the
    author go with them.
    """

    media: str | None
    content: tuple | None
    title: str | None
    body: str | None
    author: str | None


def read_user_profile(ids):
    username = (ids[USERNAME].get("text") or "").removeprefix(ACCOUNT_PREFIX)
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


def read_viewer(root, ids):
    content = ids.get(VIEWER_CONTENT)
    media = VIEWER_MEDIA.fullmatch(
        content.get("content-desc") or "" if content is not None else ""
    )
    descriptions = [n.get("content-desc") for n in root.iter("node")]
    return Viewer(
        media=media["kind"].lower() if media else None,
        content=bounds(content) if content is not None else None,
        title=prefixed(descriptions, VIEWER_TITLE),
        body=prefixed(descriptions, VIEWER_BODY),
        author=prefixed(descriptions, ACCOUNT_PREFIX),
    )


def prefixed(descriptions, prefix):
    """The first description that starts with `prefix`, without it."""
    return next(
        (d.removeprefix(prefix) for d in descriptions if d and d.startswith(prefix)),
        None,
    )
