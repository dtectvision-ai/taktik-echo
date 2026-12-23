"""Facebook browsed on a second phone: replays of Galaxy A06 captures (Android 16, edge to edge)."""

from dataclasses import replace
from itertools import pairwise
from types import SimpleNamespace

import pytest
from lxml import etree
from unit.social_media.facebook.replay import Replay, xml
from unit.social_media.facebook.test_browser import ACCOUNT
from unit.social_media.facebook.ui.test_galaxy_a06_screens import (
    SIZE,
    screen,
    with_tabs,
)

from taktik.core.shared.behavior.gesture_primitives import _minimum_controlled_travel
from taktik.core.shared.input import taktik_keyboard as keyboard
from taktik.core.shared.phone_interaction import InteractionError, Status
from taktik.core.social_media.facebook.services.browsing import FacebookBrowser
from taktik.core.social_media.facebook.services.browsing.engagement import settled_menu
from taktik.core.social_media.facebook.services.browsing.navigation import motion
from taktik.core.social_media.facebook.ui.screen import read_screen


@pytest.mark.parametrize("name", ["post-menu-feed", "reel-menu"])
def test_an_open_menu_settles_without_system_bar_overlays(name):
    menu = screen(name)
    app = SimpleNamespace(
        _snapshot=lambda: menu,
        phone=SimpleNamespace(wait=lambda *_, **__: None),
        guard=SimpleNamespace(check=lambda: None),
    )
    assert menu.menu_labels
    assert settled_menu(app, menu) == menu


A06_START = {
    ("galaxy-a06/home-top", "Profile, tab 4 of 6"): "galaxy-a06/own-profile-top",
    # The link row is captured after scrolling; these two captures are not one gesture apart.
    ("galaxy-a06/own-profile-top", "More profile settings"): (
        "galaxy-a06/own-settings-scrolled-to-link"
    ),
    ("galaxy-a06/own-settings-scrolled-to-link", "Back"): (
        "galaxy-a06/own-profile-top"
    ),
    ("galaxy-a06/own-profile-top", "Home, tab 1 of 6"): "galaxy-a06/home-top",
    # The profile's filter tab lies beneath the Home tab, and the replay's hit test picks the
    # smallest node instead of the one drawn on top, as the phone does.
    ("galaxy-a06/own-profile-top", "All, 1 of 3"): "galaxy-a06/home-top",
}


@pytest.fixture
def a06(monkeypatch):
    monkeypatch.setattr("taktik.core.shared.device.facade.time.sleep", lambda _: None)
    replay = Replay("galaxy-a06/home-top", size=SIZE)
    replay.transitions.update(A06_START)
    return replay


def test_account_verification_and_home_observation(a06):
    browser = FacebookBrowser(a06.phone, {"home"})
    browser.start(ACCOUNT, "home")
    assert browser.browsing_valid
    assert a06.taps[:3] == ["Profile, tab 4 of 6", "More profile settings", "Back"]
    assert a06.screen == "galaxy-a06/home-top"
    assert not a06.gestures
    assert browser.observe().author_display_name == "Errol Gager"


class SearchReplay(Replay):
    """Typing goes into the captured entry's field; Enter shows the captured All results."""

    entry = "galaxy-a06/search-entry-empty"

    def __init__(self):
        super().__init__("galaxy-a06/home-top", size=SIZE)
        self.transitions.update(A06_START)
        self.transitions["galaxy-a06/home-top", "Search"] = self.entry
        reels = "Reels search results, 2 of 7"
        self.transitions["galaxy-a06/search-results-default", reels] = (
            "galaxy-a06/search-results-reels"
        )
        self.query = "Search"

    def dump_hierarchy(self):
        value = super().dump_hierarchy()
        if self.screen != self.entry:
            return value
        root = etree.fromstring(value.encode())
        root.xpath('.//*[@class="android.widget.EditText"]')[0].set("text", self.query)
        return etree.tostring(root, encoding="unicode")

    def click(self, x, y):
        if self.screen == self.entry:
            self.transitions[self.screen, self.query] = lambda: None
        super().click(x, y)

    def press(self, key):
        if key == "enter":
            self.screen = "galaxy-a06/search-results-default"
        else:
            super().press(key)


@pytest.fixture
def search(monkeypatch):
    monkeypatch.setattr("taktik.core.shared.device.facade.time.sleep", lambda _: None)
    replay = SearchReplay()
    monkeypatch.setattr(
        keyboard, "run_adb_shell", lambda *a: keyboard.TAKTIK_KEYBOARD_IME
    )
    monkeypatch.setattr(keyboard, "select_taktik_keyboard", lambda *a: True)
    monkeypatch.setattr(keyboard, "wait_until_bound", lambda *a: None)
    monkeypatch.setattr(keyboard, "restore_original_keyboard", lambda *a: True)

    def clear(*args):
        replay.query = ""
        return True

    def type_text(serial, value, **kwargs):
        replay.query += value
        return True

    monkeypatch.setattr(keyboard, "clear_text_with_taktik_keyboard", clear)
    monkeypatch.setattr(keyboard, "type_text_human", type_text)
    return replay


def test_search_starts_from_the_top_bar_button_labelled_search(search):
    browser = FacebookBrowser(search.phone, {"search"})
    browser.start(ACCOUNT, "search", "astronomy", search_tab="reels")
    assert "Search" in search.taps and "Search Facebook" not in search.taps
    assert search.screen == "galaxy-a06/search-results-reels"
    assert browser.observe().workflow == "search"


def test_search_types_while_the_cursor_handle_has_its_own_window(search):
    search.entry = "galaxy-a06/search-handle-window"
    search.transitions["galaxy-a06/home-top", "Search"] = search.entry
    assert read_screen(xml(search.entry), SIZE).kind == "search_entry"
    browser = FacebookBrowser(search.phone, {"search"})
    browser.start(ACCOUNT, "search", "astronomy", search_tab="reels")
    assert "Search" in search.taps and "Search Facebook" not in search.taps
    assert search.screen == "galaxy-a06/search-results-reels"
    assert browser.observe().workflow == "search"


def test_comments_open_through_the_count_not_the_composer_button(a06):
    a06.screens["counts-home"] = with_tabs("feed-scrolled-4")
    a06.transitions["galaxy-a06/own-profile-top", "Home, tab 1 of 6"] = "counts-home"
    a06.transitions["galaxy-a06/own-profile-top", "All, 1 of 3"] = "counts-home"
    a06.transitions["counts-home", "2.4K comments"] = (
        "galaxy-a06/comments-feed-photo-no-keyboard"
    )
    a06.transitions["galaxy-a06/comments-feed-photo-no-keyboard", "Close"] = (
        "counts-home"
    )
    browser = FacebookBrowser(a06.phone, {"home"})
    browser.start(ACCOUNT, "home")
    source = browser.observe()
    assert source.author_display_name == "Context Corner"
    a06.taps.clear()
    report = browser.inspect_thread(source, max_scrolls=0)
    assert a06.taps == ["2.4K comments", "Close"]
    assert [c["author_display_name"] for c in report["comments"]] == [
        "Ron Seymor",
        "Brian Flahive",
        "Marta Camargo",
        "Selvan Kugan",
    ]
    assert report["source_key"] == source.source_key
    assert browser.observe(previous=source).identity == source.identity


VERIFICATION = [f"galaxy-a06/account-verification-{i}" for i in range(6)]


def test_account_verification_waits_for_settings_at_rest_before_scrolling(a06):
    """Captured verification frames; the sliding frame comes from another run (synthetic order)."""
    profile, opening, *settings = VERIFICATION
    a06.transitions["galaxy-a06/home-top", "Profile, tab 4 of 6"] = profile
    a06.transitions[profile, "Profile, tab 4 of 6"] = profile
    a06.transitions[settings[-1], "Back"] = profile
    a06.transitions[profile, "Home, tab 1 of 6"] = "galaxy-a06/home-top"
    a06.transitions[profile, "All, 1 of 3"] = "galaxy-a06/home-top"
    arriving = ["galaxy-a06/own-settings-sliding-in", opening]
    read_at_gesture = []

    def open_settings():
        a06.screen = settings[0]

    a06.transitions[profile, "More profile settings"] = open_settings
    original = a06.dump_hierarchy

    def read():
        if a06.screen == settings[0] and arriving:
            return xml(arriving.pop(0))
        return original()

    a06.dump_hierarchy = read
    scrolls = iter(settings[1:])

    def swipe(points, duration):
        read_at_gesture.append(a06.screen)
        a06.gestures.append(points)
        a06.screen = next(scrolls)

    a06.swipe_points = swipe
    browser = FacebookBrowser(a06.phone, {"home"})
    browser.start(ACCOUNT, "home")
    assert browser.browsing_valid
    assert read_at_gesture == settings[:3]


def lagging(name, travel):
    """Synthetic: a captured feed screen whose list moved only `travel` pixels further, as it
    does when a swipe reaches the end of what Facebook has loaded."""
    root = etree.fromstring(xml("galaxy-a06/" + name).encode())
    facebook = next(w for w in root if w.get("package") == "com.facebook.katana")
    for node in facebook.iter("node"):
        left, top, right, bottom = map(
            int, node.get("bounds").replace("][", ",").strip("[]").split(",")
        )
        if top > 43:
            node.set(
                "bounds", f"[{left},{max(43, top - travel)}][{right},{bottom - travel}]"
            )
    return etree.tostring(root, encoding="unicode")


def test_a_swipe_that_stalls_at_the_loaded_end_waits_before_the_next(a06):
    a06.screens["galaxy-a06/home-feed"] = with_tabs("feed-swipe-0")
    a06.screens["galaxy-a06/stalled"] = lagging("feed-swipe-1", 20)
    for tab in ("Home, tab 1 of 6", "All, 1 of 3"):
        a06.transitions["galaxy-a06/own-profile-top", tab] = "galaxy-a06/home-feed"
    swipes = iter(
        ["galaxy-a06/feed-swipe-1", "galaxy-a06/stalled", "galaxy-a06/feed-swipe-2"]
        + ["galaxy-a06/feed-swipe-3"]
    )
    swiped_at = []

    def swipe(points, duration):
        swiped_at.append((a06.screen, a06.now))
        a06.gestures.append(points)
        a06.screen = next(swipes)

    browser = FacebookBrowser(a06.phone, {"home"})
    browser.start(ACCOUNT, "home")
    a06.swipe_points = swipe
    assert browser.observe().author_display_name == "Roya News English"
    browser.advance()
    assert browser.observe().author_display_name == "Nick Raley"
    # How long each screen a swipe landed on stayed before the next swipe.
    pauses = {screen: later - now for (_, now), (screen, later) in pairwise(swiped_at)}
    assert pauses["galaxy-a06/stalled"] >= 3
    assert pauses["galaxy-a06/feed-swipe-1"] < 3
    assert pauses["galaxy-a06/feed-swipe-2"] < 3


def test_startup_launches_a_fresh_facebook_so_home_opens_at_its_head(a06):
    """A resumed Facebook reopens mid-feed (captured: home-reopened-midfeed), where no post can
    prove Home; startup stops the app first so it opens Home at the top."""
    a06.screen = "galaxy-a06/home-reopened-midfeed"
    original = a06.app_stop

    def app_stop(package):
        original(package)
        a06.screen = "galaxy-a06/home-top"

    a06.app_stop = app_stop
    browser = FacebookBrowser(a06.phone, {"home"})
    browser.start(ACCOUNT, "home")
    assert browser.browsing_valid
    assert a06.lifecycle[:2] == [
        ("stop", "com.facebook.katana"),
        ("start", "com.facebook.katana"),
    ]
    assert a06.taps[0] == "Profile, tab 4 of 6"


def test_a_workflow_switch_launches_the_facebook_its_session_started(search):
    """Only a browser's first start stops Facebook; a switch finds browsing where it left it."""
    browser = FacebookBrowser(search.phone, {"home", "search"})
    browser.start(ACCOUNT, "home")
    browser.transition("search", "astronomy", search_tab="reels")
    assert browser.observe().workflow == "search"
    assert search.lifecycle == [
        ("stop", "com.facebook.katana"),
        ("start", "com.facebook.katana"),
        ("start", "com.facebook.katana"),
    ]


THREADS = [f"feed-threads-promotion-{i}" for i in range(3)]


def test_threads_promotion_is_a_known_module_that_proves_movement():
    promotion = ("threads_promotion", "Fixture, discover new threads")
    reads = [screen(name) for name in THREADS]
    for read in reads:
        assert promotion in [m.key for m in read.navigation_modules]
    # The last read has no post with an author; set the source's tail aside too, and only the
    # promotion shows the feed moved.
    assert not any(p.author_display_name for p in reads[2].posts)
    alone = [
        replace(
            read,
            navigation_modules=tuple(
                m for m in read.navigation_modules if m.key == promotion
            ),
        )
        for read in reads
    ]
    assert [motion(a, b) for a, b in pairwise(alone)] == [-23.0, -25.0]


def test_a_discover_threads_title_off_the_options_line_is_no_module():
    root = etree.fromstring(xml("galaxy-a06/" + THREADS[0]).encode())
    title = root.xpath('.//*[@content-desc="Fixture, discover new threads"]')[0]
    title.set("bounds", "[66,1400][396,1436]")
    read = read_screen(etree.tostring(root, encoding="unicode"), SIZE)
    assert not [m for m in read.navigation_modules if m.key[0] == "threads_promotion"]


# Captured advances from a photo post too tall to show its header beside a successor. Below it a
# row holding only post options and Hide never rendered, so the captures end without a successor.
TALL = {
    "counts-row": [f"feed-tall-photo-{i}" for i in range(9)],
    "count-buttons": [f"feed-tall-photo-count-buttons-{i}" for i in range(7)],
}


def advancing(a06, frames):
    """Start Home on the first frame, then land each swipe on the next one until they run out.

    Returns the browser and the distance each swipe asked for."""
    first, *rest = frames
    home = xml("galaxy-a06/" + first)
    a06.screens["tall-home"] = (
        home if screen(first).kind == "home" else with_tabs(first)
    )
    for tab in ("Home, tab 1 of 6", "All, 1 of 3"):
        a06.transitions["galaxy-a06/own-profile-top", tab] = "tall-home"
    browser = FacebookBrowser(a06.phone, {"home"})
    browser.start(ACCOUNT, "home")
    landings = iter(rest)
    distances = []

    def swipe(points, duration):
        distances.append(points[0][1] - points[-1][1])
        landing = next(landings, None)
        if landing is None:
            raise KeyboardInterrupt("end of captured evidence")
        a06.screen = "galaxy-a06/" + landing

    a06.swipe_points = swipe
    return browser, distances


@pytest.mark.parametrize("layout", TALL)
def test_advance_passes_a_post_taller_than_the_room_beside_its_header(a06, layout):
    frames = TALL[layout]
    browser, distances = advancing(a06, frames)
    with pytest.raises(KeyboardInterrupt, match="end of captured evidence"):
        browser.advance()
    # Every captured swipe proved movement, the last after the header had gone and only the
    # source's body and the counts and actions closing its card remained.
    assert len(distances) == len(frames)
    last = screen(frames[-1])
    assert not last.posts
    assert [m.key[0] for m in last.navigation_modules] == ["post_body", "post_tail"]
    # Once the header reached the top, the drag kept those instead of creeping at the minimum:
    # the last swipes asked for the same full step as the first.
    assert distances[-3:] == [distances[0]] * 3
    assert distances[0] > _minimum_controlled_travel(SIZE[1])


@pytest.mark.parametrize("media", ["Reel", "Play video"])
def test_a_card_whose_media_plays_offers_no_tail(media):
    """Synthetic: the captured headerless photo card with its photo labelled as playing media,
    which can change height and carry the rows below it without a scroll."""
    tall = xml("galaxy-a06/" + TALL["counts-row"][-1])
    assert [m.key[0] for m in read_screen(tall, SIZE).navigation_modules] == [
        "post_body",
        "post_tail",
    ]
    playing = tall.replace('content-desc="Photo"', f'content-desc="{media}"')
    assert not read_screen(playing, SIZE).navigation_modules


@pytest.mark.parametrize("contradiction", ["author", "caption"])
def test_a_tail_under_a_contradicting_post_stops_advance(a06, contradiction):
    frames = TALL["counts-row"]
    # Frame 7 still reads the source's card, its header clipped, above its tail.
    old, new = {
        "author": ("Anonymous", "Other Author"),
        "caption": ("Harrison Ford called Trump", "Somebody else called Trump"),
    }[contradiction]
    a06.screens["galaxy-a06/" + frames[7]] = xml("galaxy-a06/" + frames[7]).replace(
        old, new
    )
    browser, distances = advancing(a06, frames)
    with pytest.raises(InteractionError, match="context was lost"):
        browser.advance()
    assert len(distances) == 7
    assert not browser.browsing_valid


def tail_only(read):
    """The read with only the counts and actions closing a card left as evidence."""
    return replace(
        read,
        posts=(),
        navigation_modules=tuple(
            m for m in read.navigation_modules if m.key[0] == "post_tail"
        ),
    )


def test_changed_counts_cannot_prove_a_headerless_tail_moved():
    *_, before, after = TALL["counts-row"]
    recounted = xml("galaxy-a06/" + after).replace("295 comments", "296 comments")
    assert motion(tail_only(screen(before)), tail_only(screen(after))) == -25.0
    assert (
        motion(tail_only(screen(before)), tail_only(read_screen(recounted, SIZE)))
        is None
    )


# Captured advances where the source's header reaches the top while its successor shows little
# more than its name: a photo post with an interest prompt above its counts, then a Reel post.
# The A06 lays each caption out one pixel above its media; together they still prove movement.
HANDOVER = {
    "photo": [f"feed-handover-photo-{i}" for i in range(6)],
    "reel": [f"feed-handover-reel-{i}" for i in range(5)],
}


@pytest.mark.parametrize("card", HANDOVER)
def test_advance_proves_movement_after_the_source_header_leaves_the_top(a06, card):
    frames = HANDOVER[card]
    browser, distances = advancing(a06, frames)
    with pytest.raises(KeyboardInterrupt, match="end of captured evidence"):
        browser.advance()
    assert len(distances) == len(frames)
    # No post is read for the source any more, and the successor has only begun to show.
    assert [p.observable for p in screen(frames[-1]).posts] == [False]


# Captured: below the source, the next post shows its name and audience, then its caption.
REVEALED = [f"feed-revealed-successor-{i}" for i in range(4)]


def entering_alone(index, change=None):
    """Synthetic: a capture with the source's card gone, so only the post entering from below can
    show the feed moved; `change` rewrites one of that post's fields."""
    root = etree.fromstring(xml("galaxy-a06/" + REVEALED[index]).encode())
    menu = root.xpath('.//*[@content-desc="More options for Jessica Parson’s post"]')[0]
    card = next(
        node
        for node in menu.iterancestors()
        if node.getparent().get("class") == "androidx.recyclerview.widget.RecyclerView"
    )
    card.getparent().remove(card)
    text = etree.tostring(root, encoding="unicode")
    return text.replace(*change) if change else text


def advancing_into(a06, index, change=None):
    """Advance from the source through the captures, the last with only the entering post."""
    a06.screens["galaxy-a06/entering-alone"] = entering_alone(index, change)
    return advancing(a06, [*REVEALED[:index], "entering-alone"])


def test_a_post_revealing_its_header_from_below_proves_movement(a06):
    # Its caption appears in the last capture: the name and audience it showed before prove it.
    browser, distances = advancing_into(a06, 2)
    assert browser.observe().author_display_name == "Jessica Parson"
    with pytest.raises(KeyboardInterrupt, match="end of captured evidence"):
        browser.advance()
    assert len(distances) == 3


@pytest.mark.parametrize(
    "index,change",
    [
        (2, ("T.j. OBrien", "Other Author")),
        (2, ("18h•Shared with: Public", "19h•Shared with: Public")),
        (3, ("Disgusting!!!", "Delightful!!!")),
    ],
    ids=["author", "audience", "caption"],
)
def test_a_post_whose_header_changes_from_below_stops_advance(a06, index, change):
    browser, distances = advancing_into(a06, index, change)
    with pytest.raises(InteractionError, match="context was lost"):
        browser.advance()
    assert len(distances) == index
    assert not browser.browsing_valid


def visiting_reel(search):
    browser = FacebookBrowser(search.phone, {"search"})
    browser.start(ACCOUNT, "search", "astronomy", search_tab="reels")
    grid = search.screen
    player = "galaxy-a06/search-reel-opened"
    source = browser.browser.observe()
    search.transitions[grid, source.scroll_surface.label] = player
    search.returns[player] = grid
    search.taps.clear()
    return browser, browser.observe()


@pytest.fixture
def reel_visit(search):
    return visiting_reel(search)


def test_search_player_uses_caption_button_below_separate_title():
    player = xml("galaxy-a06/search-reel-opened")
    titled = player.replace("Travel across", "Separate title&#10;Travel across", 1)
    original = read_screen(player, SIZE)
    assert read_screen(titled, SIZE).posts == original.posts
    unrelated = titled.replace("Separate title&#10;", "Different ")
    assert read_screen(unrelated, SIZE).kind != "search_player"


def test_search_player_with_profile_shortcut_and_no_related_reels_bar():
    player = xml("galaxy-a06/search-reel-opened")
    shortcut = player.replace("Find related reels", "Navigate to your Reels profile")
    assert read_screen(shortcut, SIZE).kind == "search_player"
    missing = shortcut.replace("Navigate to your Reels profile", "More")
    assert read_screen(missing, SIZE).kind != "search_player"


@pytest.mark.parametrize("seconds", [0, 6])
def test_watch_selected_search_reel_and_return(search, reel_visit, seconds):
    from PIL import Image

    browser, item = reel_visit
    colors = iter(("black", "white", "black"))

    def frame():
        assert search.screen.endswith("search-reel-opened")
        return Image.new("RGB", SIZE, next(colors))

    search.screenshot = frame
    start = search.now
    if seconds:
        browser.watch_search_reel(item, seconds=seconds)
    else:
        browser.act("watch", item)
    assert search.now - start >= 1 + seconds
    assert len(search.taps) == 1
    assert browser.observe().identity == item.identity
    browser.advance()
    assert browser.observe().identity != item.identity


def test_watch_a_search_reel_whose_preview_is_cut_inside_a_letter(search):
    """Facebook cuts a preview at a byte, and draws "?" for the part left of a Hebrew letter."""
    from PIL import Image

    grid = "galaxy-a06/search-results-reels"
    search.screens[grid] = xml(grid).replace("…", "?…")
    browser, item = visiting_reel(search)
    assert item.caption.replace("\u2060", "").strip().endswith("?…")
    colors = iter(("black", "white", "black"))
    search.screenshot = lambda: Image.new("RGB", SIZE, next(colors))
    browser.act("watch", item)
    assert browser.observe().identity == item.identity


def test_watch_static_search_reel_does_not_succeed(search, reel_visit):
    browser, item = reel_visit
    with pytest.raises(InteractionError, match="motion") as error:
        browser.act("watch", item)
    assert error.value.result.status == Status.UNSUPPORTED
    assert browser.browsing_valid
    assert browser.observe().identity == item.identity
    assert search.screen.endswith("search-results-reels")
    assert len(search.taps) == 1


@pytest.mark.parametrize("wrong_author", [True, False])
def test_wrong_search_reel_refused(search, reel_visit, wrong_author):
    browser, item = reel_visit
    player = "galaxy-a06/search-reel-opened"
    search.screens[player] = xml(player).replace(
        item.author_display_name if wrong_author else item.caption[:15],
        "Another creator",
    )
    search.screenshot = lambda: pytest.fail("An unattributed player cannot be sampled.")
    with pytest.raises(InteractionError, match="attribute") as error:
        browser.watch_search_reel(item, seconds=6)
    assert error.value.result.status == Status.UNSUPPORTED
    assert len(search.taps) == 1
    assert browser.browsing_valid
    assert browser.observe().identity == item.identity
    browser.advance()
    assert browser.observe().identity != item.identity


@pytest.mark.parametrize("change", ["source", "position", "query", "tab"])
def test_unattributed_player_cannot_resume_on_changed_grid(search, reel_visit, change):
    browser, item = reel_visit
    player = "galaxy-a06/search-reel-opened"
    search.screens[player] = xml(player).replace(item.caption[:15], "Other caption")
    grid = xml(search.screen)
    if change == "source":
        grid = grid.replace(item.author_display_name, "Other creator")
    elif change == "position":
        grid = grid.replace("[8,225][356,844]", "[8,226][356,845]")
        moved = read_screen(grid, SIZE).posts[0]
        source = browser.browser.observe()
        assert moved.content_key == source.content_key and moved.bounds != source.bounds
    elif change == "query":
        grid = grid.replace("astronomy", "chemistry")
    else:
        grid = xml("galaxy-a06/search-results-default")
    search.returns[player] = "different-grid"
    search.screens["different-grid"] = grid
    with pytest.raises(InteractionError, match="unconfirmed") as error:
        browser.act("watch", item)
    assert search.screen == "different-grid"
    assert error.value.result.status == Status.UNCERTAIN
    assert not browser.browsing_valid


def test_unrecognized_screen_does_not_receive_back(search, reel_visit):
    browser, item = reel_visit
    player = "galaxy-a06/search-reel-opened"
    search.screens[player] = xml("galaxy-a06/home-top")
    with pytest.raises(InteractionError, match="opened search Reel") as error:
        browser.act("watch", item)
    assert search.screen == player
    assert error.value.result.status == Status.UNCERTAIN
    assert not browser.browsing_valid


def test_search_reel_refuses_changed_return_grid(search, reel_visit):
    from PIL import Image

    browser, item = reel_visit
    grid = search.screen
    colors = iter(("black", "white", "black"))

    def frame():
        search.screens[grid] = xml(grid).replace(item.author_display_name, "Changed")
        return Image.new("RGB", SIZE, next(colors))

    search.screenshot = frame
    with pytest.raises(InteractionError, match="occurrence changed"):
        browser.act("watch", item)
    assert not browser.browsing_valid
    assert len(search.taps) == 1


def test_skipping_search_reel_leaves_grid_alone(search, reel_visit):
    browser, item = reel_visit
    browser.act("skip", item)
    assert not search.taps
    assert browser.observe().identity == item.identity


def test_second_search_tile_cannot_use_first_reel_playback(search, reel_visit):
    browser, first = reel_visit
    browser.advance()
    second = browser.observe()
    assert second.author_display_name != first.author_display_name
    label = browser.browser.observe().scroll_surface.label
    search.transitions[search.screen, label] = "galaxy-a06/search-reel-opened"
    with pytest.raises(InteractionError, match="attribute") as error:
        browser.act("watch", second)
    assert error.value.result.status == Status.UNSUPPORTED
    assert search.taps == [label]
    assert browser.browsing_valid
    assert browser.observe().identity == second.identity
