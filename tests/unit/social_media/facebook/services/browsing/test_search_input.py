"""Native retained-prefix recovery through public Browser and real Phone."""

import pytest
from lxml import etree
from unit.social_media.facebook.replay import xml
from unit.social_media.facebook.test_browser import ACCOUNT
from unit.social_media.facebook.test_search import SearchReplay

from taktik.core.shared.input import taktik_keyboard as keyboard
from taktik.core.shared.phone_interaction import InteractionError
from taktik.core.social_media.facebook.services.browsing import FacebookBrowser


class PrefixReplay(SearchReplay):
    def __init__(self, pending_reads=3):
        super().__init__()
        self.phase = "before"
        self.pending_reads = pending_reads
        self.pending_seen = 0
        self.chunks = []
        self.entry_taps = 0
        self.clears = 0
        self.retained = "a"
        self.focus_after_tap = True
        self.change_after_tap = False
        self.lose_focus_again = False
        self.changed_context = None
        self.clear_control = True
        self.final_defect = None

    def dump_hierarchy(self):
        if self.screen != "search-entry":
            return super().dump_hierarchy()
        if self.phase == "refocused" and self.pending_seen < self.pending_reads:
            self.pending_seen += 1
            root = etree.fromstring(xml("search-prefix-refocus-pending").encode())
            field = root.xpath('.//*[@class="android.widget.EditText"]')[0]
            field.set("text", self.query)
            return etree.tostring(root, encoding="unicode")
        frame = {
            "before": "before",
            "lost": "lost",
            "refocused": "refocused",
            "completed": "appended",
        }[self.phase]
        root = etree.fromstring(xml("search-prefix-" + frame).encode())
        field = root.xpath('.//*[@class="android.widget.EditText"]')[0]
        if not self.clear_control:
            for control in root.xpath('.//*[@content-desc="Clear text"]'):
                control.getparent().remove(control)
        if self.phase != "before":
            field.set("text", self.query)
        if self.phase == "refocused":
            field.set("focused", str(self.focus_after_tap).lower())
            if self.change_after_tap:
                field.set("text", "Different query")
        if self.phase == "completed" and self.lose_focus_again:
            field.set("focused", "false")
        if self.phase == self.changed_context:
            etree.SubElement(
                field.getparent(),
                "node",
                attrib={
                    "class": "android.widget.TabWidget",
                    "package": "com.facebook.katana",
                    "content-desc": "Reels search results, selected",
                    "bounds": "[0,300][100,400]",
                    "selected": "true",
                },
            )
        if self.final_defect == "focus":
            field.set("focused", "false")
        elif self.final_defect == "scope":
            root.xpath('.//*[@resource-id="android:id/content"]')[0].set(
                "resource-id", "changed"
            )
        elif self.final_defect == "clipped":
            field.getparent().set("bounds", "[0,0][1,1]")
        elif self.final_defect == "disabled":
            field.set("enabled", "false")
        elif self.final_defect == "overlay":
            etree.SubElement(
                root,
                "node",
                attrib={"package": "other.app", "bounds": "[0,136][1080,257]"},
            )
        return etree.tostring(root, encoding="unicode")

    def click(self, x, y):
        if self.screen != "search-entry":
            return super().click(x, y)
        self.entry_taps += 1
        if self.phase == "lost":
            self.phase = "refocused"

    def clear(self, *args):
        self.clears += 1
        self.query = ""
        return True

    def type_text(self, serial, text, **kwargs):
        self.chunks.append((text, kwargs.get("typos")))
        if self.phase == "before":
            self.query = self.retained
            self.phase = "lost"
        else:
            self.query += text
            self.phase = "completed"
        return True


@pytest.fixture
def prefix(monkeypatch):
    monkeypatch.setattr("taktik.core.shared.device.facade.time.sleep", lambda _: None)
    replay = PrefixReplay()
    monkeypatch.setattr(
        keyboard, "run_adb_shell", lambda *a: keyboard.TAKTIK_KEYBOARD_IME
    )
    monkeypatch.setattr(keyboard, "select_taktik_keyboard", lambda *a: True)
    monkeypatch.setattr(keyboard, "wait_until_bound", lambda *a: None)
    monkeypatch.setattr(keyboard, "clear_text_with_taktik_keyboard", replay.clear)
    monkeypatch.setattr(keyboard, "type_text_human", replay.type_text)
    monkeypatch.setattr(keyboard, "restore_original_keyboard", lambda *a: True)
    browser = FacebookBrowser(replay.phone, {"home", "search"})
    browser.start(ACCOUNT, "home")
    try:
        yield replay, browser
    finally:
        replay.phone.close().require()


@pytest.mark.parametrize("pending_reads", [0, 3, 100])
def test_native_prefix_refocus_reads_through_the_cursor_handle_window(
    prefix, pending_reads
):
    replay, browser = prefix
    replay.pending_reads = pending_reads
    browser.transition("search", "astronomy", search_tab="reels")
    assert replay.submissions == ["astronomy"]
    assert replay.chunks == [("astronom", False), ("stronomy", False)]
    assert replay.clears == 1 and replay.entry_taps == 2
    assert (replay.pending_seen > 0) == (pending_reads > 0)
    assert browser.observe().post_context["search_query"] == "astronomy"


@pytest.mark.parametrize("retained", ["wastronom", "Different query", ""])
def test_nonprefix_focus_loss_never_refocuses_or_submits(prefix, retained):
    replay, browser = prefix
    replay.retained = retained
    with pytest.raises(InteractionError):
        browser.transition("search", "astronomy", search_tab="reels")
    assert not replay.submissions and replay.entry_taps == 1
    assert len(replay.chunks) == 1 and not browser.browsing_valid


@pytest.mark.parametrize("defect", ["focus", "query", "second_loss"])
def test_prefix_recovery_refuses_unsettled_or_changed_field(prefix, defect):
    replay, browser = prefix
    replay.pending_reads = 0
    replay.focus_after_tap = defect != "focus"
    replay.change_after_tap = defect == "query"
    replay.lose_focus_again = defect == "second_loss"
    with pytest.raises(InteractionError):
        browser.transition("search", "astronomy", search_tab="reels")
    assert not replay.submissions and not browser.browsing_valid
    assert replay.entry_taps <= 2
    assert len(replay.chunks) == (2 if defect == "second_loss" else 1)


@pytest.mark.parametrize(
    "query,prefix_text", [("a", "a"), ("חלל and étoiles 🪐", "חל")]
)
def test_prefix_continuation_preserves_unicode_and_complete_retained_text(
    prefix, query, prefix_text
):
    replay, browser = prefix
    replay.retained = prefix_text
    browser.transition("search", query, search_tab="reels")
    assert replay.submissions == [query]
    assert replay.clears == 1 and replay.entry_taps == 2


@pytest.mark.parametrize("when", ["before_refocus", "before_submit"])
def test_prefix_version_drift_prevents_search_submission(prefix, monkeypatch, when):
    replay, browser = prefix
    original = replay.type_text

    def typing(*args, **kwargs):
        result = original(*args, **kwargs)
        if (when == "before_refocus" and replay.phase == "lost") or (
            when == "before_submit" and replay.phase == "completed"
        ):
            replay.version_code += 1
        return result

    monkeypatch.setattr(keyboard, "type_text_human", typing)
    with pytest.raises(InteractionError):
        browser.transition("search", "astronomy", search_tab="reels")
    assert not replay.submissions and browser.browser.guard.refused
    assert replay.entry_taps == (1 if when == "before_refocus" else 2)


def test_failed_typing_does_not_trigger_prefix_recovery(prefix, monkeypatch):
    replay, browser = prefix

    def failed(*args, **kwargs):
        replay.type_text(*args, **kwargs)
        return False

    monkeypatch.setattr(keyboard, "type_text_human", failed)
    with pytest.raises(InteractionError, match="did not complete text entry"):
        browser.transition("search", "astronomy", search_tab="reels")
    assert replay.entry_taps == 1 and not replay.submissions


@pytest.mark.parametrize("phase", ["lost", "completed"])
def test_changed_search_context_prevents_refocus_or_submission(prefix, phase):
    replay, browser = prefix
    replay.changed_context = phase
    with pytest.raises(InteractionError):
        browser.transition("search", "astronomy", search_tab="reels")
    assert not replay.submissions and not browser.browsing_valid
    assert replay.entry_taps == (1 if phase == "lost" else 2)


def test_native_nonempty_field_evidence_is_required_for_continuation(prefix):
    replay, browser = prefix
    replay.clear_control = False
    with pytest.raises(InteractionError, match="Text focus changed"):
        browser.transition("search", "astronomy", search_tab="reels")
    assert replay.entry_taps == 1 and not replay.submissions


@pytest.mark.parametrize("defect", ["focus", "scope", "clipped", "disabled", "overlay"])
def test_final_native_snapshot_refuses_late_field_loss(prefix, monkeypatch, defect):
    replay, browser = prefix
    original = browser.browser._snapshot

    def snapshot(*args, **kwargs):
        if replay.phase == "completed":
            replay.final_defect = defect
        return original(*args, **kwargs)

    monkeypatch.setattr(browser.browser, "_snapshot", snapshot)
    with pytest.raises(InteractionError):
        browser.transition("search", "astronomy", search_tab="reels")
    assert not replay.submissions and not browser.browsing_valid
    assert replay.entry_taps == 2
