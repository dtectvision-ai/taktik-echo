"""Post observations, supported browsing capabilities, and execution outcomes."""

from dataclasses import dataclass, field

from taktik.core.shared.phone_interaction import InteractionError, Status

WORKFLOWS = ["home", "reels", "explore", "search", "profile"]
PLATFORM_WORKFLOWS = {
    "instagram": WORKFLOWS,
    "tiktok": ["for_you", "search", "profile"],
    "x": ["for_you", "following", "search"],
    "facebook": ["home", "search", "reels"],
    "reddit": ["home", "search", "subreddit"],
}

ACTIONS = [
    "skip",
    "watch",
    "inspect",
    "read_more",
    "like",
    "save",
    "follow",
    "unfollow",
    "not_interested",
]


PLATFORM_ACTIONS = {
    "instagram": ACTIONS,
    "tiktok": ACTIONS,
    "x": [*ACTIONS, "inspect_thread", "inspect_profile"],
    "facebook": [*ACTIONS, "inspect_thread", "inspect_profile"],
    # `downvote` exists only on Reddit, whose vote is one tri-state value: `like` votes up.
    "reddit": [*ACTIONS, "downvote", "inspect_thread", "inspect_profile"],
}


@dataclass
class PostObservation:
    username: str
    caption: str
    identity: str
    workflow: str
    frames: list[bytes] = field(default_factory=list)
    visible_text: list[str] = field(default_factory=list)
    elapsed: float = 0
    caption_expanded: bool = False
    like_count: int | None = None
    post_time: str | None = None
    platform: str = "instagram"
    media_type: str = "unknown"
    slide_index: int | None = None
    slide_count: int | None = None
    excluded: bool = False
    source_key: str = ""
    date_label: str = ""
    caption_type: str | None = None
    post_context: dict | None = None
    native_post_id: str | None = None
    post_url: str | None = None
    author_display_name: str | None = None
    author_profile_url: str | None = None
    author_native_id: str | None = None
    title: str | None = None
    community: str | None = None


@dataclass(frozen=True)
class ActionResult:
    """When `advanced` is true, the action itself moved to the next post: observe that one, and do not
    advance again."""

    advanced: bool = False


PlatformError = InteractionError


def outcome_known(error):
    """Whether a failure is a refusal, not an input whose outcome is unknown."""
    return (
        isinstance(error, InteractionError) and error.result.status != Status.UNCERTAIN
    )


class FeedEmpty(RuntimeError):
    """The selected feed has a recognized empty state."""
