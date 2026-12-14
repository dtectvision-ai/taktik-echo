"""Node facts kept for one reading of an unchanging tree."""

from lxml import etree

from taktik.core.shared.ui.tree_facts import fold_down, remembered


def _tree():
    """hierarchy > a > (b > c, d): a tree for the fold, not a screen."""
    root = etree.Element("hierarchy")
    a = etree.SubElement(root, "node", id="a")
    b = etree.SubElement(a, "node", id="b")
    c = etree.SubElement(b, "node", id="c")
    d = etree.SubElement(a, "node", id="d")
    return root, c, d


def _path(parent_path, element):
    return parent_path + "/" + element.get("id", element.tag)


def _counting(step):
    calls = []

    def counted(value, element):
        calls.append(element)
        return step(value, element)

    return counted, calls


def test_a_fold_runs_from_the_root_down_to_the_node():
    _, c, _ = _tree()

    assert fold_down(c, _path, "") == "/hierarchy/a/b/c"
    with remembered():
        assert fold_down(c, _path, "") == "/hierarchy/a/b/c"


def test_one_reading_works_each_node_out_once():
    _, c, d = _tree()
    step, calls = _counting(_path)

    with remembered():
        fold_down(c, step, "")
        fold_down(c, step, "")
        assert fold_down(d, step, "") == "/hierarchy/a/d"

    assert len(calls) == 5  # hierarchy, a, b, c, then only d


def test_outside_a_reading_a_changed_tree_is_seen():
    _, c, _ = _tree()
    assert fold_down(c, _path, "") == "/hierarchy/a/b/c"

    c.getparent().set("id", "renamed")

    assert fold_down(c, _path, "") == "/hierarchy/a/renamed/c"


def test_a_reading_forgets_its_facts_when_it_ends():
    _, c, _ = _tree()
    with remembered():
        assert fold_down(c, _path, "") == "/hierarchy/a/b/c"

    c.getparent().set("id", "renamed")

    with remembered():
        assert fold_down(c, _path, "") == "/hierarchy/a/renamed/c"
