"""The browsing a platform does through its own Android app, read from the app's screen hierarchy."""

import io
from abc import abstractmethod

from taktik.core.shared.browsing import PlatformError
from taktik.core.shared.device.snapshot import ScreenSnapshot
from taktik.core.shared.platform_browser import PlatformBrowser
from taktik.core.shared.post_urls import post_link_in
from taktik.core.shared.ui.geometry import bounds, nodes

LAUNCH_READS = 10
FRAME_BOX = (1024, 1024)


class NativeAppBrowser(PlatformBrowser, abstract=True):
    """A platform browser that drives the app installed as `package`.

    It reads the app's screen only while the app is in the foreground, and it opens the logged-in
    account's profile from the app's `profile_tab`.

    An app can close while it is browsed, and Android can open it again on its main screen. Every
    screen read is then refused until `start` or `recover` has checked the account again.

    Evidence capture (`browsing_evidence.capture_evidence`) copies the observed post's link through
    the app's share sheet, so only a native app browser declares the hooks it calls.
    """

    package: str
    display_name: str
    workflow: str
    share_sheet_resource_ids: tuple[str, ...] = ()

    def __init__(self, phone, enabled_workflows):
        super().__init__(phone, enabled_workflows)
        self.width, self.height = phone.read("size")
        self.target = ""
        self.verified_account = None
        self._expected = None
        self._process = None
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

    @property
    def browsing_valid(self):
        """Whether the app is in front, still in the process whose account was verified."""
        if self.verified_account is None:
            return False
        try:
            self.snapshot()
        except PlatformError:
            return False
        return True

    def recover(self):
        """Open the app again, check its account and return to the workflow at a new position."""
        if self._expected is None:
            raise PlatformError(
                f"Start {self.display_name} and verify its account first."
            )
        self.start(self._expected, self.workflow, self.target)

    def _open_account(self, account):
        """Open the app on its profile tab, once that names the account."""
        self.verified_account = None
        self.expanded = self.caption_open = False
        self.launch()
        self.go_tab("profile_tab")
        if self._profile_handle().casefold() != account.casefold():
            raise PlatformError(
                f"The active {self.display_name} username does not match the configured "
                "account mapping."
            )
        self.verified_account = self._expected = account

    def launch(self):
        """Open the app, then wait until a snapshot of its screen reads."""
        self._process = None
        self.phone.command("launch", self.package).require()
        for attempt in range(LAUNCH_READS):
            try:
                self.snapshot()
                break
            except PlatformError:
                if attempt == LAUNCH_READS - 1:
                    raise
                self.sleep(0.3)
        self._process = self.phone.app_process(self.package)

    def _require_same_process(self):
        """Refuse an app that closed since `launch`, even one Android opened again."""
        if self._process is None:
            return
        if self.phone.app_process(self.package) == self._process:
            return
        if self.verified_account is not None:
            self.verified_account = None
            self.phone.record_app_exit(self.package, self._process)
        raise PlatformError(f"{self.display_name} closed during the session.")

    def press_back(self):
        """Press Back, but not in an app that closed: Back leaves the screen Android opened it on."""
        self._require_same_process()
        self.phone.command("back").require()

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
        # Checked after the read, during which the app can close and open again.
        self._require_same_process()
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

    def _await_one(self, selectors):
        """Find one control on the screen a navigation tap is still opening."""
        for _ in range(6):
            choices = nodes(self.snapshot(), selectors, (0, 0, self.width, self.height))
            if len(choices) == 1:
                return choices[0]
            self.sleep(0.4)
        raise PlatformError(f"The {self.display_name} control is missing or ambiguous.")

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
