"""Passive recognition of the captured blank Facebook startup shell."""

from taktik.core.shared.ui.geometry import bounds, intersection, text_of
from taktik.core.social_media.facebook.ui.constants import PACKAGE
from taktik.core.social_media.facebook.ui.nodes import parse, status_bar_bounds

STRUCTURAL_CLASSES = {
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
        status = status_bar_bounds(window)
    except ValueError:
        return False
    content = window.xpath('.//*[@resource-id="android:id/content"]')
    if not status or not content:
        return False
    if any(
        (content_rect := bounds(node)) is None or content_rect[1] < status[3]
        for node in content
    ):
        return False
    for node in window.iter("node"):
        rect = bounds(node)
        if (
            node.get("package") != PACKAGE
            or node.get("class") not in STRUCTURAL_CLASSES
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
    for other in root:
        if other is window:
            continue
        rect = bounds(other)
        if (
            other.get("package") != "com.android.systemui"
            or rect is None
            or intersection(rect, (0, 0, size[0], status[3])) != rect
        ):
            return False
        if any(
            node.get("package") != "com.android.systemui"
            or node.get("clickable") != "false"
            or node.get("long-clickable") != "false"
            or bounds(node) is None
            or intersection(bounds(node), rect) != bounds(node)
            for node in other.iter("node")
        ):
            return False
    return True
