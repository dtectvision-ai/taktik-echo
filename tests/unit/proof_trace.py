"""Proof traces: the calls a flow really makes between named components, for a pull request's proof page.

A proof test asks the `proof_flow` fixture for a flow, spies on the real objects the flow crosses,
drives the flow from its entry point and asserts on the outcome it records. With `TAKTIK_PROOF_TRACES`
naming a folder, each flow is written there as `<flow name>.json` once its test has ended, in the trace
format the `pr-proof` skill renders; without it the test runs and writes nothing. Every test that uses
the fixture carries the `proof` marker, so `python -m pytest -m proof` runs them all.

How to write a proof test: docs/proof-tests.md.
"""

from __future__ import annotations

import dataclasses
import enum
import functools
import inspect
import json
import os
import re
import subprocess
import threading
from collections.abc import Callable, Mapping
from pathlib import Path, PurePath
from types import MethodType, SimpleNamespace

import pytest

from unit.paths import CORE

TRACE_ENV = "TAKTIK_PROOF_TRACES"
TRACE_VERSION = 1
# A screen dump would swell the trace and the page; its start is enough to show what crossed.
TEXT_LIMIT = 2000
_FLOW_NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
_NO_OUTCOME = object()
_CALL_PASSED = pytest.StashKey[bool]()


@dataclasses.dataclass(frozen=True)
class TreeState:
    """The commit a trace was recorded at, and whether the tree had uncommitted changes."""

    commit: str
    clean: bool


def read_tree_state(root: Path) -> TreeState:
    def git(*args: str) -> str:
        return subprocess.run(
            ["git", "-C", str(root), *args], check=True, capture_output=True, text=True
        ).stdout.strip()

    return TreeState(
        commit=git("rev-parse", "HEAD"), clean=not git("status", "--porcelain")
    )


class ProofFlow:
    """One flow's crossings between named components, in the order the calls began."""

    def __init__(self, name: str, actor: str):
        if not _FLOW_NAME.fullmatch(name):
            raise ValueError(
                f"A flow name is lowercase words joined by dashes, not {name!r}."
            )
        self.name, self.actor = name, actor
        self.steps: list[dict] = []
        self._outcome = _NO_OUTCOME
        self._spied: dict[int, tuple[object, str]] = {}
        self._undo: list[Callable[[], None]] = []
        self._thread = threading.local()

    def spy(self, target, component: str, *methods: str):
        """Record every call to `methods` of `target` as a crossing into `component`, and return `target`.

        `target` is an object or a module, or a class to also catch the instances the flow builds itself.
        """
        if not methods:
            raise ValueError(f"Name the methods of {component} to spy on.")
        self._spied[id(target)] = (target, component)
        for method in methods:
            self._replace(
                target, method, self._spied_attribute(target, component, method)
            )
        return target

    def record_outcome(self, value):
        """Record the flow's observable result, and return it for the test's assertion."""
        self._outcome = self.json_value(value)
        return value

    @property
    def has_outcome(self) -> bool:
        return self._outcome is not _NO_OUTCOME

    def restore(self) -> None:
        """Put back every spied method, the last one replaced first."""
        while self._undo:
            self._undo.pop()()

    def trace(self, *, test: str, passed: bool, tree: TreeState) -> dict:
        return {
            "version": TRACE_VERSION,
            "flow": self.name,
            "test": test,
            "commit": tree.commit,
            "clean": tree.clean,
            "passed": passed,
            "steps": self.steps,
            "outcome": self._outcome if self.has_outcome else None,
        }

    def json_value(self, value):
        """`value` as JSON a reviewer can read, a spied object or an instance of a spied class as its component's name."""
        return self._json_value(value, holders=())

    def _json_value(self, value, holders: tuple[int, ...]):
        component = self._component_of(value)
        if component is not None:
            return f"<{component}>"
        if id(value) in holders:
            return f"<cycle: {type(value).__name__}>"
        inner = functools.partial(self._json_value, holders=(*holders, id(value)))
        if isinstance(value, enum.Enum):
            return inner(value.value)
        if value is None or isinstance(value, (bool, int, float)):
            return value
        if isinstance(value, str):
            return clipped(value)
        if isinstance(value, PurePath):
            return str(value)
        if isinstance(value, (bytes, bytearray)):
            return f"<{len(value)} bytes>"
        if dataclasses.is_dataclass(value) and not isinstance(value, type):
            return {
                field.name: inner(getattr(value, field.name))
                for field in dataclasses.fields(value)
            }
        if isinstance(value, SimpleNamespace):
            value = vars(value)
        if isinstance(value, Mapping):
            return {str(key): inner(item) for key, item in value.items()}
        if isinstance(value, (list, tuple)):
            return [inner(item) for item in value]
        if isinstance(value, (set, frozenset)):
            return sorted((inner(item) for item in value), key=repr)
        if callable(value) and hasattr(value, "__qualname__"):
            return value.__qualname__
        return clipped(repr(value))

    def _component_of(self, value) -> str | None:
        spied = self._spied.get(id(value))
        if spied is not None and spied[0] is value:
            return spied[1]
        for target, component in self._spied.values():
            if isinstance(target, type) and isinstance(value, target):
                return component
        return None

    def _spied_attribute(self, target, component: str, method: str):
        original = inspect.getattr_static(target, method)
        if isinstance(target, type) and inspect.isfunction(original):

            @functools.wraps(original)
            def spied_method(instance, *args, **kwargs):
                return self._cross(
                    component, method, MethodType(original, instance), args, kwargs
                )

            return spied_method
        if isinstance(target, type) and isinstance(original, classmethod):
            function = original.__func__

            @functools.wraps(function)
            def spied_class_method(cls, *args, **kwargs):
                return self._cross(
                    component, method, MethodType(function, cls), args, kwargs
                )

            return classmethod(spied_class_method)
        call = getattr(target, method)

        @functools.wraps(call)
        def spied(*args, **kwargs):
            return self._cross(component, method, call, args, kwargs)

        # On a class, a plain function would be bound to the instance; a static or class method is not.
        return staticmethod(spied) if isinstance(target, type) else spied

    def _replace(self, target, name: str, replacement) -> None:
        own = getattr(target, "__dict__", {})
        had_own, original = name in own, own.get(name)
        setattr(target, name, replacement)
        if had_own:
            self._undo.append(lambda: setattr(target, name, original))
        else:
            self._undo.append(lambda: delattr(target, name))

    def _cross(self, component: str, method: str, call, args, kwargs):
        active = self._active_components()
        caller = active[-1] if active else self.actor
        if caller == component:
            return call(*args, **kwargs)
        step = {
            "caller": caller,
            "callee": component,
            "call": method,
            "arguments": self._arguments(call, args, kwargs),
        }
        self.steps.append(step)
        active.append(component)
        try:
            returned = call(*args, **kwargs)
        except BaseException as error:
            step["raised"] = f"{type(error).__name__}: {error}"
            raise
        finally:
            active.pop()
        step["returned"] = self.json_value(returned)
        return returned

    def _active_components(self) -> list[str]:
        # Per thread: a call another thread makes starts from the actor, not from this thread's callee.
        if not hasattr(self._thread, "components"):
            self._thread.components = []
        return self._thread.components

    def _arguments(self, call, args, kwargs) -> dict:
        try:
            sent = inspect.signature(call).bind(*args, **kwargs).arguments
        except (TypeError, ValueError):
            # No readable signature, or a call the callee is about to refuse: keep what was sent.
            sent = {
                **{f"arg{index}": value for index, value in enumerate(args)},
                **kwargs,
            }
        return {name: self.json_value(value) for name, value in sent.items()}


def clipped(text: str) -> str:
    if len(text) <= TEXT_LIMIT:
        return text
    return f"{text[:TEXT_LIMIT]}… ({len(text) - TEXT_LIMIT} more characters)"


def write_trace(folder: Path, trace: dict) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{trace['flow']}.json"
    path.write_text(
        json.dumps(trace, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return path


# ---------------------------------------------------------------------------
# The pytest plugin, registered by tests/unit/conftest.py


def pytest_configure(config):
    config.addinivalue_line(
        "markers", "proof: records a proof flow (the proof_flow fixture)"
    )


def pytest_collection_modifyitems(items):
    for item in items:
        if "proof_flow" in getattr(item, "fixturenames", ()):
            item.add_marker(pytest.mark.proof)


# Outermost, so it reads the report after any other wrapper has turned it red.
@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    if report.when == "call":
        item.stash[_CALL_PASSED] = report.passed


@pytest.fixture(scope="session")
def _proof_tree() -> TreeState | None:
    """Read once, before any trace is written: a trace folder inside the tree would dirty it."""
    return read_tree_state(CORE) if os.environ.get(TRACE_ENV) else None


@pytest.fixture(scope="session")
def _proof_flow_names() -> set[str]:
    return set()


@pytest.fixture
def proof_flow(request, _proof_tree, _proof_flow_names):
    """`proof_flow(name, actor=...)` starts a flow whose first calls come from `actor`."""
    flows: list[ProofFlow] = []

    def start(name: str, *, actor: str) -> ProofFlow:
        if name in _proof_flow_names:
            raise ValueError(
                f"Another proof test already records the flow {name!r}, and its trace file is named after it."
            )
        _proof_flow_names.add(name)
        flows.append(ProofFlow(name, actor))
        return flows[-1]

    yield start
    for flow in reversed(flows):
        flow.restore()
    _finish(flows, request.node, _proof_tree)


def _finish(flows: list[ProofFlow], node, tree: TreeState | None) -> None:
    passed = node.stash.get(_CALL_PASSED, False)
    folder = os.environ.get(TRACE_ENV)
    for flow in flows:
        if folder and tree:
            trace = flow.trace(
                test=node.nodeid, passed=passed and flow.has_outcome, tree=tree
            )
            write_trace(Path(folder), trace)
    missing = [flow.name for flow in flows if passed and not flow.has_outcome]
    if missing:
        pytest.fail(
            f"Proof flows {missing} recorded no outcome: assert on flow.record_outcome(result)."
        )
