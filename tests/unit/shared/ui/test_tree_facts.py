"""Node facts kept for one reading of an unchanging tree, and readings kept per dump text."""

from lxml import etree

from taktik.core.shared.ui.tree_facts import fold_down, once_per_dump, per_tree, remembered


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


def test_a_tree_index_is_built_once_per_reading_and_never_outside_one():
    root, c, d = _tree()
    built = []

    def index(tree_root):
        built.append(tree_root)
        return len(list(tree_root.iter()))

    assert per_tree(root, index) is None
    with remembered():
        assert per_tree(c, index) == 5
        assert per_tree(d, index) == 5
    assert built == [root]


def test_the_same_dump_is_read_once_and_each_caller_gets_its_own_copy():
    reads = []

    @once_per_dump
    def read(xml, size):
        reads.append((xml, size))
        return {"xml": xml, "size": size, "words": xml.split()}

    first = read("one dump", (1080, 2400))
    first["words"].append("changed by a caller")
    second = read("one dump", (1080, 2400))

    assert second == {"xml": "one dump", "size": (1080, 2400), "words": ["one", "dump"]}
    assert len(reads) == 1


def test_another_dump_or_screen_size_is_read_again():
    reads = []

    @once_per_dump
    def read(xml, size):
        reads.append((xml, size))
        return len(xml) * size[0]

    read("one dump", (1080, 2400))
    read("another dump", (1080, 2400))
    read("one dump", (720, 1600))
    read(b"one dump", (1080, 2400))

    assert len(reads) == 4


def test_a_size_that_is_not_a_tuple_of_ints_is_read_every_time():
    reads = []

    @once_per_dump
    def read(xml, size):
        reads.append(size)
        return size

    assert read("one dump", [1080, 2400]) == [1080, 2400]
    assert read("one dump", [1080, 2400]) == [1080, 2400]
    assert read("one dump", (1080.0, 2400.0)) == (1080.0, 2400.0)
    assert read("one dump", (1080.0, 2400.0)) == (1080.0, 2400.0)

    assert len(reads) == 4
