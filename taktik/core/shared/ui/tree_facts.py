"""Facts about the nodes of one unchanging hierarchy, worked out once per reading.

A screen reader asks the same questions of the same nodes many times: is it inside all its
ancestors, which layers cover it. Inside `remembered()` each answer is kept, keyed by node, until
the block ends. Outside it nothing is kept, as a tree that may change between calls requires.
"""

from contextlib import contextmanager
from contextvars import ContextVar

_READING = ContextVar("tree_facts", default=None)


@contextmanager
def remembered():
    """Keep node facts for the reading of one tree that does not change inside the block."""
    token = _READING.set({})
    try:
        yield
    finally:
        _READING.reset(token)


def known(kind):
    """The table of facts of this kind kept for the reading in progress, empty outside one."""
    reading = _READING.get()
    if reading is None:
        return {}
    table = reading.get(kind)
    if table is None:
        table = reading[kind] = {}
    return table


def per_tree(node, build):
    """`build(root)` for the tree holding `node`, built once per reading; None outside a reading,
    where building it for one question would cost more than asking the tree."""
    if _READING.get() is None:
        return None
    table = known(build)
    root = node.getroottree().getroot()
    if root not in table:
        table[root] = build(root)
    return table[root]


def fold_down(node, step, top):
    """`step(parent_value, element)` folded from the root down to `node`, `top` standing for the
    root's missing parent. Every value on the way is kept under `step`, so a chain is walked once
    per reading."""
    table = known(step)
    chain = []
    current = node
    while current is not None and current not in table:
        chain.append(current)
        current = current.getparent()
    value = top if current is None else table[current]
    for element in reversed(chain):
        value = table[element] = step(value, element)
    return value
