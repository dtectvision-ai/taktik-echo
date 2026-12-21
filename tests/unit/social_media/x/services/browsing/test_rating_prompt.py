"""The app rating dialog must never receive an answer or replay an action."""

import pytest
from lxml import etree
from unit.social_media.x.services.browsing.test_search import (
    FIXTURES,
    SearchReplay,
    changed_query,
    document,
    shifted_results,
)

from taktik.core.shared.phone_interaction import ForegroundApp, InteractionError, Status
from taktik.core.social_media.x.services.browsing.navigation import X, XError
from taktik.core.social_media.x.ui.screen import PACKAGE

PROMPT = (FIXTURES.parent / "rating-prompt.xml").read_text()


class RatingReplay(SearchReplay):
    def __init__(self):
        super().__init__()
        self.after_back = self.xml
        self.xml = PROMPT

    def read(self, what):
        if what == "size" and "android.widget.RadioButton" in self.xml:
            return (720, 1600)
        return super().read(what)

    def command(self, name, value):
        super().command(name, value)
        if name == "back":
            self.xml = self.after_back


def test_launch_dismisses_once_and_still_verifies_the_account():
    replay = RatingReplay()
    app = X(replay.phone)
    app.start("fixture_owner")
    assert app.verified_account == "@fixture_owner"
    assert replay.events == [
        ("launch", PACKAGE),
        ("back", None),
        ("tap", "Show navigation drawer"),
        ("tap", "Close navigation menu"),
    ]


def test_wrong_account_after_back_cannot_start():
    replay = RatingReplay()
    app = X(replay.phone)
    with pytest.raises(XError, match="active X handle"):
        app.start("another")
    assert app.verified_account is None
    assert replay.events[-1] == ("tap", "Show navigation drawer")


def test_second_occurrence_over_search_restores_same_post_without_replaying_input():
    replay = RatingReplay()
    app = X(replay.phone)
    selected = app.start("fixture_owner", "search", query="astronomy")
    replay.after_back, replay.xml = replay.xml, PROMPT
    replay.events.clear()
    assert app.observe() == selected
    assert replay.events == [("back", None)]


def test_changed_search_after_dismissal_invalidates_the_selection():
    replay = RatingReplay()
    replay.xml = document("for-you")
    app = X(replay.phone)
    app.start("fixture_owner", "search", query="astronomy")
    replay.after_back = changed_query(replay.xml, "other")
    replay.xml = PROMPT
    replay.events.clear()
    with pytest.raises(XError, match="verified search"):
        app.observe()
    assert app.verified_account is None
    assert replay.events == [("back", None)]


def test_persistent_prompt_never_gets_a_second_back_even_on_recovery():
    replay = RatingReplay()
    replay.after_back = PROMPT
    app = X(replay.phone)
    with pytest.raises(XError, match="rating"):
        app.start("fixture_owner")
    with pytest.raises(XError, match="rating"):
        app.recover()
    assert app.verified_account is None
    assert replay.events == [("launch", PACKAGE), ("back", None), ("launch", PACKAGE)]


@pytest.mark.parametrize(
    "old,new",
    [
        ("enjoying using X", "enjoying using Y"),
        ("com.twitter.android", "other.package"),
        ("5 stars", "4 stars"),
        ("[0,0][720,43]", "[0,0][720,870]"),
        ('content-desc="Back"', 'content-desc="Confirm"'),
        ('checkable="true" checked="false"', 'checkable="true" checked="true"'),
        ('selected="false"', 'selected="true"'),
        ("android.widget.RadioButton", "android.widget.Button"),
        ('<node index="0" text=""', '<node index="0" text="Confirm"'),
    ],
)
def test_unverified_or_preselected_prompt_receives_no_input(old, new):
    replay = RatingReplay()
    replay.xml = PROMPT.replace(old, new)
    with pytest.raises(XError):
        X(replay.phone).start("fixture_owner")
    assert replay.events == [("launch", PACKAGE)]


def test_prompt_changed_before_back_receives_no_input():
    replay = RatingReplay()
    read = replay.read

    def changing_read(what):
        value = read(what)
        if what == "hierarchy":
            replay.xml = PROMPT.replace("1 star", "unrelated")
        return value

    replay.read = changing_read
    with pytest.raises(XError):
        X(replay.phone).start("fixture_owner")
    assert replay.events == [("launch", PACKAGE)]


def test_prompt_without_system_bars():
    replay = RatingReplay()
    root = etree.fromstring(PROMPT.encode())
    del root[:2]
    replay.xml = etree.tostring(root, encoding="unicode")
    X(replay.phone).start("fixture_owner")
    assert replay.events.count(("back", None)) == 1


def test_foreground_changes_during_confirmation():
    replay = RatingReplay()
    owners = iter([PACKAGE, PACKAGE, PACKAGE, "other.package"])
    replay.foreground_app = lambda: ForegroundApp(next(owners), "Activity")
    with pytest.raises(XError, match="changed before dismissal"):
        X(replay.phone).start("fixture_owner")
    assert replay.events == [("launch", PACKAGE)]


def test_uncertain_back_is_never_retried():
    replay = RatingReplay()
    replay.after_back = PROMPT
    command = replay.command

    def lost_reply(name, value):
        command(name, value)
        if name == "back":
            raise TimeoutError()

    replay.command = lost_reply
    app = X(replay.phone)
    with pytest.raises(InteractionError) as error:
        app.start("fixture_owner")
    assert error.value.result.status == Status.UNCERTAIN
    with pytest.raises(XError, match="rating"):
        app.recover()
    assert replay.events.count(("back", None)) == 1


def test_interrupt_after_scroll_verifies_position_without_replaying_scroll():
    replay = RatingReplay()
    replay.xml = document("for-you")
    replay.latest = shifted_results(350)
    replay.scrolls = [PROMPT]
    replay.after_back = document("search-latest")
    app = X(replay.phone)
    app.start("fixture_owner", "search", query="astronomy", result_tab="latest")
    app.advance()
    replay.events.clear()
    assert app.advance().author == "@Astronomy1world"
    assert [event[0] for event in replay.events] == ["gesture", "back"]
