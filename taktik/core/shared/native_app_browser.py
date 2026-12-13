"""The browsing a platform does through its own Android app, read from the app's screen hierarchy."""

import io
from abc import abstractmethod

from taktik.core.shared.browsing import PlatformError
from taktik.core.shared.device.snapshot import ScreenSnapshot
from taktik.core.shared.platform_browser import PlatformBrowser
from taktik.core.shared.post_urls import post_link_in
from taktik.core.shared.ui.geometry import bounds

LAUNCH_READS = 10
FRAME_BOX = (1024, 1024)


class NativeAppBrowser(PlatformBrowser, abstract=True):
    """A platform browser that drives the app installed as `package`.

    It reads the app's screen only while the app is in the foreground, and it opens the logged-in
    account's profile from the app's `profile_tab`.

    Evidence capture (`browsing_evidence.capture_evidence`) copies the observed post's link through
    the app's share sheet, so only a native app browser declares the hooks it calls.
    """

    package: str
    display_name: str
    share_sheet_resource_ids: tuple[str, ...] = ()

    def __init__(self, phone, enabled_workflows):
        super().__init__(phone, enabled_workflows)
        self.width, self.height = phone.read("size")
        self.expanded = False
        self.caption_open = False

    def sleep(self, seconds):
        self.phone.wait(seconds, purpose="readiness")

    def start_current_account(self):
        """Open the app on its profile tab and read the logged-in account's handle."""
        self.phone.command("launch", self.package).require()
        self.sleep(1)
        self.go_tab("profile_tab")
        return self._profile_handle()

    def launch(self):
        """Open the app, then wait until a snapshot of its screen reads."""
        self.phone.command("launch", self.package).require()
        for attempt in range(LAUNCH_READS):
            try:
                self.snapshot()
                return
            except PlatformError:
                if attempt == LAUNCH_READS - 1:
                    raise
                self.sleep(0.3)

    def snapshot(self):
        """The root of the app's screen hierarchy."""
        try:
            root = ScreenSnapshot(self.phone.read("hierarchy")).root
            in_foreground = self._covers_half_the_screen(root)
        except PlatformError:
            raise
        except Exception as error:
            raise PlatformError(
                f"Cannot read {self.display_name}'s screen ({type(error).__name__})."
            ) from error
        if not in_foreground:
            raise PlatformError(f"{self.display_name} is not the foreground app.")
        return root

    def _covers_half_the_screen(self, root):
        # Android 16 can report the launcher as resumed while the app is visibly active,
        # so the app's own nodes on screen decide.
        half_the_screen = self.width * self.height * 0.5
        return any(
            _area(bounds(node)) >= half_the_screen
            for node in root.iter()
            if node.get("package") == self.package and bounds(node)
        )

    def tap(self, node):
        self.phone.tap(bounds(node)).require()

    def capture_frames(self, crop, count, interval):
        """JPEG frames of the `crop` region of the screen, `interval` seconds apart."""
        frames = []
        for index in range(count):
            if index:
                self.phone.wait(interval, purpose="frame")
            frames.append(self._frame(crop))
        return frames

    def _frame(self, crop):
        image = self.phone.read("screenshot").crop(crop).convert("RGB")
        image.thumbnail(FRAME_BOX)
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=80)
        return buffer.getvalue()

    def observed_view(self, observation):
        """The post on screen, once it is the observed one, its caption possibly opened since."""
        return self._current(observation, expanded=True)

    def resolve_copied_link(self, value):
        """The canonical post URL named by a copied share link, or None when it names none."""
        return post_link_in(self.name, value)

    @abstractmethod
    def reveal_share_buttons(self, view, observation) -> list:
        """The Share controls of the observed post in `view`, moving them on screen if needed."""

    @abstractmethod
    def close_caption(self) -> None:
        """Close the caption the browser opened, leaving the post selected."""

    @abstractmethod
    def go_tab(self, name):
        """Select the app's navigation tab `name`."""

    @abstractmethod
    def _profile_handle(self) -> str:
        """The handle of the profile on screen."""


def _area(rect):
    left, top, right, bottom = rect
    return (right - left) * (bottom - top)
