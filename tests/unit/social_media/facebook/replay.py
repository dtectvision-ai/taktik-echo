"""Captured screens over the real Phone/backend and simulated Android transport."""

import functools
from pathlib import Path
from types import SimpleNamespace

from lxml import etree
from PIL import Image
from unit.shared.phone_interaction.focused_activity import focused_dump

from taktik.core.shared.device.app_inspection import WINDOW_DISPLAYS_COMMAND
from taktik.core.shared.phone_interaction import Phone
from taktik.core.shared.phone_interaction._device import TaktikDevice

FIXTURES = Path(__file__).parent / "fixtures"
LAUNCHER = "com.android.launcher3"


@functools.cache
def xml(name):
    return (FIXTURES / (name + ".xml")).read_text(encoding="utf-8")


@functools.lru_cache(maxsize=64)
def _clickables(hierarchy):
    """Each clickable node of a screen, as (bounds, label) in document order: read once per screen,
    not at every tap."""
    from taktik.core.shared.ui.geometry import bounds

    nodes = etree.fromstring(hierarchy.encode()).xpath('.//*[@clickable="true"]')
    return tuple((rect, _label(node)) for node in nodes if (rect := bounds(node)))


def _label(node):
    """A wordless button is named by its one descendant text, as the reader names it."""
    from taktik.core.shared.ui.geometry import text_of

    label = text_of(node)
    if label:
        return label
    texts = {text_of(n) for n in node.iterdescendants()} - {""}
    return texts.pop() if len(texts) == 1 else ""


def with_home_chrome(captured):
    """Synthetic startup chrome around a captured collapsed Home card."""
    root = etree.fromstring(captured.encode())
    chrome = etree.fromstring(xml("home").encode()).xpath(
        './/*[starts-with(@content-desc,"Home, tab")]/..'
    )[0]
    chrome.set("drawing-order", "99")
    root[0][0].append(chrome)
    return etree.tostring(root, encoding="unicode")


class Replay:
    def __init__(self, screen="home", *, seed=1, size=(1080, 2340)):
        self.screen = screen
        self.size = size
        self.launches = []
        self.lifecycle = []
        self.taps = []
        self.gestures = []
        self.next_scroll = "advance-home"
        self.version_name = "587.0.0.39.55"
        self.version_code = 707414324
        self.installed = True
        # Home puts the launcher in front of whatever app is there, until the next launch.
        self.at_launcher = False
        self.now = 0
        self.screens = {}
        self.transitions = {}
        self.returns = {}
        self.phone = Phone(
            TaktikDevice(self, "facebook-replay"),
            seed=seed,
            clock=lambda: self.now,
            sleep=self.sleep,
        )

    def sleep(self, seconds):
        self.now += seconds

    def shell(self, args, **kwargs):
        if args == WINDOW_DISPLAYS_COMMAND:
            output = focused_dump(LAUNCHER if self.at_launcher else self.foreground())
        elif args[:2] == ["am", "get-current-user"]:
            output = "0"
        elif args[:3] == ["pm", "list", "packages"]:
            output = "package:com.facebook.katana" if self.installed else ""
        elif args[:2] == ["dumpsys", "package"]:
            output = f"Packages:\n  Package [com.facebook.katana] (fixture):\n    versionName={self.version_name}\n    versionCode={self.version_code} minSdk=26\n    User 0: installed=true hidden=false\n"
        elif args[:3] == ["cmd", "package", "resolve-activity"]:
            output = LAUNCHER + "/.Launcher"
        else:
            raise AssertionError(args)
        return SimpleNamespace(output=output, exit_code=0)

    def window_size(self):
        return self.size

    def dump_hierarchy(self):
        return (
            self.screens[self.screen]
            if self.screen in self.screens
            else xml(self.screen)
        )

    def foreground(self):
        """The package whose activity has focus; a test swaps it to put another app in front."""
        return "com.facebook.katana"

    def app_start(self, package):
        self.launches.append(package)
        self.lifecycle.append(("start", package))
        self.at_launcher = False

    def app_stop(self, package):
        self.lifecycle.append(("stop", package))

    def screenshot(self):
        return Image.new("RGB", self.window_size())

    def long_click(self, x, y, duration=0):
        self.click(x, y)

    def click(self, x, y):
        hits = [
            (rect, label)
            for rect, label in _clickables(self.dump_hierarchy())
            if rect[0] <= x < rect[2] and rect[1] <= y < rect[3]
        ]
        _, label = min(
            hits, key=lambda hit: (hit[0][2] - hit[0][0]) * (hit[0][3] - hit[0][1])
        )
        self.taps.append(label)
        if (self.screen, label) in self.transitions:
            outcome = self.transitions[self.screen, label]
            if callable(outcome):
                outcome()
            else:
                self.screen = outcome
        elif label.startswith("Profile, tab"):
            self.screen = "own-profile"
        elif label == "More profile settings":
            self.screen = "own-settings"
        elif label == "Back" and self.screen in {"own-settings", "own-settings-link"}:
            self.screen = "own-profile"
        elif label.startswith("Home, tab"):
            self.screen = "home"
        elif label.startswith("Reels, tab"):
            self.screen = "reels"
        else:
            raise AssertionError(label)

    def press(self, key):
        if key == "back" and self.screen in self.returns:
            self.screen = self.returns[self.screen]
        elif key == "back" and self.screen in {"own-settings", "own-settings-link"}:
            self.screen = "own-profile"
        elif key == "home":
            self.at_launcher = True
        else:
            raise AssertionError((self.screen, key))

    def swipe_points(self, points, duration):
        self.gestures.append(points)
        self.screen = (
            "own-settings-link" if self.screen == "own-settings" else self.next_scroll
        )

    def swipe(self, *args, **kwargs):
        self.swipe_points(args, kwargs.get("duration", 0))
