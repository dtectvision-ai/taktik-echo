"""Captured Reddit screens over the real Phone and a simulated Android transport.

The build, the launcher activity and the screen size come from the fixture manifest, so the
replay answers what the capture phone answered. A test changes `version_name`, `version_code` or
`installed` to play another build, sets `screen` to play another capture, and lists in
`after_swipe` the capture an upward swipe leads to, in `after_reveal` the capture a downward swipe
leads to, in `transitions` the capture a tap on a labelled control leads to, and in `returns` the
capture the Back key leads to. A transition may also map the typed text to the capture it leads
to, as Send does. A tap or a Back the test did not list fails the test, so no input goes
unnoticed, and so does a gesture that touches an interactive app post. `variants` holds synthetic
hierarchies a test plays in place of a named capture. With `size`, every capture is replayed
rescaled to that screen, geometry only.

`points` records where each tap landed, so a test can tell which part of a post it touched, and
`copies` maps a tap, as `transitions` names it, to the text it puts on `clipboard`.
`arriving` maps a capture to a synthetic hierarchy that the first read after a tap leads to it
shows instead, as a screen still moving into place.
`touch_targets` maps a capture to the resource IDs of nodes that Reddit answers touches on
without marking them clickable, such as the author line of a post detail; a tap inside one is
named by that resource ID.

Taktik Keyboard types into the one search field: a tap on a text field only focuses it, the
field of the captures in `typing` shows the typed text, a tap that opens one of them empties it,
and the first typed text moves the screen to the capture `typing` names, as the suggestions show
up. `keyboard_selections` counts the
selections of Taktik Keyboard; `route_keyboard` routes the keyboard helpers to the replays.

Reddit starts in front. A stop or the Home key puts the launcher in front, and a launch brings
Reddit back on `screen`, after `loading_seconds` of the replay clock on the loading capture.
"""

import json
import weakref
from pathlib import Path
from types import SimpleNamespace

import pytest
from lxml import etree
from PIL import Image
from unit.shared.phone_interaction.focused_activity import focused_dump
from unit.shared.rescaled_screens import rescale

from taktik.core.shared.device.app_inspection import WINDOW_DISPLAYS_COMMAND
from taktik.core.shared.input import taktik_keyboard as keyboard
from taktik.core.shared.phone_interaction import Phone
from taktik.core.shared.phone_interaction._device import TaktikDevice
from taktik.core.shared.ui.geometry import bounds

FIXTURES = Path(__file__).parent / "fixtures"
MANIFEST = json.loads((FIXTURES / "manifest.json").read_text(encoding="utf-8"))
CAPTURED_SIZE = tuple(MANIFEST["size"])
LAUNCHER = "com.sec.android.app.launcher"
LAUNCHER_ACTIVITY = ".activities.LauncherActivity"
INTERACTIVE_POST = "post_dev_platform_custom_post"
EDIT_TEXT = "android.widget.EditText"
# The keyboard helpers name the phone by its serial, so each replay has its own.
REPLAYS = weakref.WeakValueDictionary()


def xml(name):
    return (FIXTURES / (name + ".xml")).read_text(encoding="utf-8")


class Replay:
    def __init__(self, screen="home", *, size=CAPTURED_SIZE, seed=1):
        self.screen = screen
        self.size = tuple(size)
        self.package = MANIFEST["package"]
        self.activity = MANIFEST["activity"]
        self.version_name = MANIFEST["version_name"]
        self.version_code = MANIFEST["version_code"]
        self.installed = True
        self.after_swipe = {"home": "home-scrolled"}
        self.after_reveal = {}
        self.variants = {}
        self.arriving = {}
        self.in_motion = None
        self.transitions = {}
        self.returns = {}
        self.running = True
        self.loading_seconds = 0
        self.launched_at = None
        self.launches = []
        self.stops = []
        self.taps = []
        self.points = []
        self.copies = {}
        self.clipboard = ""
        self.touch_targets = {}
        self.gestures = []
        self.keys = []
        self.typing = {}
        self.typed = ""
        self.keyboard_selections = 0
        self.now = 0
        serial = f"reddit-replay-{id(self)}"
        REPLAYS[serial] = self
        self.phone = Phone(
            TaktikDevice(self, serial),
            seed=seed,
            clock=lambda: self.now,
            sleep=self.sleep,
        )

    def sleep(self, seconds):
        self.now += seconds

    def shell(self, args, **kwargs):
        return SimpleNamespace(output=self._shell_output(args), exit_code=0)

    def _shell_output(self, args):
        if args[:2] == ["am", "get-current-user"]:
            return "0"
        if args[:3] == ["pm", "list", "packages"]:
            return f"package:{self.package}" if self.installed else ""
        if args[:2] == ["dumpsys", "package"]:
            return (
                f"Packages:\n  Package [{self.package}] (fixture):\n"
                f"    versionName={self.version_name}\n"
                f"    versionCode={self.version_code} minSdk=32\n"
                "    User 0: installed=true hidden=false\n"
            )
        if args == WINDOW_DISPLAYS_COMMAND:
            return focused_dump(*self.foreground())
        if args[:3] == ["cmd", "package", "resolve-activity"]:
            return f"{LAUNCHER}/{LAUNCHER_ACTIVITY}"
        # TaktikDevice turns an Exception into an InteractionError, so only a pytest failure
        # keeps an unexpected command loud.
        pytest.fail(f"Unexpected Android command: {args}")

    def window_size(self):
        return self.size

    def foreground(self):
        if self.running:
            return self.package, self.activity
        return LAUNCHER, LAUNCHER_ACTIVITY

    def shown(self):
        if not self.running:
            # No launcher capture exists, so a read of it is a test that went astray.
            pytest.fail("The replay has no capture of the launcher.")
        if self.launched_at is not None and (
            self.now - self.launched_at < self.loading_seconds
        ):
            return "home-loading"
        return self.screen

    def dump_hierarchy(self):
        shown = self.shown()
        captured = self.in_motion or self.variants.get(shown) or xml(shown)
        self.in_motion = None
        if shown in self.typing or shown in self.typing.values():
            captured = with_field_text(captured, self.typed)
        if self.size == CAPTURED_SIZE:
            return captured
        return rescale(captured, CAPTURED_SIZE, self.size)

    def app_current(self):
        package, activity = self.foreground()
        return {"package": package, "activity": activity}

    def app_start(self, package, activity=None):
        self.launches.append((package, activity))
        if package == self.package:
            self.running = True
            self.launched_at = self.now

    def app_stop(self, package):
        self.stops.append(package)
        if package == self.package:
            self.running = False

    def screenshot(self):
        return Image.new("RGB", self.size)

    def click(self, x, y):
        hierarchy = self.dump_hierarchy()
        label = touched_target(hierarchy, self.touch_targets.get(self.screen, ()), x, y)
        if label is None:
            if tapped_node(hierarchy, x, y).get("class") == EDIT_TEXT:
                return
            label = tapped_label(hierarchy, x, y)
        self.taps.append(label)
        self.points.append((x, y))
        if (self.screen, label) not in self.transitions:
            pytest.fail(f"Unexpected tap on {label!r} over {self.screen}.")
        self.clipboard = self.copies.get((self.screen, label), self.clipboard)
        following = self.transitions[self.screen, label]
        if isinstance(following, dict):
            following = following[self.typed]
        if following in self.typing:
            self.typed = ""
        self.screen = following
        self.in_motion = self.arriving.get(following)

    def long_click(self, x, y, duration=0):
        self.click(x, y)

    def press(self, key):
        self.keys.append(key)
        if key == "home":
            self.running = False
        elif key == "back":
            if self.screen not in self.returns:
                pytest.fail(f"Unexpected Back over {self.screen}.")
            self.screen = self.returns[self.screen]

    def swipe_points(self, points, duration):
        if touches_interactive_post(self.dump_hierarchy(), points):
            pytest.fail(f"A gesture touched an interactive post over {self.screen}.")
        self.gestures.append(points)
        finger_down = points[-1][1] > points[0][1]
        following = self.after_reveal if finger_down else self.after_swipe
        self.screen = following.get(self.screen, self.screen)

    def swipe(self, x1, y1, x2, y2, duration=0):
        """A flick: a straight two-point swipe."""
        self.swipe_points([(x1, y1), (x2, y2)], duration)

    def select_keyboard(self):
        self.keyboard_selections += 1
        return True

    def clear_text(self):
        self.typed = ""
        return True

    def type_text(self, text):
        self.typed += text
        self.screen = self.typing.get(self.screen, self.screen)
        return True


def route_keyboard(monkeypatch):
    """Taktik Keyboard on every replay: its helpers reach the replay of the serial they name."""
    monkeypatch.setattr(
        keyboard, "run_adb_shell", lambda serial, args: keyboard.TAKTIK_KEYBOARD_IME
    )
    monkeypatch.setattr(
        keyboard, "select_taktik_keyboard", lambda s: REPLAYS[s].select_keyboard()
    )
    monkeypatch.setattr(keyboard, "wait_until_bound", lambda serial: None)
    monkeypatch.setattr(
        keyboard, "clear_text_with_taktik_keyboard", lambda s: REPLAYS[s].clear_text()
    )
    monkeypatch.setattr(
        keyboard,
        "type_text_human",
        lambda s, text, **options: REPLAYS[s].type_text(text),
    )
    monkeypatch.setattr(keyboard, "restore_original_keyboard", lambda serial: True)


def with_field_text(hierarchy, text):
    root = etree.fromstring(hierarchy.encode("utf-8"))
    (field,) = root.xpath(f'//node[@class="{EDIT_TEXT}"]')
    field.set("text", text)
    return etree.tostring(root, encoding="unicode")


def tapped_node(hierarchy, x, y):
    """The clickable node drawn on top under the point: the last one in document order, as a child
    follows its parent and a later sibling draws over an earlier one, like a collapsed toolbar over
    the community header scrolled beneath it."""
    root = etree.fromstring(hierarchy.encode("utf-8"))
    hits = [
        node
        for node in root.iter("node")
        if node.get("clickable") == "true"
        and (rect := bounds(node))
        and rect[0] <= x < rect[2]
        and rect[1] <= y < rect[3]
    ]
    if not hits:
        pytest.fail(f"A tap at {(x, y)} hit no clickable node.")
    return hits[-1]


def touched_target(hierarchy, resource_ids, x, y):
    """The resource ID of the listed node under the point, or None."""
    root = etree.fromstring(hierarchy.encode("utf-8"))
    for node in root.iter("node"):
        rect = bounds(node)
        if (
            node.get("resource-id") in resource_ids
            and rect
            and rect[0] <= x < rect[2]
            and rect[1] <= y < rect[3]
        ):
            return node.get("resource-id")
    return None


def tapped_label(hierarchy, x, y):
    """The label of the tapped node: its own or its first descendant's text, else description, else
    its resource ID."""
    target = tapped_node(hierarchy, x, y)
    for attribute in ("text", "content-desc"):
        for node in target.iter("node"):
            if label := node.get(attribute):
                return label
    return target.get("resource-id")


def touches_interactive_post(hierarchy, points):
    root = etree.fromstring(hierarchy.encode("utf-8"))
    posts = [
        bounds(node)
        for node in root.iter("node")
        if node.get("resource-id") == INTERACTIVE_POST
    ]
    return any(
        left <= x < right and top <= y < bottom
        for left, top, right, bottom in posts
        for x, y, *_ in points
    )
