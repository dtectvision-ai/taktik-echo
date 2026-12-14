"""Reads that prove one app stayed in front from their start to their end."""

from collections.abc import Callable
from typing import TypeVar, overload

from ._session import InteractionError

_Read = TypeVar("_Read")


class NotInFront(InteractionError):
    """`package` was not in front when a read began, or `left` the front before it ended."""

    def __init__(self, package, *, left):
        self.package, self.left = package, left
        super().__init__(
            f"{package} left the front during the read."
            if left
            else f"{package} is not in front."
        )


@overload
def read_in_front(reader, package: str) -> tuple[str, tuple[int, int]]: ...
@overload
def read_in_front(reader, package: str, read: Callable[[], _Read]) -> _Read: ...
def read_in_front(reader, package, read=None):
    """Run `read` between two foreground reads, and raise NotInFront unless both name `package`.

    `reader` is a Phone, or the TaktikDevice behind one. Without `read`, it reads the hierarchy
    and the size and returns them as a pair. A screen read between the two proofs can be trusted
    to show `package`, which a single check before or after it cannot promise.
    """
    _require_in_front(reader, package, left=False)
    value = read() if read else (reader.read("hierarchy"), reader.read("size"))
    _require_in_front(reader, package, left=True)
    return value


def _require_in_front(reader, package, *, left):
    if reader.foreground_app().package != package:
        raise NotInFront(package, left=left)
