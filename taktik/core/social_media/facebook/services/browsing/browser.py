"""Shared observations guarded by content comparison, with explicit inspection."""

from dataclasses import replace
from uuid import uuid4

from taktik.core.shared.browsing import ActionResult, FeedEmpty, PostObservation
from taktik.core.shared.platform_browser import PlatformBrowser
from taktik.core.social_media.facebook.services.browsing.version import FacebookError
from taktik.core.social_media.facebook.ui.account import FacebookAccount
from taktik.core.social_media.facebook.ui.screen import read_screen

from .engagement import available_actions
from .navigation import Facebook


class AnotherPost(FacebookError):
    """A refusal about a post the screen does not select, made before any input."""


class FacebookBrowser(PlatformBrowser):
    name = "facebook"
    screen_reader = staticmethod(read_screen)
    display_name = "Facebook"
    unavailable_workflows = "Facebook supports Home, search and Reels."
    error_type = FacebookError
    post_changed_error_type = AnotherPost

    def __init__(self, phone, enabled_workflows):
        super().__init__(phone, enabled_workflows)
        self.browser = Facebook(phone)
        self.workflow = None
        self.target = ""
        self.search_tab = "posts"
        self._occurrence = 0
        self._session_id = uuid4().hex
        self._account = None
        self._retained = {}
        self._source_binding = None

    @property
    def browsing_valid(self):
        return self.browser.browsing_valid

    def _new_occurrence(self):
        self._occurrence += 1
        self._forget_source()

    def _forget_source(self):
        self._retained.clear()
        self._source_binding = None

    def _invalidate_source(self):
        if self._source_binding is not None:
            self.browser.invalidate()
        self._forget_source()

    def _refuse_source(self, reason):
        self.browser.invalidate()
        self._forget_source()
        raise FacebookError(reason)

    def _invoke(self, operation, *args, **kwargs):
        """Any failure discards the inline source binding, except a refusal about another post."""
        try:
            return operation(*args, **kwargs)
        except AnotherPost:
            raise
        except BaseException:
            self._invalidate_source()
            raise

    def _public_source_key(self, native_key):
        # A bound inline post keeps its original key after expansion, so unlike X the shared
        # guard needs no extra accepted key.
        if self._source_binding is None:
            return native_key
        expected, public_key = self._source_binding
        if native_key != expected:
            self._refuse_source("The bound native Facebook source changed.")
        return public_key

    def _bind_inline_source(self, source, report):
        continuity = report.get("source_continuity")
        if continuity is None:
            return
        before = source.post_context.get("native_source_key", source.source_key)
        current = self._invoke(self.browser.observe)
        if current is None or continuity != {
            "before": before,
            "after": current.content_key,
            "basis": "inline_photo_revealed",
        }:
            self._refuse_source("Inline source continuity does not match its return.")
        self._source_binding = current.content_key, source.source_key

    def _public_source_report(self, report):
        if self._source_binding is None:
            return report
        native_key = report.get("source_key")
        return {
            **report,
            "source_key": self._public_source_key(native_key),
            "native_source_key": native_key,
        }

    def _record_verified_context(self):
        self._account = self.browser.verified_account
        self.workflow = self.browser.workflow
        self.target = self.browser.query
        self.search_tab = self.browser.search_tab
        self._new_occurrence()

    def start(self, account, workflow, target="", *, search_tab="posts"):
        """Start as a FacebookAccount or its canonical profile URL."""
        self._invalidate_source()
        if isinstance(account, str):
            account = FacebookAccount(account)
        if workflow not in self.enabled:
            raise ValueError("Facebook workflow is not enabled.")
        self._invoke(
            self.browser.start, account, workflow, query=target, search_tab=search_tab
        )
        self._record_verified_context()

    def transition(self, workflow, target="", *, search_tab="posts"):
        self._invoke(self._transition, workflow, target, search_tab=search_tab)

    def _transition(self, workflow, target, *, search_tab):
        with self.browser._operation():
            if not self.browsing_valid:
                raise FacebookError("Recover Facebook before transitioning.")
            if (workflow, target, search_tab) != (
                self.workflow,
                self.target,
                self.search_tab,
            ):
                self.start(self._account, workflow, target, search_tab=search_tab)

    def recover(self):
        self._invalidate_source()
        self._invoke(self.browser.recover)
        self._record_verified_context()

    def resume(self):
        """Continue as a new occurrence after a refusal left the post in place."""
        bound = self._source_binding is not None
        self._forget_source()
        if bound:
            self.browser.invalidate()
        self._invoke(self.browser.resume)
        self._record_verified_context()

    def observe(self, frame_count=1, interval=1.0, previous=None):
        post = self._invoke(self.browser.observe)
        if post is None:
            self._invalidate_source()
            raise FeedEmpty("Facebook has a recognized empty result.")
        workflow = self.workflow
        if workflow is None:
            raise FacebookError("Facebook observed a post before any workflow started.")
        source_key = self._public_source_key(post.content_key)
        identity = f"facebook:{self._session_id}:{self._occurrence}:{source_key}"
        self._require_same_post_while_gathering(previous, source_key)
        context = {
            **post.context,
            "caption_complete": post.caption_complete,
            "available_actions": [c.label for c in post.controls if c.label],
            "available_engagement_actions": available_actions(post),
            "media": [
                {
                    "index": m.index if m.index is not None else i,
                    "kind": m.kind,
                    "bounds": m.bounds,
                    "total": m.total,
                }
                for i, m in enumerate(post.media)
            ],
        }
        if self._source_binding is not None:
            context["native_source_key"] = post.content_key
        retained = (
            self._retained if self._retained.get("source_key") == source_key else {}
        )
        context.update(retained.get("reports", {}))
        link = retained.get("link")
        if self.workflow == "search":
            context.update(search_query=self.target, search_tab=self.search_tab)
        return PostObservation(
            username="",
            caption=post.caption or "",
            identity=identity,
            workflow=workflow,
            platform=self.name,
            source_key=source_key,
            author_display_name=post.author_display_name,
            caption_type="full"
            if post.caption_complete is True
            else "truncated"
            if post.caption_complete is False
            else "unknown",
            media_type="album"
            if post.context.get("album_count")
            else post.media[0].kind
            if len(post.media) == 1
            else "album"
            if post.media
            else "text",
            post_context=context,
            frames=retained.get("frames", []),
            post_url=link.url if link else None,
            native_post_id=link.native_post_id if link else None,
        )

    def advance(self):
        self._invoke(self.browser.advance)
        self._new_occurrence()

    def act(self, action, observation):
        return self._invoke(self._act, action, observation)

    def _act(self, action, observation):
        self._require_action(action)
        if (
            action == "watch"
            and self.workflow == "search"
            and self.search_tab == "reels"
        ):
            return self.watch_search_reel(observation)
        operation = self._operations().get(action)
        if operation is None:
            self._current(observation)
            return ActionResult()
        result = operation(observation)
        return result if isinstance(result, ActionResult) else ActionResult()

    def watch_search_reel(self, observation, *, seconds=0):
        """Watch the selected search tile and verify the return before advancing."""
        from .search_playback import watch

        self._require_action("watch")
        self._current(observation)
        self._invoke(watch, self.browser, seconds)
        return ActionResult()

    def _operations(self):
        """Registered actions with an operation of their own; each guards its post."""
        return {
            "like": self.set_liked,
            "save": self.set_saved,
            "follow": self.follow,
            "unfollow": self.unfollow,
            "not_interested": self.not_interested,
            "read_more": self.read_more,
            "inspect": self.inspect,
            "inspect_profile": self.visit_profile,
            "inspect_thread": self.inspect_thread,
        }

    def set_liked(self, observation, selected=True):
        self._current(observation)
        return self._invoke(self.browser.set_liked, selected)

    def set_saved(self, observation, selected=True):
        self._current(observation)
        return self._invoke(self.browser.set_saved, selected)

    def saved_state(self, observation):
        self._current(observation)
        return self._invoke(self.browser.saved_state)

    def follow(self, observation):
        self._current(observation)
        return self._invoke(self.browser.set_following, True)

    def following_state(self, observation):
        self._current(observation)
        return self._invoke(self.browser.following_state)

    def unfollow(self, observation):
        self._current(observation)
        return self._invoke(self.browser.set_following, False)

    def not_interested(self, observation):
        self._current(observation)
        result = self._invoke(self.browser.not_interested)
        if result.advanced:
            self._new_occurrence()
        return result

    def undo_feedback(self, observation):
        self._current(observation)
        result = self._invoke(self.browser.undo_feedback)
        self._new_occurrence()
        return result

    def read_more(self, observation, *, max_scrolls=4, pause_at_inline_limit=False):
        if type(pause_at_inline_limit) is not bool:
            raise ValueError("Inline diagnostic checkpoint flag must be a bool.")
        current = self._current(observation)
        options = {"pause_at_inline_limit": True} if pause_at_inline_limit else {}
        from .inline_checkpoint import InlineCaptionLimit

        try:
            result = self._invoke(
                self.browser.read_more, max_scrolls=max_scrolls, **options
            )
        except InlineCaptionLimit as checkpoint:
            checkpoint.public_identity = current.identity
            checkpoint.public_source_key = current.source_key
            raise
        self._bind_inline_source(current, result)
        self._retained.clear()
        self._retain(observation, "text_inspection", result)
        return result

    def _retain(self, observation, name, report):
        current = self.observe()
        if current.source_key != observation.source_key:
            self._refuse_source(
                "Inspection source changed before retaining its evidence."
            )
        self._retained["source_key"] = current.source_key
        self._retained.setdefault("reports", {})[name] = report

    def copy_link(self, observation):
        self._current(observation)
        link = self._invoke(self.browser.copy_link)
        link = replace(link, source_key=self._public_source_key(link.source_key))
        self._retained.update(source_key=observation.source_key, link=link)
        return link

    def frame_media(self, observation, *, index=0):
        self._current(observation)
        self._retained.clear()
        report = self._public_source_report(
            self._invoke(self.browser.frame_media, index=index)
        )
        self._retain(observation, "media_framing", report)
        return report

    def inspect(
        self, observation, *, index=0, frame_count=1, interval=1.0, max_scrolls=0
    ):
        self._current(observation)
        if max_scrolls:
            self._retained.clear()
        report = self._invoke(
            self.browser.inspect_media,
            index=index,
            frame_count=frame_count,
            interval=interval,
            max_scrolls=max_scrolls,
        )
        report = self._public_source_report(report)
        self._retain(
            observation,
            "media_inspection",
            {k: v for k, v in report.items() if k != "frames"},
        )
        self._retained["frames"] = report["frames"]
        return report

    def visit_profile(self, observation):
        self._current(observation)
        report = self._invoke(self.browser.visit_profile)
        self._retain(observation, "profile_inspection", report)
        return report

    def inspect_thread(
        self, observation, *, max_posts=10, max_scrolls=4, max_entry_scrolls=0
    ):
        """Inspect comments; opt-in entry scrolls frame a retained Home photo first."""
        self._current(observation)
        if max_entry_scrolls:
            self._retained.clear()
        report = self._invoke(
            self.browser.inspect_thread,
            max_posts=max_posts,
            max_scrolls=max_scrolls,
            max_entry_scrolls=max_entry_scrolls,
        )
        report = self._public_source_report(report)
        self._retain(observation, "thread_inspection", report)
        return report
