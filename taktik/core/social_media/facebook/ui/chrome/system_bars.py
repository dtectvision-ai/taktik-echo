"""The status and navigation bars Android draws over the Facebook window.

Android draws both bars as System UI windows above the app. A layout that is not edge to edge also
keeps their backgrounds in its own window and starts its content below the status bar; Facebook on
Android 16 is edge to edge, so there only the System UI windows say where the bars are.
Either way the bars are system chrome: never content, and never a foreign overlay.
"""

from dataclasses import dataclass

from lxml.etree import _Element

from taktik.core.shared.ui.geometry import bounds

from ..models import Rect
from ..nodes import status_bar_bounds

SYSTEM_UI = "com.android.systemui"
NAVIGATION_BACKGROUND = "android:id/navigationBarBackground"


@dataclass(frozen=True)
class SystemBars:
    status: Rect | None
    navigation: Rect | None
    windows: tuple[_Element, ...]

    def inset(self, rect: Rect) -> Rect:
        left, top, right, bottom = rect
        if self.status is not None:
            top = max(top, self.status[3])
        if self.navigation is not None:
            bottom = min(bottom, self.navigation[1])
        return left, top, right, bottom


def _bar_edge(window, size):
    """The display edge a System UI bar window is anchored to, or None for any other window."""
    rect = bounds(window)
    if (
        window.get("package") != SYSTEM_UI
        or rect is None
        or rect[0] > 0
        or rect[2] < size[0]
        or not 0 < rect[3] - rect[1] < size[0] * 0.25
    ):
        return None
    if rect[1] <= 0:
        return "top"
    if rect[3] >= size[1]:
        return "bottom"
    return None


def bar_windows(root, size):
    return tuple(window for window in root if _bar_edge(window, size))


def system_bars(root, window, size) -> SystemBars:
    """Raises ValueError when the window's own status-bar background is malformed."""
    statuses, navigations = [], []
    windows = bar_windows(root, size)
    for bar in windows:
        rect = bounds(bar)
        (statuses if _bar_edge(bar, size) == "top" else navigations).append(rect)
    if (decor := status_bar_bounds(window)) is not None:
        statuses.append(decor)
    navigations.extend(
        rect
        for node in window.iter("node")
        if node.get("resource-id") == NAVIGATION_BACKGROUND and (rect := bounds(node))
    )
    return SystemBars(
        max(statuses, key=lambda rect: rect[3], default=None),
        min(navigations, key=lambda rect: rect[1], default=None),
        windows,
    )
