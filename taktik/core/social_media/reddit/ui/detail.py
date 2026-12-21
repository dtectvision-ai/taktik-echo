"""What a Reddit post detail shows: the post's header, title and body as far as they are drawn,
and the rows of its comment thread."""

from dataclasses import dataclass, replace

from taktik.core.shared.ui.geometry import bounds, required_bounds
from taktik.core.social_media.reddit.ui.labels import (
    COMMENT_AGE,
    COMMENT_HEADER,
    DETAIL_COUNTS,
    DETAIL_HEADER,
    MORE_REPLIES,
)

HEADER = "post_header_info"
METADATA = "post_metadata"
TITLE = "post_title"
THUMBNAIL_SECTION = "post_unit_title_thumbnail_section"
THUMBNAIL_TITLE = "post_unit_title_thumbnail_title"
FLAIR = "flair_text_item"
BODY = "formatted_fbp_body"
AD = "conversation_screen_ad"
COMMENT = "comment_layout"
COMMENT_HEADER_NODE = "comment_header"
COMMENT_BODY = "comment_body_tag"
COMMENT_IMAGE = "image_content_tag"
COMMENT_FOOTER = "fbp_comment_footer"
MORE_ROW = "more_comment_row"
MORE_BUTTON = "more_comments_button"
TEXT = "android.widget.TextView"
BULLET = "•"


@dataclass(frozen=True)
class Comment:
    """One comment of the thread. A comment is `complete` when the screen draws its header and its
    footer, so its whole body lies between them, or when it is collapsed and shows no more."""

    depth: int
    author: str
    age: str | None
    score: int | None
    score_label: str | None
    body: str
    collapsed: bool
    complete: bool
    left: int
    top: int

    @property
    def key(self):
        return ("comment", self.depth, self.author, self.age)


@dataclass(frozen=True)
class MoreReplies:
    """A row that loads more replies of a thread when tapped. Its depth is the depth of the
    comments its indentation lines up with, None when the screen shows no comment to tell."""

    count: int
    label: str
    left: int
    top: int
    depth: int | None = None

    @property
    def key(self):
        return ("more", self.label, self.left)

    @property
    def complete(self):
        """A row of one line is read whole wherever a screen cuts it."""
        return True


@dataclass(frozen=True)
class Detail:
    """The part of a post detail one screen draws.

    The header and the title show only near the top. `paragraphs` are the body's paragraphs the
    screen draws, each in full even where the screen cuts it, and `body_ended` tells that what
    follows the body, its counts row or the thread, is drawn too. `author_target` is the author
    line that opens the author's profile, and `community_target` the community's icon left of it,
    which opens the community's own feed.
    """

    title: str | None = None
    author: str | None = None
    community: str | None = None
    age: str | None = None
    flair: str | None = None
    paragraphs: tuple[str, ...] = ()
    body_ended: bool = False
    rows: tuple[Comment | MoreReplies, ...] = ()
    author_target: tuple | None = None
    community_target: tuple | None = None


def read_detail(column):
    """The detail the feed column of a post detail draws."""
    header = description(first(column, HEADER))
    found = DETAIL_HEADER.fullmatch(header) if header else None
    rows = thread_rows(column)
    return Detail(
        title=detail_title(column),
        author=found["author"] if found else None,
        community=found["community"] if found else None,
        age=found["age"] if found else None,
        flair=text_of(first(column, FLAIR)),
        paragraphs=paragraphs(first(column, BODY)),
        body_ended=bool(rows) or counts_shown(column) or first(column, AD) is not None,
        rows=rows,
        author_target=author_line(column) if found else None,
        community_target=community_icon(column) if found else None,
    )


def detail_title(column):
    """Reddit can draw the title alongside a thumbnail instead of above the body."""
    titles = list(column.iterfind(f".//node[@resource-id='{TITLE}']"))
    titles.extend(
        column.iterfind(
            ".//node[@resource-id='post_content']"
            f"/node[@resource-id='{THUMBNAIL_SECTION}']"
            f"/node[@resource-id='{THUMBNAIL_TITLE}']"
        )
    )
    if len(titles) != 1:
        return None
    title = titles[0]
    if title.get("resource-id") == THUMBNAIL_TITLE:
        return text_of(title) or title.get("content-desc") or None
    return text_of(title)


def first(scope, resource_id):
    return next(
        (n for n in scope.iter("node") if n.get("resource-id") == resource_id), None
    )


def text_of(node):
    return (node.get("text") or None) if node is not None else None


def description(node):
    """The first content description within `node`."""
    if node is None:
        return None
    return next(
        (n.get("content-desc") for n in node.iter("node") if n.get("content-desc")),
        None,
    )


def author_line(column):
    """The first line of the header's metadata, which names the author."""
    metadata = first(column, METADATA)
    line = next(metadata.iterchildren("node"), None) if metadata is not None else None
    return bounds(line) if line is not None else None


def community_icon(column):
    """The node of the header between its description and its metadata: the community's icon."""
    header = first(column, HEADER)
    children = list(header.iterchildren("node"))
    metadata = first(header, METADATA)
    if metadata not in children:
        return None
    before = children[: children.index(metadata)]
    icons = [node for node in before if not node.get("content-desc")]
    return bounds(icons[-1]) if icons else None


def paragraphs(body):
    """The body's paragraphs in order. A list draws each bullet as a node of its own, which a
    screen may cut away while it still draws the item, so bullets are left out."""
    if body is None:
        return ()
    texts = (n.get("text") for n in body.iter("node") if n.get("class") == TEXT)
    return tuple(text for text in texts if text and text != BULLET)


def counts_shown(column):
    return any(
        DETAIL_COUNTS.fullmatch(n.get("content-desc") or "")
        for n in column.iter("node")
    )


def thread_rows(column):
    """The comments and the rows of more replies the column draws, in thread order."""
    return placed_replies(
        [row for node in column.iterchildren("node") if (row := read_row(node))]
    )


def placed_replies(rows):
    """`rows`, each row of more replies at the depth its indentation lines up with among the
    comments of `rows`."""
    comments = [row for row in rows if isinstance(row, Comment)]
    return tuple(
        replace(row, depth=indent_depth(row.left, comments))
        if isinstance(row, MoreReplies)
        else row
        for row in rows
    )


def read_row(node):
    if node.get("resource-id") == COMMENT:
        return read_comment(node)
    button = first(node, MORE_BUTTON)
    return read_more_replies(button) if button is not None else None


def read_comment(row):
    """The comment of a row whose header the screen draws; a row cut above its header gives
    None, as it was read on the screen that drew its header."""
    header = first(row, COMMENT_HEADER_NODE)
    found = COMMENT_HEADER.fullmatch(description(header) or "")
    if not found:
        return None
    tail = COMMENT_AGE.search(found["rest"])
    body = first(row, COMMENT_BODY)
    footer = first(row, COMMENT_FOOTER)
    score_label = tail["score_label"] if tail else None
    collapsed = body is None and footer is None and score_label is None
    return Comment(
        depth=int(found["depth"]),
        author=found["author"],
        age=tail["age"] if tail else None,
        score=int(tail["score"].replace(",", "")) if tail and score_label else None,
        score_label=score_label,
        body=comment_text(body),
        collapsed=collapsed,
        complete=collapsed or footer is not None,
        left=required_bounds(header)[0],
        top=required_bounds(header)[1],
    )


def comment_text(body):
    if body is None:
        return ""
    texts = [
        n.get("text")
        for n in body.iter("node")
        if n.get("class") == TEXT and n.get("text")
    ]
    images = [
        n.get("content-desc")
        for n in body.iter("node")
        if n.get("resource-id") == COMMENT_IMAGE and n.get("content-desc")
    ]
    return "\n".join(texts + [f"[{image}]" for image in images])


def read_more_replies(button):
    found = MORE_REPLIES.fullmatch(button.get("text") or "")
    if not found:
        return None
    left, top = required_bounds(button)[:2]
    return MoreReplies(int(found["count"]), found[0], left, top)


def indent_depth(left, comments):
    """The depth whose indentation `left` lines up with, from the headers of `comments`: every
    level indents its header by the same step."""
    levels = {comment.depth: comment.left for comment in comments}
    if len(levels) < 2:
        return next((depth for depth, x in levels.items() if abs(x - left) <= 1), None)
    (low, low_left), (high, high_left) = min(levels.items()), max(levels.items())
    step = (high_left - low_left) / (high - low)
    return round(low + (left - low_left) / step) if step > 0 else None
