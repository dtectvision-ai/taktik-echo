"""Synthetic native outcomes over captured sources and the real Phone backend."""

import pytest
from unit.social_media.facebook.replay import Replay, xml
from unit.social_media.facebook.test_browser import ACCOUNT

from taktik.core.shared.phone_interaction import (
    InteractionCancelled,
    InteractionError,
    SessionExpired,
    Status,
)
from taktik.core.social_media.facebook.services.browsing import FacebookBrowser

LIKE = "Like button. Double tap and hold to react."
FEEDBACK = "Not interested Less of your reels will be like this."


@pytest.fixture
def running(monkeypatch):
    monkeypatch.setattr("taktik.core.shared.device.facade.time.sleep", lambda _: None)
    replay = Replay()
    browser = FacebookBrowser(replay.phone, {"reels", "home"})
    browser.start(ACCOUNT, "reels")
    return replay, browser, browser.observe()


@pytest.mark.parametrize("operation,label", [("set_liked", LIKE)])
@pytest.mark.parametrize("failure", ["unchanged", "source_changed", "read_error"])
def test_social_readback_failure_is_uncertain_and_never_retried(
    running, operation, label, failure
):
    replay, browser, observation = running
    replay.screens["changed"] = xml("reels").replace("Fixture Creator", "Other Creator")

    def outcome():
        if failure == "source_changed":
            replay.screen = "changed"
        elif failure == "read_error":
            replay.dump_hierarchy = lambda: (_ for _ in ()).throw(OSError("read lost"))

    replay.transitions["reels", label] = outcome
    with pytest.raises(InteractionError) as caught:
        getattr(browser, operation)(observation)
    assert caught.value.result.status == Status.UNCERTAIN
    assert replay.taps.count(label) == 1
    assert not browser.browsing_valid


@pytest.mark.parametrize("interruption", ["cancel", "deadline"])
def test_social_interruption_after_injection_keeps_its_type(running, interruption):
    replay, browser, observation = running

    def stop():
        if interruption == "cancel":
            replay.phone.configure(cancelled=lambda: True)
        else:
            replay.phone.configure(deadline=replay.now)

    replay.transitions["reels", LIKE] = stop
    with pytest.raises(
        InteractionCancelled if interruption == "cancel" else SessionExpired
    ):
        browser.set_liked(observation)
    assert replay.taps.count(LIKE) == 1
    assert not browser.browsing_valid


def add_receipt(value):
    from lxml import etree

    root = etree.fromstring(value.encode())
    parent = root[0][0]
    etree.SubElement(
        parent,
        "node",
        package="com.facebook.katana",
        **{
            "class": "android.widget.Toast",
            "text": "Reel hidden",
            "bounds": "[0,300][1080,400]",
            "drawing-order": "99",
        },
    )
    return etree.tostring(root, encoding="unicode")


def test_feedback_cannot_credit_existing_neighbor_while_source_remains(running):
    replay, browser, _ = running
    # A second active card is adversarial, never physical evidence.
    from lxml import etree

    root = etree.fromstring(xml("reels").encode())
    other = etree.fromstring(
        xml("reels").replace("Fixture Creator", "Other Creator").encode()
    )
    card = other.xpath('.//*[@content-desc="Reels tab details"]')[0]
    root.xpath('.//*[@content-desc="Reels tab details"]')[0].getparent().append(card)
    replay.screens["reels"] = etree.tostring(root, encoding="unicode")
    observation = browser.observe()
    replay.screens["receipt"] = add_receipt(replay.screens["reels"])
    replay.transitions["reels", "More options"] = "reel-menu"
    replay.transitions["reel-menu", FEEDBACK] = "receipt"
    with pytest.raises(InteractionError) as caught:
        browser.not_interested(observation)
    assert caught.value.result.status == Status.UNCERTAIN
    assert not browser.browsing_valid


def test_stale_feedback_receipt_refuses_before_mutation(running):
    replay, browser, observation = running
    replay.screens["reel-menu"] = add_receipt(xml("reel-menu"))
    replay.transitions["reels", "More options"] = "reel-menu"
    with pytest.raises(InteractionError):
        browser.not_interested(observation)
    assert FEEDBACK not in replay.taps


def test_captured_pressed_like_round_trip_and_noop(running):
    replay, browser, observation = running
    pressed = "Like button, pressed. Double tap and hold to change reaction."
    replay.screens["liked"] = xml("reels").replace(LIKE, pressed)
    replay.transitions["reels", LIKE] = "liked"
    replay.transitions["liked", pressed] = "reels"
    browser.set_liked(observation, True)
    liked = browser.observe()
    assert liked.post_context["reaction"] == "like"
    browser.set_liked(liked, True)
    assert replay.taps.count(LIKE) == 1
    browser.set_liked(liked, False)
    restored = browser.observe()
    assert restored.identity == observation.identity
    assert restored.post_context["reaction"] == "none"


def test_feedback_undo_restores_content_as_a_new_occurrence(running):
    replay, browser, source = running
    from lxml import etree

    root = etree.fromstring(
        add_receipt(xml("reels").replace("Fixture Creator", "Next Creator")).encode()
    )
    etree.SubElement(
        root[0][0],
        "node",
        package="com.facebook.katana",
        **{
            "class": "android.widget.Button",
            "text": "Undo",
            "clickable": "true",
            "enabled": "true",
            "bounds": "[800,300][1080,400]",
            "drawing-order": "100",
        },
    )
    replay.screens["receipt"] = etree.tostring(root, encoding="unicode")
    replay.transitions["reels", "More options"] = "reel-menu"
    replay.transitions["reel-menu", FEEDBACK] = "receipt"
    replay.transitions["receipt", "Undo"] = "reels"
    result = browser.not_interested(source)
    assert result.advanced
    next_post = browser.observe()
    assert next_post.identity != source.identity
    result = browser.undo_feedback(next_post)
    assert not result.advanced
    restored = browser.observe()
    assert restored.source_key == source.source_key
    assert restored.identity != source.identity


@pytest.mark.parametrize("reaction", ["Love", "Care", "Haha", "Wow", "Sad", "Angry"])
def test_other_reactions_are_never_overwritten(running, reaction):
    replay, browser, _ = running
    replay.screens["reels"] = xml("reels").replace(
        LIKE, reaction + " button, pressed. Double tap and hold to change reaction."
    )
    source = browser.observe()
    before = len(replay.taps)
    with pytest.raises(InteractionError):
        browser.set_liked(source)
    assert len(replay.taps) == before


def test_save_uses_menu_state_and_collection_sheet_return(running):
    replay, browser, source = running
    save = "Save reel Add this to your saved reels."
    unsave = "Unsave reel Remove this from your saved reels."
    replay.screens["saved-source"] = xml("reels")
    replay.transitions["reels", "More options"] = "reel-menu"
    replay.transitions["reel-menu", save] = "saved-sheet"
    replay.returns["saved-sheet"] = "saved-source"
    replay.transitions["saved-source", "More options"] = "saved-menu"
    replay.returns["saved-menu"] = "saved-source"
    replay.transitions["saved-menu", unsave] = "reels"
    replay.returns["reel-menu"] = "reels"
    browser.set_saved(source, True)
    browser.set_saved(browser.observe(), True)
    assert replay.taps.count(save) == 1
    browser.set_saved(browser.observe(), False)
    assert replay.taps.count(unsave) == 1
    assert browser.observe().identity == source.identity


def test_ambiguous_save_menu_state_cannot_mutate_even_with_save_rail(running):
    replay, browser, source = running
    replay.transitions["reels", "More options"] = "reel-menu"
    replay.screens["reel-menu"] = xml("reel-menu").replace(
        "Save reel Add this to your saved reels.", "Choose collection"
    )
    before = replay.taps.count("Save, 20K saves")
    with pytest.raises(InteractionError):
        browser.set_saved(source)
    assert replay.taps.count("Save, 20K saves") == before


def test_follow_round_trip_uses_named_profile_and_explicit_unfollow_sheet(running):
    replay, browser, source = running
    replay.transitions[
        "reels", "Fixture Creator, Privacy setting Public. View profile"
    ] = "creator-profile"
    replay.transitions["creator-profile", "Follow"] = "creator-following"
    replay.returns["creator-following"] = "following-reel"
    replay.screens["following-reel"] = xml("reels").replace(
        "Follow Fixture Creator", ""
    )
    replay.transitions[
        "following-reel", "Fixture Creator, Privacy setting Public. View profile"
    ] = "creator-following"
    replay.transitions["creator-following", "Following"] = "follow-settings"
    from lxml import etree

    root = etree.fromstring(xml("follow-settings").encode())
    for node in root.xpath('.//*[@content-desc="Unfollow" or @content-desc="Default"]'):
        node.set(
            "selected", "true" if node.get("content-desc") == "Unfollow" else "false"
        )
    replay.screens["unfollow-settings"] = etree.tostring(root, encoding="unicode")
    replay.transitions["follow-settings", "Unfollow"] = "unfollow-settings"
    replay.returns["unfollow-settings"] = "reels"
    replay.returns["creator-profile"] = "reels"
    browser.follow(source)
    browser.follow(browser.observe())
    assert replay.taps.count("Follow") == 1
    browser.unfollow(browser.observe())
    assert replay.taps.count("Unfollow") == 1
    assert browser.observe().identity == source.identity


@pytest.mark.parametrize(
    "operation,label,screen",
    [
        ("set_saved", "Save reel Add this to your saved reels.", "reel-menu"),
        ("follow", "Follow", "creator-profile"),
    ],
)
@pytest.mark.parametrize("outcome", ["unchanged", "cancel", "deadline", "transport"])
def test_save_and_follow_post_mutation_failures_are_never_retried(
    running, operation, label, screen, outcome
):
    replay, browser, source = running
    replay.transitions["reels", "More options"] = "reel-menu"
    replay.transitions[
        "reels", "Fixture Creator, Privacy setting Public. View profile"
    ] = "creator-profile"

    def mutate():
        if outcome == "cancel":
            replay.phone.configure(cancelled=lambda: True)
        elif outcome == "deadline":
            replay.phone.configure(deadline=replay.now)
        elif outcome == "transport":
            raise OSError("injected transport uncertainty")

    replay.transitions[screen, label] = mutate
    expected = (
        InteractionCancelled
        if outcome == "cancel"
        else SessionExpired
        if outcome == "deadline"
        else InteractionError
    )
    with pytest.raises(expected) as caught:
        getattr(browser, operation)(source)
    if isinstance(caught.value, InteractionError):
        assert caught.value.result.status == Status.UNCERTAIN
    assert replay.taps.count(label) == 1
    assert not browser.browsing_valid


def test_suggested_person_follow_does_not_establish_source_relationship(running):
    from lxml import etree

    replay, browser, source = running
    root = etree.fromstring(
        xml("creator-profile")
        .replace('content-desc="Follow"', 'content-desc="Message"')
        .replace('text="Follow"', 'text="Message"')
        .encode()
    )
    scope = root.xpath('.//*[@class="androidx.recyclerview.widget.RecyclerView"]')[0]
    group = etree.SubElement(
        scope,
        "node",
        package="com.facebook.katana",
        **{
            "class": "android.view.ViewGroup",
            "content-desc": "People you may know",
            "bounds": "[0,1900][1080,2200]",
        },
    )
    etree.SubElement(
        group,
        "node",
        package="com.facebook.katana",
        **{
            "class": "android.widget.TextView",
            "text": "Unrelated suggested creator",
            "bounds": "[20,1950][700,2000]",
        },
    )
    etree.SubElement(
        group,
        "node",
        package="com.facebook.katana",
        **{
            "class": "android.widget.Button",
            "text": "Follow",
            "clickable": "true",
            "enabled": "true",
            "bounds": "[800,2050][1050,2150]",
        },
    )
    replay.screens["wrong-owner"] = etree.tostring(root, encoding="unicode")
    replay.transitions[
        "reels", "Fixture Creator, Privacy setting Public. View profile"
    ] = "wrong-owner"
    with pytest.raises(InteractionError):
        browser.follow(source)
    assert "Follow" not in replay.taps


def test_follow_state_waits_for_profile_relationship_to_settle(running):
    replay, browser, source = running
    replay.transitions[
        "reels", "Fixture Creator, Privacy setting Public. View profile"
    ] = "creator-profile"
    replay.returns["creator-profile"] = "reels"
    original = replay.dump_hierarchy
    reads = 0

    def hierarchy():
        nonlocal reads
        if replay.screen == "creator-profile":
            reads += 1
            return xml("creator-profile" if reads == 1 else "creator-following")
        return original()

    replay.dump_hierarchy = hierarchy
    assert browser.following_state(source) is True


def test_follow_must_survive_reopening_the_same_profile(running):
    replay, browser, source = running
    author = "Fixture Creator, Privacy setting Public. View profile"
    replay.transitions["reels", author] = "creator-profile"
    replay.transitions["creator-profile", "Follow"] = "creator-following"
    replay.returns["creator-following"] = "reels"
    replay.returns["creator-profile"] = "reels"
    with pytest.raises(InteractionError) as caught:
        browser.follow(source)
    assert caught.value.result.status == Status.UNCERTAIN
    assert replay.taps.count("Follow") == 1
    assert not browser.browsing_valid


def test_follow_refreshes_a_stale_reopened_profile_without_repeating_mutation(running):
    replay, browser, source = running
    author = "Fixture Creator, Privacy setting Public. View profile"
    opens = 0

    def profile():
        nonlocal opens
        opens += 1
        replay.screen = "creator-following" if opens >= 3 else "creator-profile"

    replay.transitions["reels", author] = profile
    replay.transitions["creator-profile", "Follow"] = "creator-following"
    replay.returns.update({"creator-profile": "reels", "creator-following": "reels"})
    browser.follow(source)
    assert replay.taps.count("Follow") == 1
    assert opens >= 3
    assert browser.observe().identity == source.identity


def test_page_unfollow_uses_explicit_native_action_and_profile_return(running):
    replay, browser, source = running
    author = "Fixture Creator, Privacy setting Public. View profile"
    following = True

    def profile():
        replay.screen = "creator-following" if following else "creator-profile"

    def unfollow():
        nonlocal following
        following = False
        replay.screen = "creator-profile"

    replay.transitions["reels", author] = profile
    replay.transitions["creator-following", "Following"] = "page-follow-settings"
    replay.transitions["page-follow-settings", "Unfollow"] = unfollow
    replay.returns.update({"creator-profile": "reels", "creator-following": "reels"})
    browser.unfollow(source)
    assert not browser.following_state(browser.observe())
    assert replay.taps.count("Unfollow") == 1
    assert browser.observe().identity == source.identity


@pytest.mark.parametrize(
    "outcome",
    [
        "restored",
        "unchanged",
        "wrong_author",
        "following",
        "source_changed",
        "read_error",
    ],
)
def test_unfollow_reconciles_rejected_back_only_with_a_verified_relationship(
    running, outcome
):
    from lxml import etree

    replay, browser, source = running
    author = "Fixture Creator, Privacy setting Public. View profile"
    following = True
    rejected_backs = 0
    original_press = replay.press
    root = etree.fromstring(xml("follow-settings").encode())
    for node in root.xpath('.//*[@content-desc="Unfollow" or @content-desc="Default"]'):
        node.set(
            "selected", "true" if node.get("content-desc") == "Unfollow" else "false"
        )
    replay.screens["off-settings"] = etree.tostring(root, encoding="unicode")
    replay.screens["wrong-profile"] = xml("creator-profile").replace(
        "Fixture Creator", "Different Creator"
    )

    def profile():
        replay.screen = "creator-following" if following else "creator-profile"

    def unfollow():
        nonlocal following
        following = False
        replay.screen = "off-settings"

    def press(key):
        nonlocal rejected_backs
        if key != "back" or replay.screen != "off-settings":
            return original_press(key)
        rejected_backs += 1
        replay.screen = {
            "restored": "creator-profile",
            "unchanged": "off-settings",
            "wrong_author": "wrong-profile",
            "following": "creator-following",
            "source_changed": "reels",
            "read_error": "creator-profile",
        }[outcome]
        if outcome == "read_error":
            replay.dump_hierarchy = lambda: (_ for _ in ()).throw(OSError("read lost"))
        return False

    replay.transitions["reels", author] = profile
    replay.transitions["creator-following", "Following"] = "follow-settings"
    replay.transitions["follow-settings", "Unfollow"] = unfollow
    replay.returns["creator-profile"] = "reels"
    replay.press = press
    # uiautomator's False to Back is a delivered key, so a return to the source
    # post takes the verified path back through the author's profile.
    if outcome in ("restored", "source_changed"):
        browser.unfollow(source)
        assert browser.following_state(browser.observe()) is False
        assert browser.observe().identity == source.identity
    else:
        with pytest.raises(InteractionError) as caught:
            browser.unfollow(source)
        assert caught.value.result.status == Status.UNCERTAIN
        assert not browser.browsing_valid
    assert not following
    assert rejected_backs == 1
    assert replay.taps.count("Unfollow") == 1


@pytest.mark.parametrize("changed_return", [1, 2])
def test_unfollow_refuses_source_loss_after_relationship_restoration(
    running, changed_return
):
    replay, browser, source = running
    author = "Fixture Creator, Privacy setting Public. View profile"
    following = True
    returns = 0
    original_press = replay.press
    # Synthetic replacement models the captured unsolicited post-Unfollow return.
    replay.screens["replacement"] = xml("reels").replace(
        "Fixture Creator", "Different Creator"
    )

    def profile():
        replay.screen = "creator-following" if following else "creator-profile"

    def unfollow():
        nonlocal following
        following = False
        replay.screen = "creator-profile"

    def press(key):
        nonlocal returns
        if key == "back" and replay.screen == "creator-profile":
            returns += 1
            replay.screen = "replacement" if returns == changed_return else "reels"
        else:
            original_press(key)

    replay.transitions["reels", author] = profile
    replay.transitions["creator-following", "Following"] = "page-follow-settings"
    replay.transitions["page-follow-settings", "Unfollow"] = unfollow
    replay.press = press
    with pytest.raises(InteractionError, match="occurrence changed") as caught:
        browser.unfollow(source)
    assert caught.value.result.status == Status.UNCERTAIN
    assert not following
    assert returns == changed_return
    assert replay.taps.count("Unfollow") == 1
    assert not browser.browsing_valid


@pytest.mark.parametrize("seed", [0, 7, 9, 15])
def test_page_unfollow_waits_for_native_sheet_geometry_to_settle(monkeypatch, seed):
    monkeypatch.setattr("taktik.core.shared.device.facade.time.sleep", lambda _: None)
    replay = Replay(seed=seed)
    browser = FacebookBrowser(replay.phone, {"reels"})
    browser.start(ACCOUNT, "reels")
    source = browser.observe()
    author = "Fixture Creator, Privacy setting Public. View profile"
    following = True
    original_read = replay.dump_hierarchy
    original_click = replay.click
    taps = []

    def profile():
        replay.screen = "creator-following" if following else "creator-profile"

    def unfollow():
        nonlocal following
        following = False
        replay.screen = "creator-profile"

    def hierarchy():
        if replay.screen == "page-follow-settings-opening":
            replay.screen = "page-follow-settings-settled"
            return xml("page-follow-settings-opening")
        return original_read()

    def click(x, y):
        if replay.screen == "page-follow-settings-settled":
            taps.append((x, y))
            if y >= 2241:
                return
        original_click(x, y)

    replay.dump_hierarchy = hierarchy
    replay.click = click
    replay.transitions["reels", author] = profile
    replay.transitions["creator-following", "Following"] = (
        "page-follow-settings-opening"
    )
    replay.transitions["page-follow-settings-settled", "Unfollow"] = unfollow
    replay.returns.update({"creator-profile": "reels", "creator-following": "reels"})
    browser.unfollow(source)
    assert not browser.following_state(browser.observe())
    assert len(taps) == 1
    assert replay.taps.count("Unfollow") == 1
    assert browser.observe().identity == source.identity


@pytest.mark.parametrize("change", ["moving", "disappeared"])
def test_unsettled_follow_sheet_refuses_before_mutation(running, change):
    replay, browser, source = running
    author = "Fixture Creator, Privacy setting Public. View profile"
    replay.transitions["reels", author] = "creator-following"
    replay.transitions["creator-following", "Following"] = "page-follow-settings"
    original = replay.dump_hierarchy
    reads = 0

    def hierarchy():
        nonlocal reads
        if replay.screen == "page-follow-settings":
            reads += 1
            if change == "disappeared" and reads > 1:
                return xml("creator-following")
            return xml(
                "page-follow-settings-opening"
                if reads % 2
                else "page-follow-settings-settled"
            )
        return original()

    replay.dump_hierarchy = hierarchy
    with pytest.raises(InteractionError) as caught:
        browser.unfollow(source)
    assert caught.value.result.status != Status.UNCERTAIN
    assert "Unfollow" not in replay.taps
    assert reads <= 8
    assert not browser.browsing_valid


@pytest.mark.parametrize("collapsed", [False, True])
def test_home_save_round_trip_uses_explicit_post_menu_state(monkeypatch, collapsed):
    monkeypatch.setattr("taktik.core.shared.device.facade.time.sleep", lambda _: None)
    replay = Replay()
    if collapsed:
        replay.screens["home"] = xml("home-image")
        replay.next_scroll = "home-image-advanced"
    browser = FacebookBrowser(replay.phone, {"home"})
    browser.start(ACCOUNT, "home")
    if collapsed:
        browser.advance()
    origin = replay.screen
    source = browser.observe()
    label = next(
        c
        for c in source.post_context["available_actions"]
        if c.startswith("More options for ")
    )
    replay.screens["saved-quick-menu"] = xml("home-saved-quick-menu")
    saved = False

    def menu():
        replay.screen = "saved-quick-menu" if saved else "home-quick-menu"

    def save():
        nonlocal saved
        saved = True
        replay.screen = "saved-sheet"

    def unsave():
        nonlocal saved
        saved = False
        replay.screen = origin

    replay.transitions[origin, label] = menu
    replay.transitions["home-quick-menu", "Save post "] = save
    replay.transitions["saved-quick-menu", "Unsave post "] = unsave
    replay.returns.update(
        {"home-quick-menu": origin, "saved-quick-menu": origin, "saved-sheet": origin}
    )
    assert browser.saved_state(source) is False
    browser.set_saved(source, True)
    assert browser.saved_state(browser.observe()) is True
    browser.set_saved(browser.observe(), False)
    assert browser.saved_state(browser.observe()) is False
    assert browser.observe().identity == source.identity
    assert replay.taps.count("Save post ") == replay.taps.count("Unsave post ") == 1
