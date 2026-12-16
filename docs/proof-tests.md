# Proof tests

A proof test drives a flow from the entry point a caller would use, and records the calls that cross between named components.
It runs in the normal suite; the `proof_flow` fixture is in `tests/unit/proof_trace.py`.
`tests/unit/shared/phone_interaction/test_foreground_app.py` is a short example.

- Spy on a module function where the caller looks it up.
  A module that wrote `from x import f` calls its own copy of `f`, so spy on that module.
- Spy on a class when the flow builds the instance itself.
- Name the four to eight components a reviewer recognises, not every helper.
- Fake only what lies outside the engine: the Android device, the network, a model API.
  Prefer a fake the suite already has, and end its component's name with `(fake)`.
- Never spy on, stub or fake the component that the flow proves.

To write each flow as `<flow name>.json`, name a folder outside the tree:

```bash
TAKTIK_PROOF_TRACES="$(mktemp -d)" python -m pytest -m proof
```
