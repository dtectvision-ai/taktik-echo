"""Non-post feed modules can prove movement without supplying observations."""

from taktik.core.shared.ui.geometry import required_bounds, text_of

from .feed_modules import feed_modules
from .models import Control, NavigationModule
from .nodes import spans, uncovered_part
from .suggestions import suggestion_trays


def navigation_modules(window, viewport, overlays):
    return (
        reel_trays(window, viewport, overlays)
        + feed_modules(window, viewport, overlays)
        + suggestion_trays(window, viewport, overlays)
    )


def reel_trays(window, viewport, overlays):
    result = []
    for grid in window.xpath(
        './/*[@class="androidx.recyclerview.widget.RecyclerView"]'
    ):
        tiles = grid.xpath(
            './node/node[@class="android.widget.Button" and starts-with(@content-desc,"View reel by ")]'
        )
        if not tiles or len(tiles) != len(grid):
            continue
        labels = tuple(text_of(n) for n in tiles)
        if len(set(labels)) != len(labels):
            continue
        scope = grid.getparent().getparent()
        if scope.get("class") != "android.view.ViewGroup":
            continue
        surfaces = tuple(
            Control(text_of(n), required_bounds(n))
            for n in tiles
            if uncovered_part(n, viewport, overlays)
        )
        if len(surfaces) != len(tiles):
            continue
        evidence = tuple(s for s in spans(scope, viewport, overlays) if s.visible)
        result.append(NavigationModule(("reel_tray", labels), evidence, surfaces))
    return tuple(result)
