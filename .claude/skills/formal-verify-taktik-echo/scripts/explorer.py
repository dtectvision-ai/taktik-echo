"""Bounded exhaustive exploration of a deterministic program's environment choices.

The program under check runs unchanged.
Every point where the outside world could answer in more than one way asks `Choices.pick`.
`explore` re-runs the program once per distinct sequence of answers, depth first,
so every combination of answers within the bounds is executed exactly once.
"""

from dataclasses import dataclass, field


class BoundReached(BaseException):
    """A run asked for more choices than the depth bound allows.

    A BaseException, so product code that catches Exception cannot swallow it.
    """


@dataclass
class Step:
    point: str
    options: tuple
    index: int

    @property
    def answer(self):
        return self.options[self.index]


@dataclass
class Choices:
    forced: list
    depth_bound: int
    steps: list = field(default_factory=list)

    def pick(self, point, options):
        options = tuple(options)
        position = len(self.steps)
        if position >= self.depth_bound:
            raise BoundReached(f"more than {self.depth_bound} environment choices")
        index = self.forced[position] if position < len(self.forced) else 0
        self.steps.append(Step(point, options, index))
        return options[index]


def _next_prefix(steps):
    for position in range(len(steps) - 1, -1, -1):
        step = steps[position]
        if step.index + 1 < len(step.options):
            return [s.index for s in steps[:position]] + [step.index + 1]
    return None


def explore(run_once, depth_bound):
    """Yield (steps, outcome) for every answer sequence, where outcome is run_once's return."""
    prefix = []
    while prefix is not None:
        choices = Choices(prefix, depth_bound)
        outcome = run_once(choices)
        yield choices.steps, outcome
        prefix = _next_prefix(choices.steps)
