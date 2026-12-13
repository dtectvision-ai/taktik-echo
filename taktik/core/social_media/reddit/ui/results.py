"""The items of the Posts results of a Reddit search: compact result cards, read from their one
merged description, and the headers and modules between them."""

from dataclasses import dataclass

from taktik.core.shared.ui.geometry import required_bounds
from taktik.core.social_media.reddit.ui.labels import SEARCH_COUNTS, SEARCH_RESULT
from taktik.core.social_media.reddit.ui.posts import Post, content_key, has_content

RESULT = "search_post_section"


@dataclass(frozen=True)
class ResultCard:
    """One item of the results: `post` for a result card, `unknown` for anything else.

    A card is one described node with no header node of its own, so a card cut by the top of the
    screen and a card that starts exactly there have the same bounds; only a card that starts
    below the top counts as on screen.
    """

    kind: str
    bounds: tuple
    post: Post | None = None

    @property
    def key(self):
        return self.post.key if self.post else None

    @property
    def description_top(self):
        return self.bounds[1]

    @property
    def title_bounds(self):
        """The band where the card draws its title: left of its thumbnail, between its community
        line and its counts. A tap there opens the post detail of most results.

        The band is the card's middle fifth: on device the touch target of the community line
        reaches into the top third of a card with a one-line title, and opens the community."""
        left, top, right, bottom = self.bounds
        fifth = (bottom - top) // 5
        return left, top + 2 * fifth, (left + right) // 2, bottom - 2 * fifth

    @property
    def media_bounds(self):
        """A card opens its media only through its detail or its whole card."""
        return None

    @property
    def vote_bounds(self):
        """A card shows no vote control."""
        return None

    @property
    def receipt(self):
        return None

    def starts_within(self, top, bottom):
        return self.post is not None and top < self.bounds[1] < bottom

    def starts_above(self, top, bottom):
        return self.bounds[1] < top


def read_result(node):
    """The result item a child of the results column holds, or None for a spacer."""
    if not has_content(node):
        return None
    if any(n.get("resource-id") == RESULT for n in node.iter("node")):
        post = read_card(node)
        if post is not None:
            return ResultCard("post", required_bounds(node), post)
    return ResultCard("unknown", required_bounds(node))


def read_card(node):
    described = next((n for n in node.iter("node") if n.get("content-desc")), None)
    match = described is not None and SEARCH_RESULT.fullmatch(
        described.get("content-desc")
    )
    if not match:
        return None
    counts = SEARCH_COUNTS.fullmatch(match["counts"] or "")
    # A card shows no body and no media type; it shows all it can once its counts show.
    return Post(
        key=content_key(match["community"], "", match["title"]),
        community=match["community"],
        author="",
        title=match["title"],
        body="",
        caption_type="unknown",
        split_ambiguous=False,
        media_type="unknown",
        score=number(counts["score"]) if counts else None,
        score_label=counts["score_label"] if counts else None,
        age=match["age"],
        comment_count=number(counts["comments"]) if counts else None,
        repost_count=None,
        translation_available=None,
        flair=None,
        content_known=counts is not None,
    )


def number(label):
    return int(label.replace(",", ""))
