"""A node's rectangle, read leniently or required of a laid-out node."""

import pytest
from lxml import etree

from taktik.core.shared.ui.geometry import MissingBounds, bounds, required_bounds

DUMP = etree.fromstring(
    '<hierarchy rotation="0">'
    '<node class="android.widget.FrameLayout" bounds="[0,63][1080,2337]"/>'
    "</hierarchy>"
)


def test_a_laid_out_node_has_its_rectangle_either_way():
    node = DUMP[0]
    assert bounds(node) == required_bounds(node) == (0, 63, 1080, 2337)


def test_the_hierarchy_root_has_no_rectangle():
    assert bounds(DUMP) is None


def test_requiring_the_rectangle_of_a_node_without_one_names_the_node():
    with pytest.raises(MissingBounds, match="hierarchy node has no bounds"):
        required_bounds(DUMP)
