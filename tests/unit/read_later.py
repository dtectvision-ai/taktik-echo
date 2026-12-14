"""A tree an audit reads, read when a test first looks into it instead of when pytest collects.

Every xdist worker collects every test module: a gate test that read the whole repository at import
(`MODULES = audit.read_tree()`) read it once per worker before the first test ran, about half of
the collection. `ReadLater(audit.read_tree)` is the same mapping, read on its first use, once per
process.
"""

from __future__ import annotations

import functools
from collections.abc import Callable, Iterator, Mapping
from typing import TypeVar

V = TypeVar("V")


class ReadLater(Mapping[str, V]):
    def __init__(self, read: Callable[[], Mapping[str, V]]):
        self._read = functools.cache(read)

    def __getitem__(self, key: str) -> V:
        return self._read()[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self._read())

    def __len__(self) -> int:
        return len(self._read())
