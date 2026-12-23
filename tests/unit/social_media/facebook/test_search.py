"""Scoped native typing through Phone with simulated Android/IME transport."""

import pytest
from lxml import etree
from unit.social_media.facebook.replay import Replay, xml
from unit.social_media.facebook.test_browser import ACCOUNT

from taktik.core.shared.input import taktik_keyboard as keyboard
from taktik.core.shared.phone_interaction import InteractionError
from taktik.core.shared.ui.geometry import bounds
from taktik.core.social_media.facebook.services.browsing import FacebookBrowser


class SearchReplay(Replay):
    def __init__(self):
        super().__init__()
        self.query = "Search"
        self.submissions = []
        self.restored = False
        self.transitions["home", "Search Facebook"] = "search-entry"
        self.transitions["search-entry", "Search"] = lambda: None
        root = etree.fromstring(xml("search-all").encode())
        reel_tab = root.xpath(
            './/*[@class="android.widget.TabWidget" and starts-with(@content-desc,"Reels search results,")]'
        )[0].get("content-desc")
        self.transitions["search-all", reel_tab] = "search-reels"
        self.returns.update(
            {s: "home" for s in ["search-entry", "search-all", "search-reels"]}
        )

    def dump_hierarchy(self):
        value = super().dump_hierarchy()
        if self.screen.startswith("search"):
            root = etree.fromstring(value.encode())
            root.xpath('.//*[@class="android.widget.EditText"]')[0].set(
                "text", self.query
            )
            return etree.tostring(root, encoding="unicode")
        return value

    def press(self, key):
        if key == "enter":
            self.submissions.append(self.query)
            self.screen = "search-all"
        else:
            super().press(key)

    def click(self, x, y):
        if self.screen == "search-entry":
            self.transitions[self.screen, self.query or "Search"] = lambda: None
        super().click(x, y)


@pytest.fixture
def search(monkeypatch):
    monkeypatch.setattr("taktik.core.shared.device.facade.time.sleep", lambda _: None)
    replay = SearchReplay()
    monkeypatch.setattr(
        keyboard, "run_adb_shell", lambda *a: keyboard.TAKTIK_KEYBOARD_IME
    )
    monkeypatch.setattr(keyboard, "select_taktik_keyboard", lambda *a: True)
    monkeypatch.setattr(keyboard, "wait_until_bound", lambda *a: None)

    def clear(*args):
        replay.query = ""
        return True

    def type_text(serial, value, **kwargs):
        replay.query += value
        return True

    def restore(*args):
        replay.restored = True
        return True

    monkeypatch.setattr(keyboard, "clear_text_with_taktik_keyboard", clear)
    monkeypatch.setattr(keyboard, "type_text_human", type_text)
    monkeypatch.setattr(keyboard, "restore_original_keyboard", restore)
    return replay, FacebookBrowser(replay.phone, {"home", "search"})


def test_search_unicode_replacement_category_and_multiple_observations(search):
    replay, browser = search
    for query in ["astronomy", "חלל and étoiles 🪐"]:
        if replay.submissions:
            browser.transition("search", query, search_tab="reels")
        else:
            browser.start(ACCOUNT, "search", query, search_tab="reels")
        source = browser.observe()
        assert source.post_context["search_query"] == query
        assert source.post_context["search_tab"] == "reels"
        for _ in range(3):
            browser.advance()
        assert browser.observe().identity != source.identity
    assert replay.submissions == ["astronomy", "חלל and étoiles 🪐"]
    replay.phone.close().require()
    assert replay.restored


def redisplay_results_query(replay, monkeypatch, displayed):
    original = replay.dump_hierarchy

    def hierarchy():
        value = original()
        if replay.screen not in {"search-all", "search-reels"}:
            return value
        root = etree.fromstring(value.encode())
        root.xpath('.//*[@class="android.widget.EditText"]')[0].set(
            "text", displayed(replay.query)
        )
        return etree.tostring(root, encoding="unicode")

    monkeypatch.setattr(replay, "dump_hierarchy", hierarchy)


@pytest.mark.parametrize("displayed", [str.lower, str.upper])
def test_search_accepts_results_that_redisplay_the_query_in_another_case(
    search, monkeypatch, displayed
):
    replay, browser = search
    redisplay_results_query(replay, monkeypatch, displayed)
    query = "Singapore Étoiles"
    browser.start(ACCOUNT, "search", query, search_tab="reels")
    source = browser.observe()
    for _ in range(3):
        browser.advance()
    successor = browser.observe()
    assert successor.identity != source.identity
    assert source.post_context["search_query"] == query
    assert successor.post_context["search_query"] == query
    assert replay.submissions == [query]
    replay.phone.close().require()
    assert replay.restored


@pytest.mark.parametrize(
    "displayed",
    [lambda q: q.lower()[:-1], lambda q: q + "s", lambda q: q.replace(" ", "  ")],
    ids=["missing-character", "extra-character", "extra-space"],
)
def test_search_refuses_results_whose_query_differs_beyond_case(
    search, monkeypatch, displayed
):
    replay, browser = search
    redisplay_results_query(replay, monkeypatch, displayed)
    with pytest.raises(InteractionError, match="submitted search query"):
        browser.start(ACCOUNT, "search", "Singapore Étoiles", search_tab="reels")
    assert not browser.browsing_valid
    replay.phone.close().require()
    assert replay.restored


def test_unavailable_posts_category_is_not_substituted_with_all(search):
    replay, browser = search
    with pytest.raises(InteractionError, match="Posts"):
        browser.start(ACCOUNT, "search", "astronomy")
    assert replay.screen == "search-all"
    assert not browser.browsing_valid
    replay.phone.close().require()
    assert replay.restored


def test_readback_mismatch_does_not_submit(search, monkeypatch):
    replay, browser = search
    monkeypatch.setattr(keyboard, "type_text_human", lambda *a, **kw: True)
    with pytest.raises(InteractionError, match="exact requested text"):
        browser.start(ACCOUNT, "search", "astronomy", search_tab="reels")
    assert not replay.submissions
    assert not browser.browsing_valid
    replay.phone.close().require()
    assert replay.restored


@pytest.mark.parametrize("query", ["astronomy", "a"])
def test_captured_native_focus_loss_stops_typing_and_submission(
    search, monkeypatch, query
):
    replay, browser = search
    original = replay.dump_hierarchy
    original_click = replay.click
    chunks = []
    field_taps = []

    def click(x, y):
        if replay.screen == "search-entry":
            field_taps.append((x, y))
            return
        original_click(x, y)

    def hierarchy():
        if replay.screen == "search-entry":
            return xml("search-focus-lost" if chunks else "search-focus-before")
        return original()

    def type_text(serial, value, **kwargs):
        chunks.append(value)
        return True

    monkeypatch.setattr(replay, "dump_hierarchy", hierarchy)
    monkeypatch.setattr(replay, "click", click)
    monkeypatch.setattr(keyboard, "type_text_human", type_text)
    browser.start(ACCOUNT, "home")
    with pytest.raises(InteractionError, match="did not receive focus"):
        browser.transition("search", query, search_tab="reels")
    assert chunks == [query[:8]]
    assert len(field_taps) == 2
    assert not replay.submissions
    assert not browser.browsing_valid
    replay.phone.close().require()
    assert replay.restored


@pytest.mark.parametrize("loading_reads", [1, 100])
def test_search_waits_for_results_before_framing(search, monkeypatch, loading_reads):
    replay, browser = search
    original = replay.dump_hierarchy
    reads = 0

    def delayed_results():
        nonlocal reads
        if replay.screen == "search-reels":
            reads += 1
            if reads <= loading_reads:
                return xml("search-reels-loading")
        return original()

    monkeypatch.setattr(replay, "dump_hierarchy", delayed_results)
    if loading_reads == 1:
        browser.start(ACCOUNT, "search", "astronomy", search_tab="reels")
        assert browser.observe().author_display_name == "Reel Author A"
        assert reads > loading_reads
    else:
        with pytest.raises(InteractionError, match="search results"):
            browser.start(ACCOUNT, "search", "astronomy", search_tab="reels")
        assert not browser.browsing_valid
    assert not replay.gestures[1:]  # Account enrollment alone scrolls Profile Settings.
    replay.phone.close().require()
    assert replay.restored


def test_search_scrolls_result_cards_to_an_independently_verified_successor(search):
    replay, browser = search
    root = etree.fromstring(xml("search-reels").encode())
    cards = root.xpath('.//*[starts-with(@content-desc,"Reel by ")]')
    for card in cards:
        for node in card.getparent().getparent().iter("node"):
            rect = bounds(node)
            if rect:
                node.set(
                    "bounds", f"[{rect[0]},{rect[1] - 200}][{rect[2]},{rect[3] - 200}]"
                )
    new_card = etree.fromstring(
        etree.tostring(cards[0].getparent().getparent()).replace(
            b"Reel Author A", b"Reel Author E"
        )
    )
    for node in new_card.iter("node"):
        rect = bounds(node)
        if rect:
            node.set(
                "bounds", f"[{rect[0]},{rect[1] + 1000}][{rect[2]},{rect[3] + 1000}]"
            )
    cards[0].getparent().getparent().getparent().append(new_card)
    replay.screens["search-scrolled"] = etree.tostring(root, encoding="unicode")
    replay.next_scroll = "search-scrolled"
    browser.start(ACCOUNT, "search", "astronomy", search_tab="reels")
    for _ in range(4):
        browser.advance()
    assert browser.observe().author_display_name == "Reel Author E"
    assert len(replay.gestures) == 2
    replay.phone.close().require()
    assert replay.restored


def test_search_result_scroll_surface_keeps_nested_actions_excluded():
    from taktik.core.social_media.facebook.services.browsing.navigation import (
        scroll_region,
    )
    from taktik.core.social_media.facebook.ui.screen import read_screen

    root = etree.fromstring(xml("search-reels").encode())
    card = root.xpath('.//*[starts-with(@content-desc,"Reel by ")]')[0]
    action_bounds = (50, 600, 500, 700)
    etree.SubElement(
        card,
        "node",
        package="com.facebook.katana",
        **{
            "class": "android.widget.Button",
            "text": "Share",
            "bounds": "[50,600][500,700]",
            "clickable": "true",
            "enabled": "true",
        },
    )
    screen = read_screen(etree.tostring(root), (1080, 2340))
    _, excluded = scroll_region(screen)
    assert action_bounds in excluded
    assert screen.posts[0].bounds not in excluded


def test_verified_creators_remain_separate_observable_search_results(search):
    replay, browser = search
    replay.screens["search-reels"] = xml("search-reels-verified")
    browser.start(ACCOUNT, "search", "astronomy", search_tab="reels")
    seen = []
    for author in [
        "Verified Author A",
        "Verified Author A",
        "Reel Author C",
        "Verified Author B",
    ]:
        if seen:
            browser.advance()
        source = browser.observe()
        assert source.author_display_name == author
        assert "Meta Verified" not in source.caption
        seen.append(source.source_key)
    assert len(set(seen)) == 4
    replay.phone.close().require()
    assert replay.restored


def test_search_opens_when_every_author_has_a_right_to_left_name(search):
    replay, browser = search
    replay.screens["search-reels"] = xml("search-reels-rtl-authors")
    browser.start(ACCOUNT, "search", "astronomy", search_tab="reels")
    results = [browser.observe()]
    for _ in range(3):
        browser.advance()
        results.append(browser.observe())
    assert [r.author_display_name for r in results] == [
        "מקור בדיקה",
        "מקור בדיקה",
        "יוצר בדיקה",
        "ערוץ בדיקה 99",
    ]
    assert len({r.source_key for r in results}) == 4
    replay.phone.close().require()
    assert replay.restored


def test_search_selects_taktik_keyboard_before_opening_the_focused_search_field(
    search, monkeypatch
):
    replay, browser = search
    screens_at_selection = []

    def select(serial):
        screens_at_selection.append(replay.screen)
        return True

    monkeypatch.setattr(keyboard, "select_taktik_keyboard", select)
    browser.start(ACCOUNT, "search", "astronomy", search_tab="reels")
    assert screens_at_selection[0] == "home"
    replay.phone.close().require()
    assert replay.restored
