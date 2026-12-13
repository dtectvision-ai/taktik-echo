"""Complete native menu surface used to distinguish disjoint external windows."""

from taktik.core.shared.ui.geometry import (
    bounds,
    intersection,
    required_bounds,
    text_of,
)

from ..constants import PACKAGE
from ..nodes import visible


def menu_bounds(window, viewport):
    closes = window.xpath(
        './/*[@class="android.widget.Button" and @content-desc="Close"]'
    )
    if len(closes) != 1:
        return None
    close = closes[0]
    sheet = close.getparent()
    shell = sheet.getparent()
    rect = bounds(sheet)
    if (
        sheet.get("class") != "android.widget.LinearLayout"
        or shell is None
        or len(sheet) != 2
        or sheet[0] is not close
        or sheet[1].get("class") != "android.view.ViewGroup"
        or shell.get("class") != "android.widget.FrameLayout"
        or len(shell) != 1
        or rect is None
        or bounds(shell) != rect
        or not visible(shell, viewport)
        or close.get("clickable") != "true"
        or not visible(close, viewport)
        or required_bounds(close)[:3] != rect[:3]
        or bounds(sheet[1]) != (rect[0], required_bounds(close)[3], rect[2], rect[3])
    ):
        return None
    owner = shell
    while owner.get("resource-id") != "android:id/content":
        parent = owner.getparent()
        if parent is None or parent is window or len(parent) != 1:
            return None
        owner = parent
    descendants = set(sheet.iter("node"))
    if any(
        node.get("package") != PACKAGE
        or node.get("enabled") != "true"
        or node.get("visible-to-user") != "true"
        for node in sheet.iterancestors("node")
    ):
        return None
    for node in window.iter("node"):
        if node not in descendants:
            if text_of(node) or node.get("clickable") == "true":
                return None
            continue
        node_rect = bounds(node)
        if (
            node.get("package") != PACKAGE
            or node.get("enabled") != "true"
            or node.get("visible-to-user") != "true"
            or node_rect is None
            or intersection(node_rect, rect) != node_rect
        ):
            return None
    return rect
