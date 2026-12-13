"""The items of a Reddit feed, on Home or in a community: posts, read from their one merged
description, and the items that browsing passes by default."""

import hashlib
import re
from dataclasses import dataclass
from typing import NamedTuple

from taktik.core.shared.ui.geometry import bounds, required_bounds
from taktik.core.social_media.reddit.ui.labels import (
    DESCRIBED_MEDIA,
    FLAIR,
    HIDDEN_COMMUNITY,
    POST_DESCRIPTION,
)

POST = "post_unit"
PROMOTED = "promoted_post_unit"
APP_POST = "post_dev_platform_custom_post"
# A community feed shows the module's header as an item of its own; Home holds it in the module.
COMMUNITIES = {"communities_grid", "communities_grid_header"}
HIGHLIGHTS = "community_highlight_section"
# What a hidden post leaves in its place: a receipt with an Undo control.
HIDDEN = "hidden_post_header"
UNDO = "hidden_post_undo_button"
FLAIR_BOX = "flair_box"
BODY = "post_preview_text"
FOOTER = "post_footer"
MEDIA_NODES = {"post_image_gallery": "album", "post_self_image": "image"}
# The nodes below a title that are not its media.
UNDER_TITLE = {FLAIR_BOX, BODY, FOOTER}

# The description holds at most this many UTF-16 units of the body, so a body of exactly this
# length was cut by the feed.
BODY_PREVIEW_UNITS = 300
SEPARATOR = ", "


@dataclass(frozen=True)
class Post:
    """One post as its feed shows it. `author` is empty where the feed does not name it, and a
    count, a mark or a flair the feed does not show is None.

    `content_known` tells whether the screen shows all the post's feed can show, so that scrolling
    it further into view reveals nothing more.
    """

    key: str
    community: str
    author: str
    title: str
    body: str
    caption_type: str
    split_ambiguous: bool
    media_type: str
    score: int | None
    score_label: str | None
    age: str
    comment_count: int | None
    repost_count: int | None
    translation_available: bool | None
    flair: str | None
    content_known: bool


class Split(NamedTuple):
    title: str
    body: str
    caption_type: str
    ambiguous: bool
    flair: str | None = None


@dataclass(frozen=True)
class Receipt:
    """What a post hidden as not interesting leaves in its place: its community, and the bounds of
    the Undo control that brings it back, None until drawn."""

    community: str | None
    undo: tuple | None


@dataclass(frozen=True)
class FeedItem:
    """One item of the feed: `post`, `promoted`, `app_post`, `communities`, `highlights`, `hidden`
    (the receipt of a hidden post) or `unknown`.

    A post also holds `description_top`, the top of its merged description, and `header_top`, the
    top of the node drawn after it. `title_bounds` is its title, which opens the post detail,
    `media_bounds` its image, gallery or video, which opens the media viewer, and `vote_bounds` its
    vote control, each None until drawn. A hidden post holds its `receipt`.
    """

    kind: str
    bounds: tuple
    post: Post | None = None
    description_top: int | None = None
    header_top: int | None = None
    title_bounds: tuple | None = None
    media_bounds: tuple | None = None
    vote_bounds: tuple | None = None
    receipt: Receipt | None = None

    @property
    def key(self):
        return self.post.key if self.post else None

    def starts_within(self, top, bottom):
        """Whether the post's header is drawn between `top` and `bottom`.

        A post cut by the top edge keeps its description, but its next node then starts at the
        description's own top.
        """
        if self.header_top is None or self.description_top is None:
            return False
        return top <= self.description_top < self.header_top < bottom

    def starts_above(self, top, bottom):
        """Whether the post starts above `top` with its header hidden: the feed is past its start."""
        return self.bounds[1] < top and not self.starts_within(top, bottom)


def read_item(node, community=None):
    """The feed item a child of the feed column holds, or None for a spacer without content.

    `community` names the community whose own feed holds the node; its posts' `From` then names
    their author instead of their community.
    """
    ids = resource_ids(node)
    kind = passed_kind(ids)
    if kind == "hidden":
        return FeedItem(kind, required_bounds(node), receipt=read_receipt(node))
    if kind is None:
        unit = next(n for n in node.iter("node") if n.get("resource-id") == POST)
        post = read_post(unit, required_bounds(node), community)
        if post is not None:
            return post
        kind = "unknown"
    if kind == "unknown" and not has_content(node):
        return None
    return FeedItem(kind, required_bounds(node))


def passed_kind(ids):
    """The kind of an item that browsing passes, or None for a post to read."""
    if PROMOTED in ids:
        return "promoted"
    if ids & COMMUNITIES:
        return "communities"
    if APP_POST in ids:
        return "app_post"
    if HIGHLIGHTS in ids:
        return "highlights"
    if HIDDEN in ids:
        return "hidden"
    return None if POST in ids else "unknown"


def read_receipt(node):
    """The receipt of a hidden post: the community it names and its clickable Undo control."""
    named = (
        HIDDEN_COMMUNITY.fullmatch(n.get("content-desc", "")) for n in node.iter("node")
    )
    community = next((match["community"] for match in named if match), None)
    undo = next((n for n in node.iter("node") if n.get("resource-id") == UNDO), None)
    clickable = (
        [n for n in undo.iter("node") if n.get("clickable") == "true"]
        if undo is not None
        else []
    )
    return Receipt(community, bounds(clickable[0]) if clickable else None)


def has_content(node):
    return any(
        n.get("text") or n.get("content-desc") or n.get("resource-id")
        for n in node.iter("node")
    )


def resource_ids(node):
    return {n.get("resource-id") for n in node.iter("node")}


def read_post(unit, rect, community):
    children = list(unit.iterchildren("node"))
    described = next((c for c in children if c.get("content-desc")), None)
    if described is None:
        return None
    match = POST_DESCRIPTION.fullmatch(described.get("content-desc"))
    if match is None:
        return None
    following = children[children.index(described) + 1 :]
    header_top = required_bounds(following[0])[1] if following else None
    ids = resource_ids(unit)
    if community is None:
        community, author = match["origin"], ""
    else:
        author = match["origin"]
    post = post_of(match, ids, body_evidence(following, ids), community, author)
    return FeedItem(
        "post",
        rect,
        post,
        required_bounds(described)[1],
        header_top,
        title_bounds=bounds(following[1]) if len(following) > 1 else None,
        media_bounds=media_bounds(unit, following, post.media_type),
        vote_bounds=vote_bounds(children),
    )


def vote_bounds(children):
    """The vote control: the first node of the post's footer, which draws nothing else first."""
    footer = next((c for c in children if c.get("resource-id") == FOOTER), None)
    control = next(footer.iterchildren("node"), None) if footer is not None else None
    return bounds(control) if control is not None else None


def media_bounds(unit, following, media):
    """The bounds of the post's media: its image or gallery node, or for a video the unnamed node
    drawn after the header, the title and the flair."""
    named = [n for n in unit.iter("node") if n.get("resource-id") in MEDIA_NODES]
    if named:
        return bounds(named[0])
    if media != "video":
        return None
    drawn = [n for n in following[2:] if n.get("resource-id") not in UNDER_TITLE]
    return bounds(drawn[0]) if drawn else None


def body_evidence(following, ids):
    """`shown` when the body preview is drawn, `absent` when the node drawn below the header and
    the title is something else, `unseen` when nothing below the title is drawn yet."""
    if BODY in ids:
        return "shown"
    # The nodes after the description are the header, the title, the flair a post may have, then
    # the body or what follows.
    drawn = [node for node in following if node.get("resource-id") != FLAIR_BOX]
    return "absent" if len(drawn) > 2 else "unseen"


def post_of(match, ids, evidence, community, author):
    text = match["text"]
    split = split_title(text, evidence)
    media = media_type(match["media"], ids)
    return Post(
        key=content_key(community, author, text),
        community=community,
        author=author,
        title=split.title,
        body=split.body,
        caption_type=split.caption_type,
        split_ambiguous=split.ambiguous,
        media_type=media,
        score=int(match["score"]),
        score_label=match["score_label"],
        age=match["age"],
        comment_count=int(match["comments"]),
        repost_count=int(match["reposts"] or 0),
        translation_available=bool(match["translated"]),
        flair=split.flair,
        content_known="unknown" not in (split.caption_type, media),
    )


def content_key(community, author, text):
    """The same post keeps its key while its counts and its age change."""
    digest = hashlib.sha256(f"{community}\n{author}\n{text}".encode()).hexdigest()
    return digest[:32]


def media_type(described, ids):
    if described:
        return DESCRIBED_MEDIA[described]
    for node, kind in MEDIA_NODES.items():
        if node in ids:
            return kind
    # Media sits above the footer, so without the footer the media may still be off screen.
    return "text" if FOOTER in ids else "unknown"


def split_title(text, evidence):
    """The title and the body of `text`, for the body `evidence` that `body_evidence` gives.

    A flair splits the title from what follows for certain. Otherwise an unseen body leaves the whole
    text as the title: the body, if any, is in it.
    """
    if FLAIR in text:
        return flaired_split(text)
    if evidence != "shown":
        return Split(text, "", "full" if evidence == "absent" else "unknown", False)
    cut = cut_body(text)
    if cut is not None:
        title, body = cut
        return Split(title, body, "truncated", False)
    separators = [m.start() for m in re.finditer(SEPARATOR, text)]
    before_capital = [i for i in separators if text[i + len(SEPARATOR) :][:1].isupper()]
    for candidates in (before_capital, separators):
        if len(candidates) == 1:
            title, body = split_at(text, candidates[0])
            return Split(title, body, "full", False)
    if not separators:
        return Split(text, "", "full", True)
    title, body = split_at(text, separators[0])
    return Split(title, body, "full", True)


def flaired_split(text):
    """The flair may hold ", " itself, so the flair and the body after it are split for certain
    only by a body cut at the preview length or by a single separator."""
    title, rest = text.split(FLAIR, 1)
    cut = cut_body(rest)
    if cut is not None:
        flair, body = cut
        return Split(title, body, "truncated", False, flair)
    flair, _, body = rest.partition(SEPARATOR)
    return Split(title, body, "full", SEPARATOR in body, flair)


def cut_body(text):
    """(title, body) when the text ends with a body of exactly the preview length."""
    units = text.encode("utf-16-le")
    width = 2 * BODY_PREVIEW_UNITS
    if len(units) <= width:
        return None
    try:
        head, body = (
            units[:-width].decode("utf-16-le"),
            units[-width:].decode("utf-16-le"),
        )
    except UnicodeDecodeError:
        return None
    if not head.endswith(SEPARATOR):
        return None
    return head.removesuffix(SEPARATOR), body


def split_at(text, index):
    return text[:index], text[index + len(SEPARATOR) :]
