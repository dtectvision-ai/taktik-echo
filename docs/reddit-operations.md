# Native Reddit browsing

This guide states what the Reddit platform supports today and how its evidence is captured.
The [Reddit plan](reddit-plan.md) is the specification, and the [Reddit checklist](reddit-checklist.md) holds the state of each acceptance item.

Milestone 1 (foundation) is in place: the pinned build, its version guard, the app catalog entry, the capture script, the device-run driver, the fixtures and their replay.
Milestone 2 adds read-only browsing of the Home feed: the `home` workflow with the actions `skip` and `watch`.
Milestone 3 adds read-only browsing of a search and of a community's own feed: the `search` and `subreddit` workflows, and `transition` between the three.
Inspection and engagement come with milestones 4 and 5.

## Pinned build

`taktik/core/social_media/reddit/ui/constants.py` pins the one Android build the readers were captured from.

| Value | Pinned |
| --- | --- |
| Package | `com.reddit.frontpage` |
| Activity | `launcher.default` |
| Version name | `2026.48.2` |
| Version code | `2648040` |

The values were read on 2026-12-07 from a Galaxy A06 (SM-A065F), Android 16, 720 x 1600, English (United States).
`launcher.default` is the launcher alias of `com.reddit.launch.main.MainActivity`, and Android names the alias as the focused activity while Reddit runs.
The app catalog entry `reddit` in `taktik/core/shared/device/apps.py` launches the same alias.

`services/browsing/version.py` holds `VersionGuard` and `RedditError`, a kind of `InteractionError`.
`VersionGuard` only names Reddit, its pinned build and `RedditError`; the check and its refusal live in `PinnedBuildGuard` (`taktik/core/shared/phone_interaction/pinned_build.py`), which Facebook's guard shares.
`VersionGuard.check()` reads the installed package metadata without launching anything, and returns it when it is the pinned build.
Another version name, another version code or a missing app raises `RedditError` with the required build.
After one failed or interrupted check, every later check of that guard raises "Reddit version verification was lost; close the session.", even when the pinned build is back.
A new session builds a new guard, which checks again from the start.

## Home browsing

`RedditBrowser` (`taktik/core/social_media/reddit/services/browsing/browser.py`) is the `PlatformBrowser` named `reddit`, and `Reddit` (`navigation.py`, next to it) is its navigator.
Its workflows are `home`, `search` and `subreddit`, and its only actions are `skip` and `watch`, which send no input: browsing is read-only.
Any other workflow is refused with "Reddit supports Home, Search and Subreddit.", and any other action is unsupported before the screen is read.

Use case flow, for one Home session:

1. `start(account, "home")` checks the build, brings Reddit to the front through its catalog entry when it is not, and leaves a community menu, a full-screen post or another tab with one Back or the bottom navigation.
   Bars hidden by an earlier scroll are brought back with a downward flick, up to three times.
2. It taps You, reads `u/<name>` on the own profile, and refuses another account there with no further input.
   The account is a username, accepted with or without `u/` and in any case.
3. It taps Home, leaves the Following tab for For You, and selects the first post that starts on screen, scrolled up into view when the screen cuts it before its body or media.
4. `observe()` maps the selected post to a `PostObservation`: community, title, body as caption, media type, score, age, comment and repost counts, and the translation mark.
   A post the reader cannot split clearly into title and body has `post_context["title_split"] = "ambiguous"`.
5. `advance()` scrolls until the feed shows a recognized post below the one selected before, at most 8 scrolls.
   It passes promoted posts, interactive app posts, the Suggested communities module, crossposts and anything else it does not recognize, without touching them, and the next observation lists each kind passed once in `post_context["navigation_gaps"]`.
   A post cut at the bottom of the screen gets more scrolls, at most 8, until its body and media show, so it is read whole.
6. `recover()` returns to a selected For You post from any screen it can leave with one Back, the bottom navigation or a launch, and reads the account again on the own profile, as start does.
   A decision made before recovery still applies to the same post after it.

Any failure ends browsing: observe and advance are refused until `recover()` succeeds.
A recover before a successful start is refused before any input.
The checklist lists the rules the reader relies on, under [What the reader relies on](reddit-checklist.md#what-the-reader-relies-on).

## Search and community browsing

`start(account, "search", query)` opens the Posts results of `query`, and `start(account, "subreddit", name)` opens the own feed of the community `name`.
Both go through the search field of Home, so both need Taktik Keyboard on the phone.
Each workflow is one feed value in `feeds.py` (Home, a search, a community), which checks its target, recognizes its screen and opens it from For You; the search input that opens the last two is in `search_input.py`.

Use case flow, for one search or community session:

1. Start refuses a target it cannot type before any input.
   A query is text on one line, without spaces around it.
   A community name has no `r/` prefix and holds 2 to 21 letters, digits and underscores, the first no underscore.
   `search_tab` is `"posts"`, the only tab supported; any other is refused.
2. It leaves an earlier search or community through their own Back controls, never the Back key, after one Back on an overlay that covers them, then verifies the account on the own profile and returns to For You, as a Home start does.
3. It selects Taktik Keyboard, taps Search Reddit, and types the target into the empty search field without typos.
4. A search taps Send once the field holds exactly the query, then the Posts tab.
   A community taps its suggestion `r/<name>`, in whatever case Reddit shows it.
5. The feed counts as reached only when the search field holds the query on the Posts tab, or when the community title names the community.
6. `observe()` maps the selected post.
   A search result shows no author, body or media type, so `username` and `caption` are empty and `caption_type` and `media_type` are `unknown`; `post_context` adds `search_query` and `search_tab`.
   A community post names its author as `username` and its flair as `post_context["flair"]`.
   A flair may hold ", " itself, so when more than one ", " follows it and the body is not cut at the preview length, the split is marked `post_context["title_split"] = "ambiguous"`.
7. `advance()` works as on Home.
   It passes the community highlights module, promoted posts, the Suggested communities module and the related searches between results.
   A result that starts exactly at the top edge counts as cut, so a scroll leaves a gap of 2 percent of the screen height above the next item, and above a post it brings into view.
8. A search that found nothing starts and stays valid, but `observe()` and `advance()` raise `FeedEmpty` without any input.
9. `transition(workflow, target)` starts the other feed with the account verified again, and does nothing when the workflow, the target and the tab are the ones already open.
10. `recover()` starts the same workflow and target again, so a search or a community comes back from its top.
    After a failed transition, that is the feed the transition chose, and observations name it.

## Captures and fixtures

`scripts/lab/reddit_capture.py` is the capture session for the pinned build, on the shared `scripts/lab/pinned_capture.py` that Facebook also uses.
Use case flow: the device-run driver (`scripts/eval/reddit_validation.py`, see [Device runs](#device-runs)) passes its account lock paths and the shared reservation check of `scripts/lab/controller_reservations.py` to `capture_session`, which takes the account locks and the device lock, runs the reservation check, connects one `Phone` with a deadline, and checks the build before it hands over the session.
The driver does not take those locks itself, because a second take of the same lock in one process is refused.
Each `snapshot(label)` checks the build again, then stores the hierarchy and the screenshot and records the label, the screen size and the build.
The record also names the Git revision and the hash of every Python file under `taktik/core/social_media/reddit` and `taktik/core/shared`, of `scripts/lab/reddit_capture.py`, `scripts/eval/reddit_validation.py`, `scripts/eval/device_run.py`, `scripts/lab/pinned_capture.py` and `scripts/lab/controller_reservations.py`, and ends with the checked cleanup result.
A refused build, an interruption or a failed cleanup is recorded, and the locks are released only after cleanup.

Raw captures and screenshots stay in ignored local storage under `tests/smoke/`, because this repository is public.
Fixtures under `tests/unit/social_media/reddit/fixtures/` are anonymized copies with a `manifest.json` that pins the build and screen size and holds the hash of each raw capture and each fixture.
The fixture README lists the anonymization rules.

## Device runs

`scripts/eval/reddit_validation.py` is the one driver of every Reddit device run; each milestone adds its workflow to it instead of writing its own.
Use case flow, for the foundation run of milestone 1:

1. The driver reads the ignored local configuration through `LocalConfig` of `scripts/lab/controller_reservations.py`: the serial, the account lock paths, the controller reservation databases and, for the `home` workflow, the account.
2. It opens one capture session, which takes the locks, refuses a phone that a controller has enabled a persona or queued a job for, connects, and checks the build.
3. It stops Reddit and checks that another app is in front.
4. It launches the catalog entry `reddit`, which names the package and its launcher activity.
5. It waits until that activity is in front and the Home feed shows a post; when the wait runs out, the run ends as failed and nothing more runs, the snapshot included.
6. It takes the Home snapshot.
7. After the session, it checks that the cleanup succeeded, that the phone has its own keyboard back and that the locks are free, and writes `run.json`.

Every step is logged in `run.json` with its outcome, its detail and a screenshot `step-<n>-<name>.png`.
A step's operation returns the detail the log keeps, and `expect(condition, message, **detail)` raises `StepFailed` with the detail of a failure.
That step log and the keyboard check live in `scripts/eval/device_run.py`, which the guard run `scripts/eval/guard_validation.py` shares.
A workflow that enters text starts with `select_keyboard(run)`, which selects Taktik Keyboard as its first step, and the session's cleanup gives the phone its own keyboard back.
The first failure ends the run, and `run.json` and the capture record both name it.
The log names no account and holds no post text; the screenshots and hierarchies next to it show real posts and stay in ignored local storage.

The local configuration is a JSON file under ignored storage, such as `tests/smoke/reddit-plan/reddit-validation.json` in the main checkout:

```json
{"serial": "<adb serial>", "account_locks": ["<lock file>"], "reservation_databases": ["<control.sqlite3>"]}
```

`LocalConfig` refuses a configuration without a reservation database, so a run never skips the controller check.
The check reads the controller's `personas` and `jobs` tables read-only, and a driver of any platform passes it to its capture session as `partial(check_reservations, databases=config.reservation_databases)`.
The `home` and `subreddit-search` workflows also need the account to verify, as an optional `"account": "<username>"` key of the same file; a run of them without it is refused before it connects.
The file holds exactly these keys, so the account never comes from the command line or the log.

Run it from the repository root into a new run folder:

```sh
python -m scripts.eval.reddit_validation --config tests/smoke/reddit-plan/reddit-validation.json --output tests/smoke/reddit-plan/1-foundation/run-05
python -m scripts.eval.reddit_validation --config tests/smoke/reddit-plan/reddit-validation.json --workflow home --advances 12 --output tests/smoke/reddit-plan/2-home/run-06
python -m scripts.eval.reddit_validation --config tests/smoke/reddit-plan/reddit-validation.json --workflow subreddit-search --community cats --query cats --advances 12 --output tests/smoke/reddit-plan/3-subreddit-search/run-06
```

The home run starts on the account, observes, advances `--advances` times (12 by default) with an observation after each, presses the Home key, and recovers.
It logs each observed post by the first 12 hex digits of a hash of its content key, with its media type and the kinds of items passed before it, and the foreground app after the Home key.
A start on another account fails the run, and nothing more runs.

The community and search run selects Taktik Keyboard first, starts on the community `--community`, advances `--advances` times, transitions to the search `--query` and advances as often, presses the Home key, recovers the search, transitions to `--empty-query` and expects `FeedEmpty` from both observe and advance, and ends with a transition to Home.
The empty query is a quoted made-up word by default, because Reddit's search corrects a bare one into results.
The log names neither the community nor the queries.

## Screen sizes

Reader and driver code must work on any phone, not only on the capture phone.
`tests/unit/social_media/reddit/replay.py` plays the captures through the real `Phone`, at the captured size or rescaled to another size by `tests/unit/shared/rescaled_screens.py`.
Replay tests use 540 x 1170 and 1440 x 3120 besides the captured 720 x 1600.
A rescaled capture changes geometry only; it cannot show a layout that another phone would arrange differently.
`tests/unit/social_media/reddit/test_device_independence.py` fails when production Reddit code holds the captured width or height, as a number or inside text.

## Checks

- The browsing workflow in `.github/workflows/browsing.yml` runs the Reddit tests on Python 3.10 and 3.14, and lints and formats the Reddit code, the capture scripts and the Reddit tests.
- `scripts/build/verify_browsing_distribution.py` requires the Reddit package in both distributions.
