"""The link of the selected Reddit post, copied through the Copy link entry of its detail's menu.

Reddit copies a new share link for each copy, so a clipboard that changed after the tap is fresh
evidence of this copy, and a value the clipboard already held never counts.
"""

from dataclasses import dataclass
from urllib.parse import urlsplit

from taktik.core.shared.post_urls import canonicalize
from taktik.core.social_media.reddit.services.browsing.inspection import (
    detail_of,
    open_detail,
    visit,
)
from taktik.core.social_media.reddit.services.browsing.version import RedditError
from taktik.core.social_media.reddit.ui.labels import COPY_LINK, POST_MENU


@dataclass(frozen=True)
class PostLink:
    """A canonical link of the post of `source_key`. A share link has no native post ID, since
    only a network redirect names its post. `returned` tells where browsing landed afterwards."""

    source_key: str
    url: str
    native_post_id: str | None
    returned: str


def copy_link(app):
    return PostLink(**visit(app, open_detail, copied_link))


def copied_link(app, screen, item):
    detail_of(screen, item.post)
    before = clipboard(app.phone)
    app._tap(screen, POST_MENU)
    menu = app._settled(
        lambda s: s.kind == "post_menu" and COPY_LINK in s.controls,
        "the Reddit post menu",
    )
    app._tap(menu, COPY_LINK)
    copied = app._poll(
        lambda: fresh(clipboard(app.phone), before), "a freshly copied Reddit link"
    )
    # Copy link closes the menu itself, and its sheet shows emptied for a moment, which is no
    # screen a visit leaves.
    app._settled(lambda s: s.kind != "sheet", "Reddit closing the post menu")
    try:
        url, native_id = canonicalize("reddit", copied)
    except ValueError as error:
        raise RedditError("Reddit copied no link of a post.") from error
    if community_of(url).casefold() != item.post.community.casefold():
        raise RedditError("Reddit copied the link of another community's post.")
    return {"source_key": item.key, "url": url, "native_post_id": native_id}


def clipboard(phone):
    return (phone.read("clipboard") or "").strip()


def fresh(value, before):
    return value if value and value != before else None


def community_of(url):
    return urlsplit(url).path.split("/")[2]
