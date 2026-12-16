# X browsing

A caller starts X as a named handle, verifies the account in the navigation drawer, browses For you, Following, or a Top or Latest search, and reads each post as a `PostObservation` with separate quote and media metadata through `taktik.core.social_media.x.services.browsing.XBrowser`.

## Sub-features

- `x-account-check` opens the drawer and refuses when the drawer handle differs from the expected account.
- `x-for-you` and `x-following` open the Home timeline tab, frame an observable post, and advance with verified movement.
- `x-search-top` opens Explore, clears and types the query with Taktik Keyboard, verifies the exact query, and shows Top results.
- `x-search-latest` does the same with the Latest tab.
- `x-empty-search` recognizes the native no-results panel and raises instead of returning a post.

## How to get to it (user POV)

- persona-engine starts an X session for a persona with an `accounts.x` handle; a search start passes `search_tab`.
- Any caller does `XBrowser(Phone.connect(serial), {workflow}).start(handle, workflow, target, search_tab="top")` under `device_lock(serial)`, then `observe()` and `advance()`.

## Driving it with drive.py

Preconditions:

- `doctor.py --serial <serial> --platform x` ends with `READY`.
- The user names the signed-in X handle. The doctor prints no `x` account for a phone whose persona has none; ask before driving X there.
- X is signed in and its drawer is reachable.

- **For you.** Run `.venv/bin/python .claude/skills/verify-taktik-echo/scripts/drive.py --serial <serial> --platform x --account <handle> --workflow for_you --advances 1 2>&1 | tail -5`. The last line is `PASSED: evidence in <dir>`.
- **Account check.** The `reads/` hierarchies show the drawer with `@<handle>` before the timeline.
- **Observed post.** `observations[0].username` is a handle visible in `01-started.png`, and `post_context` lists `available_engagement_actions` without any being used.
- **Advance.** `observations[1].identity` differs and `02-advanced-1.png` shows its author's header.
- **Search Top.** Run with `--workflow search --target "astronomy"`. The `started` checkpoint shows the exact query and the Top tab selected, and `observations[0].post_context.search_query` is `astronomy`.
- **Search Latest.** Run with `--workflow search --target "astronomy" --search-tab latest`. The `started` checkpoint shows the Latest tab selected and `post_context.search_tab` is `latest`.
- **Empty search.** Run with `--workflow search --target "dofobegabifidu"`. `drive.py` exits 1 with `FeedEmpty` in `error`, which is the expected outcome here, and the `started` hierarchy shows the native no-results panel. Report it as passed only with both.
- **No mutation and restored.** `action_census` has no like, bookmark, follow, or feedback, `cleanup.status` is `success`, and `still_different` is `{}`.

## Gotchas

- `docs/x-operations.md` records direct validation only for English X 12.42.0-prod.01 on a Pixel 4a, Android 13, 1080 x 2340, with 12.41.0-prod.01 covered by fixtures alone. The SM-A065F has 12.42.0-prod.01 but is a 720 x 1600 Android 16 phone, so a failure there may be a layout the readers never saw. Report it as such.
- Not yet run on a device by this skill.
- Typing a search records it in the account's recent searches.
