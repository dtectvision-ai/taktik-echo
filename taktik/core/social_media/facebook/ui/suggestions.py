"""Recommendation headers prove feed movement without becoming authored posts."""

from taktik.core.shared.ui.geometry import (
    bounds,
    intersection,
    required_bounds,
    text_of,
)

from .constants import PACKAGE
from .feed_modules import evidence, named, native
from .models import Control, NavigationModule, Rect
from .nodes import exposed, uncovered_part, visible

GRID = "androidx.recyclerview.widget.RecyclerView"
TITLES = {"Suggested Pages for you", "People you may know", "Suggested for you"}


def profile_surfaces(grid, viewport: Rect, overlays):
    result = []
    for card in grid:
        pictures = [
            node
            for node in card.iter("node")
            if node.get("class") == "android.widget.ImageView"
            and text_of(node).endswith("'s profile picture")
        ]
        if len(pictures) != 1:
            continue
        picture = pictures[0]
        name = text_of(picture).removesuffix("'s profile picture")
        rect = bounds(picture)
        if (
            not name
            or len(card) != 1
            or text_of(card[0]) != name
            or card[0] not in picture.iterancestors()
            or picture.get("enabled") != "true"
            or picture.get("clickable") != "true"
            or any(
                node.get("package") != PACKAGE
                for node in (picture, *picture.iterancestors())
                if node.tag != "hierarchy"
            )
            or not uncovered_part(picture, viewport, overlays)
            or rect is None
            or rect[2] - rect[0] < (viewport[2] - viewport[0]) * 0.45
            or rect[3] - rect[1] < (viewport[2] - viewport[0]) * 0.3
            or (visible_rect := intersection(rect, viewport)) is None
        ):
            continue
        result.append(Control(text_of(picture), visible_rect))
    if len({surface.label for surface in result}) != len(result):
        return ()
    return tuple(result)


def header(row, grid):
    titles = [
        node
        for node in row.iter("node")
        if text_of(node) in TITLES
        and node.get("class") == "android.view.ViewGroup"
        and native(node)
    ]
    options = named(row, "See more options for this post", "android.widget.Button")
    hides = named(row, "Hide", "android.widget.Button")
    if len(titles) != 1 or len(options) != 1 or len(hides) != 1:
        return None
    title, option, hide = titles[0], options[0], hides[0]
    t, o, h = required_bounds(title), required_bounds(option), required_bounds(hide)
    if (
        option.get("clickable") != "true"
        or hide.get("clickable") != "true"
        or not t[0] < o[0] < h[0]
        or not o[1] <= t[1] <= o[3]
        or not o[1] <= h[1] < h[3] <= o[3]
        or max(t[3], o[3]) > required_bounds(grid)[1]
    ):
        return None
    return title, option, hide


def tray_header(row, grids, viewport):
    if (
        row.get("class") != "android.view.ViewGroup"
        or not native(row)
        or len(grids) != 1
    ):
        return None
    grid = grids[0]
    if (
        grid.get("package") != PACKAGE
        or grid.get("enabled") != "true"
        or grid.get("scrollable") != "true"
        or not exposed(grid)
        or not len(grid)
        or required_bounds(grid)[2] - required_bounds(grid)[0]
        < (viewport[2] - viewport[0]) * 0.9
        or any(
            text_of(node).startswith("More options for ")
            and text_of(node) != "More options for this post"
            for node in row.iter("node")
        )
    ):
        return None
    return header(row, grid)


def suggestion_trays(window, viewport, overlays):
    result = []
    for row in window.xpath(f'.//*[@class="{GRID}"]/node'):
        grids = row.xpath(f'.//*[@class="{GRID}"]')
        if not grids:
            continue
        nodes = tray_header(row, grids, viewport)
        if nodes is None or not visible(nodes[0], viewport, overlays):
            continue
        title = text_of(nodes[0])
        surfaces = (
            profile_surfaces(grids[0], viewport, overlays)
            if title == "People you may know"
            else ()
        )
        result.append(
            NavigationModule(
                ("suggestion_tray", title),
                evidence(nodes, viewport, overlays),
                surfaces,
            )
        )
    return tuple(result)


def card_touch_bounds(node, viewport):
    ancestors = [n for n in (node, *node.iterancestors()) if n.tag != "hierarchy"]
    if any(n.get("visible-to-user") == "false" for n in ancestors):
        return None
    rectangles = [bounds(n) for n in ancestors]
    if any(rect is None for rect in rectangles):
        return viewport
    clipped = viewport
    for rect in rectangles:
        clipped = intersection(clipped, rect)
        if clipped is None:
            break
    return clipped


def card_exclusions(window, viewport, modules):
    allowed = {
        (surface.label, intersection(surface.bounds, viewport))
        for module in modules
        for surface in module.surfaces
    }
    # A clipped card is ineligible for actions but still intercepts native input.
    return tuple(
        clipped
        for row in window.xpath(f'.//*[@class="{GRID}"]/node')
        if row.xpath(f'.//*[@class="{GRID}"]')
        for node in row.iter("node")
        if node.get("clickable") == "true"
        and (clipped := card_touch_bounds(node, viewport)) is not None
        and (text_of(node), clipped) not in allowed
    )
