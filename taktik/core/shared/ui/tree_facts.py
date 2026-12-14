"""Facts about the nodes of one unchanging hierarchy, worked out once per reading.

A screen reader asks the same questions of the same nodes many times: is it inside all its
ancestors, which layers cover it. Inside `remembered()` each answer is kept, keyed by node, until
the block ends. Outside it nothing is kept, as a tree that may change between calls requires.

Across readings only `once_per_dump` keeps anything, keyed by the dump text itself.
"""

from contextlib import contextmanager
from contextvars import ContextVar
from copy import copy, deepcopy
from dataclasses import fields, is_dataclass
from functools import lru_cache, wraps

_READING: ContextVar[dict | None] = ContextVar("tree_facts", default=None)

#: Dumps whose readings are kept: a wait polls one screen a few times, and a flow returns to the
#: screens it just left.
DUMPS_KEPT = 16

#: Values nothing can change in place.
_ATOMS = frozenset({str, int, float, complex, bool, bytes, type(None)})


def once_per_dump(read):
    """`read(xml, size)`, a pure reader of a dump, worked out once per dump text and screen size.

    Polling a screen that has not changed yields the same dump, and its reading is kept. The key
    is the dump itself, so a kept reading cannot go stale. Each call gets its own copy of every
    part a caller can change in place (a dict, a list); the parts nothing can change (atoms, and
    tuples and frozen dataclasses made only of them) are shared. A dump that is neither str nor
    bytes, or a size that is not a tuple of ints, is read every time.
    """

    @lru_cache(maxsize=DUMPS_KEPT, typed=True)
    def kept(xml, size):
        reading = read(xml, size)
        immutable = set()
        _immutable_parts(reading, immutable)
        return reading, immutable

    @wraps(read)
    def reader(xml, size):
        if (
            type(xml) not in (str, bytes)
            or type(size) is not tuple
            or any(type(length) is not int for length in size)
        ):
            return read(xml, size)
        reading, immutable = kept(xml, size)
        return _fresh(reading, immutable, {})

    return reader


def _frozen_dataclass(kind):
    return is_dataclass(kind) and getattr(kind, "__dataclass_params__").frozen


def _immutable_parts(value, found):
    """Add to `found` the id of every part of `value` that nothing can change in place: an atom, or
    a tuple, frozenset or frozen dataclass made only of such parts. True when `value` is one."""
    if id(value) in found:
        return True
    kind = type(value)
    if kind in _ATOMS:
        immutable = True
    elif kind is tuple or kind is frozenset:
        immutable = all([_immutable_parts(item, found) for item in value])
    elif _frozen_dataclass(kind):
        immutable = all(
            [_immutable_parts(getattr(value, f.name), found) for f in fields(value)]
        )
    else:
        immutable = False
    if immutable:
        found.add(id(value))
    return immutable


def _fresh(value, immutable, memo):
    """`value` with every part outside `immutable` copied, sharing preserved through `memo`."""
    key = id(value)
    if key in immutable:
        return value
    if key in memo:
        return memo[key]
    kind = type(value)
    if kind is tuple:
        result = tuple(_fresh(item, immutable, memo) for item in value)
    elif _frozen_dataclass(kind):
        result = copy(value)
        for f in fields(value):
            object.__setattr__(result, f.name, _fresh(getattr(value, f.name), immutable, memo))
    else:
        result = deepcopy(value, memo)
    memo[key] = result
    return result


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
