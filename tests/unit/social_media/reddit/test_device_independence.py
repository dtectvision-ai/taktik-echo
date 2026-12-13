"""Production Reddit code never holds the screen size of the phone the fixtures came from.

Every distance is derived from the screen size the phone reports or from the bounds of a related
node (docs/reddit-plan.md, "device-independent screen logic"). A literal width or height of the
capture phone is the clearest sign that this rule was broken.
"""

import ast
import re

from unit.paths import CORE
from unit.social_media.reddit.replay import MANIFEST

REDDIT = CORE / "taktik/core/social_media/reddit"
FOUNDATION_MODULES = {"ui/constants.py", "services/browsing/version.py"}
# The layout of docs/reddit-plan.md: the readers hold every geometry rule of the Home feed.
HOME_MODULES = {
    "ui/screen.py",
    "ui/posts.py",
    "services/browsing/navigation.py",
    "services/browsing/browser.py",
}
INSPECTION_MODULES = {
    "ui/detail.py",
    "ui/visits.py",
    "services/browsing/inspection.py",
    "services/browsing/links.py",
}


def dimension_literals(source, size):
    """Each number equal to a dimension of `size`, and each text naming one as its own token."""
    return [
        (node.lineno, node.value)
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Constant) and names_a_dimension(node.value, size)
    ]


def names_a_dimension(value, size):
    if isinstance(value, bool):
        return False
    if isinstance(value, int | float):
        return value in size
    dimension = r"(?<!\d)(?:" + "|".join(str(d) for d in size) + r")(?!\d)"
    return isinstance(value, str) and re.search(dimension, value) is not None


def production_sources():
    return sorted(REDDIT.rglob("*.py"))


def test_the_check_finds_a_dimension_written_as_a_number_or_in_text():
    size = (720, 1600)
    source = (
        'MARGIN = 720\nHEIGHT = 1600.0\nLABEL = "720x1600"\nOK = 17200\nFLAG = True\n'
    )
    assert dimension_literals(source, size) == [
        (1, 720),
        (2, 1600.0),
        (3, "720x1600"),
    ]


def test_the_foundation_home_and_inspection_modules_exist_to_be_checked():
    names = {path.relative_to(REDDIT).as_posix() for path in production_sources()}
    assert FOUNDATION_MODULES | HOME_MODULES | INSPECTION_MODULES <= names


def test_no_production_reddit_code_holds_the_captured_screen_size():
    sources = production_sources()
    assert sources, f"No production Reddit code under {REDDIT}."
    findings = [
        f"{path.relative_to(CORE)}:{line}: {value!r}"
        for path in sources
        for line, value in dimension_literals(
            path.read_text(encoding="utf-8"), MANIFEST["size"]
        )
    ]
    assert not findings
