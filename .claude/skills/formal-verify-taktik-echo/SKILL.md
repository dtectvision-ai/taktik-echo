---
name: formal-verify-taktik-echo
description: Exhaustively check the real Instagram engagement code (`Instagram.act` in taktik/core/social_media/instagram/services/browsing/browser.py) against every combination of device and app answers within a bound, so a like, save, follow, unfollow, or Not interested that may have landed is never reported as a retryable FAILED, never repeated, never undone, and never claimed when it did not happen. Use when a change touches Instagram act, its verification helpers, the PlatformBrowser post guard, the Instagram post menu and profile selectors, Phone result statuses, or the TaktikDevice backend, before handing the change off. No phone or adb needed.
---

# Formal verification of Instagram engagement safety

## What is verified

The property, in one sentence: when `Instagram.act()` may have changed the account, it either confirms the change or says the outcome is uncertain, and it only ever moves the observed post or author toward the requested state.

The harm it prevents, in one sentence: persona-engine treats a FAILED `act()` as "nothing happened, keep browsing" and only stops on UNCERTAIN (`../persona-engine/scripts/persona_engine/session.py`, the `except (ModelError, InvalidDecision, PlatformError)` branch), so a mis-reported tap lets a session keep acting on a real account as if a like, follow, or unfollow never landed.

It is checked as four properties on every explored run:

| Id | Property | Broken means |
| --- | --- | --- |
| P1 | After a commit tap whose Phone result was success or uncertain, `act()` never raises an `InteractionError` whose `result.status` is `failed`. | The caller is told to carry on after a mutation that may have landed. |
| P2 | `act()` never issues a second commit tap after one may have landed (the Unfollow confirmation button is part of the same attempt). | A double tap toggles a like or save back off, or repeats a follow. |
| P3 | Every account change is the requested one, on the observed post or its author, in the requested direction. | Unliking, unsaving, unfollowing, or acting on the wrong post. |
| P4 | When `act()` returns normally, the requested state holds on the account. | persona-engine records an engagement that did not happen. |

A commit tap is a tap on the like button, save button, inline Follow button, a post menu row, the Unfollow confirmation, the profile Follow button, or the profile sheet's Unfollow row (`COMMIT_CONTROLS` in `scripts/instagram_world.py`).

## How it works, and why this tool

The question is whether the real Python code behaves for every way the phone and app can answer, not whether an abstract design is sound, so a hand-written TLA+ model would only restate the code.
No verifier runs this code: CrossHair cannot reason through lxml hierarchy parsing and the device seam.
So `scripts/check.py` runs the shipped `Instagram`, `PlatformBrowser`, `Phone`, `read_post`, and selector code unchanged, and a bounded exhaustive explorer (`scripts/explorer.py`, stateless depth-first search over environment choices) re-runs `act()` once for every distinct sequence of answers.
It needs nothing beyond the checkout's `.venv` (versions pinned by `requirements.lock`); there is nothing to download.

The environment lives in `scripts/instagram_world.py`:

- `FakeBackend` fills the `Phone` backend seam that `TaktikDevice` (`taktik/core/shared/phone_interaction/_device.py`) fills on a phone.
- `FakeBackend.selector_platforms` names `instagram`, because `PlatformBrowser.__init__` refuses a phone whose connection did not match the platform's selector catalogues. The check registers no catalogue, so the selectors are the bundled English and French locale entries, the ones the fixtures below were captured against.
- Every `Phone.read("hierarchy")` renders the true screen from real captures in `tests/unit/social_media/instagram/fixtures/`: `ig410_en_profile_posts_next_photo_framed.xml` (name_1's framed post), `ig410_en_profile_following.xml` (the author's profile), and `ig410_en_profile_grid.xml` (where Back from the post leads). Like, save, Follow, menu, and sheet state are applied as attributes and added nodes.
- A tap lands on whatever control is under it now, not on what the code last read, so stale coordinates are caught as P3.
- Each tap is answered one of five ways: lands with success; lands but Instagram ignores it; reaches Instagram then the transport fails (uncertain); the transport fails before the touch (uncertain); refused before injection (failed).
- `back` is never refused, because `BaseDeviceFacade.press_back` swallows plain errors and transport errors escape as `ExecutionAborted` (uncertain). `open_url` can fail cleanly when `am start` exits non-zero. If `TaktikDevice` changes these semantics, update `TAP_ANSWERS` and `COMMAND_ANSWERS`.
- Instagram's own nondeterminism is explored too: a save may open the collection sheet, the Unfollow row may ask for confirmation, and Not interested may frame the next post or leave nothing attributable framed.
- Each screen read may bring one external disturbance: the feed scrolls on its own so the next post (`other_user`) is framed, or a system overlay covers Instagram for that one read.

Bounds and assumptions:

- 96 starting configurations: each of `like`, `save`, `follow`, `unfollow`, `not_interested` times liked, saved, following name_1, inline Follow button shown or absent, and for `unfollow` also the `profile` workflow enabled or not.
- At most one disturbance per run (`--disturbances`, default 1). At the sync commit, 2 explored 5992 runs and found nothing, also with `--strict`.
- At most 120 environment choices per run (`--depth`); the deepest run uses 12.
- Feed posts only. Reels (`_red_heart` screenshot check), `_show_post_buttons` (like row below the screen, `HomeScroll`), `read_more` and an open caption, and the Facebook, X, and TikTok `act()` are not covered. Reaching any unmodeled device call stops the run as a MODEL GAP, never silently.
- The observation is built from `Instagram._view()` with the same fields `observe()` returns; frame capture and `_peek_post_time` are not explored.
- No real capture of the Instagram post menu exists, so its rows are rendered as a clickable container around a non-clickable label. If a real row's label node is itself clickable, the Unfollow confirmation selector in `_menu_action` (`POST_SELECTORS.unfollow_confirmation`, in English `//*[@text="Unfollow" and @clickable="true"]` from the locale entry `post.unfollow_confirmation`) could re-tap the menu row; the explorer found exactly that (P2) when rows were rendered that way. Capturing a real menu with `/verify-taktik-echo` would settle it.
- Cancellation and deadline expiry are not explored; they raise `InteractionCancelled`, which stops the caller.

## When to run it

Run it when a change touches any file in the coverage record below, or changes how persona-engine reads `act()` outcomes.
To see whether covered code moved since the verification was last confirmed:

```bash
git diff --stat c2b2e4fadb5d247c1004272c0930caf86113f6a8 HEAD -- \
    taktik/core/social_media/instagram/services/browsing/browser.py \
    taktik/core/shared/platform_browser.py \
    taktik/core/shared/browsing.py \
    taktik/core/social_media/instagram/ui/posts.py \
    taktik/core/social_media/instagram/ui/selectors/surfaces/post/detail.py \
    taktik/core/social_media/instagram/ui/selectors/surfaces/profile.py \
    taktik/core/social_media/instagram/ui/selectors/locales/en.py \
    taktik/core/social_media/instagram/ui/selectors/locales/fr.py \
    taktik/core/shared/phone_interaction/_session.py \
    taktik/core/shared/phone_interaction/_device.py \
    taktik/core/shared/device/facade.py \
    tests/unit/social_media/instagram/fixtures/ig410_en_profile_posts_next_photo_framed.xml \
    tests/unit/social_media/instagram/fixtures/ig410_en_profile_following.xml \
    tests/unit/social_media/instagram/fixtures/ig410_en_profile_grid.xml
```

## Run it

From the checkout root (the folder holding `setup.py`), with the checkout's virtualenv:

```bash
.venv/bin/python .claude/skills/formal-verify-taktik-echo/scripts/check.py
```

It takes about one minute on 8 cores and prints the checkout and revision it verified.
Use `--action like` (repeatable) for a quicker focused run, `--repo <path>` to verify another checkout or worktree, `--verbose` to print the counterexample of each known finding, and `--strict` to fail on known findings too.

| Exit | Meaning |
| --- | --- |
| 0 | `PASS`: every violation is listed in `known_findings.json`, and no modeling gap. |
| 1 | `NEW VIOLATION`: a property broke in a way not recorded before. |
| 2 | `MODEL GAP`: the code reached a device call the model does not describe, or the depth bound. |

The `outcomes` lines tally how each action ended.
If an action never `returned`, the rendering no longer matches what the code reads, and a PASS would be vacuous: fix the model first.
A `KNOWN FINDING NO LONGER REPRODUCES` line means a finding was fixed: remove it from `known_findings.json`.

## Reading a result

Each violation prints its shortest counterexample as numbered steps in the code's words, for example:

```
NEW VIOLATION P1 like: reports FAILED after a like button tap may have landed: The observed post is no longer on screen; action discarded.
  start: act('like') on name_1's framed feed post; liked=False, ...
   1. screen read: nothing else happens
   2. tap on like button: lands; Phone reports success
   3. screen read: the feed scrolls on its own: the next post is framed
  act() raised failed The observed post is no longer on screen; action discarded.
  account changes: observed post liked False->True
```

To tell a real bug from a modeling error, replay the steps against the code:

- Real bug: every step is something a phone or Instagram can do, and the product code turns it into the bad outcome. Open the function that raised and follow the steps. Report it; do not weaken a property or remove a choice to make it pass.
- Modeling error: a step cannot happen on a device. Check the answer against `TaktikDevice` and the facade (can this call really return that status?), or the rendered screen against a real capture. Fix `instagram_world.py`, and say what you changed and why.
  An example from building this check: `back` was first allowed to be refused, which produced a false P1 finding; `press_back` cannot report failed, so the answer was removed.

## Findings

None is open at the sync commit, and `known_findings.json` is empty.
The check first found three P1 findings, all fixed in `0fd380113` (PR #127), which reports any FAILED after a tap that may have landed as UNCERTAIN through `_committed`:

- A. like and save: after the tap landed, `_verify_toggle` reread the post with `_current` and raised FAILED when the feed moved or an overlay covered Instagram for one read.
- B. save: when Back left the collection sheet open, `_close_save_sheet` raised FAILED "The save sheet did not close." although the post was saved.
- C. unfollow with the `profile` workflow: after the profile's Unfollow row tap, the confirmation read or the return to the post raised FAILED and replaced a confirmed unfollow or an UNCERTAIN tap.

Making `_committed` re-raise every failure brings all three back (see the scratch breaks below).
A new real bug that cannot be fixed in the same change goes into `known_findings.json` with a note, and into this list.

## When a change is intended

If a change deliberately alters behavior inside the covered code (a new control, a new verification step, a new status from the backend), update the model in the same change: renders and `hit()` for new controls, `apply()` for their effects, `COMMIT_CONTROLS` if the tap can change the account, and the answer tables for backend changes.
Then show the check can still fail: make a scratch break of the property in a throwaway worktree, run with `--repo`, confirm it reports, and drop the worktree.
The breaks used to prove this skill, each against `browser.py` at the sync commit, with `--strict` and only the actions named:

| Scratch break | Caught as |
| --- | --- |
| Delete `if submitted: self._unconfirmed(name)` in `_menu_action` | P1 for `unfollow` and `not_interested` |
| Call `self.tap(target)` twice in the like branch of `act` | P2 and P3 for `like` (and P1) |
| Delete the already-selected `return` in the like branch of `act` | P3 `observed post liked True->False` |
| Make `_verify_toggle` return at once | P4 `returns success while observed post liked is False` |
| Make `_committed` re-raise every failure | P1 for `like`, `save`, and `unfollow`: findings A, B, and C |

```bash
git worktree add --detach /tmp/fv-break HEAD
# edit /tmp/fv-break/taktik/core/social_media/instagram/services/browsing/browser.py
.venv/bin/python .claude/skills/formal-verify-taktik-echo/scripts/check.py --repo /tmp/fv-break --action like
git worktree remove --force /tmp/fv-break
```

## Coverage record

Sync commit: `c2b2e4fadb5d247c1004272c0930caf86113f6a8` (branch `main`).
At that commit the check explored 5776 runs over 96 configurations, every action returned in some runs, and it reported no finding, also with `--strict`.

| File | What the verification relies on |
| --- | --- |
| `taktik/core/social_media/instagram/services/browsing/browser.py` | `Instagram.act`, `_same_post`, `_post_changed_error`, `_committed`, `_verify_toggle`, `_menu_action`, `_open_post_menu`, `_verify_menu_change`, `_unconfirmed`, `_unfollow_author`, `_profile_following_control`, `_unfollow_on_profile`, `_close_save_sheet`, `_close_caption`, `open_profile`, `_active_username`, `snapshot`, `tap`, `tap_control`, `_view` (run as shipped) |
| `taktik/core/shared/platform_browser.py` | `PlatformBrowser.__init__` (`_require_matched_selectors`), `_require_action`, `_current` (run as shipped) |
| `taktik/core/shared/browsing.py` | `PLATFORM_ACTIONS["instagram"]`, which `_require_action` checks |
| `taktik/core/social_media/instagram/ui/posts.py` | `read_post`, `same_content`, `MENU_ROWS`, `MENU_ROWS_AFTER`, `MENU_ROWS_DONE`, `menu_choice`, `FOLLOWING_LABEL`, `NOT_FOLLOWING_LABELS` (run as shipped) |
| `taktik/core/social_media/instagram/ui/selectors/surfaces/post/detail.py` and `locales/en.py`, `locales/fr.py` | `POST_SELECTORS.menu_controls` and `unfollow_confirmation`, with the locale entries `post.menu_controls` and `post.unfollow_confirmation` |
| `taktik/core/social_media/instagram/ui/selectors/surfaces/profile.py` | `PROFILE_SELECTORS.username` and `follow_button_anchors` |
| `taktik/core/shared/phone_interaction/_session.py` | `Phone._run`, `Result.require`, `tap`, `command`, `read`, `wait`, `cleanup`, `selector_platforms` (run as shipped) |
| `taktik/core/shared/phone_interaction/_device.py` | `TaktikDevice.tap`, `command`, `_call`, `_transport` status semantics (`ExecutionAborted`), mirrored in `TAP_ANSWERS` and `COMMAND_ANSWERS` |
| `taktik/core/shared/device/facade.py` | `press_back` and `human_tap` error handling, mirrored in the same tables |
| The three fixtures named above | Screens the model renders |
| `../persona-engine/scripts/persona_engine/session.py` | The caller treating FAILED as retryable and UNCERTAIN or UNSUPPORTED as a stop (the reason P1 matters) |

Move the sync commit forward only after you have confirmed, at the new commit, that the model still describes this code: the answer tables match the backend, the renders match what the code reads (every action has `returned` outcomes), the scratch breaks above are still caught, and the findings list matches the run.
Update the commit hash in the `git diff` command above at the same time.
