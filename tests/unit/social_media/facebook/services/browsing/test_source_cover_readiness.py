"""Captured shade continuation through public Browser and real Phone transport.

Account startup, clocks and delivery scheduling are simulated.
The native cleanup continuation is a replay, not a successful physical observation.
"""

from copy import deepcopy

import pytest
from lxml import etree
from unit.social_media.facebook import test_search
from unit.social_media.facebook.replay import Replay, xml
from unit.social_media.facebook.test_browser import ACCOUNT
from unit.social_media.facebook.test_observation_overlays import captured_sequence

from taktik.core.shared.phone_interaction import (
    InteractionCancelled,
    InteractionError,
    SessionExpired,
)
from taktik.core.shared.ui.geometry import bounds
from taktik.core.social_media.facebook.services.browsing import FacebookBrowser
from taktik.core.social_media.facebook.services.browsing.navigation import ATTEMPTS
from taktik.core.social_media.facebook.ui.screen import read_screen

search = test_search.search


@pytest.fixture
def running(monkeypatch):
    monkeypatch.setattr("taktik.core.shared.device.facade.time.sleep", lambda _: None)
    replay = Replay()
    replay.screens["home"] = xml("home-before-shade")
    browser = FacebookBrowser(replay.phone, {"home"})
    browser.start(ACCOUNT, "home")
    source = browser.observe()
    replay.taps.clear()
    replay.gestures.clear()
    yield replay, browser, source
    replay.phone.close().require()


@pytest.mark.parametrize("first", ["system-shade-only", "home-beneath-shade"])
def test_captured_full_cover_continuation_requires_fresh_original_source(
    running, first
):
    replay, browser, source = running
    reads = captured_sequence(
        replay, [xml(first), xml("home-beneath-shade"), xml("home-after-shade")]
    )
    restored = browser.observe(previous=source)
    assert restored.identity == source.identity
    assert restored.source_key == source.source_key
    assert restored.author_display_name == source.author_display_name
    assert restored.caption == source.caption
    assert len(reads) == 3
    assert not replay.taps and not replay.gestures
    assert browser.browsing_valid


def shade_over(raw):
    """Synthetic pairing of a native source with the captured shade window."""
    root = etree.fromstring(raw.encode())
    for window in list(root):
        if window.get("package") != "com.facebook.katana":
            root.remove(window)
    root.append(etree.fromstring(xml("system-shade-only").encode())[0])
    return etree.tostring(root, encoding="unicode")


@pytest.mark.parametrize("name", ["system-shade-only", "home-beneath-shade"])
def test_shade_never_exposes_hidden_posts_or_controls(name):
    screen = read_screen(xml(name), (1080, 2340))
    assert screen.kind == "system_cover"
    assert not screen.posts and not screen.controls and not screen.spans
    assert screen.viewport is None
    assert screen.overlays == ((0, 0, 1080, 2340),)
    assert screen.clipboard_text is None


@pytest.mark.parametrize("count", [1, ATTEMPTS - 1])
def test_last_budgeted_clear_sample_can_restore_source(running, count):
    replay, browser, source = running
    reads = captured_sequence(
        replay, [xml("system-shade-only")] * count + [xml("home-after-shade")]
    )
    assert browser.observe(previous=source).identity == source.identity
    assert len(reads) == count + 1
    assert not replay.taps and not replay.gestures


@pytest.mark.parametrize("name", ["system-shade-only", "home-beneath-shade"])
def test_persistent_shade_refuses_without_input(running, name):
    replay, browser, source = running
    reads = captured_sequence(replay, [xml(name)])
    with pytest.raises(InteractionError, match="obscured"):
        browser.observe(previous=source)
    assert len(reads) == ATTEMPTS
    assert not replay.taps and not replay.gestures
    assert not browser.browsing_valid


@pytest.mark.parametrize(
    "variant",
    [
        "malformed",
        "empty",
        "foreign",
        "hidden",
        "disabled",
        "partial",
        "panel_missing",
        "panel_duplicate",
        "child_foreign",
        "clipboard",
        "unknown",
    ],
)
def test_unknown_missing_windows_are_not_readiness(running, variant):
    replay, browser, source = running
    root = etree.fromstring(xml("system-shade-only").encode())
    window = root[0]
    if variant == "malformed":
        raw = "<hierarchy>"
    elif variant == "empty":
        raw = "<hierarchy/>"
    else:
        if variant == "foreign":
            window.set("package", "com.example.foreign")
        elif variant == "hidden":
            window.set("visible-to-user", "false")
        elif variant == "disabled":
            window.set("enabled", "false")
        elif variant == "partial":
            window.set("bounds", "[0,0][1080,500]")
        elif variant == "panel_missing":
            window.remove(
                window.xpath(
                    './*[@resource-id="com.android.systemui:id/notification_panel"]'
                )[0]
            )
        elif variant == "panel_duplicate":
            panel = './*[@resource-id="com.android.systemui:id/notification_panel"]'
            window.append(deepcopy(window.xpath(panel)[0]))
        elif variant == "child_foreign":
            window[0].set("package", "com.example.foreign")
        elif variant == "clipboard":
            window[-1].set("resource-id", "com.android.systemui:id/clipboard_ui")
        elif variant == "unknown":
            for child in list(window):
                window.remove(child)
        raw = etree.tostring(root, encoding="unicode")
    reads = captured_sequence(replay, [raw, xml("home-after-shade")])
    with pytest.raises(InteractionError):
        browser.observe(previous=source)
    assert len(reads) == 1
    assert not replay.taps and not replay.gestures
    assert not browser.browsing_valid


@pytest.mark.parametrize("when", ["covered", "clear"])
@pytest.mark.parametrize(
    "change",
    [
        "creator",
        "caption",
        "card_bounds",
        "author_bounds",
        "media_bounds",
        "viewport",
        "missing_source",
        "duplicate_source",
    ],
)
def test_known_source_contradiction_refuses_on_its_first_sample(running, when, change):
    replay, browser, source = running
    raw = xml("home-after-shade")
    root = etree.fromstring(raw.encode())
    if change in {"creator", "caption"}:
        old, new = {
            "creator": ("Fixture Cover Creator", "Another Creator"),
            "caption": ("A captured fixture caption", "A changed fixture caption"),
        }[change]
        assert old in raw
        raw = raw.replace(old, new)
    elif change == "card_bounds":
        raw = raw.replace("[0,798][1080,2340]", "[0,799][1080,2340]")
        assert (
            read_screen(raw, (1080, 2340)).posts[0].bounds
            != read_screen(xml("home-after-shade"), (1080, 2340)).posts[0].bounds
        )
    elif change == "viewport":
        raw = raw.replace(",2186]", ",2185]")
        assert (
            read_screen(raw, (1080, 2340)).viewport
            != read_screen(xml("home-after-shade"), (1080, 2340)).viewport
        )
    else:
        card = root.xpath('.//*[@bounds="[0,798][1080,2340]"]')[0]
        if change == "missing_source":
            card.getparent().remove(card)
        elif change == "duplicate_source":
            card.getparent().append(deepcopy(card))
        else:
            screen = read_screen(raw, (1080, 2340))
            post = screen.posts[0]
            if change == "card_bounds":
                target = card
            elif change == "viewport":
                target = root.xpath('.//*[@resource-id="android:id/content"]')[0]
            else:
                rect = (
                    post.author.bounds
                    if change == "author_bounds"
                    else post.media[0].bounds
                )
                value = f"[{rect[0]},{rect[1]}][{rect[2]},{rect[3]}]"
                target = root.xpath(".//*[@bounds=$value]", value=value)[0]
            left, top, right, bottom = bounds(target)
            target.set("bounds", f"[{left},{top + 1}][{right},{bottom}]")
        raw = etree.tostring(root, encoding="unicode")
    if when == "covered":
        raw = shade_over(raw)
    reads = captured_sequence(
        replay, [xml("system-shade-only"), raw, xml("home-after-shade")]
    )
    with pytest.raises(InteractionError):
        browser.observe(previous=source)
    assert len(reads) == 2
    assert not replay.taps and not replay.gestures
    assert not browser.browsing_valid


@pytest.mark.parametrize(
    "name", ["menu", "own-profile", "own-settings-link", "search-all", "reels"]
)
@pytest.mark.parametrize("covered", [True, False])
def test_changed_account_or_workflow_context_is_immediately_refused(
    running, name, covered
):
    replay, browser, source = running
    raw = shade_over(xml(name)) if covered else xml(name)
    reads = captured_sequence(
        replay, [xml("system-shade-only"), raw, xml("home-after-shade")]
    )
    with pytest.raises(InteractionError):
        browser.observe(previous=source)
    assert len(reads) == 2
    assert not replay.taps and not replay.gestures
    assert not browser.browsing_valid


@pytest.mark.parametrize("event", ["cancel", "deadline", "foreground", "version"])
def test_cover_wait_preserves_interruptions_and_permanent_version_refusal(
    running, event
):
    replay, browser, source = running
    reads = captured_sequence(
        replay, [xml("system-shade-only"), xml("home-after-shade")]
    )
    original = replay.phone.wait

    def interrupt(*args, **kwargs):
        if event == "cancel":
            replay.phone.configure(cancelled=lambda: True)
        elif event == "deadline":
            replay.phone.configure(deadline=replay.now)
        elif event == "foreground":
            replay.foreground = lambda: "com.android.launcher3"
        else:
            replay.version_code += 1
        return original(*args, **kwargs)

    replay.phone.wait = interrupt
    expected = {"cancel": InteractionCancelled, "deadline": SessionExpired}.get(
        event, InteractionError
    )
    with pytest.raises(expected):
        browser.observe(previous=source)
    assert len(reads) == 1
    assert not replay.taps and not replay.gestures
    assert not browser.browsing_valid
    if event == "version":
        replay.version_code -= 1
        with pytest.raises(InteractionError, match="close the session"):
            browser.recover()
        assert len(reads) == 1


@pytest.mark.parametrize("covered", [True, False])
@pytest.mark.parametrize("change", ["query", "category"])
def test_search_cover_refuses_changed_query_or_category(search, covered, change):
    replay, browser = search
    try:
        browser.start(ACCOUNT, "search", "חלל and étoiles 🪐", search_tab="reels")
        source = browser.observe()
        original = replay.dump_hierarchy()
        raw = (
            original.replace("חלל and étoiles 🪐", "different query")
            if change == "query"
            else xml("search-all")
        )
        if covered:
            raw = shade_over(raw)
        replay.taps.clear()
        replay.gestures.clear()
        reads = captured_sequence(replay, [xml("system-shade-only"), raw, original])
        with pytest.raises(InteractionError):
            browser.observe(previous=source)
        assert len(reads) == 2
        assert not replay.taps and not replay.gestures
        assert not browser.browsing_valid
    finally:
        replay.phone.close().require()


@pytest.mark.parametrize("displayed", [str, str.upper], ids=["exact", "upper-case"])
def test_search_cover_retains_unicode_query_and_occurrence(search, displayed):
    replay, browser = search
    try:
        query = "חלל and étoiles 🪐"
        browser.start(ACCOUNT, "search", query, search_tab="reels")
        source = browser.observe()
        original = replay.dump_hierarchy().replace(query, displayed(query))
        replay.taps.clear()
        replay.gestures.clear()
        reads = captured_sequence(
            replay, [xml("system-shade-only"), shade_over(original), original]
        )
        current = browser.observe(previous=source)
        assert current.identity == source.identity
        assert current.post_context["search_query"] == query
        assert len(reads) == 3
        assert not replay.taps and not replay.gestures
    finally:
        replay.phone.close().require()
