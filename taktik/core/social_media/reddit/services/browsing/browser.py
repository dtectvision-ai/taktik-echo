"""Reddit observations of Home, a search or a community, guarded by content comparison, with
inspections that visit the post's detail, its author or its media and come back, and engagement:
the post's vote, its save, its community's membership, and Show fewer posts like this."""

from contextlib import contextmanager
from datetime import datetime
from uuid import uuid4

from taktik.core.shared.browsing import (
    PLATFORM_ACTIONS,
    ActionResult,
    FeedEmpty,
    PostObservation,
)
from taktik.core.shared.platform_browser import PlatformBrowser
from taktik.core.shared.ui.post_time import UTC, post_time_utc
from taktik.core.social_media.reddit.services.browsing.engagement import (
    DIRECTIONS,
    refused_actions,
)
from taktik.core.social_media.reddit.services.browsing.feeds import SEARCH_TAB
from taktik.core.social_media.reddit.services.browsing.navigation import Reddit
from taktik.core.social_media.reddit.services.browsing.version import (
    RedditError,
    Refusal,
)

INSPECTION_SCROLLS = 4
THREAD_POSTS = 10
# A video's frames are captured while the viewer shows it, so their number stays small.
MAX_FRAMES = 10


class RedditBrowser(PlatformBrowser):
    name = "reddit"
    display_name = "Reddit"
    unavailable_workflows = "Reddit supports Home, Search and Subreddit."
    error_type = RedditError

    def __init__(self, phone, enabled_workflows):
        self.enabled = self.checked_workflows(enabled_workflows)
        super().__init__(phone)
        self.browser = Reddit(phone)
        self._occurrence = 0
        self._session_id = uuid4().hex
        # What inspections read of the post of `source_key`, for its later observations.
        self._retained = {}

    @property
    def browsing_valid(self):
        return self.browser.browsing_valid

    def start(self, account, workflow, target="", *, search_tab=SEARCH_TAB):
        """Start as the account's username, with or without its `u/` prefix.

        `target` is the query of a search, whose Posts tab is the only one supported, or the name
        of a community without its `r/` prefix.
        """
        if workflow not in self.enabled:
            raise ValueError("Reddit workflow is not enabled.")
        if search_tab != SEARCH_TAB:
            raise ValueError("Reddit search supports the Posts tab only.")
        self.browser.start(account, workflow, target)
        self._new_occurrence()

    def transition(self, workflow, target="", *, search_tab=SEARCH_TAB):
        """Open another feed as the verified account, which is verified again on the way."""
        if not self.browsing_valid:
            raise RedditError("Recover Reddit before transitioning.")
        feed = self.browser.feed
        if (workflow, target, search_tab) != (feed.workflow, feed.target, SEARCH_TAB):
            self.start(
                self.browser.verified_account, workflow, target, search_tab=search_tab
            )

    def recover(self):
        self.browser.recover()
        self._new_occurrence()

    def advance(self):
        if not self.browser.advance():
            raise self._empty()
        self._new_occurrence()

    def _new_occurrence(self):
        self._occurrence += 1
        self._retained = {}

    def observe(self, frame_count=1, interval=1.0, previous=None):
        """The selected post, with what inspections of it retained: their reports, the frames of
        `inspect` and the link of `copy_link`. Frames come only from `inspect`, which opens the
        media, so `frame_count` and `interval` gather nothing here."""
        selection = self.browser.observe()
        if selection is None:
            raise self._empty()
        post = selection.post
        captured_at = datetime.now(UTC)
        self._require_same_post_while_gathering(previous, post.key)
        retained = (
            self._retained if self._retained.get("source_key") == post.key else {}
        )
        link = retained.get("link")
        return PostObservation(
            username=post.author,
            caption=post.body,
            identity=f"reddit:{self._session_id}:{self._occurrence}:{post.key}",
            workflow=self.browser.feed.workflow,
            like_count=post.score,
            post_time=post_time_utc(post.age, captured_at),
            platform=self.name,
            media_type=post.media_type,
            source_key=post.key,
            date_label=post.age,
            caption_type=post.caption_type,
            post_context={
                **self._context(selection),
                **retained.get("reports", {}),
            },
            title=post.title,
            community=post.community,
            frames=list(retained.get("frames", [])),
            post_url=link.url if link else None,
            native_post_id=link.native_post_id if link else None,
        )

    def _empty(self):
        return FeedEmpty(
            f"The Reddit search for {self.browser.feed.target!r} found no posts."
        )

    def _context(self, selection):
        post = selection.post
        shown = {
            "score_label": post.score_label,
            "comment_count": post.comment_count,
            "repost_count": post.repost_count,
            "translation_available": post.translation_available,
            "flair": post.flair,
        }
        context = {key: value for key, value in shown.items() if value is not None}
        refused = refused_actions(self.browser.feed.workflow, post.community)
        context["available_actions"] = [
            action for action in PLATFORM_ACTIONS[self.name] if action not in refused
        ]
        context.update(self.browser.feed.context())
        engaged = {"vote": selection.vote, "joined": selection.joined}
        context.update(
            {key: value for key, value in engaged.items() if value is not None}
        )
        if passed := self.browser.passed_before(post.key):
            context["navigation_gaps"] = [
                {"basis": "skipped", "item": kind} for kind in passed
            ]
        if post.split_ambiguous:
            context["title_split"] = "ambiguous"
        return context

    def act(self, action, observation):
        """Skip and watch send no input; the inspections visit and come back, and the engagements
        change the post's state; each tells whether browsing came back to another post."""
        self._require_action(action)
        self._require_offered(action, observation)
        operation = self._operations().get(action)
        if operation is None:
            self._current(observation)
            return ActionResult()
        result = operation(observation)
        if isinstance(result, ActionResult):
            return result
        return ActionResult(advanced=result["returned"] == "other_post")

    def _require_offered(self, action, observation):
        """Refuse, before any read, an action the observed post refuses for certain."""
        if action in refused_actions(observation.workflow, observation.community):
            raise RedditError.unsupported(
                f"Reddit does not offer {action} on this {observation.workflow} post."
            )

    def _operations(self):
        return {
            "read_more": self.read_more,
            "inspect": self.inspect,
            "inspect_thread": self.inspect_thread,
            "inspect_profile": self.visit_profile,
            "like": lambda observation: self.set_vote(observation, "up"),
            "downvote": lambda observation: self.set_vote(observation, "down"),
            "save": self.set_saved,
            "follow": self.follow,
            "unfollow": self.unfollow,
            "not_interested": self.not_interested,
        }

    def set_vote(self, observation, direction):
        """Vote the post `up` or `down`, or clear its vote with None."""
        if not isinstance(direction, str | None) or direction not in DIRECTIONS:
            raise ValueError("A Reddit vote is 'up', 'down' or None.")
        self._current(observation)
        self.browser.set_vote(direction)
        return ActionResult()

    def saved_state(self, observation):
        """Whether the post is saved, as its menu shows."""
        self._current(observation)
        with self._landing(observation):
            state, returned = self.browser.saved_state()
        self._retain(observation, returned)
        return state

    def set_saved(self, observation, selected=True):
        """Save the post, or unsave it with `selected` false."""
        if not isinstance(selected, bool):
            raise TypeError("A Reddit save state is True or False.")
        self._current(observation)
        with self._landing(observation):
            returned = self.browser.set_saved(selected)
        return self._landed(observation, returned)

    def follow(self, observation):
        """Join the community that owns the post."""
        return self._set_joined(observation, "follow", True)

    def unfollow(self, observation):
        """Leave the community that owns the post."""
        return self._set_joined(observation, "unfollow", False)

    def _set_joined(self, observation, action, selected):
        self._require_offered(action, observation)
        self._current(observation)
        with self._landing(observation):
            returned = self.browser.set_joined(selected)
        return self._landed(observation, returned)

    def not_interested(self, observation):
        """Hide a Home post with Show fewer posts like this; the next post is selected."""
        self._require_offered("not_interested", observation)
        self._current(observation)
        self.browser.not_interested()
        self._new_occurrence()
        return ActionResult(advanced=True)

    def undo_feedback(self, observation):
        """Bring back the post `not_interested` hid, which is selected again."""
        self._current(observation)
        self.browser.undo_feedback()
        self._new_occurrence()
        return ActionResult(advanced=True)

    def _landed(self, observation, returned):
        self._retain(observation, returned)
        return ActionResult(advanced=returned == "other_post")

    def read_more(self, observation, *, max_scrolls=INSPECTION_SCROLLS):
        """The post's full body, read in its post detail."""
        self._current(observation)
        with self._landing(observation):
            report = self.browser.read_more(
                max_scrolls=bounded(max_scrolls, "max_scrolls")
            )
        self._retain(observation, report["returned"], text_inspection=report)
        return report

    def inspect_thread(
        self, observation, *, max_posts=THREAD_POSTS, max_scrolls=INSPECTION_SCROLLS
    ):
        """Up to `max_posts` comments of the post, read in its post detail."""
        self._current(observation)
        with self._landing(observation):
            report = self.browser.inspect_thread(
                max_posts=bounded(max_posts, "max_posts", least=1),
                max_scrolls=bounded(max_scrolls, "max_scrolls"),
            )
        self._retain(observation, report["returned"], thread_inspection=report)
        return report

    def visit_profile(self, observation):
        """The profile of the post's author, opened from its post detail."""
        self._current(observation)
        with self._landing(observation):
            report = self.browser.visit_profile()
        self._retain(observation, report["returned"], profile_inspection=report)
        return report

    def inspect(self, observation, *, frame_count=1, interval=1.0):
        """Frames of the post's media in the media viewer: `frame_count` of a video, one of an
        image, `interval` seconds apart."""
        self._current(observation)
        if bounded(frame_count, "frame_count", least=1) > MAX_FRAMES:
            raise ValueError(f"Reddit captures at most {MAX_FRAMES} frames.")
        if not isinstance(interval, int | float) or interval < 0:
            raise ValueError("Reddit frames need a non-negative interval.")
        with self._landing(observation):
            report = self.browser.inspect_media(
                frame_count=frame_count, interval=interval
            )
        frames = report["frames"]
        self._retain(
            observation,
            report["returned"],
            media_inspection={**report, "frames": len(frames)},
            frames=frames,
        )
        return report

    def copy_link(self, observation):
        """The post's link, copied from the menu of its post detail."""
        self._current(observation)
        with self._landing(observation):
            link = self.browser.copy_link()
        self._retain(observation, link.returned, link=link)
        return link

    @contextmanager
    def _landing(self, observation):
        """A visit refused once it opened came back too, and lands like any visit."""
        try:
            yield
        except Refusal as refusal:
            self._retain(observation, refusal.returned)
            raise

    def _retain(self, observation, returned, frames=None, link=None, **reports):
        """Keep what an inspection read for the later observations of its post, when browsing
        came back to it; another post selected is a new occurrence."""
        if returned == "other_post":
            self._new_occurrence()
            return
        if returned != "same_post":
            self._retained = {}
            return
        if self._retained.get("source_key") != observation.source_key:
            self._retained = {"source_key": observation.source_key, "reports": {}}
        self._retained["reports"].update(reports)
        if frames is not None:
            self._retained["frames"] = frames
        if link is not None:
            self._retained["link"] = link


def bounded(value, name, least=0):
    if type(value) is not int or value < least:
        raise ValueError(f"Reddit {name} must be an integer of at least {least}.")
    return value
