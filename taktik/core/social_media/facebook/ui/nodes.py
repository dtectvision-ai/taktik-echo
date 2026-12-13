"""Native node validity and geometry independent of Facebook layout rules."""

from lxml import etree

from taktik.core.shared.ui.geometry import (
    bounds,
    free_regions,
    intersection,
    required_bounds,
    text_of,
)
from taktik.core.social_media.facebook.ui.constants import PACKAGE

from .lengths import rect_size, tap_region_minimum
from .media import photo_sphere
from .models import Control, Span


def parse(xml):
    try:
        root = etree.fromstring(
            xml.encode() if isinstance(xml, str) else xml,
            etree.XMLParser(resolve_entities=False, no_network=True),
        )
    except (etree.XMLSyntaxError, ValueError, TypeError):
        return None
    if root.tag != "hierarchy" or root.getroottree().docinfo.doctype:
        return None
    return root


def exposed(node):
    rect = bounds(node)
    if rect is None:
        return False
    for ancestor in (node, *node.iterancestors()):
        if ancestor.tag == "hierarchy":
            continue
        if ancestor.get("visible-to-user") == "false":
            return False
        outer = bounds(ancestor)
        if outer is None or intersection(rect, outer) != rect:
            return False
    return True


def native(node):
    return exposed(node) and all(
        parent.get("package") == PACKAGE and parent.get("enabled") != "false"
        for parent in (node, *node.iterancestors())
        if parent.tag != "hierarchy"
    )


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


def covering_frames(node):
    """Upper sibling layers own their descendants' input and opaque surface."""
    result = []
    rect = bounds(node)
    if rect is None:
        return ()
    for owner in (node, *node.iterancestors()):
        parent = owner.getparent()
        if parent is None or parent.tag == "hierarchy":
            break
        siblings = list(parent)

        def order(child, siblings=siblings):
            value = child.get("drawing-order", "")
            return (
                int(value) if value.isdigit() else siblings.index(child),
                siblings.index(child),
            )

        for layer in siblings:
            if (
                layer is owner
                or order(layer) <= order(owner)
                or layer.get("class") != "android.widget.FrameLayout"
            ):
                continue
            cover = bounds(layer)
            if (
                not cover
                or not intersection(cover, rect)
                or any(
                    a.get("visible-to-user") == "false"
                    for a in (layer, *layer.iterancestors())
                )
            ):
                continue
            if any(
                n.get("visible-to-user") != "false"
                and (text_of(n) or n.get("clickable") == "true")
                for n in layer.iter("node")
            ):
                result.append(cover)
    return tuple(result)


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
