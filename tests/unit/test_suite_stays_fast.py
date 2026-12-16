"""What would slow every test of the suite down, or let one escape its virtual clock.

`tests/unit/conftest.py` holds the clock. Every xdist worker imports every test module before its first
test, and plays the autouse fixtures of `conftest.py` around each one.
"""
import ast
import subprocess

import pytest

from unit.paths import CORE

FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
#: Calls that walk a tree of files, parse a source or start a process.
SCANS = {"rglob", "walk", "scandir", "check_call", "check_output", "Popen", "subprocess.run", "ast.parse"}
PER_TEST_FOLDERS = {"tmp_path", "tmp_path_factory", "tmpdir", "tmpdir_factory"}


def _sources(words, *folders):
    """The Python files under `folders` whose text holds one of `words`: parsing all of them takes 20 s."""
    listed = subprocess.run(
        ["git", "-C", str(CORE), "ls-files", "-z", "--", *folders], check=True, capture_output=True, text=True
    )
    for name in listed.stdout.split("\0"):
        if not name.endswith(".py") or not (CORE / name).is_file():
            continue
        text = (CORE / name).read_text(encoding="utf-8-sig")
        if any(word in text for word in words):
            yield name, ast.parse(text)


def clock_escapes(tree):
    """The lines that bind a function of `time` at import, where the virtual clock cannot replace it."""
    return [node.lineno for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.module == "time"]


def _calls(node):
    return [call for call in ast.walk(node) if isinstance(call, ast.Call)]


def _names(call):
    """`run` and `subprocess.run` for `subprocess.run(...)`."""
    if isinstance(call.func, ast.Attribute):
        return {call.func.attr, f"{getattr(call.func.value, 'id', '')}.{call.func.attr}"}
    return {getattr(call.func, "id", "")}


def _calls_at_import(node):
    if isinstance(node, ast.Lambda):
        return
    if isinstance(node, FUNCTIONS):
        for part in [*node.decorator_list, *node.args.defaults, *filter(None, node.args.kw_defaults)]:
            yield from _calls_at_import(part)
        return
    if isinstance(node, ast.Call):
        yield node
    for child in ast.iter_child_nodes(node):
        yield from _calls_at_import(child)


def scans_at_import(tree):
    """The lines that scan files or start a process as the module is imported, a `parametrize` included,
    directly or through functions of the module."""
    called = {f.name: set().union(*map(_names, _calls(f))) for f in tree.body if isinstance(f, FUNCTIONS)}
    scanning = set(SCANS)
    for _ in called:
        scanning |= {name for name, names in called.items() if names & scanning}
    return [call.lineno for call in _calls_at_import(tree) if _names(call) & scanning]


def folders_made_per_test(tree):
    """The autouse fixtures that make a numbered folder for each test. Each new one lists all the earlier
    ones, so the setup grows with the square of the number of tests."""
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, FUNCTIONS):
            continue
        for decorator in (d for d in node.decorator_list if isinstance(d, ast.Call)):
            options = {k.arg: k.value.value for k in decorator.keywords if isinstance(k.value, ast.Constant)}
            per_test = options.get("autouse") and options.get("scope", "function") == "function"
            if per_test and PER_TEST_FOLDERS & {argument.arg for argument in node.args.args}:
                found.append(node.name)
    return found


def real_clocks_without_a_reason(tree):
    """The lines that mark a test `real_time` and do not say why it needs the real clock."""
    explained = {id(call.func) for call in _calls(tree) if call.args}
    return [node.lineno for node in ast.walk(tree)
            if isinstance(node, ast.Attribute) and node.attr == "real_time" and id(node) not in explained]


def test_no_module_takes_a_function_of_time_at_import():
    escapes = {name: clock_escapes(tree) for name, tree in _sources(["from time"], "taktik", "bridges", "scripts", "tests")}
    assert {name: lines for name, lines in escapes.items() if lines} == {}, "write `import time`, then `time.sleep(...)`"


def test_no_test_module_scans_the_repository_at_import():
    scans = {name: scans_at_import(tree) for name, tree in _sources([f"{name}(" for name in SCANS], "tests")}
    assert {name: lines for name, lines in scans.items() if lines} == {}, "scan inside a test, or wrap in `ReadLater`"


def test_a_test_on_the_real_clock_says_why():
    marks = {name: real_clocks_without_a_reason(tree) for name, tree in _sources(["mark.real_time"], "tests")}
    assert {name: lines for name, lines in marks.items() if lines} == {}, '@pytest.mark.real_time("<reason>")'


def test_the_harness_makes_no_folder_per_test():
    (_, tree), = _sources(["autouse"], "tests/unit/conftest.py")
    assert folders_made_per_test(tree) == [], "use one session folder and a counter, as `_no_operator_settings_file`"


@pytest.mark.parametrize(
    ("check", "source", "found"),
    [
        (clock_escapes, "from time import sleep", [1]),
        (clock_escapes, "import time\ntime.sleep(1)", []),
        (scans_at_import, "FILES = list(ROOT.rglob('*.py'))", [1]),
        (scans_at_import, "def files():\n    return tree()\ndef tree():\n    return ROOT.rglob('*')\nX = files()", [5]),
        (scans_at_import, "@mark.parametrize('f', ROOT.rglob('*'))\ndef test(f): ...", [1]),
        (scans_at_import, "TREE = ast.parse(TEXT)", [1]),
        (scans_at_import, "FILES = ReadLater(lambda: ROOT.rglob('*'))\ndef test():\n    ROOT.rglob('*')", []),
        (real_clocks_without_a_reason, "@pytest.mark.real_time\ndef test(): ...", [1]),
        (real_clocks_without_a_reason, "@pytest.mark.real_time()\ndef test(): ...", [1]),
        (real_clocks_without_a_reason, "@pytest.mark.real_time('a process')\ndef test(): ...", []),
        (folders_made_per_test, "@fixture(autouse=True)\ndef home(tmp_path): ...", ["home"]),
        (folders_made_per_test, "@fixture(autouse=True, scope='session')\ndef home(tmp_path_factory): ...", []),
        (folders_made_per_test, "@fixture\ndef home(tmp_path): ...", []),
    ],
)
def test_finds_what_slows_the_suite(check, source, found):
    assert check(ast.parse(source)) == found
