"""One Instagram advance() on the home feed frames the post right after the observed one.

Measured on a 720x1600 phone (Instagram 458 in English) on 2026-12-13, four of five advances skipped
six posts. A flick from a post whose successor's header already sat at 66 % of the screen carried the
feed at least 1106 px (that post's photo went from 1149 px to above the list), so the successor was
never framed. Another advance landed a carousel's header at 34 % of the screen with its button row
under the tab bar; the flick meant to show that row carried the feed 644 px, and the carousel left
the screen.

The screens are those dumps, anonymized. `profile_posts_phone.py` replays them: a drag moves the
feed 1:1 and a flick moves it the distance the phone's flick did. Past the bottom of a capture the
replay knows nothing, so a feed carried beyond it shows no post.
"""

from loguru import logger
from unit.shared.captured_screen_phone import CapturedScreenPhone
from unit.social_media.instagram.services.profile_posts_phone import (
    PKG,
    ProfilePostsPhone,
    ReplayGestures,
    capture,
)

from taktik.core.clone.device.proxy import CloneAwareDeviceProxy
from taktik.core.shared.browsing import PlatformError
from taktik.core.shared.device.snapshot import ScreenSnapshot
from taktik.core.social_media.instagram.actions.atomic.scroll.feed_scroll import (
    FeedScrollMixin,
)
from taktik.core.social_media.instagram.actions.base.device.facade import DeviceFacade
from taktik.core.social_media.instagram.services.browsing.browser import Instagram
from taktik.core.social_media.instagram.ui.posts import read_post

WIDTH, HEIGHT = 720, 1600
#: The feed's travel after a flick from rest: the least the phone's flick carried it.
ADVANCE_FLING_PX = 1106
#: The feed's travel after the flick meant to show a low post's button row.
REVEAL_FLING_PX = 644


class ReplayedFeed(ReplayGestures, FeedScrollMixin):
    """The home feed's scroll engine (`HomeScroll` in production) on the replayed phone. It
    chooses a flick to advance, as it did on the phone."""

    screen_width = WIDTH

    def __init__(self, phone, flings):
        self.screen_height = phone.height
        self.phone = phone
        self.device = DeviceFacade(CloneAwareDeviceProxy(phone, PKG))
        self.logger = logger.bind(module="test_instagram_advance_frames_the_next_post")
        self.gestures = []
        self.flings = list(flings)

    def _interaction_sleep(self, seconds):
        self.phone.sleep(seconds)

    def _choose_advance_mode(self, context, base_drag_probability=0.15):
        return {
            "context": context,
            "mode": "flick",
            "style": None,
            "burst_remaining": 0,
        }

    def _strong_flick(self, direction="up", distance_px=None, **_kwargs):
        self.gestures.append(("flick", direction, int(distance_px)))
        travel = self.flings.pop(0) if self.flings else REVEAL_FLING_PX
        self.phone.coast_to_rest(self.phone.current_offset() + travel, [(0.0, 0)])
        return True


def advance(phone, feed):
    screen = CapturedScreenPhone(
        {}, "feed", size=(WIDTH, HEIGHT), package=PKG, selector_platforms=("instagram",)
    )
    Instagram(screen.phone, {"home"}, scroll=feed).advance()


def framed_author(phone):
    """Who the browser observes on the phone's screen now; None when it frames no post."""
    root = ScreenSnapshot(phone.dump_hierarchy()).root
    try:
        return read_post(root, WIDTH, HEIGHT).username
    except PlatformError:
        return None


def test_an_advance_frames_the_post_whose_header_is_on_screen():
    phone = ProfilePostsPhone(
        screen=capture("ig458_en_home_feed_next_header_on_screen.xml"), height=HEIGHT
    )
    assert framed_author(phone) == "name_6"

    advance(phone, ReplayedFeed(phone, [ADVANCE_FLING_PX]))

    assert framed_author(phone) == "name_4"


def test_showing_a_low_posts_button_row_keeps_the_post_on_screen():
    phone = ProfilePostsPhone(
        screen=capture("ig458_en_home_feed_ad_framed_next_header_below.xml"),
        height=HEIGHT,
        further=(
            capture("ig458_en_home_feed_carousel_low_buttons_under_tab_bar.xml"),
            ADVANCE_FLING_PX,
        ),
    )
    feed = ReplayedFeed(phone, [ADVANCE_FLING_PX, REVEAL_FLING_PX, REVEAL_FLING_PX])
    # The session's framing policy left the carousel low on the phone (a 28 % chance).
    feed._decide_post_framing = lambda **landing: {
        **landing,
        "needed": True,
        "correct": False,
        "probability": 0.281,
        "reason": "deferred",
        "reaction_delay_s": 0.0,
        "target_ratio": None,
    }

    advance(phone, feed)

    assert framed_author(phone) == "user_2"
