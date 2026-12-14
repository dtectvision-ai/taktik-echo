"""The proof trace helper records the crossings a flow really makes, in the format `render_proof.py` reads."""

import enum
import json
import os
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

from unit.paths import CORE
from unit.proof_trace import (
    TEXT_LIMIT,
    TRACE_ENV,
    TRACE_VERSION,
    ProofFlow,
    TreeState,
    read_tree_state,
    write_trace,
)


class Store:
    def __init__(self):
        self.saved = {}

    def load(self, query):
        return self.saved.get(query)

    def save(self, query, slot):
        self.saved[query] = slot
        self.load(query)


class Controller:
    def __init__(self, store):
        self.store = store

    def resume(self, query, *, slot=1):
        if self.store.load(query) is None:
            self.store.save(query, slot)
        return self.store.load(query)


class Refusing:
    def act(self):
        raise RuntimeError("phone gone")


def resume_flow():
    flow = ProofFlow("resume", actor="Operator")
    store = flow.spy(Store(), "Store", "load", "save")
    controller = flow.spy(Controller(store), "Controller", "resume")
    return flow, controller


def crossings(flow):
    return [(step["caller"], step["callee"], step["call"]) for step in flow.steps]


def test_each_crossing_is_recorded_with_what_was_sent_and_returned():
    flow, controller = resume_flow()

    controller.resume("trail shoes", slot=2)

    assert flow.steps[0] == {
        "caller": "Operator",
        "callee": "Controller",
        "call": "resume",
        "arguments": {"query": "trail shoes", "slot": 2},
        "returned": 2,
    }


def test_the_caller_is_the_component_whose_call_is_running_and_steps_keep_their_start_order():
    flow, controller = resume_flow()

    controller.resume("trail shoes")

    assert crossings(flow) == [
        ("Operator", "Controller", "resume"),
        ("Controller", "Store", "load"),
        ("Controller", "Store", "save"),
        ("Controller", "Store", "load"),
    ]


def test_a_call_inside_one_component_is_not_a_crossing():
    flow, controller = resume_flow()

    controller.resume("trail shoes")

    assert ("Store", "Store", "load") not in crossings(flow)


def test_a_raised_error_is_recorded_and_still_raised():
    flow = ProofFlow("refusal", actor="Operator")
    refusing = flow.spy(Refusing(), "Phone (fake)", "act")

    with pytest.raises(RuntimeError, match="phone gone"):
        refusing.act()

    assert flow.steps[0]["raised"] == "RuntimeError: phone gone"
    assert "returned" not in flow.steps[0]


def test_a_spied_class_records_the_instances_the_flow_builds_itself_and_is_put_back():
    flow = ProofFlow("resume", actor="Operator")
    flow.spy(Store, "Store", "load")

    Store().load("trail shoes")
    flow.restore()
    Store().load("after the flow")

    assert crossings(flow) == [("Operator", "Store", "load")]
    assert flow.steps[0]["arguments"] == {"query": "trail shoes"}
    assert "load" in vars(Store) and not hasattr(Store.load, "__wrapped__")


def test_a_spied_static_method_keeps_its_arguments():
    class Paths:
        @staticmethod
        def join(head, tail):
            return f"{head}/{tail}"

    flow = ProofFlow("join", actor="Operator")
    flow.spy(Paths, "Paths", "join")

    assert Paths().join("a", "b") == "a/b"
    assert flow.steps[0]["arguments"] == {"head": "a", "tail": "b"}


def test_a_spied_class_method_still_builds_the_subclass_it_is_called_on():
    class Device:
        @classmethod
        def connect(cls, serial):
            return cls()

    class FakeDevice(Device):
        pass

    flow = ProofFlow("connect", actor="Operator")
    flow.spy(Device, "Device", "connect")

    assert type(FakeDevice.connect("emulator-5554")) is FakeDevice
    assert flow.steps[0]["arguments"] == {"serial": "emulator-5554"}


def test_a_spied_module_function_and_instance_method_are_put_back():
    module = ModuleType("inspection")
    module.read = lambda device: "app"
    original = module.read
    store = Store()
    flow = ProofFlow("read", actor="Operator")
    flow.spy(module, "Inspection", "read")
    flow.spy(store, "Store", "load")

    flow.restore()

    assert module.read is original
    assert "load" not in vars(store)


def test_a_spied_object_sent_or_returned_is_named_by_its_component():
    flow = ProofFlow("named", actor="Operator")
    store = flow.spy(Store(), "Store", "load")
    module = ModuleType("inspection")
    module.read = lambda device: device
    flow.spy(module, "Inspection", "read")

    module.read(store)

    assert flow.steps[0]["arguments"] == {"device": "<Store>"}
    assert flow.steps[0]["returned"] == "<Store>"


def test_an_instance_of_a_spied_class_is_named_by_its_component():
    flow = ProofFlow("named", actor="Operator")
    flow.spy(Store, "Store", "load")
    controller = flow.spy(Controller(Store()), "Controller", "resume")

    assert flow.json_value(controller) == "<Controller>"
    assert flow.json_value(controller.store) == "<Store>"


@dataclass
class Node:
    name: str
    children: list = field(default_factory=list)


def test_a_value_that_holds_itself_is_written_without_endless_recursion():
    root = Node("root")
    root.children.append(Node("leaf", children=[root]))
    shared = Node("shared")

    value = ProofFlow("cycle", actor="Operator").json_value([root, shared, shared])

    assert value[0]["children"][0]["children"] == ["<cycle: Node>"]
    assert value[1] == value[2] == {"name": "shared", "children": []}


class Status(str, enum.Enum):
    SUCCESS = "success"


@dataclass(frozen=True)
class App:
    package: str
    activity: str


def test_values_are_written_as_readable_json():
    flow = ProofFlow("values", actor="Operator")

    assert flow.json_value(App("example.app", "example.app.Main")) == {
        "package": "example.app",
        "activity": "example.app.Main",
    }
    assert flow.json_value(SimpleNamespace(output="ok", exit_code=0)) == {
        "output": "ok",
        "exit_code": 0,
    }
    assert flow.json_value((Status.SUCCESS, b"png", Path("a/b"), {2, 1})) == [
        "success",
        "<3 bytes>",
        "a/b",
        [1, 2],
    ]
    assert flow.json_value(Store.load) == "Store.load"


def test_a_long_text_is_clipped_and_says_how_much_was_left_out():
    value = ProofFlow("long", actor="Operator").json_value("x" * (TEXT_LIMIT + 5))

    assert value == "x" * TEXT_LIMIT + "… (5 more characters)"


@pytest.mark.parametrize(
    "name", ["Resume", "resume flow", "resume/flow", "-resume", ""]
)
def test_a_flow_name_must_be_a_safe_file_name(name):
    with pytest.raises(ValueError, match="lowercase words"):
        ProofFlow(name, actor="Operator")


def test_a_spy_names_at_least_one_method():
    with pytest.raises(ValueError, match="Store"):
        ProofFlow("resume", actor="Operator").spy(Store(), "Store")


def test_the_trace_holds_what_the_renderer_checks(tmp_path):
    flow, controller = resume_flow()
    flow.record_outcome(controller.resume("trail shoes"))
    tree = TreeState(commit="c" * 40, clean=True)

    path = write_trace(
        tmp_path,
        flow.trace(test="tests/unit/test_a.py::test_resume", passed=True, tree=tree),
    )

    assert path == tmp_path / "resume.json"
    trace = json.loads(path.read_text(encoding="utf-8"))
    assert {
        key: trace[key]
        for key in ("version", "flow", "commit", "clean", "passed", "outcome")
    } == {
        "version": TRACE_VERSION,
        "flow": "resume",
        "commit": "c" * 40,
        "clean": True,
        "passed": True,
        "outcome": 1,
    }
    assert len(trace["steps"]) == 4


def test_the_tree_state_is_the_head_commit_and_whether_anything_is_uncommitted(
    tmp_path,
):
    head = commit_repository(tmp_path)

    assert read_tree_state(tmp_path) == TreeState(commit=head, clean=True)
    (tmp_path / "new.txt").write_text("change")
    assert read_tree_state(tmp_path) == TreeState(commit=head, clean=False)


# ---------------------------------------------------------------------------
# The fixture, run in a pytest of its own


PROOF_TESTS = """
class Phone:
    def read(self):
        return "home"


def test_reads(proof_flow):
    flow = proof_flow("reads", actor="Operator")
    phone = flow.spy(Phone(), "Phone (fake)", "read")
    assert flow.record_outcome(phone.read()) == "home"


def test_fails(proof_flow):
    flow = proof_flow("fails", actor="Operator")
    phone = flow.spy(Phone(), "Phone (fake)", "read")
    assert flow.record_outcome(phone.read()) == "feed"


def test_forgets_the_outcome(proof_flow):
    flow = proof_flow("forgets-the-outcome", actor="Operator")
    flow.spy(Phone(), "Phone (fake)", "read").read()


def test_reuses_a_flow_name(proof_flow):
    proof_flow("reads", actor="Operator")


def test_not_a_proof():
    pass
"""


# The test that forgets its outcome passes, then errors at teardown.
RUN_SUMMARY = "2 failed, 2 passed, 1 deselected, 1 error"
PROOF_TESTS_ONLY = ["-p", "unit.proof_trace", "-p", "no:cacheprovider", "-m", "proof"]


def run_proof_tests(folder: Path, traces: Path | None) -> subprocess.CompletedProcess:
    (folder / "pytest.ini").write_text("[pytest]\n")
    (folder / "test_flows.py").write_text(PROOF_TESTS)
    env = {**os.environ, "PYTHONPATH": str(CORE / "tests")}
    env.pop(TRACE_ENV, None)
    if traces:
        env[TRACE_ENV] = str(traces)
    return subprocess.run(
        [sys.executable, "-m", "pytest", *PROOF_TESTS_ONLY],
        check=False,
        cwd=folder,
        env=env,
        capture_output=True,
        text=True,
    )


def test_the_proof_marker_selects_the_proof_tests_and_each_flow_writes_its_trace(
    tmp_path,
):
    traces = tmp_path / "traces"

    run = run_proof_tests(tmp_path, traces)

    assert RUN_SUMMARY in run.stdout, run.stdout
    assert "recorded no outcome" in run.stdout
    assert "already records the flow 'reads'" in run.stdout
    written = {
        path.stem: json.loads(path.read_text()) for path in traces.glob("*.json")
    }
    assert {name: trace["passed"] for name, trace in written.items()} == {
        "reads": True,
        "fails": False,
        "forgets-the-outcome": False,
    }
    reads = written["reads"]
    assert reads["test"] == "test_flows.py::test_reads"
    assert reads["commit"] == read_tree_state(CORE).commit
    assert reads["outcome"] == "home"
    assert reads["steps"] == [
        {
            "caller": "Operator",
            "callee": "Phone (fake)",
            "call": "read",
            "arguments": {},
            "returned": "home",
        }
    ]


def test_without_a_trace_folder_the_proof_tests_run_and_write_nothing(tmp_path):
    run = run_proof_tests(tmp_path, traces=None)

    assert RUN_SUMMARY in run.stdout, run.stdout
    assert not list(tmp_path.rglob("*.json"))


def commit_repository(folder: Path) -> str:
    def git(*args):
        return subprocess.run(
            [
                "git",
                "-C",
                str(folder),
                "-c",
                "user.name=proof",
                "-c",
                "user.email=proof@example.com",
                *args,
            ],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

    folder.mkdir(exist_ok=True)
    git("init", "-q")
    git("commit", "-q", "--allow-empty", "-m", "start")
    return git("rev-parse", "HEAD")
