"""Visible caption spans aligned across verified native detail movements."""

from itertools import combinations


class CaptionReading:
    def __init__(self, body):
        self.body = body
        self._samples = []
        self._positions = {}
        self._viewport = None
        self._consistent = True

    def observe(self, screen, post, displacement):
        if self._viewport is not None and self._viewport != screen.viewport:
            self._consistent = False
        self._viewport = screen.viewport
        visible = set()
        for span in post.spans:
            if (
                not span.visible
                or span.text not in self.body
                or not screen.viewport[1]
                < span.bounds[1]
                < span.bounds[3]
                < screen.viewport[3]
            ):
                continue
            left, top, right, bottom = span.bounds
            aligned = (left, top - displacement, right, bottom - displacement)
            previous = self._positions.setdefault(span.text, aligned)
            if previous != aligned:
                self._consistent = False
            visible.add(span.text)
        self._samples.append(frozenset(visible))

    @property
    def readable(self):
        return self._positions.keys()

    @property
    def viewports(self):
        if not self.body:
            return None
        for count in range(1, len(self._samples) + 1):
            if any(
                set(self.body) <= set().union(*group)
                for group in combinations(self._samples, count)
            ):
                return count
        return None

    @property
    def exceeds_viewport(self):
        if (
            not self._consistent
            or not self.body
            or not set(self.body) <= self.readable
            or self._viewport is None
        ):
            return False
        top = min(rect[1] for rect in self._positions.values())
        bottom = max(rect[3] for rect in self._positions.values())
        return bottom - top > self._viewport[3] - self._viewport[1]
