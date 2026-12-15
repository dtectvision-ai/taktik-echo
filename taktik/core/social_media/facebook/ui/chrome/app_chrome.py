"""Facebook's own chrome: the bar across the top of a page and the row of tabs.

Both are found by where they sit, not by what they say: the account on one phone has a Menu
button in its top bar and another account has none, and the bar's wrapper class differs too.
"""

from taktik.core.shared.ui.geometry import bounds

from ..models import Rect

# A strip inside one of these scrolls away with the content, so it is content, not chrome.
LISTS = {
    "androidx.recyclerview.widget.RecyclerView",
    "android.widget.ListView",
    "android.widget.ScrollView",
}


def _in_list(node):
    return any(a.get("class") in LISTS for a in node.iterancestors("node"))


def _bar_high(rect, size):
    return 0 < rect[3] - rect[1] < size[0] * 0.25


def _page_top(node, size):
    """The top of the page a strip lies on: its nearest ancestor that is not itself a strip."""
    for ancestor in node.iterancestors("node"):
        if (rect := bounds(ancestor)) is not None and not _bar_high(rect, size):
            return rect[1]
    return None


def top_bar(window, viewport, size) -> Rect | None:
    """The page's top bar: a full-width, bar-high strip holding a control, outside any list,
    that starts at the top of its page or of the viewport; a strip further down is page content.

    Several nested wrappers share the bar's bounds; a taller strip wins, so content is never
    counted as visible beneath any of them.
    """
    bars = [
        rect
        for node in window.iter("node")
        if node.get("visible-to-user") != "false"
        and (rect := bounds(node)) is not None
        and rect[0] <= viewport[0]
        and rect[2] >= viewport[2]
        and _bar_high(rect, size)
        and (page_top := _page_top(node, size)) is not None
        and rect[1] <= max(viewport[1], page_top)
        and not any(a.get("class") in LISTS for a in node.iterancestors("node"))
        and any(n.get("clickable") == "true" for n in node.iter("node"))
    ]
    return min(bars, key=lambda rect: (rect[1], -rect[3]), default=None)


def tab_bar_top(tabs) -> int | None:
    return min((rect[1] for tab in tabs if (rect := bounds(tab))), default=None)
