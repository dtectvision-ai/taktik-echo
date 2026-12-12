"""Read-only Reddit observations of Home, a search or a community, guarded by content comparison."""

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
from taktik.core.social_media.reddit.services.browsing.feeds import SEARCH_TAB
from taktik.core.social_media.reddit.services.browsing.navigation import Reddit
from taktik.core.social_media.reddit.services.browsing.version import RedditError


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
        self._occurrence += 1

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
        self._occurrence += 1

    def advance(self):
        if not self.browser.advance():
            raise self._empty()
        self._occurrence += 1

    def observe(self, frame_count=1, interval=1.0, previous=None):
        """The selected post; media frames come with the inspection milestone."""
        post = self.browser.observe()
        if post is None:
            raise self._empty()
        captured_at = datetime.now(UTC)
        self._require_same_post_while_gathering(previous, post.key)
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
            post_context=self._context(post),
            title=post.title,
            community=post.community,
        )

    def _empty(self):
        return FeedEmpty(
            f"The Reddit search for {self.browser.feed.target!r} found no posts."
        )

    def _context(self, post):
        shown = {
            "score_label": post.score_label,
            "comment_count": post.comment_count,
            "repost_count": post.repost_count,
            "translation_available": post.translation_available,
            "flair": post.flair,
        }
        context = {key: value for key, value in shown.items() if value is not None}
        context["available_actions"] = list(PLATFORM_ACTIONS[self.name])
        context.update(self.browser.feed.context())
        if passed := self.browser.passed_before(post.key):
            context["navigation_gaps"] = [
                {"basis": "skipped", "item": kind} for kind in passed
            ]
        if post.split_ambiguous:
            context["title_split"] = "ambiguous"
        return context

    def act(self, action, observation):
        """Skip and watch on the observed post; neither sends input."""
        self._require_action(action)
        self._current(observation)
        return ActionResult()
