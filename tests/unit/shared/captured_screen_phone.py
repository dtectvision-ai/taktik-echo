"""The real Phone over a simulated Android transport that shows captured screens.

A browser test names the captures it needs and switches `screen` to play what the phone shows next,
or lists in `after_tap`, `after_back` and `after_url` the screen a tap, a Back press or a VIEW intent
leads to. Every read and input is recorded, so a test can
assert that a refused action touched nothing. `selector_platforms` are the platforms whose selector
catalogues the phone's connection would have matched, which Instagram and TikTok require.
"""

from types import SimpleNamespace

from PIL import Image
from unit.shared.phone_interaction.focused_activity import focused_dump

from taktik.core.shared.device.app_inspection import WINDOW_DISPLAYS_COMMAND
from taktik.core.shared.phone_interaction import Phone
from taktik.core.shared.phone_interaction._device import TaktikDevice


class CapturedScreenPhone:
    def __init__(
        self, screens, screen, *, size, package, seed=1, selector_platforms=()
    ):
        self.screens = screens
        self.screen = screen
        self.size = size
        self.package = package
        self.after_tap = {}
        self.after_back = {}
        self.after_url = {}
        self.reads = 0
        self.inputs = []
        self.now = 0
        self.phone = Phone(
            TaktikDevice(self, "captured-screens", selector_platforms),
            seed=seed,
            clock=lambda: self.now,
            sleep=self.sleep,
        )

    def sleep(self, seconds):
        self.now += seconds

    def window_size(self):
        return self.size

    def dump_hierarchy(self):
        self.reads += 1
        return self.screens[self.screen]

    def screenshot(self):
        return Image.new("RGB", self.size)

    def shell(self, args, **kwargs):
        if args == WINDOW_DISPLAYS_COMMAND:
            return SimpleNamespace(output=focused_dump(self.package), exit_code=0)
        if args[:2] == ["am", "start"]:
            self.inputs.append(("url", args[-2]))
            self.screen = self.after_url.get(self.screen, self.screen)
        return SimpleNamespace(output="", exit_code=0)

    def click(self, x, y):
        self.inputs.append(("tap", x, y))
        self.screen = self.after_tap.get(self.screen, self.screen)

    def long_click(self, x, y, duration=0):
        self.click(x, y)

    def press(self, key):
        self.inputs.append(("press", key))
        if key == "back":
            self.screen = self.after_back.get(self.screen, self.screen)

    def swipe_points(self, points, duration):
        self.inputs.append(("swipe", points))

    def swipe(self, *args, **kwargs):
        self.inputs.append(("swipe", args))
