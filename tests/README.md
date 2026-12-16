# Tests

`tests/unit` mirrors the code, and `scripts/audits/audit_tree_layout.py` holds that layout.

A path out of a test's own folder is written from `CORE` (`from unit.paths import CORE`), so the test can move with its code.
What it reads next to it is written from `Path(__file__).parent`.

`tests/poc/` and `tests/smoke/` are ignored by Git: experiments, scripts that need a phone, and raw captures with real accounts.
A check that protects against a regression goes to `tests/unit`.

```bash
python -m pytest tests/unit/social_media/tiktok/workflows/publish
```
