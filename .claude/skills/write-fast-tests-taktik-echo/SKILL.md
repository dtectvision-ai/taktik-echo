---
name: write-fast-tests-taktik-echo
description: Write or change a taktik-echo unit test, fixture, test double or conftest hook so the full suite stays about ten times faster than serial (18446 tests in about 180 s on a 4-core laptop). Use when adding tests under tests/unit, adding a fixture or replay double, touching tests/unit/conftest.py, writing product code that tests call thousands of times, or when a test shows up in `--durations`. Covers the virtual clock, collection cost under xdist, shared parses, process-global state, and how to run tests as an agent.
---

# Write fast tests for taktik-echo

The suite runs with pytest-xdist and every test on a virtual clock.
Its speed comes from a few rules that a single careless test, fixture or hook can undo for all 18000 tests.
Each rule below names the mechanism that already exists, so a new test uses it instead of rebuilding it.

## Running tests as an agent

- Run the tests of the area you changed, in parallel: `python -m pytest tests/unit/<area> -n 4 --dist worksteal`.
- Never run the whole suite locally.
  `tests/unit/conftest.py` stops an agent that selects more than 5000 tests outside CI.
- The full suite runs in CI, in the `Tests` workflow (`.github/workflows/tests.yml`), on Python 3.10 and 3.14.
  Push the branch and read `gh pr checks --watch`, or run `gh workflow run tests.yml --ref <branch>` and then `gh run watch`.
- Use `--dist worksteal`, not `load`.
  With `load` one worker inherits the last batches and finishes 30 to 40 s after the others.

## Time: never wait for real

Every test runs on `_VirtualClock` (`tests/unit/conftest.py`).
A `time.sleep` on the main thread moves `time.time`, `time.monotonic` and `time.perf_counter` forward and returns at once.
A polling loop runs the same number of tries as on a phone, without the wall-clock time.

- Write the test as if sleeps were free.
  Do not shrink timeouts or settle delays to make a test fast; the clock already does that.
- Product code calls `time.sleep(...)` and `time.monotonic()` through the module.
  `from time import sleep` binds the real function at import and escapes the clock.
  No product module does it today; keep it that way.
- A test that replaces `time.sleep` with `monkeypatch.setattr` still moves the clock: the fixture wraps the replacement.
  Do not undo that wrapper.
- While a thread the test started is alive, main-thread sleeps are real, because the test is waiting for that thread's real work.
  Join or stop every thread a test starts as soon as the test no longer needs it.
- Mark a test `@pytest.mark.real_time` only when it waits on a real process or measures real elapsed time.
  Three tests in the suite carry it.
  Give a new one its reason in the docstring.

## Collection: nothing heavy at import

Every xdist worker imports every test module before the first test runs.
Work at module level is paid once per worker, before any test.

- Never read the repository, parse source trees or load large fixtures at module level.
- For a mapping a gate test reads from the tree, wrap the reader: `MODULES = ReadLater(audit.read_tree)` (`tests/unit/read_later.py`).
  It reads on first use, once per process.
- `pytest.mark.parametrize` over a repository scan runs the scan at collection.
  Parametrize over a fixed list, or loop inside one test over the lazily read mapping.
- An audit's self-test cases are lambdas built when checked (see `self_test_cases` in `scripts/audits/audit_import_layers.py`).
  Keep new cases lazy.

## Parse once, share the result

The same few screens and source files are read by thousands of tests.

- uiautomator2's `PageSource.root` parses each fake screen once per run (fixture `_one_parse_per_screen`).
  Selector override YAML is parsed once per run, and each read gets a deep copy (`_one_parse_per_override_file`).
- In a test module where several tests parse the same file, cache the pure reader with `functools.cache`: `census()` in `tests/unit/contract/test_workflow_contract_error_codes.py` and `_tree(path)` in `tests/unit/kernel/test_handler_params.py` are examples.
- In a replay double, cache reading a screen by its path, and cache per-screen derived data with a bounded `functools.lru_cache`, as `tests/unit/social_media/facebook/replay.py` and `tests/unit/social_media/reddit/replay.py` do.
- Cache only pure functions of immutable input, keyed by the input itself (a path, the dump text).
  Return immutable values or copies, so no test can change what the next test reads.
- Screens come from captured fixtures under `fixtures/`, not hand-written XML.
  `scripts/audits/audit_screen_test_fixtures.py` enforces this.

## Fixtures and hooks: cost per test times 18000

An autouse fixture or a `pytest_runtest_*` hook runs for every test.
One extra millisecond there costs about 20 s of CPU per run.

- Never call `tmp_path_factory.mktemp` in an autouse fixture.
  Each call lists every earlier numbered folder, so setup grows with the square of the test count.
  Use one session folder with a counter, as `_no_operator_settings_file` does.
- Never hash or diff all of `sys.modules` per test.
  To find the modules a test imported, use `_imported_since`, which slices the tail of the ordered `sys.modules`.
- Prefer a session-scoped fixture with `pytest.MonkeyPatch.context()` over a function-scoped patch that every test repeats.

## Process-global state: put it back

xdist reorders tests, and a worker runs thousands of them in one process.
State one test leaves behind changes another test's result.

- Change globals through `monkeypatch`, which restores them.
- The telemetry sink is restored after each test by `_telemetry_sink_never_outlives_its_test`.
  Swap it through `telemetry.configure_telemetry_sink`, `clear_telemetry_sink` and `current_telemetry_sink`, never through the module's private variable.
- The leak guard fails a test that leaves a test double on a product module.
  Fix the test; do not widen the guard.
- A test must pass alone and in any order: `python -m pytest <file>::<test>` and the area run with `-n 4` both pass.

## Product code that tests drive hard

Fakes call product readers far more often than a phone does, so a hot path shows there first, and it is often a real bug.

- Never rewrite a whole growing record on every event: the cost grows with the square of the run.
  `Capture` (`scripts/lab/pinned_capture.py`) saves at most once per `SAVE_INTERVAL_S`, plus at each step and at the end.
- `json.dumps(indent=...)` takes the pure-Python encoder.
  Keep it off per-event paths.
- Facts about one unchanging UI tree are computed once per reading with `taktik/core/shared/ui/tree_facts.py`: `remembered()`, `fold_down` for ancestor chains, `per_tree` for whole-tree indexes, `once_per_dump` for a pure reader of a dump.
  Use these before walking ancestors per node.

## Checking a new test's cost

- Run the area with `--durations=20`.
  A new test above 1 s needs a reason; find it before accepting it.
- Profile one slow test with `python -m cProfile -o /tmp/t.prof -m pytest <file>::<test> -p no:xdist -o addopts=''`, then read the top cumulative entries with `pstats`.
- When reporting a suite timing, start each run on a quiet machine (load under 1.5), take the median of several runs, and compare pass and skip counts with the baseline run.
