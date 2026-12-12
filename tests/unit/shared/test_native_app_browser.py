"""The steps every browser of a native Android app shares: launch, screen reads, taps and frames.

The screens are real dumps, anonymized: a TikTok For You video (1080x2400), and the launcher's home.
"""

import io

import pytest
from PIL import Image
from unit.paths import CORE
from unit.shared.captured_screen_phone import CapturedScreenPhone

from taktik.core.shared.browsing import (
    PLATFORM_ACTIONS,
    PLATFORM_WORKFLOWS,
    PlatformError,
)
from taktik.core.shared.native_app_browser import (
    FRAME_BOX,
    LAUNCH_READS,
    NativeAppBrowser,
)
from taktik.core.shared.phone_interaction import InteractionError
from taktik.core.shared.ui.geometry import bounds

PACKAGE = "com.zhiliaoapp.musically"
SIZE = (1080, 2400)
SCREENS = {
    "app": (
        CORE / "tests/unit/social_media/tiktok/fixtures/tt4314_fr_for_you_video.xml"
    ).read_text(encoding="utf-8"),
    "launcher": (
        CORE / "tests/unit/shared/device/fixtures/android12_fr_launcher_home.xml"
    ).read_text(encoding="utf-8"),
    "unreadable": "",
}


class LaunchingPhone(CapturedScreenPhone):
    def app_start(self, package, activity=None):
        self.inputs.append(("launch", package))


class SampleError(InteractionError):
    """The sample app's refusals."""


class SampleApp(NativeAppBrowser):
    name = "sample"
    display_name = "Sample"
    package = PACKAGE
    unavailable_workflows = "Sample supports feed."
    error_type = SampleError

    def __init__(self, phone):
        super().__init__(phone, {"feed"})
        self.tabs = []

    def go_tab(self, name):
        self.tabs.append(name)

    def _profile_handle(self):
        return "sample.user"

    def reveal_share_buttons(self, view, observation):
        return []

    def close_caption(self):
        self.caption_open = False

    def start(self, account, workflow, target=""):
        pass

    def transition(self, workflow, target=""):
        pass

    def observe(self, frame_count=1, interval=1.0, previous=None):
        pass

    def act(self, action, observation):
        pass

    def advance(self):
        pass


@pytest.fixture
def sample(monkeypatch):
    monkeypatch.setattr("taktik.core.shared.device.facade.time.sleep", lambda _: None)
    monkeypatch.setitem(PLATFORM_WORKFLOWS, "sample", ["feed"])
    monkeypatch.setitem(PLATFORM_ACTIONS, "sample", ["skip"])


@pytest.fixture
def device(sample):
    return LaunchingPhone(SCREENS, "app", size=SIZE, package=PACKAGE)


@pytest.fixture
def app(device):
    return SampleApp(device.phone)


def test_a_new_browser_knows_the_screen_size_and_starts_with_the_caption_closed(app):
    assert (app.width, app.height) == SIZE
    assert not app.expanded
    assert not app.caption_open


def app_node(root):
    return next(node for node in root.iter() if node.get("package"))


def test_the_screen_reads_while_the_app_covers_at_least_half_of_it(app):
    assert app_node(app.snapshot()).get("package") == PACKAGE


def test_the_screen_is_refused_while_another_app_shows(device, app):
    device.screen = "launcher"
    with pytest.raises(PlatformError, match="Sample is not the foreground app."):
        app.snapshot()


def test_the_screen_is_refused_while_the_app_covers_less_than_half_of_it(sample):
    twice_as_wide_and_tall = (SIZE[0] * 2, SIZE[1] * 2)
    device = LaunchingPhone(
        SCREENS, "app", size=twice_as_wide_and_tall, package=PACKAGE
    )
    with pytest.raises(PlatformError, match="Sample is not the foreground app."):
        SampleApp(device.phone).snapshot()


def test_an_unreadable_screen_is_refused_with_the_app_s_name(device, app):
    device.screen = "unreadable"
    with pytest.raises(PlatformError, match="Cannot read Sample's screen"):
        app.snapshot()


def test_launch_returns_once_the_app_s_screen_reads(device, app):
    app.launch()
    assert device.inputs == [("launch", PACKAGE)]
    assert device.reads == 1


def test_launch_gives_up_after_its_reads_when_the_app_never_shows(device, app):
    device.screen = "launcher"
    with pytest.raises(PlatformError, match="Sample is not the foreground app."):
        app.launch()
    assert device.reads == LAUNCH_READS


def test_the_current_account_is_read_from_the_profile_tab(device, app):
    assert app.start_current_account() == "sample.user"
    assert device.inputs == [("launch", PACKAGE)]
    assert app.tabs == ["profile_tab"]


def test_a_tap_lands_on_the_node(device, app):
    avatar = next(
        node
        for node in app.snapshot().iter()
        if node.get("resource-id") == f"{PACKAGE}:id/yx4"
    )
    left, top, right, bottom = bounds(avatar)
    app.tap(avatar)
    [(kind, x, y)] = device.inputs
    assert kind == "tap"
    assert left <= x < right and top <= y < bottom


def frame_images(frames):
    return [Image.open(io.BytesIO(frame)) for frame in frames]


def test_frames_are_jpeg_crops_of_the_requested_region(app):
    images = frame_images(app.capture_frames((100, 200, 640, 800), 2, 0.5))
    assert [image.format for image in images] == ["JPEG", "JPEG"]
    assert [image.size for image in images] == [(540, 600), (540, 600)]


def test_frames_are_shrunk_into_the_frame_box(app):
    [image] = frame_images(app.capture_frames((0, 0, *SIZE), 1, 0.5))
    assert image.width <= FRAME_BOX[0] and image.height <= FRAME_BOX[1]


def test_frames_are_taken_the_interval_apart(device, app):
    app.capture_frames((0, 0, *SIZE), 3, 0.5)
    assert device.now == pytest.approx(1.0)


def test_a_native_app_browser_must_provide_the_evidence_capture_hooks(sample, device):
    class WithoutEvidenceHooks(SampleApp):
        reveal_share_buttons = NativeAppBrowser.reveal_share_buttons
        close_caption = NativeAppBrowser.close_caption

    with pytest.raises(TypeError) as refusal:
        WithoutEvidenceHooks(device.phone)
    assert "close_caption" in str(refusal.value)
    assert "reveal_share_buttons" in str(refusal.value)


def test_a_copied_link_resolves_to_the_canonical_post_url_of_the_platform(
    app, monkeypatch
):
    monkeypatch.setattr(
        "taktik.core.shared.native_app_browser.post_link_in",
        lambda platform, value: f"{platform}:{value}",
    )
    assert app.resolve_copied_link("copied") == "sample:copied"


def test_an_app_has_no_share_sheet_ids_of_its_own_by_default():
    assert SampleApp.share_sheet_resource_ids == ()
