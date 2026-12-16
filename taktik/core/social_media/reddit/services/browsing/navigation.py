"""Account-verified browsing of a Reddit feed through one owned Phone, and engagement with its
selected post: the For You feed of Home, the Posts results of a search, or a community's own feed."""

from contextlib import contextmanager
from typing import NamedTuple

from taktik.core.shared.device.apps import APPS
from taktik.core.social_media.reddit.services.browsing import (
    engagement,
    inspection,
    links,
)
from taktik.core.social_media.reddit.services.browsing.feeds import HomeFeed, feed_of
from taktik.core.social_media.reddit.services.browsing.version import (
    RedditError,
    Refusal,
    VersionGuard,
)
from taktik.core.social_media.reddit.ui.constants import PACKAGE
from taktik.core.social_media.reddit.ui.labels import BACK, FOR_YOU, HOME, YOU
from taktik.core.social_media.reddit.ui.posts import Post
from taktik.core.social_media.reddit.ui.screen import (
    OVERLAYS,
    SEARCH_SCREENS,
    VISITS,
    account_name,
    read_screen,
)

APP = APPS["reddit"]
POLLS = 20
POLL_SECONDS = 0.5
RATING_WAIT_SECONDS = 2
INPUT_SECONDS = 0.3
SCROLL_SECONDS = 0.5
MAX_SCROLLS = 8
# Home, For You, and one spare move for a tab that opened slowly.
ROUTE_MOVES = 3
# The deepest stack browsing leaves, one Back each: an overlay, an author's profile, its post
# detail, a community opened from the search suggestions, and the suggestions.
LEAVE_MOVES = 5
# Hidden bars come back on a downward flick. On the Galaxy A06 a controlled downward scroll right
# after Reddit resumed left them hidden in most tries, and a flick brought them back in each try;
# the spare flicks cover a flick that lands while the feed still settles. In soak run 04 three
# flicks after a resume scrolled the feed and left the bars hidden, so Reddit is then started
# afresh, which opens Home at its top with its bars.
REVEALS = 3
# Shares of the scroll region's height; the phone refuses a scroll above 0.8 of its region.
DEFAULT_TRAVEL = 0.6
MAX_TRAVEL = 0.75
# Shares of the screen: the shortest controlled scroll, the flick that brings hidden bars back,
# the narrowest strip a scroll may start in, and the gap a scroll leaves above the item it brings
# up, so that a search result does not land exactly on the top edge, where it reads as cut.
MIN_TRAVEL = 0.05
REVEAL_TRAVEL = 0.25
NARROWEST_REGION = 0.08
LEAD = 0.02


class Selection(NamedTuple):
    """The selected post, its vote where its feed shows votes (`up`, `down`, `none`, or `unknown`
    while its vote control does not show whole), and whether the account joined the community
    whose own feed shows."""

    post: Post
    vote: str | None
    joined: bool | None


class Reddit:
    """Browsing of one feed: one verified account, one selected post, what was passed to reach it,
    and the post `not_interested` hid, which `undo_feedback` can bring back."""

    def __init__(self, phone):
        self.phone = phone
        self.guard = VersionGuard(phone)
        self.verified_account = None
        self.feed = HomeFeed()
        self._expected = None
        self._selected = None
        self._passed = (None, ())
        self._hidden = None

    @property
    def browsing_valid(self):
        return self.verified_account is not None and not self.guard.refused

    @contextmanager
    def _operation(self):
        """Browsing ends on any failure but a refusal, which tells where it landed itself."""
        try:
            self.guard.check()
            yield
            self.guard.check()
        except Refusal:
            raise
        except BaseException:
            self.verified_account = None
            raise

    def start(self, account, workflow="home", target=""):
        """Verify the account on its own profile, then open the feed of `workflow`: For You, the
        Posts results of the query `target`, or the community named `target`."""
        expected = account_name(account)
        if not expected:
            raise ValueError("Reddit needs the account's username.")
        self._open(expected, feed_of(workflow, target))

    def recover(self):
        """Return to a selected post of the same feed after a failure, verifying the account
        again."""
        if self._expected is None:
            raise RedditError("Start Reddit and verify its account first.")
        self._open(self._expected, self.feed)

    def _open(self, expected, feed):
        with self._operation():
            self.verified_account = None
            self.feed = feed
            self._hidden = None
            screen = self._leave_to_tabs(self._in_front())
            profile = self._own_profile(self._bottom_navigation(screen))
            if (profile.account or "").casefold() != expected.casefold():
                raise RedditError("The Reddit profile names another account.")
            self._for_you(profile)
            feed.open(self)
            self._enter_feed()
            self.verified_account = self._expected = expected

    def observe(self):
        """The selected post: the one advance chose while it still starts on screen, else the
        first post that does. None when the search found nothing."""
        with self._operation():
            found = self._selected_on_screen()
            if found is None:
                return None
            screen, item = found
            vote = None
            if self.feed.shows_votes:
                vote = engagement.shown_vote(self, screen, item)
            joined = screen.membership.joined if screen.membership else None
            return Selection(selected_post(item), vote, joined)

    def selected_key(self):
        """The key of the post `observe` would select, read without its vote; None when the search
        found nothing."""
        with self._operation():
            found = self._selected_on_screen()
            return None if found is None else found[1].key

    def _selected_on_screen(self):
        self._require_valid()
        screen = self._snapshot()
        if self.feed.shows(screen) and screen.empty:
            return None
        item = self._selection(screen)
        if item is None:
            raise RedditError("Reddit shows no selectable post.")
        self._selected = item.key
        return screen, item

    def read_more(self, *, max_scrolls):
        """The full body of the selected post, read in its post detail."""
        return inspection.read_more(self, max_scrolls=max_scrolls)

    def inspect_thread(self, *, max_posts, max_scrolls):
        """The comments of the selected post, read in its post detail."""
        return inspection.inspect_thread(
            self, max_posts=max_posts, max_scrolls=max_scrolls
        )

    def visit_profile(self):
        """The profile of the selected post's author, opened from its post detail."""
        return inspection.visit_profile(self)

    def inspect_media(self, *, frame_count, interval):
        """Frames of the selected post's media, captured in the media viewer."""
        return inspection.inspect_media(
            self, frame_count=frame_count, interval=interval
        )

    def copy_link(self):
        """The link of the selected post, copied from the menu of its post detail."""
        return links.copy_link(self)

    def set_vote(self, direction):
        engagement.set_vote(self, direction)

    def saved_state(self):
        return engagement.saved_state(self)

    def set_saved(self, selected):
        return engagement.set_saved(self, selected)

    def set_joined(self, selected):
        return engagement.set_joined(self, selected)

    def not_interested(self):
        self._hidden = engagement.not_interested(self)

    def undo_feedback(self):
        engagement.undo_feedback(self, self._hidden)
        self._hidden = None

    def passed_before(self, key):
        """The kinds of items the last movement passed to reach the post of `key`."""
        selected, passed = self._passed
        return list(passed) if key == selected else []

    def advance(self):
        """Select the next post, and tell whether there was one to move to: a search that found
        nothing has none, and sends no input."""
        with self._operation():
            self._require_valid()
            screen = self._snapshot()
            if self.feed.shows(screen) and screen.empty:
                return False
            previous = self._selection(screen)
            if previous is None:
                raise RedditError("Reddit shows no selected post to advance from.")
            self._select(*self._scan(screen, previous.key))
            return True

    def _require_valid(self):
        if self.browsing_valid:
            return
        if self._expected is None:
            raise RedditError("Start Reddit and verify its account first.")
        raise RedditError("Recover Reddit before browsing on.")

    def _selection(self, screen):
        if not self.feed.shows(screen):
            return None
        posts = screen.posts_within()
        tracked = [post for post in posts if post.key == self._selected]
        return next(iter(tracked or posts), None)

    def _select(self, screen, item, passed):
        """Select the post `item` of `screen` once it is framed, with the kinds passed to reach
        it."""
        self._frame(screen, item)
        self._choose(item.key, passed)

    def _choose(self, key, passed=()):
        """Make the post of `key` the selected one, reached past items of the kinds `passed`."""
        self._selected = key
        self._passed = (key, tuple(dict.fromkeys(passed)))

    def _enter_feed(self):
        """Settle on the feed, after one Back on a sheet it opened with, such as the alerts a
        joined community offers."""
        screen = self._settled_past_sheet(
            self._loaded, f"the Reddit {self.feed.workflow} feed"
        )
        if screen.empty:
            return
        item = self._selection(screen)
        if item is None:
            self._select(*self._scan(screen, None))
        else:
            self._select(screen, item, ())

    def _loaded(self, screen):
        return self.feed.shows(screen) and (screen.empty or screen.items)

    def _settled_past_sheet(self, accept, description):
        """The screen `accept` takes, after one Back on a sheet that opened over it."""
        screen = self._settled(lambda s: s.kind == "sheet" or accept(s), description)
        if screen.kind == "sheet":
            self._back()
            screen = self._settled(accept, description)
        return screen

    def _select_after(self, screen, place):
        """Select the first post below the item at `place`, which took the place of the selected
        post, that starts on screen, else the first a scroll brings; its key. It is not scrolled
        into place, so that the item stays on screen."""
        stand_in = screen.items[place]
        item = next(iter(screen.posts_within(screen.items[place + 1 :])), None)
        passed = (stand_in.kind,)
        if item is None:
            above = [i.key for i in screen.items[:place] if i.kind == "post"]
            screen, item, kinds = self._scan(screen, above[-1] if above else None)
            passed = (stand_in.kind, *kinds)
        self._choose(item.key, passed)
        return item.key

    def _scan(self, screen, previous):
        """Scroll until a post below `previous` starts on screen: the screen, that post, and the
        kinds of the items passed on the way."""
        passed = screen.passed(previous)
        for _ in range(MAX_SCROLLS):
            before = screen
            self._scroll(screen, previous)
            screen = self._feed_after_scroll()
            if screen.layout() == before.layout():
                continue
            passed += screen.passed(previous)
            following = screen.next_post(previous)
            if following is not None:
                return screen, following, passed
        raise RedditError(f"No next Reddit post within {MAX_SCROLLS} scrolls.")

    def _frame(
        self,
        screen,
        item,
        framed=lambda screen, item: selected_post(item).content_known,
    ):
        """Scroll a post up toward the top of the viewport until `framed` accepts it on the screen,
        by default once its body and its media are drawn, or until it starts at the top. The screen
        and the post as the scrolling left them."""
        for _ in range(MAX_SCROLLS):
            travel = frame_travel(screen, item)
            if framed(screen, item) or travel < screen.size[1] * MIN_TRAVEL:
                return screen, item
            region = self._scroll_region(screen)
            self._gesture("scroll", region, "up", fitted(travel, region))
            screen = self._feed_after_scroll()
            item = next(
                (post for post in screen.posts_within() if post.key == item.key), None
            )
            if item is None:
                raise RedditError(
                    "Reddit lost the selected post while bringing it into view."
                )
        raise RedditError(
            f"Reddit did not bring the selected post into view within {MAX_SCROLLS} scrolls."
        )

    def _feed_after_scroll(self):
        """The feed after a scroll; an overlay the scroll opened gets one Back."""
        screen = self._snapshot()
        if not self.feed.shows(screen) and screen.kind != "rating_prompt":
            self._back()
            screen = self._snapshot()
        if not self.feed.shows(screen):
            raise RedditError(
                f"Reddit left its {self.feed.workflow} feed for {screen.kind}."
            )
        return screen

    def _in_front(self):
        """The loaded screen, after launching Reddit through its catalog entry if needed."""
        if not self._reddit_in_front():
            self.phone.command("launch", (APP["package"], APP["activity"])).require()
            self.phone.wait(APP["launch_wait"], purpose="readiness")
            self._poll(self._reddit_in_front, "Reddit in front after its launch")
        return self._settled()

    def _leave_to_tabs(self, screen):
        """Leave the overlays, an inspection's visits, the search and the communities opened from
        it, so that the app's tabs show again. The Home tab keeps a community opened from it, so
        choosing another tab and coming back would show that community."""
        stacked = SEARCH_SCREENS | OVERLAYS | VISITS
        screen = self._leave(screen, stacked, keyed=OVERLAYS)
        if screen.kind == "rating_prompt":
            # Back moves the page behind the rating window. Let it expire, then start afresh
            # once if it persists. The profile must still verify before we enter any feed.
            self.phone.wait(RATING_WAIT_SECONDS, purpose="readiness")
            screen = self._settled()
            if screen.kind == "rating_prompt":
                screen = self._restart()
            screen = self._leave(screen, stacked, keyed=OVERLAYS)
            if screen.kind == "rating_prompt":
                raise RedditError.unsupported("Reddit still shows the rating prompt.")
        if screen.kind in stacked:
            raise RedditError.unsupported(f"Reddit does not leave {screen.kind}.")
        return screen

    def _leave(self, screen, kinds, keyed=frozenset()):
        """The screen reached from `screen` once it shows none of `kinds`, or after `LEAVE_MOVES`
        Backs. Each Back is the screen's own Back control, or the Back key on the kinds of `keyed`,
        where none shows, or where a tap on the control left nothing, as one does when the media
        viewer's overlays hide under it."""
        for _ in range(LEAVE_MOVES):
            if screen.kind not in kinds:
                break
            screen = self._back_from(screen, keyed)
        return screen

    def _back_from(self, screen, keyed):
        if BACK in screen.controls and screen.kind not in keyed:
            self._tap(screen, BACK)
            reached = self._after_back(screen)
            if left(screen, reached):
                return reached
        self._back()
        return self._left(screen)

    def _after_back(self, screen):
        """The screen once it left `screen`, or as it is when it still shows after the polls."""
        try:
            return self._left(screen)
        except RedditError:
            return self._snapshot()

    def _left(self, screen):
        return self._settled(
            lambda s: s.kind != "loading" and left(screen, s),
            f"Reddit leaving {screen.kind}",
        )

    def _land(self, screen, source_key):
        """Where browsing landed after a visit from the post of `source_key`: `same_post`,
        `other_post`, which becomes the selected post, or `off_feed` when `screen` is None or shows
        no feed, after which browsing needs `recover()`."""
        item = None if screen is None else self._selection(screen)
        if item is None:
            self.verified_account = None
            return "off_feed"
        if item.key == source_key:
            return "same_post"
        self._choose(item.key)
        return "other_post"

    def _bottom_navigation(self, screen):
        """A screen whose bottom navigation offers You, or the own profile itself."""
        return self._with_bars(screen, offers_profile, "its profile")

    def _with_bars(self, screen, arrived, goal):
        """The screen `arrived` accepts, its bars brought back by flicking the feed if needed, and
        by starting Reddit afresh once the flicks leave them hidden."""
        moves = [*[self._reveal_bars] * REVEALS, self._restart_from_feed]
        return self._route(screen, arrived, moves, goal)

    def _own_profile(self, screen):
        if screen.kind != "profile":
            self._tap(screen, YOU)
        return self._settled(
            lambda s: s.kind == "profile" and s.account, "the own Reddit profile"
        )

    def _for_you(self, screen):
        """Return to the For You feed from another tab, the Following feed or one overlay."""
        moves = [self._toward_for_you] * ROUTE_MOVES
        return self._route(screen, is_feed, moves, "its Home feed")

    def _route(self, screen, arrived, moves, goal):
        """The screen `arrived` accepts, reached from `screen` with one Back on an overlay and the
        `moves` in turn, each of which returns whether it found a move to make. Back is never pressed
        on Home: there it leaves For You or closes Reddit."""
        backed = False
        moves = iter(moves)
        while not arrived(screen):
            if screen.kind in OVERLAYS and not backed:
                self._back()
                backed = True
            else:
                move = next(moves, None)
                if move is None or not move(screen):
                    raise RedditError.unsupported(
                        f"Reddit shows no way to {goal} from {screen.kind}."
                    )
            screen = self._settled()
        return screen

    def _toward_for_you(self, screen):
        if screen.kind == "following":
            self._tap(screen, FOR_YOU)
        elif HOME in screen.controls:
            self._tap(screen, HOME)
        else:
            return False
        return True

    def _reddit_in_front(self):
        return self.phone.foreground_app().package == PACKAGE

    def _snapshot(self):
        if not self._reddit_in_front():
            raise RedditError("Reddit is not in front.")
        screen = read_screen(self.phone.read("hierarchy"), self.phone.read("size"))
        if not self._reddit_in_front():
            raise RedditError("Reddit left the front while being read.")
        return screen

    def _settled(
        self, accept=lambda s: s.kind != "loading", description="Reddit loaded"
    ):
        return self._poll(lambda: self._accepted(accept), description)

    def _accepted(self, accept):
        screen = self._snapshot()
        return screen if accept(screen) else None

    def _poll(self, read, description):
        for attempt in range(POLLS):
            if value := read():
                return value
            if attempt + 1 < POLLS:
                self.phone.wait(POLL_SECONDS, purpose="readiness")
        raise RedditError(f"Cannot verify {description}.")

    def _tap(self, screen, label):
        target = screen.controls.get(label)
        if target is None:
            raise RedditError.unsupported(f"Reddit shows no {label} control.")
        self._press(target)

    def _press(self, target):
        self.guard.check()
        self.phone.tap(target).require()
        self.phone.wait(INPUT_SECONDS, purpose="readiness")

    def _hold(self, target):
        self.guard.check()
        self.phone.tap(target, kind="long_press").require()
        self.phone.wait(INPUT_SECONDS, purpose="readiness")

    def _back(self):
        self.guard.check()
        self.phone.command("back").require()
        self.phone.wait(INPUT_SECONDS, purpose="readiness")

    def _scroll(self, screen, previous):
        region = self._scroll_region(screen)
        self._gesture("scroll", region, "up", scroll_travel(screen, region, previous))

    def _scroll_up(self, screen, travel=None):
        """Scroll the screen's content up by `travel`, by as far as one gesture may go when
        None."""
        region = self._scroll_region(screen)
        wanted = region[3] - region[1] if travel is None else travel
        shortest = screen.size[1] * MIN_TRAVEL
        self._gesture("scroll", region, "up", max(shortest, fitted(wanted, region)))

    def _reveal_bars(self, screen):
        """Flick the feed down to bring its hidden bars back, and tell whether it could: only the
        feed hides them."""
        if screen.kind != "feed":
            return False
        region = self._scroll_region(screen)
        travel = fitted(screen.size[1] * REVEAL_TRAVEL, region)
        self._gesture("flick", region, "down", travel)
        return True

    def _restart_from_feed(self, screen):
        """Stop Reddit and launch it again, and tell whether it could: only the feed hides its
        bars."""
        if screen.kind != "feed":
            return False
        self._restart()
        return True

    def _restart(self):
        self.guard.check()
        self.phone.command("stop", APP["package"]).require()
        self.phone.wait(APP["stop_wait"], purpose="readiness")
        return self._in_front()

    def _scroll_region(self, screen):
        region = screen.scroll_region(screen.size[0] * NARROWEST_REGION)
        if region is None:
            raise RedditError.unsupported(
                "No part of the Reddit feed is free to scroll."
            )
        return region

    def _gesture(self, intent, region, direction, travel):
        self.guard.check()
        self.phone.gesture(intent, direction, region, distance=travel).require()
        self.phone.wait(SCROLL_SECONDS, purpose="readiness")


def left(screen, reached):
    """Whether `reached` is past `screen`: another kind, or another unknown screen, since unknown
    stands for every screen browsing does not read, such as a prompt over a page that failed to
    load."""
    return reached.kind != screen.kind or (
        screen.kind == "unknown" and reached != screen
    )


def offers_profile(screen):
    return screen.kind == "profile" or (
        screen.kind not in OVERLAYS and YOU in screen.controls
    )


def is_feed(screen):
    return screen.kind == "feed"


def selected_post(item):
    """The post of an item that `posts_within` selected, which always holds one."""
    if item.post is None:
        raise RedditError("Reddit selected an item that holds no post.")
    return item.post


def frame_travel(screen, item):
    """How far a scroll brings `item` up to just below the top of the viewport."""
    return item.description_top - screen.feed_viewport[1] - screen.size[1] * LEAD


def scroll_travel(screen, region, previous):
    """Bring the item below `previous` just below the top of the viewport, within what the region
    allows."""
    top, bottom = screen.feed_viewport[1], screen.feed_viewport[3]
    upcoming = [
        item.bounds[1] for item in screen.after(previous) if item.bounds[1] > top
    ]
    wanted = (
        upcoming[0] - top - screen.size[1] * LEAD
        if upcoming and upcoming[0] < bottom
        else (region[3] - region[1]) * DEFAULT_TRAVEL
    )
    return max(screen.size[1] * MIN_TRAVEL, fitted(wanted, region))


def fitted(travel, region):
    """`travel`, shortened to what one gesture may cover in `region`."""
    return min(travel, (region[3] - region[1]) * MAX_TRAVEL)
