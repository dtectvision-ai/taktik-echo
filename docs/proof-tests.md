# Proof tests

A proof test shows that a flow of the engine does what an issue set out to do, from a real run of the code.
It drives one concrete example through the real code, records every call that crosses from one high-level component to another, and asserts the observable result.
The `pr-proof` skill runs the proof tests of a pull request, renders the recorded traces into a page of the components and the calls between them, and links that page from the pull request.
A proof test is an ordinary test too: the normal suite runs it, and it writes nothing unless a trace folder is named.

The helper is `tests/unit/proof_trace.py`, a pytest plugin that `tests/unit/conftest.py` registers.

## The use case flow

1. The issue names its proof flows, each with a concrete example input and the result a user or caller can observe.
2. A proof test feeds that example through the real code from its entry point, with spies on the components the flow crosses.
3. `TAKTIK_PROOF_TRACES=<folder> python -m pytest -m proof` runs every proof test and writes one trace file per flow into `<folder>`.
4. `render_proof.py` of the `pr-proof` skill accepts a trace only if a passing test recorded it on a clean tree at the head commit, and builds the page from the accepted traces.

## A worked example

Platform code asks the `Phone` which app is in front, while the Android device shows the Facebook login screen.
The test lives in `tests/unit/shared/phone_interaction/test_foreground_app.py`:

```python
def test_platform_code_reads_the_focused_app_through_the_phone(proof_flow):
    flow = proof_flow("foreground-app-from-focused-activity", actor="Platform code")
    raw = flow.spy(
        WindowDisplaysPhone(ANDROID_13), "Android device (fake)", "shell", "app_current"
    )
    device = flow.spy(TaktikDevice(raw, "fixture"), "TaktikDevice", "foreground_app")
    phone = flow.spy(Phone(device), "Phone", "foreground_app")
    # TaktikDevice calls `current_app` by the name it imported, so the spy goes there.
    flow.spy(_device, "App inspection", "current_app")

    assert flow.record_outcome(phone.foreground_app()) == FACEBOOK
    assert raw.app_current_calls == 0
```

It records four steps:

| # | Step | Call | Sent | Returned |
|---|------|------|------|----------|
| 1 | Platform code → Phone | `foreground_app` | nothing | the Facebook login activity |
| 2 | Phone → TaktikDevice | `foreground_app` | nothing | the Facebook login activity |
| 3 | TaktikDevice → App inspection | `current_app` | `device="<Android device (fake)>"` | the Facebook login activity |
| 4 | App inspection → Android device (fake) | `shell` | `args=["dumpsys", "window", "displays"]`, `timeout=10` | the dump and exit code 0 |

`app_current` is spied too, and no step names it: the focused activity in the dump answered, so the library read never ran.

## Writing a proof test

### Start the flow

Ask the `proof_flow` fixture for a flow: `flow = proof_flow("<name>", actor="<who starts it>")`.
The name is lowercase words joined by dashes, and it is the trace's file name, so it must be unique across the proof tests; a name another proof test already used fails the test.
The actor is whoever makes the first call, such as `Platform code`, `Operator` or `Desktop app`.
A test that uses the fixture carries the `proof` marker on its own, so `-m proof` selects it.

### The entry point

Drive the flow from the entry point a user or caller would use, such as a `Phone` method, a browser operation or a bridge handler.
Do not call a component halfway down the flow: the page would show a flow that starts where no caller starts it.

### Spies

`flow.spy(target, "<Component>", "<method>", ...)` replaces the named methods of `target` with spies that call the real methods, and returns `target`.
A step is recorded only when the code really makes that call, with the arguments it sent and the value it returned or the error it raised.
The caller of a step is the spied component whose call is running, or the actor when none is; a call inside one component is not a crossing and is not recorded.
The steps keep the order in which the calls began.

- `target` is an object, a module, or a class.
  Spy on a class when the flow builds the instance itself, such as a manager made inside a `connect`.
- A module function is spied where the caller looks it up.
  A module that wrote `from x import f` calls its own copy of `f`, so spy on that module, as the worked example does with `_device`.
- A spied object, or an instance of a spied class, sent or returned in a step is written as its component's name, such as `<Android device (fake)>`.
- Name components a reviewer recognises, four to eight per flow, not every helper function.
- Never spy on, stub or fake a component the flow is proving.

Every spy is put back when the test ends.

### Fakes for external boundaries only

Fake only what lies outside the engine: the Android device, the network, a model API.
Name a fake as its own component with `(fake)` after it, such as `Android device (fake)` or `OpenRouter (fake)`, so the page never passes a fake off as the real thing.
Prefer a fake the suite already has, such as `WindowDisplaysPhone` or the replay phones, over a new one.

### The assertion and the outcome

Record the flow's observable result with `flow.record_outcome(result)`, which returns `result`, and assert on it: `assert flow.record_outcome(phone.foreground_app()) == FACEBOOK`.
A proof test that passes without recording an outcome fails at teardown, and its trace is written as not passed.
Further assertions after it are welcome, such as the library read never running in the worked example.

### The environment variable

`TAKTIK_PROOF_TRACES` names the folder the traces are written into, created if missing.
Without it the proof tests run like any other test and write nothing.
The commit and whether the tree is clean are read once, when the first proof test starts, so keep the trace folder outside the tree or in an ignored path.

## Running the proof tests

```bash
TAKTIK_PROOF_TRACES=/tmp/proof-traces python -m pytest -m proof
```

Each flow is written as `<flow name>.json` once its test has ended.
The worked example's trace, cut to its first step, reads:

```json
{
 "version": 1,
 "flow": "foreground-app-from-focused-activity",
 "test": "tests/unit/shared/phone_interaction/test_foreground_app.py::test_platform_code_reads_the_focused_app_through_the_phone",
 "commit": "<the 40-character head commit>",
 "clean": true,
 "passed": true,
 "steps": [
  {
   "caller": "Platform code",
   "callee": "Phone",
   "call": "foreground_app",
   "arguments": {},
   "returned": {"package": "com.facebook.katana", "activity": "com.facebook.katana.LoginActivity"}
  }
 ],
 "outcome": {"package": "com.facebook.katana", "activity": "com.facebook.katana.LoginActivity"}
}
```

A text longer than 2000 characters, such as a screen dump, is cut there and says how much was left out.
Never edit a trace and never write one by hand: the page proves only what a passing test recorded.
