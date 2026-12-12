"""Google Play's update sheet is closed by its X on every platform, never by "Update from Play".

The sheet is a captured dump (`android16_en_play_update_sheet.xml`): Galaxy A06, Android 16 in
English, Play 54.8.12, raised by X on its cold start. Play obfuscates every id but its button row,
so the X is found by its description, or without it by its place as the sheet's first clickable
image (`unlabelled_sheet`, the shape of a phone in another language).
"""

from pathlib import Path

import pytest

from taktik.core.shared.device import permissions
from taktik.core.shared.device.facade import BaseDeviceFacade
from taktik.core.shared.device.permissions import (
    PermissionHandler,
    close_play_update_prompt,
)
from taktik.core.shared.device.snapshot import ScreenSnapshot
from taktik.core.shared.device.ui_dump import iter_widgets, parse_bounds, parse_ui_dump
from taktik.core.shared.ui.selectors.system.permission_prompt import (
    PLAY_UPDATE_PROMPT_SELECTORS,
)
from taktik.core.social_media.instagram.ui.detectors import problematic_page
from taktik.core.social_media.instagram.ui.detectors.problematic_page import (
    ProblematicPageDetector,
)
from taktik.core.social_media.instagram.ui.selectors.shell.auth import AUTH_SELECTORS
from taktik.core.social_media.tiktok.ui.selectors.shell.popups import POPUP_SELECTORS

FIXTURES = Path(__file__).parent / "fixtures"
CAPTURED_SHEET = (FIXTURES / "android16_en_play_update_sheet.xml").read_text(
    encoding="utf-8"
)
APP_UNDER_SHEET = (FIXTURES / "android12_fr_launcher_home.xml").read_text(
    encoding="utf-8"
)
INSTAGRAM_UNDER_SHEET = (
    Path(__file__).parents[2]
    / "social_media/instagram/fixtures/ig410_fr_home_feed_framed_post_hides_likes.xml"
).read_text(encoding="utf-8")
CLOSE = "Dismiss update dialog"
CLOSE_BOUNDS = (619, 708, 720, 809)
UPDATE = "Update from Play"

CLOSE_LISTS = {
    "shared": PLAY_UPDATE_PROMPT_SELECTORS.dismiss,
    "tiktok_system_popup": POPUP_SELECTORS.system_deny_button,
    "instagram_login_popup": AUTH_SELECTORS.play_update_close,
}


def unlabelled_sheet() -> str:
    return CAPTURED_SHEET.replace(f'content-desc="{CLOSE}"', 'content-desc=""')


SHEETS = pytest.mark.parametrize(
    "sheet", [CAPTURED_SHEET, unlabelled_sheet()], ids=["captured", "unlabelled"]
)


def label(node) -> str:
    return node.content_desc or node.text


@pytest.fixture(autouse=True)
def no_reaction_pause(monkeypatch):
    monkeypatch.setattr(permissions.time, "sleep", lambda *_: None)


@pytest.mark.parametrize("closers", CLOSE_LISTS.values(), ids=CLOSE_LISTS.keys())
@SHEETS
def test_every_close_list_finds_the_x(closers, sheet):
    button = ScreenSnapshot(sheet).first(closers)

    assert button is not None
    assert button.bounds == CLOSE_BOUNDS
    assert button.class_name == "android.widget.ImageView"


@SHEETS
def test_no_close_selector_reaches_another_button_of_the_sheet(sheet):
    photo = ScreenSnapshot(sheet)
    for selector in PLAY_UPDATE_PROMPT_SELECTORS.dismiss:
        reached = {label(node) for node in photo.find((selector,))}
        assert reached <= {CLOSE, ""}, selector
        assert UPDATE not in reached


def test_the_sheet_is_recognised_by_its_button_row_and_nothing_else_on_an_app():
    assert ScreenSnapshot(CAPTURED_SHEET).exists(PLAY_UPDATE_PROMPT_SELECTORS.prompt)
    assert ScreenSnapshot(CAPTURED_SHEET).exists(AUTH_SELECTORS.play_update_sheet)
    assert not ScreenSnapshot(APP_UNDER_SHEET).exists(
        PLAY_UPDATE_PROMPT_SELECTORS.all_xpaths()
    )


def test_instagram_closes_the_sheet_as_a_problematic_page_by_its_x(proof_flow):
    flow = proof_flow("instagram-closes-play-update-sheet", actor="Platform workflow")
    phone = flow.spy(
        SheetOverAppPhone(CAPTURED_SHEET, app=INSTAGRAM_UNDER_SHEET),
        "Android device (fake)",
        "dump_hierarchy",
        "click",
    )
    detector = flow.spy(
        ProblematicPageDetector(phone),
        "Problematic page detector",
        "detect_and_handle_problematic_pages",
    )
    # The detector's closer calls the step by the name its module imported.
    flow.spy(problematic_page, "Play update step", "close_play_update_prompt")
    flow.spy(BaseDeviceFacade, "Device facade", "wait_for_snapshot", "human_tap")

    outcome = flow.record_outcome(detector.detect_and_handle_problematic_pages())

    assert outcome["page_type"] == "google_play_update_sheet"
    assert outcome["closed"] is True
    assert phone.tapped == [CLOSE_BOUNDS]


class SheetOverAppPhone:
    """A uiautomator2 device: the sheet over an app until a tap on its X closes it.

    `tapped` holds the bounds of the smallest widget under every tap."""

    def __init__(self, sheet: str | None, app: str = APP_UNDER_SHEET):
        self.sheet = sheet
        self.app = app
        self.tapped: list[tuple[int, int, int, int] | None] = []

    def dump_hierarchy(self, compressed: bool = False) -> str:
        return self.sheet if self.sheet is not None else self.app

    def click(self, x: int, y: int) -> None:
        tapped = widget_bounds_at(self.dump_hierarchy(), x, y)
        self.tapped.append(tapped)
        if tapped == CLOSE_BOUNDS:
            self.sheet = None


def widget_bounds_at(xml: str, x: int, y: int):
    """The bounds of the smallest widget under (x, y), the one a finger there presses."""
    hits = []
    for node in iter_widgets(parse_ui_dump(xml)):
        bounds = parse_bounds(node.get("bounds", ""))
        if bounds and bounds[0] <= x < bounds[2] and bounds[1] <= y < bounds[3]:
            hits.append(((bounds[2] - bounds[0]) * (bounds[3] - bounds[1]), bounds))
    return min(hits)[1] if hits else None


@SHEETS
def test_the_shared_step_closes_the_sheet_by_its_x(sheet):
    phone = SheetOverAppPhone(sheet)
    said = []

    closed = close_play_update_prompt(
        phone, log=lambda level, message: said.append(message)
    )

    assert closed is True
    assert phone.tapped == [CLOSE_BOUNDS]
    assert phone.sheet is None
    assert said == ["Google Play update sheet closed"]


def test_the_shared_step_touches_nothing_without_the_sheet():
    phone = SheetOverAppPhone(None)

    assert close_play_update_prompt(phone, wait_s=0.0) is False
    assert phone.tapped == []


def test_the_permission_handler_closes_the_sheet_before_its_rounds(proof_flow):
    flow = proof_flow(
        "permission-handler-closes-play-update-sheet", actor="Platform workflow"
    )
    phone = flow.spy(
        SheetOverAppPhone(CAPTURED_SHEET),
        "Android device (fake)",
        "dump_hierarchy",
        "click",
    )
    handler = flow.spy(PermissionHandler(phone), "PermissionHandler", "deny")
    flow.spy(permissions, "Play update step", "close_play_update_prompt")
    flow.spy(BaseDeviceFacade, "Device facade", "wait_for_snapshot", "human_tap")

    denied = handler.deny(rounds=1, per_round_wait=0.0)

    screen = {"tapped": phone.tapped, "sheet_on_screen": phone.sheet is not None}
    assert flow.record_outcome(screen) == {
        "tapped": [CLOSE_BOUNDS],
        "sheet_on_screen": False,
    }
    assert denied == 0
