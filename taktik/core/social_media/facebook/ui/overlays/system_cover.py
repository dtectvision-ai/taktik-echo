"""Captured Android shade recognition and non-actionable continuity evidence."""

from taktik.core.shared.ui.geometry import bounds

from ..chrome.system_bars import SYSTEM_UI, bar_windows
from ..constants import PACKAGE
from ..models import CoveredContext, CoveredSource

NOTIFICATION_PANEL = SYSTEM_UI + ":id/notification_panel"


def system_shade(root, size):
    """The pulled-down notification shade: one full-display System UI window holding the panel.

    The system bars may stay drawn beside it; what else the vendor layers into it varies.
    """
    others = [node for node in root if node not in bar_windows(root, size)]
    windows = [node for node in others if node.get("package") == SYSTEM_UI]
    if len(windows) != 1 or any(
        node.get("package") not in {SYSTEM_UI, PACKAGE} for node in others
    ):
        return None
    window = windows[0]
    if (
        window.get("class") != "android.widget.FrameLayout"
        or not full_layer(window, size)
        or any(node.get("package") != SYSTEM_UI for node in window.iter("node"))
        or window.xpath('.//*[@resource-id="com.android.systemui:id/clipboard_ui"]')
    ):
        return None
    panels = [node for node in window if node.get("resource-id") == NOTIFICATION_PANEL]
    if len(panels) != 1 or not full_layer(panels[0], size):
        return None
    return window


def full_layer(node, size):
    return (
        bounds(node) == (0, 0, *size)
        and node.get("enabled") == "true"
        and node.get("visible-to-user") == "true"
    )


def source_evidence(post):
    return CoveredSource(
        post.content_key,
        post.bounds,
        post.author.bounds if post.author is not None else None,
        tuple(media.bounds for media in post.media),
    )


def context_evidence(screen):
    return CoveredContext(
        screen.kind,
        screen.viewport,
        screen.query,
        screen.search_tab,
        tuple(source_evidence(post) for post in screen.posts),
        screen.empty,
    )
