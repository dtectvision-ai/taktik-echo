# taktik-echo device verification map

This directory is the maintained source for verifying taktik-echo's browsing behavior on a physical Android phone.
Read the index before driving a phone, then use the matching feature file as the recipe.

## Baseline preconditions

- The checkout's `.venv` imports `taktik` from this checkout. Run `.claude/skills/verify-taktik-echo/scripts/setup-env.sh` once per checkout.
- One phone is chosen by serial with `python3 .claude/skills/verify-taktik-echo/scripts/doctor.py --list`.
- `python3 .claude/skills/verify-taktik-echo/scripts/doctor.py --serial <serial> --platform <platform>` ends with `READY (<serial>)`.
- The app under test is signed in to the handle passed as `--account`. persona-engine's `configs/personas/<name>.yaml` names it, and the doctor prints it.
- The phone is awake, unlocked, and showing whatever its owner left; the run records that state and restores it.
- Never drive a phone the doctor reports as busy.

## Driving conventions

- Every recipe runs through `.venv/bin/python .claude/skills/verify-taktik-echo/scripts/drive.py`, which calls the same public browser methods persona-engine calls.
- Treat every command as literal and always pass `--serial`.
- Recipes are read-only: start, observe, advance. Engagement (`act`, `copy_link`, feedback, follow) is out of scope unless the user asks for that exact mutation, and then it needs its own recipe and an undo plan.
- Stable handles are resource IDs and accessibility labels, such as `com.instagram.android:id/profile_tab`. Coordinates in evidence are for review only.
- One run per phone at a time. Runs on different serials may run in parallel.

## Proof and skip reporting

- Capture the user path and the resulting state: the `started` checkpoint, each `advanced-N` checkpoint, and an observation after each.
- UI proof is a screenshot plus the uiautomator hierarchy of the same moment, both in the run directory.
- Side-effect proof is `action_census` and `inputs` in `result.json`: only navigation inputs, each tap on the control the recipe names.
- Restoration proof is `cleanup.status == "success"` and `still_different == {}`.
- Open every checkpoint PNG and compare it to the observation. Report a mismatch even when `passed` is true.
- Report a refused or blocked journey with the command, the doctor or error line, and the unmet precondition. Do not report a workflow as verified through a different workflow.

## Feature entry contract

Each feature file starts with an H1 title and one paragraph describing the user-visible behavior.
It then uses exactly four H2 sections in this order.

1. `Sub-features` lists short IDs with one line for each behavior.
2. `How to get to it (user POV)` lists every caller entry point.
3. `Driving it with drive.py` starts with `Preconditions:` and uses labeled bullets that pair each step with an exact command and observable result.
4. `Gotchas` lists traps that can waste or invalidate a run.

## Features

- [Instagram browsing](./instagram-browsing.md) covers account-verified Home, Reels, Explore, Search, and Profile browsing. Home was proven on SM-A065F on 2026-12-13.
- [TikTok browsing](./tiktok-browsing.md) covers account-verified For You, Search, and Profile browsing.
- [X browsing](./x-browsing.md) covers drawer-verified For you, Following, and Search browsing with Top and Latest tabs.
- [Facebook browsing](./facebook-browsing.md) covers profile-URL-verified Home, Search, and Reels browsing behind an exact build guard.

Reddit browsing exists only on the `integration/reddit` line and its worktrees, not on `main` or `feature/facebook-platform`. Add a feature file when it lands on the branch you verify.
