"""The Reddit captures laid out on other screen sizes, so readers are replayed beyond one phone.

The captured screen is 720 x 1600 (20:9). The other sizes are a smaller and a larger phone with a
19.5:9 aspect ratio, so both the scale and the aspect ratio change.
"""

from itertools import combinations

import pytest
from lxml import etree
from unit.shared.rescaled_screens import rescale
from unit.social_media.reddit.replay import CAPTURED_SIZE, MANIFEST, xml

from taktik.core.shared.ui.geometry import bounds

SMALLER = (540, 1170)
LARGER = (1440, 3120)
SIZES = [SMALLER, LARGER]
CAPTURES = [name.removesuffix(".xml") for name in sorted(MANIFEST["files"])]
SYSTEM_UI = "com.android.systemui"
#: Pairs of bound indexes on the same axis: left and right, then top and bottom.
EDGES_ON_ONE_AXIS = [(i, j) for axis in ((0, 2), (1, 3)) for i in axis for j in axis]


def sign(value):
    return (value > 0) - (value < 0)


def nodes(document):
    return list(etree.fromstring(document.encode("utf-8")).iter("node"))


def without_bounds(node):
    return {key: value for key, value in node.attrib.items() if key != "bounds"}


def paired(name, size):
    """Each captured node with its rescaled counterpart, in document order."""
    captured = nodes(xml(name))
    rescaled = nodes(rescale(xml(name), CAPTURED_SIZE, size))
    assert len(captured) == len(rescaled)
    return list(zip(captured, rescaled))


@pytest.mark.parametrize("name", CAPTURES)
def test_rescaling_to_the_captured_size_changes_nothing(name):
    for before, after in paired(name, CAPTURED_SIZE):
        assert before.attrib == after.attrib


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("name", CAPTURES)
def test_text_classes_ids_flags_and_nesting_stay_as_captured(name, size):
    for before, after in paired(name, size):
        assert without_bounds(before) == without_bounds(after)
        assert len(before) == len(after)


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("name", CAPTURES)
def test_every_bound_is_scaled_on_its_own_axis(name, size):
    (captured_width, captured_height), (width, height) = CAPTURED_SIZE, size
    for before, after in paired(name, size):
        left, top, right, bottom = bounds(before)
        expected = (
            left * width / captured_width,
            top * height / captured_height,
            right * width / captured_width,
            bottom * height / captured_height,
        )
        assert all(
            abs(edge - exact) <= 0.5 for edge, exact in zip(bounds(after), expected)
        )


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("name", CAPTURES)
def test_the_screen_edges_and_the_system_bars_stay_on_the_screen_edges(name, size):
    width, height = size
    rescaled = nodes(rescale(xml(name), CAPTURED_SIZE, size))
    rects = [bounds(node) for node in rescaled]
    # A dialog's capture holds no full-screen window, but the system bars still span the screen.
    assert (min(r[0] for r in rects), min(r[1] for r in rects)) == (0, 0)
    assert (max(r[2] for r in rects), max(r[3] for r in rects)) == (width, height)
    assert all(0 <= l <= r <= width and 0 <= t <= b <= height for l, t, r, b in rects)
    status_bar = [
        bounds(n)
        for n in rescaled
        if n.get("resource-id") == f"{SYSTEM_UI}:id/status_bar"
    ]
    navigation_bar = [
        bounds(n)
        for n in rescaled
        if n.get("resource-id") == f"{SYSTEM_UI}:id/navigation_bar_frame"
    ]
    assert [rect[1] for rect in status_bar] == [0]
    assert [rect[3] for rect in navigation_bar] == [height]


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("name", CAPTURES)
def test_shared_edges_stay_shared_and_no_two_edges_swap_order(name, size):
    edges = [(bounds(before), bounds(after)) for before, after in paired(name, size)]
    for (a, a_scaled), (b, b_scaled) in combinations(edges, 2):
        for i, j in EDGES_ON_ONE_AXIS:
            before = sign(a[i] - b[j])
            after = sign(a_scaled[i] - b_scaled[j])
            assert after == before or (before != 0 and after == 0)
