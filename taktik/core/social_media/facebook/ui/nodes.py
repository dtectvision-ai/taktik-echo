"""Native node validity and geometry independent of Facebook layout rules."""

from lxml import etree

from taktik.core.shared.text import without_direction_marks
from taktik.core.shared.ui.geometry import (
    UNBOUNDED,
    bounds,
    free_regions,
    intersection,
    required_bounds,
    text_of,
)
from taktik.core.shared.ui.tree_facts import fold_down, known
from taktik.core.social_media.facebook.ui.constants import PACKAGE

from .lengths import rect_size, tap_region_minimum
from .media import photo_sphere
from .models import Control, Span


def parse(xml):
    """The dump's tree, its labels without direction marks, or None when it is not a hierarchy.

    Facebook wraps a right-to-left name in marks inside a label ("Reel by <marks>name<marks>,…")
    and shows the same name bare, so no reader could match the two. An edit field keeps its marks:
    it holds what was typed, which Search compares with its query.
    """
    try:
        root = etree.fromstring(
            xml.encode() if isinstance(xml, str) else xml,
            etree.XMLParser(resolve_entities=False, no_network=True),
        )
    except (etree.XMLSyntaxError, ValueError, TypeError):
        return None
    if root.tag != "hierarchy" or root.getroottree().docinfo.doctype:
        return None
    for node in root.iter("node"):
        if node.get("class") != "android.widget.EditText":
            for attribute in ("text", "content-desc"):
                if value := node.get(attribute):
                    node.set(attribute, without_direction_marks(value))
    return root


def _clip_step(clip, element):
    if clip is None or element.tag == "hierarchy":
        return clip
    outer = None if element.get("visible-to-user") == "false" else bounds(element)
    if outer is None:
        return None
    return (
        max(clip[0], outer[0]),
        max(clip[1], outer[1]),
        min(clip[2], outer[2]),
        min(clip[3], outer[3]),
    )


def exposed(node):
    """The node has bounds, lies whole inside the bounds of itself and each ancestor but the
    hierarchy root, and none of them is hidden. Inside each box is inside the box they share:
    the clip, None once one of them is hidden or has no bounds."""
    rect = bounds(node)
    if rect is None:
        return False
    clip = fold_down(node, _clip_step, UNBOUNDED)
    return clip is UNBOUNDED or (clip is not None and intersection(rect, clip) == rect)


def _owned_step(owned, element):
    return owned and (
        element.tag == "hierarchy"
        or (element.get("package") == PACKAGE and element.get("enabled") != "false")
    )


def native(node):
    return exposed(node) and fold_down(node, _owned_step, True)


def status_bar_bounds(window):
    bars = window.xpath('.//*[@resource-id="android:id/statusBarBackground"]')
    if not bars:
        return None
    if len(bars) != 1:
        raise ValueError("ambiguous native status-bar background")
    bar = bars[0]
    rect, outer = bounds(bar), required_bounds(window)
    if (
        bar.getparent() is not window
        or bar.get("class") != "android.view.View"
        or bar.get("package") != PACKAGE
        or bar.get("enabled") != "true"
        or bar.get("visible-to-user") != "true"
        or text_of(bar)
        or len(bar)
        or not exposed(bar)
        or any(
            bar.get(attribute) != "false"
            for attribute in (
                "clickable",
                "long-clickable",
                "focusable",
                "scrollable",
                "checkable",
            )
        )
        or rect is None
        or rect[:3] != outer[:3]
        or rect[3] - rect[1] > (outer[2] - outer[0]) * 0.25
    ):
        raise ValueError("unrecognized native status-bar background")
    return rect


def _cover(layer):
    """The bounds of a shown FrameLayout holding shown text or input, or None."""
    covers = known(_cover)
    if layer in covers:
        return covers[layer]
    cover = (
        bounds(layer) if layer.get("class") == "android.widget.FrameLayout" else None
    )
    if cover and (
        any(
            a.get("visible-to-user") == "false" for a in (layer, *layer.iterancestors())
        )
        or not any(
            n.get("visible-to-user") != "false"
            and (text_of(n) or n.get("clickable") == "true")
            for n in layer.iter("node")
        )
    ):
        cover = None
    covers[layer] = cover
    return cover


def _covers_step(parent_covers, owner):
    """The covers drawn above `owner` among its siblings, then those above its ancestors, up to
    the window's top layer."""
    parent = owner.getparent()
    if parent is None or parent.tag == "hierarchy":
        return ()
    siblings = list(parent)
    if len(siblings) < 2:
        return parent_covers
    orders = {}
    for index, child in enumerate(siblings):
        value = child.get("drawing-order", "")
        orders[child] = (int(value) if value.isdigit() else index, index)
    return (
        tuple(
            cover
            for layer in siblings
            if layer is not owner
            and orders[layer] > orders[owner]
            and (cover := _cover(layer))
        )
        + parent_covers
    )


def covering_frames(node):
    """Upper sibling layers own their descendants' input and opaque surface."""
    rect = bounds(node)
    if rect is None:
        return ()
    return tuple(
        cover
        for cover in fold_down(node, _covers_step, ())
        if intersection(cover, rect)
    )


def visible(node, viewport, overlays=()):
    rect = bounds(node)
    if not exposed(node) or viewport is None or intersection(rect, viewport) != rect:
        return False
    return not any(
        intersection(rect, cover) for cover in (*overlays, *covering_frames(node))
    )


def uncovered_part(node, viewport, overlays=()):
    rect = bounds(node)
    part = intersection(rect, viewport) if rect and viewport else None
    return (
        exposed(node)
        and part is not None
        and not any(
            intersection(part, cover) for cover in (*overlays, *covering_frames(node))
        )
    )


def controls(scope, viewport, overlays=()):
    minimum = tap_region_minimum(rect_size(viewport))
    result = []
    for node in scope.iter("node"):
        label = text_of(node)
        if not label and photo_sphere(node):
            label = "360 photo"
        if not label and node.get("class") == "android.widget.Button":
            labels = {
                text_of(child)
                for child in node.iterdescendants()
                if visible(child, viewport, overlays)
            } - {""}
            if len(labels) == 1:
                label = labels.pop()
        if (
            (label or node.get("class") == "android.widget.Button")
            and node.get("clickable") == "true"
            and node.get("enabled") == "true"
            and node.get("package") == PACKAGE
            and bounds(node)
            and exposed(node)
        ):
            clipped = intersection(bounds(node), viewport)
            covers = (*overlays, *covering_frames(node))
            regions = list(free_regions(clipped, covers, minimum)) if clipped else []
            regions = [r for r in regions if r[3] - r[1] >= minimum]
            if not regions:
                continue
            rect = max(regions, key=lambda r: (r[2] - r[0]) * (r[3] - r[1]))
            selected = (
                node.get("selected") == "true"
                if node.get("selected") is not None
                else None
            )
            result.append(Control(label, rect, selected))
    return tuple(result)


def spans(scope, viewport, overlays=()):
    result = []
    for node in scope.iter("node"):
        value = text_of(node)
        if (
            value
            and (rect := bounds(node))
            and not any(text_of(child) == value for child in node.iterdescendants())
        ):
            result.append(Span(value, rect, visible(node, viewport, overlays)))
    return tuple(result)
