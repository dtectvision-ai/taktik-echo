"""Passive recognition of the captured blank Facebook startup shell."""

from taktik.core.shared.ui.geometry import bounds, intersection, text_of
from taktik.core.social_media.facebook.ui.chrome.system_bars import system_bars
from taktik.core.social_media.facebook.ui.constants import PACKAGE
from taktik.core.social_media.facebook.ui.nodes import parse

# Layout, plus the unlabeled logo images of Facebook's launch splash: a startup shell shows
# nothing to read and nothing to press.
PASSIVE_CLASSES = {
    "android.widget.ImageView",
    "android.widget.FrameLayout",
    "android.widget.LinearLayout",
    "android.widget.HorizontalScrollView",
    "androidx.viewpager.widget.ViewPager",
    "android.view.View",
}


def blank_startup(xml, size):
    root = parse(xml)
    if root is None:
        return False
    windows = [node for node in root if node.get("package") == PACKAGE]
    if len(windows) != 1:
        return False
    window = windows[0]
    outer = bounds(window)
    if outer is None or intersection(outer, (0, 0, *size)) != outer:
        return False
    try:
        bars = system_bars(root, window, size)
    except ValueError:
        return False
    if bars.status is None or not window.xpath(
        './/*[@resource-id="android:id/content"]'
    ):
        return False
    for node in window.iter("node"):
        rect = bounds(node)
        if (
            node.get("package") != PACKAGE
            or node.get("class") not in PASSIVE_CLASSES
            or text_of(node)
            or node.get("hint")
            or rect is None
            or intersection(rect, outer) != rect
            or any(
                node.get(attribute) != "false"
                for attribute in (
                    "clickable",
                    "long-clickable",
                    "checkable",
                    "password",
                )
            )
        ):
            return False
    return all(other is window or other in bars.windows for other in root)
