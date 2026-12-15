"""Public startup replay from session 27, with simulated account verification."""

import pytest
from unit.social_media.facebook.replay import FIXTURES, Replay
from unit.social_media.facebook.test_browser import ACCOUNT

from taktik.core.social_media.facebook.services.browsing import FacebookBrowser

HERE = FIXTURES


def test_native_blank_startup_reaches_home_without_relaunch(monkeypatch):
    monkeypatch.setattr("taktik.core.shared.device.facade.time.sleep", lambda _: None)
    replay = Replay()
    blank = (HERE / "startup-blank-shell.xml").read_text()
    home = (HERE / "startup-home-settled.xml").read_text()
    original = replay.dump_hierarchy
    reads = 0

    def read():
        nonlocal reads
        reads += 1
        if reads == 1:
            return blank
        if replay.screen == "home" and not replay.taps:
            return home
        return original()

    replay.dump_hierarchy = read
    browser = FacebookBrowser(replay.phone, {"home"})
    browser.start(ACCOUNT, "home")
    assert browser.browsing_valid
    assert browser.observe().workflow == "home"
    assert replay.launches == ["com.facebook.katana"]
    assert replay.taps[0].startswith("Profile, tab")


@pytest.fixture
def pending(monkeypatch):
    monkeypatch.setattr("taktik.core.shared.device.facade.time.sleep", lambda _: None)
    replay = Replay()
    blank = (HERE / "startup-blank-shell.xml").read_text()
    original = replay.dump_hierarchy
    replay.reads = 0

    def read():
        replay.reads += 1
        return blank if replay.reads == 1 else original()

    replay.dump_hierarchy = read
    return replay, blank


def test_blank_remains_unsupported_outside_startup(pending):
    from taktik.core.social_media.facebook.ui.screen import read_screen

    _, blank = pending
    assert read_screen(blank, (1080, 2340)).kind == "unsupported"


def test_persistent_blank_is_bounded_without_input(pending):
    from taktik.core.shared.phone_interaction import InteractionError, Status

    replay, blank = pending

    def read():
        replay.reads += 1
        assert replay.reads <= 9
        return blank

    replay.dump_hierarchy = read
    browser = FacebookBrowser(replay.phone, {"home"})
    with pytest.raises(
        InteractionError, match="Cannot return to Home from unsupported"
    ) as error:
        browser.start(ACCOUNT, "home")
    assert error.value.result.status == Status.UNSUPPORTED
    assert replay.reads == 9
    assert not replay.taps and not replay.gestures
    assert not browser.browsing_valid


@pytest.mark.parametrize(
    "change",
    [
        "login",
        "clickable",
        "long-clickable",
        "foreign-window",
        "shade",
        "duplicate-window",
        "malformed",
        "invalid-bounds",
        "hidden-label",
        "dialog",
        "foreign-child",
        "missing-status",
    ],
)
def test_unrecognized_or_actionable_layout_is_not_delayed(pending, change):
    from copy import deepcopy

    from lxml import etree

    from taktik.core.shared.phone_interaction import InteractionError

    replay, blank = pending
    root = etree.fromstring(blank.encode())
    window = root[0]
    node = window.xpath('.//*[@resource-id="android:id/content"]')[-1]
    if change == "login":
        node.set("text", "Log in")
        node.set("class", "android.widget.TextView")
    elif change in {"clickable", "long-clickable"}:
        node.set(change, "true")
    elif change == "foreign-window":
        root[1].set("package", "android")
    elif change == "shade":
        root[1].set("bounds", "[0,0][1080,2340]")
    elif change == "duplicate-window":
        root.append(deepcopy(window))
    elif change == "invalid-bounds":
        node.set("bounds", "[0,0][1080,9999]")
    elif change == "hidden-label":
        node.set("visible-to-user", "false")
        node.set("text", "Log in")
    elif change == "dialog":
        node.set("class", "android.app.Dialog")
    elif change == "foreign-child":
        node.set("package", "android")
    elif change == "missing-status":
        bar = window.xpath('.//*[@resource-id="android:id/statusBarBackground"]')[0]
        window.remove(bar)
        root.remove(root[1])
    data = (
        "<invalid"
        if change == "malformed"
        else etree.tostring(root, encoding="unicode")
    )

    def read():
        replay.reads += 1
        return data

    replay.dump_hierarchy = read
    browser = FacebookBrowser(replay.phone, {"home"})
    with pytest.raises(InteractionError, match="Cannot return to Home"):
        browser.start(ACCOUNT, "home")
    assert replay.reads == 1
    assert not replay.taps and not replay.gestures
    assert not browser.browsing_valid


@pytest.mark.parametrize("interruption", ["cancel", "deadline", "foreground"])
def test_pending_startup_honors_session_boundaries(pending, interruption):
    from taktik.core.shared.phone_interaction import (
        InteractionCancelled,
        InteractionError,
        SessionExpired,
    )

    replay, _ = pending
    original = replay.phone.wait
    waits = []

    def wait(seconds, **kwargs):
        waits.append(seconds)
        if replay.reads:
            if interruption == "cancel":
                replay.phone.configure(cancelled=lambda: True)
            elif interruption == "deadline":
                replay.phone.configure(deadline=replay.now)
            else:
                replay.foreground = lambda: "android"
        return original(seconds, **kwargs)

    replay.phone.wait = wait
    browser = FacebookBrowser(replay.phone, {"home"})
    error = {
        "cancel": InteractionCancelled,
        "deadline": SessionExpired,
        "foreground": InteractionError,
    }[interruption]
    with pytest.raises(error):
        browser.start(ACCOUNT, "home")
    # After the app stop, after the launch, then one readiness wait on the pending read.
    assert waits == [0.5, 0.5, 0.3]
    assert replay.reads == 1
    assert not replay.taps and not replay.gestures
    assert not browser.browsing_valid


@pytest.mark.parametrize("pin", ["version", "account"])
def test_pending_does_not_bypass_pins(pending, pin):
    from taktik.core.shared.phone_interaction import InteractionError
    from taktik.core.social_media.facebook.services.browsing import FacebookAccount

    replay, _ = pending
    account = ACCOUNT
    if pin == "version":
        replay.version_code += 1
    else:
        account = FacebookAccount(
            "https://www.facebook.com/profile.php?id=100000000000002"
        )
    browser = FacebookBrowser(replay.phone, {"home"})
    with pytest.raises(InteractionError):
        browser.start(account, "home")
    assert not browser.browsing_valid
    if pin == "version":
        assert not replay.launches and not replay.taps


def test_blank_after_profile_verification_is_refused(pending):
    from taktik.core.shared.phone_interaction import InteractionError

    replay, blank = pending
    original = replay.dump_hierarchy

    def read():
        if replay.screen == "home" and replay.taps:
            return blank
        return original()

    replay.dump_hierarchy = read
    browser = FacebookBrowser(replay.phone, {"home"})
    with pytest.raises(
        InteractionError, match="Cannot verify Home after tab selection"
    ):
        browser.start(ACCOUNT, "home")
    assert not browser.browsing_valid


def test_blank_reappearing_after_home_is_refused(pending):
    from unit.social_media.facebook.replay import xml

    from taktik.core.shared.phone_interaction import InteractionError

    replay, blank = pending

    def read():
        replay.reads += 1
        return xml("home") if replay.reads == 2 else blank

    replay.dump_hierarchy = read
    browser = FacebookBrowser(replay.phone, {"home"})
    with pytest.raises(
        InteractionError, match="Cannot return to Home from unsupported"
    ):
        browser.start(ACCOUNT, "home")
    assert replay.reads == 3
    assert not replay.taps and not replay.gestures
    assert not browser.browsing_valid
