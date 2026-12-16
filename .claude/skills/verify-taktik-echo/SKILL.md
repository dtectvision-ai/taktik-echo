---
name: verify-taktik-echo
description: Drive taktik-echo on a real, adb-attached Android phone the way persona-engine does (account-verified Instagram, TikTok, X, or Facebook browsing through the shared Phone session) and capture screenshots, UI hierarchies, observations, and an input census as proof. Use when you need to prove browsing behavior on a physical device, check whether a phone is ready or busy, or reproduce a device bug end to end. Not for fixture replays; those are `python -m pytest -m proof`.
---

# Verify taktik-echo on a real phone

taktik-echo is a Python library, not an app with a server.
Its user is a caller such as persona-engine, which takes a device lock, connects one `Phone` to a phone by adb serial, and calls a platform browser's `start(account, workflow, target)`, `observe(frame_count, interval)`, and `advance()`.
This skill drives that same path on a physical phone with `scripts/drive.py`, and gates every run with `scripts/doctor.py`.

All commands below run from the checkout root (the folder holding `setup.py`).
Every helper takes the phone's serial explicitly and never falls back to "the only device".

## Safety rules (real accounts)

- The phones are signed in to real social accounts. A verification run only reads, navigates, and scrolls.
- Never call `act()`, `copy_link()`, or anything that likes, follows, saves, comments, messages, reports, or sends feedback, unless the user asked for that exact mutation in this session.
- Never uninstall apps, clear app data, change account or system settings, or factory reset. `drive.py` only force-stops an app that was not running before the run.
- Never drive a phone the doctor calls busy. Two drivers on one phone corrupt both runs and can tap the wrong control on a live account.
- Hand the phone back as you found it. `drive.py` does this and records the before and after state. Look at the last screenshot anyway.
- Screenshots show real feeds and account names. They stay local under `.claude/proofs/device/`, which `.gitignore` keeps out of git. Never commit or publish them.

## Launch

There is nothing to keep running. Launch means a working Python environment plus a ready phone.

1. Create or refresh the checkout's virtualenv with the README's standalone install. It is idempotent.

   ```bash
   .claude/skills/verify-taktik-echo/scripts/setup-env.sh
   ```

   Ready when it prints `taktik imports from <this checkout>/taktik/__init__.py`.
   Each worktree needs its own `.venv`, because the editable install points at one checkout.

2. Pick the phone (see Picking a phone) and run the doctor. The phone is ready when the doctor's last line is `READY (<serial>)` and it exits 0.

A run needs the phone physically awake and unlocked. If the screen times out mid-run the journey fails cleanly; wake and unlock it by hand, never by scripting the lock screen.

## Picking a phone

```bash
python3 .claude/skills/verify-taktik-echo/scripts/doctor.py --list
```

This prints every serial adb knows, its adb state, model, and `free` or `BUSY` with the reasons.
Choose the serial whose model and signed-in accounts match the journey.
persona-engine binds each persona to one serial in `../persona-engine/configs/personas/<name>.yaml` (`session.device`), and that file's `accounts:` block holds the handle each app is signed in as.
The doctor prints those as `INFO expected account` lines for the chosen serial.
If several phones qualify, prefer one with no persona bound to it, then the one the user named.
Always pass that serial with `--serial`; adb's own default device is never used.

## Doctor

```bash
python3 .claude/skills/verify-taktik-echo/scripts/doctor.py --serial <serial> --platform instagram
```

Read-only. Standard library only, so it works before the venv exists. Repeat `--platform` to check several apps. Exit 0 means READY.

| Check | FAIL means |
| --- | --- |
| `venv` | `.venv` is missing or imports `taktik` from somewhere other than this checkout (for example persona-engine's vendored copy). |
| `selftest` | `scripts/selftest.py` failed: drive.py's own journey no longer runs against the Facebook fixture replay, so it would fail on the phone too. |
| `connected` | The serial is `absent`, `unauthorized` (accept the USB debugging prompt on the phone), or `offline` (replug, or `adb reconnect`). |
| `awake` / `unlocked` | `mWakefulness` is not `Awake`, or the keyguard is showing. |
| `taktik keyboard` | `com.alexal1.adbkeyboard` is missing; Phone.connect refuses without it. |
| `app <platform>` | The app is not installed, or Facebook is not the exact build its version guard accepts. |
| `not busy` | Another driver may own the phone. See the next section. |

Warnings do not block, but read them: `locale` other than `en-US`, `default keyboard` still set to Taktik Keyboard (a session is running or crashed before restoring it), a social app in the `foreground` (a person or run may be using it), or a running persona-engine process.

### How the doctor decides a phone is busy

- **Device lock.** Taktik and persona-engine both take `phone_interaction.locks.device_lock(serial)`, an `flock` on `/tmp/taktik-devices-<uid>/<sha256(serial)>`. The doctor reads `/proc/locks` to see whether any process holds it, without taking it. A Taktik from before the fixed `/tmp` root (persona-engine vendors one) keys the path on `tempfile.gettempdir()`, so the doctor also checks under `$TMPDIR`, and `drive.py` pins its own lock to `/tmp`.
- **persona-engine claims.** It opens `../persona-engine/state/personas/.controller/control.sqlite3` read-only. A persona bound to this serial that is `enabled`, or has a job with status `active`, or whose `state/personas/.locks/<name>` lock is held, makes the phone busy. An enabled persona counts even when idle, because its scheduler can start a session at any moment.
- **Processes.** Any other host process whose command line names the serial (an `adb -s <serial> shell`, scrcpy, another taktik run) makes it busy.

Set `PERSONA_ENGINE_DIR` if persona-engine is not the checkout's sibling folder.
If the phone is busy, stop and report the doctor's reasons. Do not disable a persona, kill a process, or delete a lock file to make it free; that belongs to whoever owns the other run.

## Drive

```bash
.venv/bin/python .claude/skills/verify-taktik-echo/scripts/drive.py \
    --serial <serial> --platform instagram --account <handle> \
    --workflow home --advances 1 2>&1 | tail -20
```

`drive.py` does, in order:

1. Runs the doctor and refuses (exit 2) unless it is READY. The doctor output is saved as `doctor.txt`.
2. Takes Taktik's device lock for the serial, rechecks the busy reasons, and records the phone's state (`phone_before`).
3. `Phone.connect(serial)` with a deadline (`--seconds`, default 240), then wraps the Phone so every read, input, and diagnostic is recorded.
4. Builds the platform browser with only the requested workflow enabled and calls `start(account, workflow, target)`. Start launches the app, opens its own-profile tab, and refuses if the signed-in handle differs from `--account`.
5. Calls `observe(1, 1.0)`, then `advance()` and `observe` again `--advances` times, and asserts each advance reached a post with a different identity.
6. Always closes the Phone (restores the user's keyboard and presses Home), runs `restore.py` logic, and records `phone_after` and anything `still_different`.

Arguments: `--platform` is `instagram`, `tiktok`, `x`, or `facebook`.
`--workflow` must be one the platform supports (`taktik/core/shared/browsing.py`, `PLATFORM_WORKFLOWS`).
`--target` is the query for `search` or the handle for `profile`.
For Facebook, `--account` is the canonical own-profile URL and `--display-name` is optional.
Taktik logs at DEBUG to stderr, so pipe through `tail`; the full log is also saved as `taktik.log`.

Exit codes: 0 journey passed and phone restored, 1 journey or cleanup failed (see `error` in `result.json`), 2 refused before touching the phone.
The per-feature recipes, with the exact commands and what proves each one, are in [features/README.md](features/README.md).

## Evidence

Each run writes one directory and prints its absolute path on the last line:

```
.claude/proofs/device/<UTC stamp>-<serial>-<platform>-<workflow>/
```

`.claude/proofs/device/` always resolves to the main checkout, even when run from a worktree.

| File | What it proves |
| --- | --- |
| `doctor.txt` | The phone was connected, unlocked, not busy, and had the right builds at start. |
| `NN-<label>.png` and `NN-<label>.xml` | Screenshot and uiautomator hierarchy at `connected`, `started`, and each `advanced-N`. |
| `observation-N-frame-M.jpg` | The cropped post frame the browser captured for observation N. |
| `reads/NNNN-hierarchy.xml` | Every hierarchy the browser read, in order: the full path it took. |
| `result.json` | Revision, branch, dirty path count, observations (author, caption, identity, counts), tap targets in `inputs`, all Phone events, `action_census`, `cleanup`, `phone_before`, `phone_after`, `still_different`, `error`, `passed`. |
| `taktik.log` | Taktik's own log, including every gesture with coordinates. |

Proof standards for this repo:

- Drive the real caller path: `Phone.connect` plus the platform browser's public methods. Fixture replays and direct adb taps prove nothing about the device.
- Capture the action and the resulting state: the `started` checkpoint and the first observation, then each advance and its observation.
- Check side effects, not just pixels. `action_census` must list only navigation (`launch`, `tap`, the platform's scroll actions, `keyboard_restore`, `home`); any like, follow, save, or text entry you did not ask for is a failed run. Match each `inputs` tap's bounds to a control in the preceding hierarchy.
- Look at every checkpoint PNG yourself. An observation can pass while the screen shows something else (a wrong post, an overlay, a stale count). Write down anything that looks off.
- `still_different` must be `{}` and `cleanup.status` must be `success`.

## Cleanup

`drive.py` cleans up on success, failure, and Ctrl-C: it closes the Phone session, which restores the keyboard and presses Home, force-stops only apps that were not running before, restores the default IME if it changed, and releases the device lock.
If `drive.py` itself was killed, rerun the restoration from the saved state:

```bash
python3 .claude/skills/verify-taktik-echo/scripts/restore.py --run <evidence dir>
```

It refuses if another run now owns the phone, and exits 0 only when nothing differs from `phone_before`.
Cleanup never deletes evidence. To remove old runs, delete their directories under `.claude/proofs/device/` by hand.
The uiautomator2 server on the phone (`/data/local/tmp/u2.jar`) is left running on purpose; Taktik reuses it, and restarting it is what costs time.
Never kill processes by name; only stop a `drive.py` you started, by its PID.

## Helpers

All live in `.claude/skills/verify-taktik-echo/scripts/`.

| Script | Run with | Purpose |
| --- | --- | --- |
| `setup-env.sh` | `bash` | Create `.venv` with `pip install --constraint requirements.lock --editable .`. |
| `doctor.py` | `python3` | `--list`, or `--serial S [--platform P ...]` readiness and busy check. |
| `drive.py` | `.venv/bin/python` | One read-only browsing journey with evidence. |
| `restore.py` | `python3` | `--run <dir>` puts the phone back to that run's `phone_before`. |
| `device.py`, `busy.py`, `paths.py`, `evidence.py` | imported | adb queries, busy detection, path resolution, and evidence and dump references shared by the scripts. |

### Offline helpers

These never touch a phone.
Run them from the checkout root with `python3`, except `selftest.py`, which needs `.venv/bin/python`.
`screen.py` and `atref.py` run Taktik in the checkout's `.venv` themselves and print which code ran.
A dump is a file path, `RUN:NNNN` (read NNNN of a drive run, or capture NNN of a persona run), `RUN:NAME` (a checkpoint or capture stem or label) or `fixture:NAME`.
`RUN` is a run directory or its bare name under either evidence root.
Their output shows real accounts; read it in the terminal and never paste it into the repo, a PR or a ticket.

- `selftest.py` runs drive.py's journey against the fixture replay; the doctor runs it before every device run: `.venv/bin/python $S/selftest.py`.
- `screen.py` prints what Taktik's screen reader sees in dumps, and motion between consecutive ones: `python3 $S/screen.py RUN:0062 RUN:0064`.
- `screen.py --ref` and `--compare` evaluate with the code at commits, cached in `~/.cache/verify-taktik-echo/code/`: `python3 $S/screen.py --compare main HEAD -- RUN:0062 RUN:0064`.
- `outline.py` prints the hierarchy tree or the ancestor paths of matching nodes: `python3 $S/outline.py RUN:0064 --recycler --grep "profile picture"`.
- `run.py` summarizes a drive or persona run, with `--steps`, `--posts`, `--latest [PLATFORM]` and `--find-sha SHA|fixture:NAME`: `python3 $S/run.py --latest facebook --steps`.
- `montage.py` writes a labelled screenshot strip inside the run's evidence directory: `python3 $S/montage.py RUN --checkpoints 12-16`.
- `fixture.py` anonymizes dumps into a worktree's fixtures from a local mapping kept under `.claude/proofs/device/`: `python3 $S/fixture.py --mapping MAP.json --checkout WORKTREE --review`.
- `atref.py` runs a pytest selection at commits in temporary worktrees, instead of `git checkout <sha> -- taktik` or `git stash`: `python3 $S/atref.py main HEAD -- tests/unit/social_media/facebook`.

Here `$S` is `.claude/skills/verify-taktik-echo/scripts`.
Each helper's `--help` has more examples.

## Related verification in this repo

- For offline fixture replays, run `python -m pytest -m proof`. Set `TAKTIK_PROOF_TRACES` to a folder outside the tree to save each flow as JSON.
- `scripts/lab/facebook_capture.py` is the Facebook-specific capture session this harness's lifecycle mirrors.
- After the app or the map changes, keep `features/` honest with `/pstack:maintain-verification-skill`.
