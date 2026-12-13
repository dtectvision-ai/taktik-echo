# Reddit platform checklist

This file holds the current state of the [Reddit plan](reddit-plan.md), one section per milestone.
History stays in git and in the pull requests.

Each item has one status.

| Status | Meaning |
| --- | --- |
| `pending` | No test exists yet. |
| `test written` | A test exists and fails because the behavior is missing. |
| `passing` | The test passes on Python 3.10 and 3.14. |
| `validated on device` | A physical run on the pinned build showed the behavior. |
| `not encountered` | The search budget ran out; replay evidence only. |

A box is ticked in the commit that brings the item to its final status for the milestone.

## Milestone 0a: `PlatformBrowser` base class

This milestone has no device behavior, so `passing` is its final status.

Tests:

- `tests/unit/shared/test_platform_browser.py`
- `tests/unit/social_media/instagram/services/browsing/test_instagram_browser_contract.py`
- `tests/unit/social_media/tiktok/services/browsing/test_tiktok_browser_contract.py`

### Base class

- [x] `passing` A browser that lacks `start`, `transition`, `observe`, `act` or `advance` cannot be built.
- [x] `passing` Enabled workflows are kept as a set.
- [x] `passing` An empty workflow set, or a workflow outside the registry, is refused with the platform's message.
- [x] `passing` `connect` opens the phone and enables the requested workflows.
- [x] `passing` `connect` refuses unavailable workflows before it opens the phone.
- [x] `passing` An action on the observed post runs.
- [x] `passing` An action outside the registry is unsupported and is not performed.
- [x] `passing` An action on another post is discarded with the platform's error.
- [x] `passing` A discarded action leaves browsing usable.
- [x] `passing` An earlier decision applies once its post is back on screen.
- [x] `passing` The expanded-caption allowance reaches the platform comparison.

### Instagram adopts the base class

New behavior:

- [x] `passing` `Instagram` is a `PlatformBrowser`.
- [x] `passing` An action outside the registry is refused before the screen is read, with its message and status unchanged.
- [x] `passing` An action outside the registry leaves an open caption open.

Behavior that did not change (these tests passed before and after):

- [x] `passing` Like taps the observed post once and is confirmed.
- [x] `passing` Like on an already liked post sends nothing.
- [x] `passing` An earlier decision applies once its post is back on screen.
- [x] `passing` An action on another post is discarded without input.
- [x] `passing` A discarded action leaves browsing usable.
- [x] `passing` `skip` and `watch` return without reading the screen.
- [x] `passing` A disabled workflow is refused at `transition`.
- [x] `passing` No workflow is needed to build the browser.
- [x] `passing` Workflows outside the registry are not checked at construction.
- [x] `passing` `connect` opens the phone with the requested workflows.

### TikTok adopts the base class

New behavior:

- [x] `passing` `TikTok` is a `PlatformBrowser`.
- [x] `passing` An action outside the registry is refused before the screen is read, with its message and status unchanged.
- [x] `passing` `connect` refuses unavailable workflows before it opens the phone.

Behavior that did not change (these tests passed before and after):

- [x] `passing` An action on the observed post passes the guard.
- [x] `passing` An earlier decision applies once its post is back on screen.
- [x] `passing` An action on another post is discarded without input.
- [x] `passing` A discarded action leaves browsing usable.
- [x] `passing` An excluded observation authorizes no action.
- [x] `passing` A disabled workflow is refused at `transition`.
- [x] `passing` No workflow is needed to build the browser.
- [x] `passing` A workflow outside the registry is refused at construction.

### Known gaps left as they are

These exist today and are outside this milestone.

- The registry lists `inspect` and `read_more` for Instagram and TikTok, but `act` refuses both; `read_more` is only reachable as its own method.
- `Instagram.act` returns `None` where the other browsers return an `ActionResult`.
- The TikTok captures are French, and the browser reads engagement state from English labels only, so no completed TikTok like is covered.

## Milestone 0b: X content comparison

`XBrowser` adopts `PlatformBrowser`.
An action is gated by the content of the post on screen, and no longer by the occurrence in its identity.
The `identity` string keeps its format.

Tests:

- `tests/unit/social_media/x/services/browsing/test_engagement.py`
- `tests/unit/social_media/x/services/browsing/test_expansion.py`
- `tests/unit/social_media/x/services/browsing/test_links.py`
- `tests/unit/social_media/x/services/browsing/test_inspection_visits.py`
- `tests/unit/scripts/eval/test_x_link_validation.py`
- `tests/unit/scripts/eval/test_x_media_validation.py`

### New behavior

- [x] `passing` `XBrowser` is a `PlatformBrowser`.
- [x] `passing` A decision from an earlier occurrence applies to the same content.
- [x] `passing` A decision about another post, or for another platform, is discarded and browsing stays valid.
- [x] `passing` After an action advanced the feed, the old decision is discarded and browsing stays valid.
- [x] `passing` After `resume()`, the decision made before the refusal is still usable.
- [x] `passing` `observe(previous=...)` compares content, and a mismatch leaves browsing valid.
- [x] `passing` `read_more` for another post is discarded before any input.
- [x] `passing` `copy_link` for another post is discarded before Share opens.
- [x] `passing` `copy_link` works for a decision from an earlier occurrence.
- [x] `passing` `visit_profile` for another post is discarded and browsing stays valid.
- [x] `passing` The media check of the evaluation script is not selected for another post, and browsing stays valid.
- [x] `passing` The link check of the evaluation script discards a decision about another post.

### Behavior that must not change (these tests pass before and after)

- [x] `passing` The observation made before `read_more` still names the expanded post.
- [x] `passing` An action outside the registry is unsupported and not attempted.
- [x] `passing` No workflow, or one outside the registry, is refused.
- [x] `passing` `connect` refuses unavailable workflows before it opens the phone.
- [x] `passing` Every other X test, unedited.

### Device run

The run is `scripts/eval/guard_validation.py`, covered by `tests/unit/scripts/eval/test_guard_validation.py`.
It ran on a Galaxy A06 (SM-A065F), Android 16, 720 x 1600, X `12.42.0-prod.01`, search workflow.
Screenshots and the run log are local, under `tests/smoke/reddit-plan/0b-x-guard/run-06/`; runs 01 to 10 are kept next to it, failed ones included.

- [x] `validated on device` Start verifies the account and opens the search results.
- [x] `validated on device` After `recover()`, the decision made before it likes the same post once.
- [x] `validated on device` The Like is removed again and the post shows no Like.
- [x] `validated on device` After `advance()`, a decision about the earlier post is discarded, no Like appears, and browsing stays valid.
- [x] `validated on device` A decision about the selected post still runs.
- [x] `validated on device` The session closes clean and the phone gets its own keyboard back.

### Documents updated

- `docs/verified-browsing.md` and `docs/x-operations.md` state the content comparison rule.

### Known limit accepted with this guard

Two posts with the same author and text have the same content key, so a decision about one applies to the other.

### Found on the device, outside this milestone

Each has its own issue and a fix in progress in its own pull request.

- #32: X search taps the query field before Taktik Keyboard is selected, so on a phone whose own keyboard is active the start is refused.
  The run selects Taktik Keyboard before the session.
- #33: X cannot frame its first post when the app resumes in the middle of Home with a collapsed top bar on this screen size.
  The run can start from a freshly started app (`--fresh-app`).
- #34: An advance after recovery was refused once as ambiguous, over tall media posts (run 07).
- #35: A search start was refused once while the results page was still blank (run 10).

The Top results change order between a search and its repeat.
When the observed post is not found again after recovery, the run ends as `incomplete`: every step passed, but only the discard path was shown (runs 05 and 08).
Run 06 found the post again and shows the accepted path.

## Milestone 0c: Facebook content comparison

`FacebookBrowser` adopts `PlatformBrowser`.
An action is gated by the content of the post on screen, and no longer by the occurrence in its identity.
The `identity` string keeps its format.

Tests:

- `tests/unit/social_media/facebook/services/browsing/test_content_guard.py` (new)
- `tests/unit/social_media/facebook/services/browsing/test_lifecycle.py`
- `tests/unit/social_media/facebook/services/browsing/test_recovery_context.py`
- `tests/unit/social_media/facebook/services/browsing/test_resume.py`
- `tests/unit/social_media/facebook/services/browsing/test_detail_close.py`
- `tests/unit/social_media/facebook/test_caption_columns.py`
- `tests/unit/social_media/facebook/test_inline_media_return.py`
- `tests/unit/social_media/facebook/test_links.py`

### New behavior

- [x] `passing` `FacebookBrowser` is a `PlatformBrowser`.
- [x] `passing` A decision from an earlier occurrence applies to the same content: a Like decided before `recover()` runs once after it.
- [x] `passing` A decision about another post, or for another platform, is discarded without input and browsing stays valid.
- [x] `passing` After `advance()`, the old decision is discarded and a new one runs.
- [x] `passing` `observe(previous=...)` compares content, and a mismatch leaves browsing valid.
- [x] `passing` An observation made by another browser session applies to the same content.
- [x] `passing` After recovery onto the same post, the earlier decision is usable.
- [x] `passing` After recovery onto another workflow, the earlier decision is discarded without input and browsing stays valid.
- [x] `passing` After `resume()`, the decision made before the refusal is usable.
- [x] `passing` After Close recovery from a post detail, a decision about the abandoned post is discarded and browsing stays valid.
- [x] `passing` After recovery from an abandoned expanded caption, `read_more` for the abandoned post is discarded and browsing stays valid.
- [x] `passing` With an inline source binding, a decision about another post is discarded and the binding survives.
- [x] `passing` With an inline source binding, an `observe(previous=...)` mismatch keeps the binding and browsing stays valid.
- [x] `passing` A dispatched action reads the selected post once before its input.
- [x] `passing` A discarded decision about another post keeps the link copied for the selected post.

### Behavior that must not change (these tests pass before and after)

- [x] `passing` With an inline source binding, the observation made before `read_more` still names the post.
- [x] `passing` With an inline source binding, any failed operation other than a refusal about another post, an unsupported action included, discards the binding and requires recovery.
- [x] `passing` A changed bound native source is refused before the next input.
- [x] `passing` An action outside the registry is unsupported and not attempted.
- [x] `passing` No workflow, or one outside the registry, is refused.
- [x] `passing` `connect` refuses unavailable workflows before it reaches the device.
- [x] `passing` Every other Facebook test, unedited.

### Device run

The run is `scripts/eval/guard_validation.py --platform facebook`, covered by `tests/unit/scripts/eval/test_guard_validation.py`.
It ran on two phones with Facebook `587.0.0.39.55`, each on the Reels workflow from a freshly started app, each on its own test account:

- Run 04 on a Pixel 4a, Android 13, 1080 x 2340.
- Runs 10 and 13 on a Galaxy A06, Android 16, 720 x 1600, system language English (United States); run 13 after the latest #50 commits were merged in.

Screenshots and the run logs are local, under `tests/smoke/reddit-plan/0c-facebook-guard/run-04/`, `run-10/` and `run-13/`; runs 01 to 13 are kept next to them, failed ones included.
All three runs passed every step below and show the same result.

- [x] `validated on device` One bounded run on Facebook: start, observe, a Like that is then restored, advance, clean close.
- [x] `validated on device` Start verifies the account and opens Reels.
- [x] `validated on device` After `recover()` onto another reel, the decision made before it is discarded, no Like appears, and browsing stays valid.
- [x] `validated on device` A Like on the selected reel shows, is removed again, and the reel shows no Like.
- [x] `validated on device` After `advance()`, a decision about the earlier reel is discarded, no Like appears, and browsing stays valid.
- [x] `validated on device` A decision about the selected reel still runs.
- [x] `validated on device` The session closes clean and the phone gets its own keyboard back.
- [ ] `not encountered` After `recover()` onto the same post, the decision made before it likes that post once.
  Replay tests cover it.
  Search budget: `--seek 4` advances after `recover()`, on Reels.
  In runs 04, 10 and 13 Reels never showed the observed reel again within that budget, so they end as `incomplete`: every step passed, but only the discard path after recovery was shown.
  The Home and Search runs stopped at start or observe and never reached recovery.

Runs that did not pass, kept as failed:

- Run 01 was started with a display name; Facebook accepts only a canonical profile URL as the account, and no device input was sent.
- Runs 02 and 03 stopped at start with `Facebook is not foreground.` while Facebook had focus (#49, fixed by #50).
- Run 05 (search, Posts tab) stopped at start with `Missing or ambiguous native control: Posts`: the results screen of this account shows the tabs All, Reels, People, Groups, Pages and Events.
- Run 06 (search, Reels tab) started, then found no post with a readable Like state within 8 posts: the result cards show a Like count and no reaction state.
- Runs 07 and 08 (Galaxy A06, Home) stopped at start: the phone was set to English (United Kingdom), where Facebook titles Profile Settings "Profile settings", and the reader accepts US English only.
  Run 07 also outlasted the startup wait on the splash screen of a freshly started app.
  The user approved switching the phone to English (United States) for the later runs.
- Run 09 (Galaxy A06, Home) started, then found no Home post with a readable Like state within 8 posts.
- Run 11 (Galaxy A06, search, Posts tab) stopped at start with `Cannot verify global Search.`: the Search entry screen showed a Recent list and People you may know.
- Run 12 (Galaxy A06, Reels) stopped at `recover()` with `Cannot verify dedicated Reels.`: recovery landed on a reel posted in a group, shown with a Join button and an anonymous participant.

No Like was left behind by any run, and each run gave the phone its own keyboard back.

### Documents updated

- `docs/facebook-operations.md` and `docs/verified-browsing.md` state the content comparison rule.

### Found on the device, outside this milestone

- #49: the foreground app read followed task order and not focus on Android 13 and 16, so Facebook startup stopped after account verification.
  Fixed by #50.
- Not filed yet: Facebook search with the default Posts tab cannot start on an account whose results screen shows no Posts tab (run 05).
- Not filed yet: Facebook start cannot verify the account on a phone set to English (United Kingdom) (run 08).
- Not filed yet: on the Galaxy A06 the splash screen of a freshly started app can outlast the startup wait (run 07); run 09 started only through a retry after a start interrupted at the own profile, which the run script no longer makes, and run 10 started without one.
- Not filed yet: on the Galaxy A06 Home showed no post with a readable Like state within 8 posts (run 09).
- Not filed yet: Facebook Search entry with a Recent list and People you may know is not recognized (run 11).
- Not filed yet: a Reels reel posted in a group, with a Join button, is not recognized as dedicated Reels (run 12).

### Known limits accepted with this guard

Two posts with the same content key cannot be told apart, so a decision about one applies to the other.
An inspection that ends on another post still invalidates browsing, because that is a failed return and not a decision about another post.

## Milestone 1: Foundation

The pinned build is Reddit `2026.48.2` (`2648040`), read on 2026-12-07 from the Galaxy A06 (SM-A065F), Android 16, 720 x 1600, three-button navigation, English (United States).
The phone reports the launcher entry `launcher.default`, an alias of `com.reddit.launch.main.MainActivity`, both when it resolves the launcher and as the focused activity while Reddit runs.
No item of this milestone depends on rare content, so none needs a search budget.

Tests:

- `tests/unit/social_media/reddit/test_fixtures.py`
- `tests/unit/social_media/reddit/test_replay.py`
- `tests/unit/social_media/reddit/test_rescaling.py`
- `tests/unit/social_media/reddit/ui/test_constants.py`
- `tests/unit/social_media/reddit/services/browsing/test_version.py`
- `tests/unit/social_media/reddit/test_app_catalog.py`
- `tests/unit/shared/device/test_app_primitives.py`
- `tests/unit/scripts/lab/test_reddit_capture.py`
- `tests/unit/social_media/reddit/test_device_independence.py`
- `tests/unit/scripts/build/test_verify_browsing_distribution.py`
- `tests/unit/social_media/reddit/test_ci_wiring.py`
- `tests/unit/scripts/eval/test_reddit_validation.py`
- `tests/unit/shared/test_phone_interaction_session.py`

Only the device run below needs the phone; every other item has no device behavior of its own, so `passing` is its final status.

### Fixtures and their manifest

- [x] `passing` The manifest pins the package, the launcher activity, the build and the screen size read from the capture phone.
- [x] `passing` The manifest lists exactly the fixture files, and each file matches its SHA-256.
- [x] `passing` Each fixture records the hash of its raw capture in local storage and is marked anonymized and not synthetic.
- [x] `passing` Each fixture shows only Reddit and the system bars, and spans the captured screen.
- [x] `passing` The account name and every community name are fixture values.
- [x] `passing` The status bar shows no notification and no real time.
- [x] `passing` The two Home captures show posts, and the loading capture of a freshly started app shows none.

### Replay harness

The harness is test code: `tests/unit/social_media/reddit/replay.py`.

- [x] `passing` At the captured size, a capture is read through the real `Phone` unchanged.
- [x] `passing` The foreground app is the captured package and launcher activity.
- [x] `passing` The installed build is the captured build, read without launching anything.
- [x] `passing` Another version name, another version code, or a missing app is answered as such.
- [x] `passing` A scroll over the feed plays the capture it leads to, at every replayed size.
- [x] `passing` Every read reports the replayed screen size: the hierarchy, the size and the screenshot.
- [x] `passing` Closing the session sends only the Home key.
- [x] `passing` A stop puts the launcher in front, and a launch brings Reddit back.
- [x] `passing` After a launch, the loading capture shows for the replayed loading time, then Home.

### Rescaling transform

The transform is test code: `tests/unit/shared/rescaled_screens.py`.
The replayed sizes are the captured 720 x 1600 (20:9), a smaller 540 x 1170 and a larger 1440 x 3120 (both 19.5:9).

- [x] `passing` Rescaling to the captured size changes nothing.
- [x] `passing` Text, classes, resource IDs, flags and nesting stay as captured.
- [x] `passing` Every bound is scaled on its own axis, to the nearest pixel.
- [x] `passing` The full screen and the system bars stay on the screen edges.
- [x] `passing` Shared edges stay shared, and no two edges swap order.

### Pinned build and version guard

- [x] `passing` `ui/constants.py` pins the package, the launcher activity and the build of the fixtures.
- [x] `passing` `RedditError` is an `InteractionError`.
- [x] `passing` The pinned build is accepted, and the check sends no input.
- [x] `passing` Another version name, another version code, or a missing app is refused with an error that names the required build, and the check sends no input.
- [x] `passing` After a refusal, every later check of that guard is refused with "close the session", even when the pinned build is back.
- [x] `passing` An interrupted check also ends verification for that guard.
- [x] `passing` A new guard checks the build again.

### App catalog

- [x] `passing` The catalog entry `reddit` names the captured package and launcher activity, with the launch and stop waits of Facebook.
- [x] `passing` Reddit has one package and no variant, and the catalog lists it after Facebook.

### Capture script

`scripts/lab/reddit_capture.py`, on the capture session `scripts/lab/pinned_capture.py` that it shares with `scripts/lab/facebook_capture.py`.

- [x] `passing` A session checks the reservation, records its cleanup, and releases the account and device locks, also after an interruption.
- [x] `passing` A cleanup failure does not hide the interruption that ended the session.
- [x] `passing` A snapshot stores the hierarchy and the screenshot, and records the label, the size and the build.
- [x] `passing` The record names the Git revision and hashes the Reddit sources and the capture script.
- [x] `passing` A wrong build is refused before the session is handed over, and nothing is stored.
- [x] `passing` A build change mid-capture refuses the snapshot, stores nothing, and refuses every later snapshot.
- [x] `passing` A label that is not a plain file stem is refused.
- [x] `passing` A session without a finite deadline or an account lock is refused before it connects.

### Run driver

`scripts/eval/reddit_validation.py` is the one driver of every Reddit device run.
It plays one workflow on a capture session, logs every step with its outcome and a screenshot, and checks the cleanup, the phone's keyboard and the released locks after the session.
Milestone 2 adds its Home workflow to it.

- [x] `passing` The foundation run stops Reddit, launches the catalog entry, waits for Home and snapshots it, with every step logged and pictured.
- [x] `passing` `Phone.command("launch", (package, activity))` starts that activity; a launch with a package alone is unchanged.
- [x] `passing` A Home that never loads, or a Reddit that does not come to the front, fails the run at the wait, and no snapshot is taken.
- [x] `passing` Reddit still in front after the stop fails the run before the launch.
- [x] `passing` A wrong build, a phone reserved by a controller or a busy account lock refuses the session, and the log names why.
- [x] `passing` A session that ends mid-run still leaves its log.
- [x] `passing` A cleanup that did not succeed, a keyboard not given back or a lock still held fails the run, even when every step passed.
- [x] `passing` A workflow that enters text selects Taktik Keyboard as its first step.
- [x] `passing` The log names no account and holds no post text, and an earlier run folder is never overwritten.
- [x] `passing` The serial, the lock paths and the reservation databases come from an ignored local file that holds exactly those values.

### Device independence

- [x] `passing` The check finds a captured dimension written as a number or inside text.
- [x] `passing` The foundation modules exist, so the check never passes on missing code.
- [x] `passing` No production Reddit code holds the captured width or height.

### Distribution and CI

- [x] `passing` Both distributions carry the Reddit code, and a missing or stale Reddit file fails the distribution gate.
- [x] `passing` The browsing workflow runs the Reddit tests on Python 3.10 and 3.14.
- [x] `passing` Ruff checks and formats the Reddit code, the capture script, the Reddit tests and the rescaling transform.

### Device run

The run is `scripts/eval/reddit_validation.py`, workflow `foundation`, covered by `tests/unit/scripts/eval/test_reddit_validation.py`.
It is one capture session on the Galaxy A06: it stops Reddit, launches it through the catalog entry `launcher.default`, waits until Reddit's launcher activity is in front and the Home feed shows a post, and takes one snapshot.
It sends no tap and no gesture.
It enters no text, so it never selects Taktik Keyboard, and the cleanup still restores the phone's own keyboard (the `keyboard_restore` event in `result.json`).
Screenshots and run logs are local, under `tests/smoke/reddit-plan/1-foundation/run-05/`; runs 01 to 04 are kept next to it.

- [x] `validated on device` The session accepts the pinned build, records Home, closes clean and releases its locks.
  Run 05, on 2026-12-08, commit a040f777, through the committed driver: the build check passed, the stop put the launcher in front, Reddit opened through `launcher.default`, Home showed 2 posts on the second poll, the snapshot was taken, cleanup succeeded, its keyboard restore included, the phone kept its own keyboard, and both locks were free afterwards; 15.2 s.
  Run 04, on 2026-12-08, commit 87a42396, showed the same through a local script that is not in the repository.

Runs that did not pass, kept as failed:

- Runs 01 and 03: the phone had no internet, so Home never loaded within the wait.
  The local script of runs 01 to 04 still took the snapshot, which shows the loading screen; the committed driver ends such a run at the wait instead.
  Every other step passed.
- Run 02: the phone was being connected to Wi-Fi while the run waited, so Settings was in front and the snapshot shows the Wi-Fi password screen.
  The run sent no input there; its cleanup pressed Home.

### What the captures showed

- Reddit is Jetpack Compose, and the plain hierarchy exposes its test tags as resource IDs, such as `post_unit`, `post_header`, `post_join_button`, `post_overflow`, `feed_lazy_column` and `bottom_nav_button`.
- The visible title, body, score and comment count of a post are not separate text nodes; they are merged into one content description on the post.
- The screen-reader hierarchy of Home holds the same nodes and values as the plain one, in another window order.
- When the feed scrolls, the top bar and the bottom navigation scroll away, and the navigation bar covers the bottom of the feed.
- On 2026-12-08 the same build and account showed Home with For You and Following tabs and a Suggested communities carousel, which the 2026-12-07 captures did not have; milestone 2 captures need both layouts.
- The clipboard format of "Copy link" (full comments URL or short `/s/` link), a risk the plan gives to this milestone, is still open: no capture used Share, so it moves to milestone 4, where `copy_link` is captured and tested.

## Milestone 2: Home read-only

`RedditBrowser` verifies the account, opens the For You feed of Home, observes its posts, advances, skips what it does not recognize, and recovers.
It sends no engagement: `skip` and `watch` are its only actions.
The captures are from 2026-12-09, on the pinned build and the Galaxy A06 of milestone 1, in the Home layout with For You and Following tabs; the layout of 2026-12-07 without tabs is still read.

Tests:

- `tests/unit/social_media/reddit/test_registry.py`
- `tests/unit/social_media/reddit/services/browsing/test_home_start.py`
- `tests/unit/social_media/reddit/services/browsing/test_home_observation.py`
- `tests/unit/social_media/reddit/services/browsing/test_home_advance.py`
- `tests/unit/social_media/reddit/services/browsing/test_home_recover.py`
- `tests/unit/social_media/reddit/services/browsing/test_home_actions.py`
- `tests/unit/social_media/reddit/test_fixtures.py`
- `tests/unit/social_media/reddit/test_replay.py`
- `tests/unit/social_media/reddit/test_device_independence.py`
- `tests/unit/scripts/eval/test_reddit_validation.py`

The replay scenarios of these tests are described in `tests/unit/social_media/reddit/home.py`.
Every item about where a post is or which post is selected is tested at 720 x 1600, 540 x 1170 and 1440 x 3120.

### What the reader relies on

These rules come from the captures and decide what the tests expect.

- Home is the screen that holds `home_screen_surface`; its For You feed is `feed_lazy_column` with the For You tab selected when the tabs show.
- Each window of the hierarchy is a top-level node, so a second Reddit window, such as a dialog or a sheet, covers the screen below it, and browsing gives it one Back.
- A post is a `post_unit` with a description of the form `From <community>, Posted <age>, [Translations available, ]<title>[, <body>][, Video | , Image gallery], <score> upvotes, <comments> comments[, Reposted <n> times]`.
- The viewport is the feed without the top bar, the bottom navigation and the system navigation bar, whichever of them shows.
- A post starts on screen when its description and the first node after it both begin inside the viewport, the node below the description's own top.
- Start, observe and recover select the post selected before when it still starts on screen, and otherwise the first recognized post that does.
  When none does, start and recover scroll to the first one below the top of the screen, and observe fails.
- Advance selects the first recognized post below the one selected before, once the feed has moved.
- Before start, recover or advance selects a post whose body or media type the screen does not show yet, they scroll it up toward the top of the viewport, at most 8 times, until both show or the post starts at the top, so a post is never read cut at the bottom of the screen.
- A body exists only when the post has `post_preview_text`.
  The description holds at most the first 300 characters of the body, so:
  - a body of exactly 300 characters (UTF-16 units) was cut, and the title is the text before it;
  - otherwise the body is whole, and the title ends at the one `, ` followed by a capital letter, or at the only `, `;
  - otherwise the split is unclear: the title ends at the first `, `, and `post_context["title_split"]` is `ambiguous`.
- A post without `post_preview_text` has no body only when something is drawn below its header and title, that is more than two nodes follow its description.
  Otherwise the post is cut before its content, so the whole text is the title and `caption_type` is `unknown`.
- The media type comes from the description (`, Video`, `, Image gallery`), then from a drawn `post_image_gallery` or `post_self_image`; a post with none of them is `text` when its `post_footer` shows, and `unknown` otherwise, since its media may still be below the screen.
- The score and the comment count come from the description in full (`24526 upvotes`), so no abbreviated label (`24.5k`) needs expanding on Home.
- Promoted posts (`promoted_post_unit`), interactive app posts (`post_dev_platform_custom_post`), the Suggested communities module (`communities_grid`) and any other item with content are not recognized posts.
- The own profile names the account as `u/<name>` in `profile_username_text`, and its bottom navigation has You selected; a profile without You selected is another user's and gets one Back.

### Registry and types

- [x] `passing` Reddit offers the `home` workflow only.
- [x] `passing` Reddit offers the actions `skip` and `watch` only; later milestones add theirs.
- [x] `passing` `PostObservation` carries `title` and `community` at its end, both `None` by default.
- [x] `passing` `RedditBrowser` is a `PlatformBrowser` named `reddit`, whose errors are `RedditError`, exported with the navigator `Reddit`.

### Account verification and Home startup

- [x] `passing` Start taps You, reads the account on the own profile, taps Home and selects a post, with no other input.
- [x] `passing` The account is a username, accepted with or without `u/` and in any case.
- [x] `passing` Another account stops start on the profile with no further input, and browsing stays invalid.
- [x] `passing` A missing account or a Home target is refused before any input.
- [x] `passing` Only the `home` workflow can be enabled.
- [x] `passing` Another build is refused before any input.
- [x] `passing` A Reddit that is not running is launched through its catalog entry and waited for.
- [x] `passing` The Following tab is left for the For You feed.
- [x] `passing` Another tab is left through the bottom navigation.
- [x] `passing` An open community menu gets one Back before the account is read.
- [x] `passing` A full-screen post is left with Back, and hidden bars are brought back with a downward flick.
- [x] `passing` Bars that one flick leaves hidden get another flick, and bars still hidden after three flicks stop start.
- [x] `passing` Hidden bars over a tall interactive app post get a flick that fits in the strip of feed beside it.
- [x] `passing` Another user's profile gets one Back, and the account is read on the own profile.
- [x] `passing` Start brings a selected post cut at the bottom of the screen up into view before it is read.
- [x] `passing` A screen that one Back does not leave stops start.

### Observation

- [x] `passing` The observation maps the selected post: community, an empty username, title, body as caption, `caption_type` (`full` or `truncated`), media type (`text`, `image`, `album`, `video`), score as `like_count`, age as `date_label`, comment and repost counts, the translation mark and the available actions.
- [x] `passing` Title and body are not repeated in `post_context`.
- [x] `passing` A body whose split from the title is unclear is reported as such, and a clear split is not.
- [x] `passing` A post cut before its body reports its body and its media type as unknown.
- [x] `passing` `post_time` is derived from the age label at the time of the observation.
- [x] `passing` The identity names the session, the occurrence and the content key.
- [x] `passing` The same post keeps its content key in another capture, and two posts of one community have different keys.
- [x] `passing` Every screen size selects and maps the same post.
- [x] `passing` The Home layout of 2026-12-07, without tabs, is still read.
- [x] `passing` Reddit not in front stops the observation without reading the feed.
- [x] `passing` A screen without a selectable post stops the observation.
- [x] `passing` A frame of another post ends gathering, and browsing stays valid.

### Advance and skip by default

- [x] `passing` Advance passes an interactive app post without touching it.
- [x] `passing` Advance passes a promoted post.
- [x] `passing` Advance brings a post cut at the bottom of the screen up into view before it is read, with another scroll when one leaves it cut, and stops within 8 scrolls when the post does not come up.
- [x] `passing` Advance passes the Suggested communities module.
- [x] `passing` Advance passes an item no reader recognizes.
- [x] `passing` Each kind of item passed is recorded once in the `navigation_gaps` of the next observation, and an advance that passed nothing records no gap.
- [x] `passing` A feed that does not move stops advance within 8 scrolls.
- [x] `passing` An overlay after a scroll, the scroll that brings a post into view included, gets one Back, and browsing continues.
- [x] `passing` A dialog window over Home after a scroll gets one Back, and browsing continues.
- [x] `passing` A screen that one Back does not bring back to the feed stops advance.
- [x] `passing` Reddit not in front stops advance before any gesture.
- [x] `passing` After a failure, advance and observe are refused until recovery.

### Recovery

- [x] `passing` Recover returns to a selected For You post from the community menu, a full-screen post, the inbox, the profile, the Following tab and Home itself.
- [x] `passing` Recover launches a Reddit that is not in front.
- [x] `passing` Recover reads the account again on the own profile, and another account stops it there.
- [x] `passing` Recover onto a feed with no selectable post scrolls to the first post below the top of the screen and records each item it passes.
- [x] `passing` A decision made before recovery applies to the same post after it.
- [x] `passing` A screen that recovery cannot leave stops it, and browsing stays invalid.
- [x] `passing` Recover before a start is refused without input.
- [x] `passing` Another build is refused on recovery before any input.

### Actions

- [x] `passing` `skip` and `watch` on the selected post send no input.
- [x] `passing` An action Reddit does not offer is unsupported before the screen is read, and browsing stays valid.
- [x] `passing` A decision about another post is discarded, and browsing stays valid.
- [x] `passing` A decision applies to the same post seen again after an advance, and an earlier decision is discarded after one.

### Run driver

`scripts/eval/reddit_validation.py` gains the workflow `home`.

- [x] `passing` The home run starts, observes, advances, leaves Reddit with the Home key and recovers, with every step logged and pictured.
- [x] `passing` Each observed post is logged by a hash of its content key, with the kinds of items passed before it.
- [x] `passing` The home log names no account and no post text.
- [x] `passing` The local configuration may also hold the account, and a home run without one is refused before connecting.
- [x] `passing` A start on another account fails the run, and nothing more runs.

### Fixtures and replay

- [x] `passing` Each new capture is listed in the manifest, matches its hash, names only fixture accounts, communities and advertisers, and shows no notification and no real time.
- [x] `passing` A tap plays the capture its control leads to at every size, and a tap or a Back the test did not list fails it, as does a gesture that touches an interactive app post.
- [x] `passing` A downward drag or flick plays the capture that brings the bars back, the Home key puts the launcher in front, and a synthetic variant plays in place of its capture.
- [x] `passing` The Home modules exist, so the check for captured screen dimensions covers them.

### Device run

The run is `scripts/eval/reddit_validation.py --workflow home`, with 12 advances.
It is one capture session on the Galaxy A06 of milestone 1, on the pinned build: start, one observation, 12 advances each followed by an observation, the Home key, and recover.
Screenshots, hierarchies and run logs are local, under `tests/smoke/reddit-plan/2-home/run-06/`; runs 01 to 05 are kept next to it.
The log names each post by the first 12 hex digits of a hash of its content key.

- [x] `validated on device` Start verifies the account on the own profile and selects a For You post.
  Run 06, on 2026-12-09, commit 6ddde9c0, step `start` (`step-01-start.png`).
- [x] `validated on device` Every observation names a community, a title, a score, an age and a media type.
  Run 06 logged a media type for all 14 observations (text, image, video and album, none unknown).
  The reader read every hierarchy saved by runs 01, 03, 05 and 06 again: 487 posts, each with a community, a title, an age and a score.
- [x] `validated on device` Each of the 12 advances selects another post.
  Run 06 logged 13 distinct post hashes for the observation and the 12 advances, each post at the top of the feed in its screenshot.
- [x] `validated on device` At least one promoted post, interactive app post or Suggested communities module is passed, recorded in `navigation_gaps`, and never tapped.
  Search budget: the 12 advances of the run.
  The captures of 2026-12-09 met a promoted post about every 5 posts.
  Run 06 passed a promoted post at `advance-3` and at `advance-9`; advance never taps, it only scrolls and, on an overlay, presses Back.
  Run 01, commit 5ea779c4, also passed the Suggested communities module at `advance-6`.
- [x] `validated on device` After the Home key put Reddit in the background, recover brings it back and selects a post.
  Run 06: `leave` put the launcher in front, and `recover` selected the post of `advance-12` again (`step-16-recover.png`).
- [x] `validated on device` The session closes clean, the phone keeps its own keyboard, and the locks are released.
  Run 06: cleanup succeeded, the keyboard was restored, both locks were free afterwards; 92.0 s.

Run 06 predates the fixes of the review of this milestone: recover now reads the account again on the own profile, start and recover frame a cut post as advance does, framing scrolls until the post shows, and the reveal flick fits its region.
The next physical run validates them on the phone.

Runs that did not pass, or ran an earlier commit:

- Run 01, commit 5ea779c4, passed, but `advance-1` read a text post cut at the bottom of the screen and took its body for part of the title.
  Advance now brings such a post up into view, and a post cut before its body reports its body as unknown.
- Runs 02 (commit 615db3aa) and 04 (commit 179ec6ca) failed at start: after Reddit came back to the front, a short downward drag left the hidden bars hidden, so start found no way to the profile.
  Run 03, commit 615db3aa, passed.
- Run 05, commit 2b85bf24, passed, but needed all three downward drags to bring the bars back.
  Probes on the phone showed a controlled drag right after a resume brought the bars back in 1 of 3 tries and a flick in 3 of 3, so start now flicks.

### What the device runs showed

- Crossposts show as `crosspost_unit`, whose outer description has no title; advance passes them as unknown items.
- Run 06 passed no Suggested communities module and no interactive app post in its 13 posts; the module only showed below the last post, after `advance-12`, and run 01 passed it once.

### Not covered by this milestone

- Link posts, a hidden score, NSFW, spoiler and flair labels were not met in the 48 posts captured on 2026-12-09, so the reader has no capture of them.
  An unknown label inside the description stays in the title or the body.
- Crossposts are passed, not read; reading them needs a capture of `crosspost_unit`.
- Frames of the post media come with milestone 4, which inspects media.
- `post_context` holds no vote or join state yet; milestone 5 reads them.

## Milestone 3: Subreddit and search

`RedditBrowser` opens the Posts results of a search and the own feed of a community through the search field of Home, observes and advances in them, finds a search empty, transitions between Home, a search and a community, and recovers into the same feed.
It still sends no engagement: `skip` and `watch` are its only actions.
The captures are from 2026-12-10, on the pinned build and the Galaxy A06 of milestone 1.

Tests:

- `tests/unit/social_media/reddit/test_registry.py`
- `tests/unit/social_media/reddit/services/browsing/test_home_start.py`
- `tests/unit/social_media/reddit/services/browsing/test_search_start.py`
- `tests/unit/social_media/reddit/services/browsing/test_search_browse.py`
- `tests/unit/social_media/reddit/ui/test_posts.py`
- `tests/unit/social_media/reddit/test_fixtures.py`
- `tests/unit/scripts/eval/test_reddit_validation.py`

The replay scenarios of these tests are described in `tests/unit/social_media/reddit/search.py`.
Every item about starting, the feed order, the empty search, transition and recovery is tested at 720 x 1600, 540 x 1170 and 1440 x 3120.

Red check: on 2026-12-10, the new and changed tests ran against the production code of `origin/integration/reddit` (commit cc5f404b): 70 Reddit tests failed on the missing behavior and the driver tests failed to import the missing `Targets`, while the 800 tests of the earlier milestones passed.

### What the reader relies on

- Search Reddit on Home (`main_top_app_bar_search`) opens the search screen, whose field is the one `EditText` inside `middle_content`, focused and empty, with Back and Send beside it.
- The Enter key types a line break into that field, so a query is sent with Send.
- Typed text shows community suggestions as `typeahead_suggestion_item`, labelled `r/<name>`.
- Send opens the results on the All tab (`search_screen_surface`); `search_bar_field` holds the query, and `search_tabs` offers Ask, All, Posts, Communities and Media, the selected tab not clickable.
- A search result is a `search_post_section` with one description, `<title>, Posted in r/<community> <age>, <score> upvotes • <comments> comments`; the card shows no author, body or media type, and a card cut at the bottom of the screen may lose its counts.
- A result has no header node, so one cut by the top edge and one that starts exactly there have the same bounds: only a result that starts below the top edge is on screen.
- A search that finds nothing shows `adjust_empty_results` instead of results; a bare made-up word is corrected into results, a quoted one is not.
- A community's own feed is `subreddit_screen_surface` with `feed_lazy_column`; its title is `subreddit_header_title`, or `subreddit_toolbar_title` once the header collapses, and reads `r/`, an invisible U+FEFF and the name.
- A community post is a `post_unit` whose description names its author where Home names the community: `From <author>[, a mod], Posted <age>, <title>, Flair: <flair>, <body>, ...`.
- The community highlights module (`community_highlight_section`) comes before the first post.
- The Back control of the results returns to Home, the Back control of a community to the search field it was opened from, and the Back control of the search field to Home.
- The Home tab keeps a community opened from it, so You and then Home return to the community, not to For You: start leaves a search or a community through their Back controls before it goes to the profile.
- Back on Home leaves For You for the previous tab or closes Reddit, so browsing never presses the Back key on Home.

### Registry and types

- [x] `passing` Reddit offers the workflows `home`, `search` and `subreddit`.
- [x] `passing` Only these three workflows can be enabled.

### Name validation and startup

- [x] `passing` A query that is empty, has spaces around it or holds a line break or a tab is refused before any input.
- [x] `passing` A community name with `r/`, a leading underscore, a space, a dash, fewer than 2 or more than 21 characters, or a line break is refused before any input.
- [x] `passing` A target that is not text is refused before any input.
- [x] `passing` A search tab other than `posts` is refused before any input, on start and on transition.
- [x] `passing` A workflow that was not enabled is refused before any input.
- [x] `passing` Another account stops start on the profile, before the search field is opened and before the keyboard is selected.
- [x] `passing` Taktik Keyboard is selected once, before Search Reddit is tapped.
- [x] `passing` A search taps You, Home, Search Reddit, Send and Posts, types exactly the query, and selects a result, with no other input.
- [x] `passing` A search is sent only when its field holds exactly the query.
- [x] `passing` A community taps You, Home, Search Reddit and its suggestion, types exactly the name, and selects a post, with no other input.
- [x] `passing` A community name in another case opens the suggestion Reddit shows.
- [x] `passing` A community that Reddit does not suggest stops start, and browsing stays invalid.

### Posts results

- [x] `passing` A search result maps its title, community, age, score and comment count; `username` and `caption` are empty, `caption_type` and `media_type` are `unknown`, and `post_context` names `search_query` and `search_tab`.
- [x] `passing` Advance moves through the results in feed order, and a result that starts exactly at the top edge is not on screen.
- [x] `passing` Advance scrolls the next result to just below the top edge.
- [x] `passing` A result cut before its counts is framed just below the top edge, where it stays on screen.
- [x] `passing` The related searches between two results are passed as unknown items.
- [x] `passing` Results of another query are not the feed of the search.

### Community feed

- [x] `passing` A community post maps its author as `username`, its community, title, body, flair, score and counts.
- [x] `passing` A flair that may hold ", " is split from the body for certain only by a body cut at the preview length or a single separator; otherwise the split is marked ambiguous.
- [x] `passing` The community highlights module is not selected.
- [x] `passing` The header of the Suggested communities module, an item of its own in a community feed, is passed as part of the module.
- [x] `passing` Advance moves through the posts of the community in feed order.

### Empty results

- [x] `passing` A search that finds nothing starts on its empty Posts tab, and browsing stays valid.
- [x] `passing` Observe and advance on it raise `FeedEmpty` and send no input.
- [x] `passing` Recover of an empty search finds it empty again.
- [x] `passing` An empty search transitions to a search with results.

### Transition and recovery

- [x] `passing` A transition between any two of Home, a search and a community opens the other feed and verifies the account again; a transition to the feed already open sends no input.
- [x] `passing` A transition leaves a search or a community through their Back controls and never presses the Back key.
- [x] `passing` A transition to another query types it into an empty field.
- [x] `passing` Recover after Reddit left the front reopens the same search or community.
- [x] `passing` Recover after a failed transition reopens the feed that transition chose, and observations name that feed.
- [x] `passing` Recover closes an overlay over a search or a community with one Back before leaving it.

### Run driver

`scripts/eval/reddit_validation.py` gains the workflow `subreddit-search`.

- [x] `passing` The run selects the keyboard, starts on a community, advances, transitions to a search, advances, leaves with the Home key, recovers, finds the empty search empty and transitions to Home, with every step logged and pictured.
- [x] `passing` Each observed post is logged by a hash of its content key, and the empty search by its outcome.
- [x] `passing` The log names no account, no community, no query and no post text.
- [x] `passing` A search that shows posts where none were expected fails the run, and nothing more runs.

### Fixtures and replay

- [x] `passing` Each new capture is listed in the manifest, matches its hash, names only fixture accounts, authors and communities, shows no notification and no real time, and only the two captures with a focused field show the keyboard window.
- [x] `passing` The replay types through Taktik Keyboard into the one search field, shows the typed text in it, and plays the capture that Send leads to for the typed query.
- [x] `passing` A tap hits the clickable node drawn on top, as the collapsed community toolbar over the header beneath it.

### Device run

The run is `scripts/eval/reddit_validation.py --workflow subreddit-search --community cats --query cats --advances 12`, with the default empty query.
It is one capture session on the Galaxy A06 of milestone 1 (SM-A065F, Android 16), on the pinned build: the keyboard step, start on the community, 12 advances, a transition to the search, 12 advances, the Home key, recover, a transition to the empty search, and a transition to Home, each followed by an observation.
Screenshots, hierarchies and run logs are local, under `tests/smoke/reddit-plan/3-subreddit-search/run-07/`; runs 01 to 06 are kept next to it.
The log names each post by the first 12 hex digits of a hash of its content key, and names neither the community nor the queries.

- [x] `validated on device` Taktik Keyboard is selected first, and the phone has its own keyboard back after the session.
  Run 07, on 2026-12-10, commit b65c59ba, steps `keyboard` (`step-01-keyboard.png`) and the session checks.
- [x] `validated on device` Start verifies the account, types the community name and opens the community from its suggestion, and selects a post.
  Run 07, step `start` (`step-02-start.png`): a text post with its flair, below the community highlights.
- [x] `validated on device` Each of the 12 advances in the community selects another post, passing what it does not recognize.
  Run 07 logged 13 distinct post hashes for `start` to `advance-12`, with media types text, image, album and video.
  Search budget: the 12 advances; `advance-4` passed a promoted post and the Suggested communities module (`step-06-advance-4.png`), and `advance-8` passed a promoted post.
- [x] `validated on device` A transition to the search verifies the account again, types the query, sends it, opens the Posts tab and selects a result.
  Run 07, step `search` (`step-15-search.png`).
- [x] `validated on device` Each of the 12 advances in the search selects another result.
  Run 07 logged 13 distinct result hashes for `search` to `search-advance-12`; `search-advance-7` passed the related searches (`step-22-search-advance-7.png`).
- [x] `validated on device` After the Home key put Reddit in the background, recover reopens the same search and selects a result.
  Run 07: `leave` put the launcher in front, and `recover` selected a result of the same search (`step-29-recover.png`).
- [x] `validated on device` A search that finds nothing starts, and observe and advance both raise `FeedEmpty`.
  Run 07, step `empty-search` (`step-30-empty-search.png`): both logged `empty`.
- [x] `validated on device` A transition from the empty search to Home selects a For You post.
  Run 07, step `home` (`step-31-home.png`).
- [x] `validated on device` The session closes clean and the locks are released.
  Run 07: cleanup succeeded, the keyboard was restored, both locks were free afterwards; 294.7 s.

Runs that did not pass, or ran an earlier commit:

- Run 01 was refused before connecting, by a local configuration without the account.
- Run 02 failed before its first step, on a workflow registry that did not offer `search` and `subreddit` yet.
- Run 03 failed at `search`: the results screen showed for a moment without its feed column, and the reader failed on it; a feed screen without its column now reads as loading.
- Runs 04 (3 advances) and 05 (6 advances) passed on uncommitted code of this branch.
- Run 06, commit 1d6a6784, passed, but logged the header of the Suggested communities module as an unknown gap beside the module; the header now counts as part of the module.

### What the device runs showed

- Reddit may show a search again at the scroll offset it had, with the sort row scrolled away and the first result exactly at the top edge.
  That result reads as cut, so start or recover then select the second result; runs 06 and 07 both did so on `recover`.
- The order of the results of one query changes between runs, so run 07 started on the result that runs 04 to 06 met second.
- A community feed shows promoted posts and the Suggested communities module as Home does, and the module's header as an item of its own.

### Not covered by this milestone

- Search tabs other than Posts, sort and time filters, and a community's own post filters (`feed_options` and its flair chips) are not used.
- A search result shows no author, body or media type, so its observation has none; reading them needs the post itself, which milestone 4 opens.
- A community that Reddit does not suggest for its name cannot be opened, since browsing opens a community only from its suggestion.
- The related searches between results are passed as unknown items, not under a name of their own.

## Milestone 4: Inspection

`RedditBrowser` opens the selected post to read it and comes back: the full body through `read_more`, the comments through `inspect_thread`, the author's profile through `visit_profile` and the action `inspect_profile`, frames of the media through `inspect`, and the post's link through `copy_link`.
Each visit reports where Back landed, and what it read stays attached to later observations of the same post.
No visit changes the account: none votes, saves, joins, replies or expands anything.
The captures are from 2026-12-11 and 2026-12-12, on the pinned build and the Galaxy A06 of milestone 1.

Tests:

- `tests/unit/social_media/reddit/ui/test_visit_screens.py`
- `tests/unit/social_media/reddit/services/browsing/test_read_more.py`
- `tests/unit/social_media/reddit/services/browsing/test_thread.py`
- `tests/unit/social_media/reddit/services/browsing/test_profile_and_link.py`
- `tests/unit/social_media/reddit/services/browsing/test_media_and_returns.py`
- `tests/unit/social_media/reddit/services/browsing/test_inspection_proof.py`
- `tests/unit/shared/test_post_urls.py`
- `tests/unit/social_media/reddit/test_registry.py`
- `tests/unit/social_media/reddit/test_fixtures.py`
- `tests/unit/scripts/eval/test_reddit_validation.py`

The replay scenarios of these tests are described in `tests/unit/social_media/reddit/inspection.py`.
The items about reading the body, the comments, the profile and the media, and about copying the link, are tested at 720 x 1600, 540 x 1170 and 1440 x 3120.

Red check: on 2026-12-12, the new and changed tests ran against the production code of `origin/integration/reddit` (commit 42b1cf2f): 66 tests failed on the missing behavior, `test_visit_screens.py` and `test_inspection_proof.py` failed to import the missing readers and visit modules, and the 1566 tests of the earlier milestones passed.

### What the reader relies on

- The title of a feed post opens the post detail, a video post's title too, and its media opens the media viewer.
- A search card is one node, and the middle of its title band opens the post detail, or the media viewer for a video post.
- A post detail is `post_detail_scaffold` with its own `feed_lazy_column`, a Back control and Post menu; its header description reads `Posted by u/<author>, Posted in r/<community>, <age>, ...`.
- The first child of `post_metadata` is the author line; it opens the author's profile although no node over it is marked clickable.
- The body is `formatted_fbp_body` text, one node per paragraph, and ends at the counts row, whose description reads `<n> votes, <n> comments, ...`.
- A list bullet is a node of its own that may scroll off while its item still shows, so bullets are not part of the body.
- The comment field `Join the conversation` covers the bottom of a detail, and the `Next comment` button floats over it.
- A comment is `comment_layout`; its `comment_header` description reads `Level <n> comment by <author>, ..., <age>, <score> votes`; a collapsed comment shows no score, body or footer.
- A row of more replies is `more_comment_row`, labelled `<n> more replies`, and indented like the comments of the depth it continues, 32 pixels per level at 720 pixels wide.
- Post menu opens a bottom sheet of `action_item` rows; Copy link puts a new share link `https://www.reddit.com/r/<community>/s/<token>` on the clipboard each time and shows a toast.
- Another user's profile shows `profile_username_text` with its Back control and its highlights: karma, contributions, account age and communities active in.
- The media viewer is `fbp_screen`; `content_video_view` describes its content as `Image` or `Video`, and its overlays hide after a moment.
- The content of the viewer spans the screen down to the comment field, under the status bar and the overlays; no node gives the bounds of the image itself.
- The viewer slides in from the right, and a read may catch it on its way, its content cut short and its action rail beyond the screen.
- Back from a viewer may return to the same post scrolled to the top of the screen.

### Registry and actions

- [x] `passing` Reddit's actions include `inspect`, `read_more`, `inspect_thread` and `inspect_profile` next to `skip` and `watch`; the engagements and `downvote` came with [milestone 5](#milestone-5-engagement).
- [x] `passing` An action on an observation of another post is refused before any visit.
- [x] `passing` A budget that is no whole number of at least one comment, or of zero or more scrolls, and a frame count outside 1 to 10, are refused before any input.
- [x] `passing` A post whose title or media the bottom bar covers is scrolled up into view before the visit opens it.

### Full body (`read_more`)

- [x] `passing` The title of the selected feed post opens its detail, which must name the same community and title, and the same author where the feed names one.
- [x] `passing` The body is read in whole paragraphs, scroll by scroll, down to the counts row, and the report says it is complete.
- [x] `passing` A body still running when the scroll budget is spent is reported incomplete.
- [x] `passing` A search result opens its detail from its title band.
- [x] `passing` A search result that opens the media viewer instead is unsupported, after the visit came back.
- [x] `passing` `act("read_more")` reports that browsing stayed on the post, and later observations of it carry the report as `post_context["text_inspection"]`.

### Comments (`inspect_thread`)

- [x] `passing` Comments are read in thread order, each with its depth, author, age, score and body.
- [x] `passing` A comment longer than half a screen is read whole, scrolled to the top before it is read.
- [x] `passing` Collapsed comments and rows of more replies are reported as such, with their depth, and are never tapped.
- [x] `passing` A row of more replies is placed at its depth from all the comments read, so a later screen that shows comments of one depth only does not lose it.
- [x] `passing` The reading stops at the comment budget, the scroll budget or the end of what the detail loaded, and says which; the report never claims the whole thread.
- [x] `passing` Later observations carry the report as `post_context["thread_inspection"]`.

### Author profile (`visit_profile`, `inspect_profile`)

- [x] `passing` The author line of the detail opens the author's profile, which must name the post's author; the report holds the username, display name and highlights.
- [x] `passing` A detail that shows no author line is unsupported, after the visit came back.
- [x] `passing` Later observations carry the report as `post_context["profile_inspection"]`.

### Media frames (`inspect`)

- [x] `passing` The media of the selected post opens the viewer, which must name the post's title while its overlays show.
- [x] `passing` The media is tapped in its top quarter, above the replay control that a video which played to its end shows over its middle, so the same video opens again after a visit.
- [x] `passing` A video gives `frame_count` frames `interval` seconds apart, an image or an album one frame, each a JPEG of the viewer's content.
- [x] `passing` A frame shows the largest part of the content that no control, label or system bar covers, and the report says when overlays left part of the content out; once the overlays hid, a frame shows the whole content.
- [x] `passing` Frames wait until two reads in a row show the viewer the same, so a viewer still sliding in is not cropped.
- [x] `passing` A post without media, and a search result, whose card shows no media, are unsupported before any input.
- [x] `passing` Later observations carry the frames and the report, the frames replaced by their count, as `post_context["media_inspection"]`.

### Copied link (`copy_link`) and URL canonicalization

- [x] `passing` Copy link in the detail's Post menu gives a share link, accepted only when the clipboard holds a value other than the one before the tap.
- [x] `passing` A share link stays `https://www.reddit.com/r/<community>/s/<token>` with no native ID; a comments link becomes `https://www.reddit.com/r/<community>/comments/<id>/` with `<id>` as the native ID.
- [x] `passing` A link of another community, another host or no post is refused.
- [x] `passing` Later observations of the same post carry `post_url` and `native_post_id`.

### Back outcomes

- [x] `passing` Each visit leaves with the Back control of the visited screen, or the Back key where it shows none or where the control left nothing, within five moves, the back-out that start and recover use too.
- [x] `passing` A visit that cannot leave still returns its report, and browsing then needs `recover()`.
- [x] `passing` A visit refused once it opened tells where it landed, and one that came back to another post starts a new occurrence.
- [x] `passing` Back to the same post keeps the occurrence, and `act` reports no advance.
- [x] `passing` Back to another post selects it as a new occurrence, drops what was retained, and `act` reports an advance.
- [x] `passing` Back to no recognized feed still returns the report, and browsing then needs `recover()`.
- [x] `passing` Recover leaves a detail, a post menu or a profile that a failed visit left open.
- [x] `passing` An advance drops what the visits retained.

### Run driver

`scripts/eval/reddit_validation.py` gains the workflow `inspection`.

- [x] `passing` The run selects the keyboard, starts on a community, and reads the body, the comments, the author's profile and the link of its first post, the comments with budgets of 60 comments and 16 scrolls, which reach past the first screens of a long thread.
- [x] `passing` It then runs `read_more` on the first result of a search, which must come back to the result, read or refused, transitions to Home, and captures frames of the first post with media, then of the next video post within its advances, with every step logged and pictured.
- [x] `passing` A video not found within the run's advances is recorded as not encountered, and the run passes.
- [x] `passing` Each visited screen is snapshotted before the visit leaves it, and the frames are saved next to the log.
- [x] `passing` A visit that comes back to another post fails the run.
- [x] `passing` The log names no account, author or post text.

### Fixtures and replay

- [x] `passing` Each new capture is listed in the manifest, matches its hash, names only fixture accounts, authors, communities and advertisers, and shows no notification and no real time.
- [x] `passing` The replay answers a touch on the author line, which no clickable node marks, and holds a clipboard that Copy link fills.

### Device run

The run is `scripts/eval/reddit_validation.py --workflow inspection --community cats --query cats`.
It is one capture session on the Galaxy A06 of milestone 1 (SM-A065F, Android 16), on the pinned build: the keyboard step, start on the community, `read_more`, `inspect_thread` with budgets of 60 comments and 16 scrolls, `visit_profile` and `copy_link` on its first post, a transition to the search and `read_more` on its first result, a transition to Home, `inspect` on the first post with media, and `inspect` on the next video post within the advances.
Screenshots, hierarchies, the media frames and the run log are local, under `tests/smoke/reddit-plan/4-inspection/run-07/`; runs 01 to 06 and probes 24 and 25 are kept next to it.
The log names each post by the first 12 hex digits of a hash of its content key, and names neither the community nor any author.

- [x] `validated on device` Start on the community selects its pinned text post, whose body the feed cuts.
  Run 07, on 2026-12-13, commit 7f09b16d, step `start` (`step-02-start.png`).
- [x] `validated on device` `read_more` reads the whole body in the detail, over two scrolls, and comes back to the same post.
  Run 07, step `read-more` (`000-read-more-visit.png`, `step-03-read-more.png`): 17 paragraphs, complete, `retained: true`.
- [x] `validated on device` `inspect_thread` reads nested and collapsed comments and comes back to the same post.
  Run 07, step `thread` (`001-thread-visit.png`, `step-04-thread.png`): 45 comments at depths 1 to 10 and 5 collapsed comments, stopped by the 16 scrolls.
- [x] `validated on device` `visit_profile` opens the author's profile from the author line and comes back.
  Run 07, step `profile` (`002-profile-visit.png`, `step-05-profile.png`): the author matched, all five highlights read.
- [x] `validated on device` `copy_link` copies a fresh share link of the post's community and comes back.
  Run 07, step `copy-link` (`003-copy-link-visit.png`, `step-06-copy-link.png`): a share link, retained as `post_url`.
- [x] `validated on device` A search result that opens the media viewer instead of its detail is refused, after the visit came back to the result.
  Run 07, steps `search` and `search-read-more` (`step-07-search.png`, `004-search-read-more-visit.png`, `step-08-search-read-more.png`): the first result, a video, opened the viewer, and the results showed the same after Back.
- [x] `validated on device` `inspect` opens the viewer of a video post on Home, captures three frames a second apart without the viewer's overlays, and comes back.
  Run 07, steps `home` and `media` (`step-09-home.png`, `005-media-visit.png`, `media-frame-1.jpg` to `media-frame-3.jpg`, `step-10-media.png`): `video` content, 3 frames, `partial: true`.
- [x] `validated on device` `inspect` opens the next video post within the advances the same way.
  Run 07, step `video` (`006-video-visit.png`, `video-frame-1.jpg` to `video-frame-3.jpg`, `step-11-video.png`): two advances on, `video` content, 3 frames.
- [x] `validated on device` A feed video that played to its end opens the viewer again.
  Probe 25, on 2026-12-13, on the code of commit 72e499e2 before it was committed, so its record names 6ef98f17 and its source hashes match 72e499e2 for every file but the driver: one video inspected three times in a row, its replay control showing in the feed before the second time; probe 24, on commit 6ef98f17, showed the second `inspect` fail.
- [x] `validated on device` The session closes clean and the locks are released.
  Run 07: cleanup succeeded, the keyboard was restored, both locks were free afterwards; 230.9 s.

Not encountered on the device, with replay evidence only: a row of more replies, which the 16 scrolls of run 07 did not reach and the captures of 2026-12-12 show.
No capture shows a visit that comes back to another post or to no feed; the replay tests route the Back of a captured visit to a captured feed or to the Inbox.

Runs that ran an earlier commit:

- Run 01 passed on uncommitted code of this branch.
- Run 02, commit 74cdd593, passed, but its frame showed the whole screen: the status bar, the viewer's header, its action rail and its author line over the image; frames now leave the overlays out.
- Run 03, commit 0f60dcd2, passed, but read the viewer while it still slid in, so its frame showed the action rail; frames now wait until the viewer is at rest.
- Run 04, commit a86fefea, passed the 8 steps the run had then; its `media` step captured one frame of an image post on Home.
- Run 05, commit 6ef98f17, failed its `video` step, which inspected again the video the `media` step had just left: the feed showed that video's replay control, which took the tap; the media is now tapped near its top (72e499e2), and the step looks from the next post on (3bf0425d).
- Run 06, commit 3bf0425d, passed every step with the default thread budgets, 7 comments at depths 1 and 2; its `media` step opened a feed video that showed its replay control.

### What the device runs showed

- Within the default 4 scrolls the comments of the pinned post reached depth 2 (run 06); within 16 they reached depth 10 and 5 collapsed comments, and no row of more replies (run 07).
- Every visit came back to the post it started from: after `read_more`, `inspect_thread`, `visit_profile` and `copy_link`, the community feed was the same as at start below the status bar, except for its animated banner, and Copy link closed the post menu itself, leaving its toast over the detail (`003-copy-link-visit.png`).
- Back from the profile needed two moves, the profile's Back control and then the detail's, within the five moves of a back-out.
- The media viewer slides in from the right; run 03 read it once on its way, its content starting 138 pixels from the left edge.
- A feed video that played to its end, as each one did after its viewer was left, shows a replay control over the middle of its media; a tap there opened nothing, and a tap near the top opened the viewer (probe 24).

### Not covered by this milestone

- Rows of more replies and collapsed comments are reported, never expanded.
- Comments are read only from the post detail, and their replies only as far as the detail shows them.
- The profile is read from its header only; its posts and comments are not read.
- A video search result opens the media viewer, not the detail, so `read_more`, `inspect_thread`, `inspect_profile` and `copy_link` are unsupported on it, and `inspect` is unsupported on any search result, whose card shows no media.
- A share link names no native post ID; only a comments link does.
- Frames come only from `inspect`, as on X and Facebook; `observe(frame_count=...)` does not open the viewer.
- Votes, saves, joins and `downvote` come with milestone 5.

## Milestone 5: Engagement

`RedditBrowser` votes, saves, joins and leaves a community, and marks a Home post as not interesting, each with a native control of the pinned build.
`like` and `downvote` set the post's one tri-state vote, `follow` and `unfollow` join and leave the community that owns the post, and `undo_feedback` restores a post marked not interesting.
Each mutation is sent once and verified by bounded rereads; an already matching state is a verified no-op, and an outcome that the rereads cannot confirm is `uncertain` and never repeated.
The captures are from 2026-12-13, on the pinned build and the Galaxy A06 of milestone 1.

Tests:

- `tests/unit/social_media/reddit/ui/test_engagement_screens.py`
- `tests/unit/social_media/reddit/services/browsing/test_votes.py`
- `tests/unit/social_media/reddit/services/browsing/test_saves.py`
- `tests/unit/social_media/reddit/services/browsing/test_membership.py`
- `tests/unit/social_media/reddit/services/browsing/test_not_interested.py`
- `tests/unit/social_media/reddit/services/browsing/test_engagement_proof.py`
- `tests/unit/social_media/reddit/test_registry.py`
- `tests/unit/social_media/reddit/test_fixtures.py`
- `tests/unit/social_media/reddit/test_replay.py`
- `tests/unit/scripts/eval/test_reddit_validation.py`

The replay scenarios of these tests are described in `tests/unit/social_media/reddit/engagement.py`.
The items about votes, saves, joins and not interested are tested at 720 x 1600, 540 x 1170 and 1440 x 3120.

Red check: on 2026-12-13, the new and changed tests ran against the production code of `origin/integration/reddit` (commit 9ce7baa4): 84 tests failed on the missing behavior, `test_engagement_screens.py`, `test_engagement_proof.py` and `test_replay.py` failed to import the missing vote reader and engagement module, and the 1862 other tests passed.
No review of the acceptance list and the tests was recorded before the implementation: the milestone ran unattended.

### What the reader relies on

- No hierarchy, plain or for the screen reader, tells a post's vote, and the score in a post's description lags behind it.
- The vote control of a feed post is the first node of its `post_footer`, unlabelled and not marked clickable: the up arrow fills a square at its left end and the down arrow one at its right end, each as tall as the control.
- An upvote draws the up arrow and the score orange, a downvote the down arrow and the score violet; with no vote both arrows are plain outlines.
- A tap on the active arrow clears the vote, and a tap on the other arrow moves it there.
- A search result card shows no vote control.
- Right after a vote Reddit may show a rating toast in a window of its own for a few seconds.
- A long press on a feed post's title opens the post's menu, the same `action_item` sheet as the detail's Post menu: `Save` or `Unsave`, and on Home `Show fewer posts like this`.
- After `Show fewer posts like this`, the post's place in the feed shows `Post hidden` with an Undo control, labelled `Undo hide and all feed adjustments`, that brings the post back in place.
- A community's own feed shows its membership as a button described `Join r/<community>` or `Leave r/<community>`, in its header and, once the header scrolled under the toolbar, in the toolbar.
- Joining shows a welcome sheet; leaving asks `Leave r/<community>?` in a dialog whose `Leave` confirms.
- Opening a joined community may show a sheet that offers its alerts; Back dismisses it.
- A post menu opened again at once after Save may still offer Save while a `Post saved` toast shows; opened again seconds later it offers Unsave.
- In a post detail, the community's icon left of the author line opens the community's own feed.

### Registry and actions

- [x] `passing` Reddit's actions are those of every platform, `downvote`, `inspect_thread` and `inspect_profile`.
- [x] `passing` `like` sets the vote up and `downvote` sets it down; `save`, `follow`, `unfollow` and `not_interested` call their setters; `skip` and `watch` still send no input.
- [x] `passing` An action on an observation of another post is refused before any input.
- [x] `passing` `available_actions` leaves out what the post refuses for certain: votes, `inspect` and `not_interested` on a search result, `not_interested` in a community, and `follow` and `unfollow` on a post of a user profile.
- [x] `passing` A feed post's observation carries `vote` (`up`, `down`, `none` or `unknown`), and a community feed's carries `joined`.

### Votes (`set_vote`, `like`, `downvote`)

- [x] `passing` A vote control that the bottom bar covers, or that Reddit has not drawn yet because the post's footer is still below the screen, is scrolled into view first.
- [x] `validated on device` Each of the six transitions between `up`, `down` and `none` taps the one arrow it needs, once, and is verified on the next screenshots.
  Run 04, on 2026-12-13, commit c117144f, step `vote`, on the community's pinned post, which started with no vote at a score of 275 (`step-02-start.png`):
  `000-vote-1-up.png` shows the up arrow and the score orange at 276;
  `001-vote-2-down.png` the down arrow and the score violet at 274;
  `002-vote-3-none.png` both arrows as outlines at 275;
  `003-vote-4-down.png` the down arrow violet at 274;
  `004-vote-5-up.png` the up arrow orange at 276;
  `005-vote-6-none.png` and `step-03-vote.png` both arrows as outlines at 275.
- [x] `validated on device` A vote that already matches leaves the vote as it is.
  Run 04, step `vote`: the no-op on `none` ran before the six transitions, and the vote read after it was still `none` (`no_op` and `states` in `run.json`); no screenshot was taken of it.
- [x] `passing` A vote that already matches sends no input.
- [x] `passing` A screenshot that shows the vote late is reread within the bounded polls.
- [x] `passing` A vote that the rereads never show is `uncertain`, is not repeated, and browsing needs `recover()`.
- [x] `passing` A search result is unsupported before any input, and so is a post at the top of the screen that shows no vote control.
- [x] `passing` An unreadable vote is unsupported before any input, and a screenshot of another size, or one taken after the feed moved, reads as `unknown`.
- [x] `passing` Checking that an action is about the selected post reads the hierarchy only, never a screenshot.

### Saves (`set_saved`, `save`)

- [x] `validated on device` In a feed, save and unsave go through the menu a long press on the post's title opens, and the post stays selected.
  Run 04, step `save`: the states read from the post's menu were unsaved, saved, and unsaved again after the no-op and the restoration (`states` in `run.json`).
  `006-save-saved.png`, `007-save-saved.png`, `008-save-unsaved.png` and `step-04-save.png` each show the community feed with the pinned post selected, after the menu closed: the feed shows no save state, so these screenshots confirm only that the post stayed selected.
  Later runs snapshot each menu a save reads, as `<n>-<step>-menu-<state>`.
- [x] `validated on device` On a search result, they go through the Post menu of the result's detail, which must name the post, and browsing comes back to the result.
  Run 04, steps `search` and `search-save`: on the first text result of `cat advice` the states read were unsaved, saved, and unsaved again (`states` in `run.json`).
  `step-06-search.png`, `011-search-save-saved.png`, `012-search-save-saved.png`, `013-search-save-unsaved.png` and `step-07-search-save.png` each show the same Posts results, scrolled alike, after the visit came back: the results show no save state, so these screenshots confirm only the return to the result.
- [x] `validated on device` The menu is opened again to verify the new state; a reopened menu that still shows the old state is closed and opened again, up to three times.
  Run 04 verified each save in a reopened menu; run 02 showed the stale menu that made the reopening necessary.
- [x] `passing` A reopened menu that offers neither Save nor Unsave yet is closed and opened again too.
- [x] `passing` A matching state only opens and closes the menu, or only visits on a search result.
- [x] `passing` A menu that never shows the new state is `uncertain`, and a first menu with neither Save nor Unsave is unsupported and closed.

### Joining and leaving (`follow`, `unfollow`)

- [x] `validated on device` In a community's own feed, the header's Join control joins and its Leave control leaves after the dialog is confirmed; the post stays selected.
  Run 04, step `join`: not joined, joined, joined again as a no-op, left (`states` in `run.json`).
  `009-join-joined.png` shows the header's `Joined` control with the alerts bell next to it, and the pinned post still on screen;
  `010-join-left.png` shows the header's `Join` control again and a `Left r/<community>` toast over the feed;
  `step-05-join.png` shows the community not joined, as at the start.
- [x] `passing` Once the header scrolled under the toolbar, the toolbar's control joins and leaves.
  It did not show on the device: the pinned post kept the header on screen.
- [x] `validated on device` The welcome sheet after a join gets one Back.
  Run 04, step `join`: the step reached the joined feed of `009-join-joined.png` after the sheet; no screenshot shows the sheet itself.
- [x] `passing` On Home and on a search result, the community's icon in the post's detail opens its feed, which must name the post's community; browsing comes back through the detail.
- [x] `passing` A matching membership sends no input in a community's own feed, and only the visit elsewhere.
- [x] `passing` A membership the rereads never show is `uncertain`.
- [x] `passing` A post of a user profile is unsupported before any input.
- [x] `passing` Starting a community whose alerts sheet shows gives the sheet one Back.

### Not interested (`not_interested`, `undo_feedback`)

- [x] `validated on device` On Home, `Show fewer posts like this` in the menu a long press on the title opens hides the post; the hidden post's receipt replaces it, and the next post is selected as a new occurrence.
  Run 04, steps `home` and `not-interested`.
  `step-08-home.png` shows the first For You post, an image post of a community about cat health, at the top of the feed;
  `014-not-interested-hidden.png` shows in its place the receipt `Post hidden` with its `Undo` control, the checked row `We'll show fewer posts like this`, and the rows to snooze and to stop recommending the hidden post's community, then the next post, a video post of another community, below it.
- [x] `validated on device` `undo_feedback` taps the receipt's Undo and selects the restored post as a new occurrence.
  Run 04, step `not-interested`: `015-not-interested-restored.png` and `step-09-not-interested.png` show the hidden post back at the top of the feed, as in `step-08-home.png`, and `run.json` logs the restored post's hash as the hidden one's.
- [x] `passing` The post selected after a hide is the first one below the receipt, never one above it, and only when none starts on screen is the feed scrolled.
- [x] `passing` `undo_feedback` takes the receipt right above the post selected after the hide, so an earlier receipt of the same community in the feed is never undone instead.
- [x] `passing` Outside Home, and on a menu that offers no `Show fewer posts like this`, `not_interested` is unsupported; the menu gets one Back.
- [x] `passing` `undo_feedback` without a hidden post, or with its receipt off screen, is unsupported before any input.
- [x] `passing` A post that does not disappear is `uncertain`.

### Run driver

`scripts/eval/reddit_validation.py` gains the workflow `engagement`.

- [x] `passing` The run starts on a community and runs restoring round trips: upvote, downvote and clear, save and unsave, join and leave, each with a no-op check; then on a search result save and unsave; then on Home not interested and undo.
- [x] `passing` Each round trip logs the state before, after the change and after the restoration, and fails the run when the restored state differs from the first.
- [x] `passing` A save snapshots each menu it reads its state from, while the menu shows.
- [x] `passing` A refusal after a round trip may have changed the account fails the run, instead of passing on to the next post.
- [x] `passing` A vote, a save and a membership the account already had are changed and then restored too.
- [x] `validated on device` Each round trip starts from the state it found and ends in it, so the account keeps what it had.
  Run 04: every round trip ended on the state it found, no vote, not saved and not joined; no state the account already had was tried on the device.
- [x] `validated on device` The log names no account, community, author or post text.
  Run 04: `run.json` names posts by the first 12 hex digits of a hash of their content key.

### Fixtures and replay

- [x] `passing` Each new capture is listed in the manifest, matches its hash, names only fixture accounts, authors, communities and advertisers, and shows no notification and no real time.
- [x] `passing` The manifest lists three vote control crops of the capture phone, which the replay draws into its screenshots.
- [x] `passing` The replay answers long presses, taps on vote arrows and on the Join control, and plays a sequence of captures for a repeated tap.

### Device run

The run is `scripts/eval/reddit_validation.py --workflow engagement --community cats --query "cat advice"`.
It is one capture session on the Galaxy A06 of milestone 1 (SM-A065F, Android 16), on the pinned build: the keyboard step, start on the community, the vote, save and join round trips on its pinned post, a transition to the search and the save round trip on its first result, a transition to Home, and not interested with its undo on the first post.
Screenshots, hierarchies and the run log are local, under `tests/smoke/reddit-plan/5-engagement/run-04/`; runs 01 to 03 and probes 22 to 28 are kept next to it.
The log names each post by the first 12 hex digits of a hash of its content key, and names neither the community nor any author.

- [x] `validated on device` The session closes clean and the locks are released.
  Run 04: cleanup succeeded, the keyboard was restored, both locks were free afterwards; 341.1 s.

Runs that ran an earlier commit:

- Run 01, commit bf8e0e4c, passed the vote, save and join round trips; with the query `cats`, every result within the advances opened the media viewer, so the search save was refused.
- Run 02, commit bf8e0e4c, passed the same round trips; on the first `cat advice` result the Post menu reopened at once after Save still offered Save while a `Post saved` toast showed, so the save was `uncertain`; reopened again later the menu offered Unsave, and probe 26 unsaved the post.
- Run 03, commit 961fef73, verified that save in a menu reopened after the stale one; its no-op visit tapped the result's title band just below the community line, which opened the community instead of the detail, so the step failed with the post saved, and probe 28 unsaved it; the band is now the card's middle fifth (c117144f).

### What the device runs showed

- An upvote turned the up arrow and the score orange, a downvote the down arrow and the score violet, and the score beside the arrows moved by one each way.
- A tap on the active arrow cleared the vote, and the score went back to its first value.
- Joining showed the welcome sheet and the `Joined` control with a bell beside it; leaving showed the `Leave r/<community>?` dialog and then a `Left r/<community>` toast.
- After `Show fewer posts like this`, the receipt offered `Snooze` and `Don't recommend` too, which the run never taps.

### Not covered by this milestone

- Votes on comments, awards, and replies.
- The toolbar's membership control was not reached on the device: the community's pinned post keeps the header on screen; the replay tests use a capture with the toolbar's control.
- A rating toast after a vote did not show in the device runs; the replay tests cover a vote shown late.

## Milestone 6: Release gates

The release gates of the whole platform: one mixed soak of an hour across Home, Search and Subreddit completes with no unhandled stop, clean cleanup and no pending mutation, and its feature coverage is reported without gating it.
`scripts/eval/reddit_validation.py` gains the workflow `soak`, written in `scripts/eval/reddit_soak.py` with the engagement run's round trips moved to `scripts/eval/reddit_steps.py`, and `scripts/eval/reddit_coverage.py` evaluates its log.
No item of this milestone depends on rare content, so none needs a search budget; what the soak reaches is reported only.

Tests:

- `tests/unit/scripts/eval/test_reddit_coverage.py`
- `tests/unit/scripts/eval/test_reddit_soak.py`
- `tests/unit/scripts/eval/test_reddit_validation.py`
- `tests/unit/scripts/eval/test_device_run.py`
- `tests/unit/scripts/lab/test_reddit_capture.py`
- `tests/unit/scripts/build/test_verify_browsing_distribution.py`
- `tests/unit/social_media/reddit/test_ci_wiring.py`

Red check: on 2026-12-13, the new tests ran against `origin/integration/reddit` (commit d13370eb): `test_reddit_coverage.py` and `test_reddit_validation.py` failed to import the missing evaluator and soak, 4 distribution tests failed on an archive with a browsing source the checkout lacks, and 3 CI wiring tests failed on the missing lint paths and integration branch.
The tests of `DeviceRun.note` were written with their implementation, not before it.
No review of the acceptance list and the tests was recorded before the implementation: the milestone ran unattended.

### Coverage evaluator

- [x] `validated on device` A soak passes on its gates alone: its duration, no unhandled stop, a clean cleanup, the phone's keyboard back, the locks released and no pending mutation.
  Run 06: every gate held and the soak passed (`soak.gates` and `soak.passed` in `run.json`).
- [x] `validated on device` The duration is one hour by default, and a shorter one can be asked for.
  Run 06 asked for none and was held to 3600 seconds; probe 02 asked for 0 and passed after one rotation (`soak.minimum_seconds` in each `run.json`).
- [x] `validated on device` A round trip whose step did not end leaves a pending mutation; a refused one changed nothing.
  Run 01, step `r01-home-3`: the hide that raised failed the `no_pending_mutation` gate; run 06 refused one save and kept that gate.
- [x] `validated on device` The coverage counts the rotations, the posts of each feed, their media and caption types, the skipped items, the outcome of each operation, the recoveries after a failure and the planned ones, the visits that landed elsewhere and the ambiguous titles, and gates nothing.
  Run 06: `soak.coverage` in `run.json` holds each count, listed under Device run below.
- [x] `validated on device` `not_reached` names each feed, media type and operation that no post showed or verified.
  Run 06 met no link post, and `not_reached` names `media:link` only.
- [x] `passing` The evaluator reads a run log again from the command line and exits on its verdict.

### Mixed soak accounting

- [x] `validated on device` A rotation opens the community, the search and Home, browses a few posts in each with one operation per post, leaves Reddit with the Home key and recovers; rotations repeat until the soak lasted its duration.
  Run 06: 9 rotations of 6 post steps in each feed, each ending with `leave` and `recover` steps, until 3916.2 seconds (the `soak` step).
- [x] `validated on device` Each post takes the operation it offers that ran least so far, and each round trip runs at most 3 times.
  Run 06: each round trip ran 3 times and each visit 25 times, refusals included (`soak.coverage.operations`).
- [x] `validated on device` A refusal is logged and the soak goes on; a refused round trip changed nothing.
  Run 06 logged 28 refusals as `refused` outcomes and went on; its refused save left no pending mutation.
- [x] `validated on device` A failure that ends browsing gets one recovery, logged by the error's type and status only, and the soak goes on; a recovery that fails stops it.
  Run 04: steps `r01-subreddit-6`, `r02-subreddit-6` and `r02-search-1` recovered and logged `RedditError: failed` or `InteractionError: failed`, then the failed recovery `r02-recover` stopped the soak.
- [x] `passing` Each recovery of a post, an off-feed landing's included, is listed in its `recovered_from` and counted among the recoveries after a failure.
- [x] `passing` A visit that lands on another post is not advanced past, and one that lands off the feed is recovered.
- [x] `passing` A search that found no posts ends the browsing of that feed; a feed that runs out after showing posts fails its next advance, which is recovered like any failure.
- [x] `passing` An uncertain change, or a refusal after a round trip's change, stops the soak with a pending mutation; the vote and join round trips of the engagement run now fail on such a refusal too, as the save and hide round trips did.
- [x] `validated on device` A post's operation is noted before it runs, so the log names a round trip that raised.
  Run 01, step `r01-home-3`: the failed step names its operation, `not_interested`.
- [x] `passing` Every failure keeps the screen and the hierarchy it left in the run folder, as `failure-<n>-<step>.png` and `.xml`, before the soak recovers from it or the run ends; a session that can no longer read logs the capture as unavailable.
- [x] `validated on device` The soak's log names no account, community, author, query or post text.
  Run 06: `run.json` and `result.json` hold neither the account nor the community nor the query, and posts appear as hashed keys only.
- [x] `passing` The capture record hashes the soak, its shared steps and the evaluator with the driver.

### Found by the soak, fixed in this milestone

Each was met by a soak run and reproduced first by a replay test that failed with the device's error, before its fix.

- [x] `passing` A hide whose receipt runs past the bottom of the feed is verified: the receipt in the post's place names no community there, because Reddit has not drawn the row that names it; a receipt on screen that names no community is still `uncertain`.
  Run 01, step `r01-home-3`: a Home post below a promoted post was hidden, its receipt ran past the bottom of the screen (`step-19-r01-home-3.png`), and the hide was reported `uncertain` although it happened; probe 03 tapped the receipt's Undo and the post came back (`001-undone.png`).
- [x] `passing` Copy link waits until the post menu it closes is gone before it comes back: right after the copy, Reddit showed the menu's sheet emptied, which no visit leaves.
  Run 01, step `r01-search-1`: the copy came back `off_feed` from the first search result, and the soak recovered.
- [x] `passing` Leaving goes on past an unknown screen that Back turns into another unknown screen: a prompt Reddit draws over a page, closed onto a page that failed to load.
  Run 03, step `r02-search-1`: the author line opened a full-screen prompt to add a birthday (`read-02150-hierarchy.xml`), the profile read timed out under it, and recovery's Back closed it onto the author's profile, which showed `Looks like Reddit is having some trouble.` with Retry (`step-33-r02-search-1.png`); both read as unknown, so leaving stopped the soak.
  The two screens are the fixtures `visit-birthday-prompt.xml` and `visit-profile-error.xml`.
- [x] `passing` A profile behind Reddit's age gate, its prompt for a birthday, is refused: browsing never answers the prompt, which would change the account, and comes back through the prompt and the profile that failed to load under it.
  Run 04, step `r02-search-1`: the same author's profile showed the prompt again (`read-02459-hierarchy.xml`); the leaving fixed after run 03 came back, and the soak recovered from the failure.
- [x] `passing` A profile that shows no `u/` username line is refused after coming back, since nothing tells it is the author's.
  Run 04, step `r01-subreddit-6`: the author line opened a profile with a display name and a description only (`read-00715-hierarchy.xml`), which read as unknown until the profile read timed out, and the soak recovered; it is the fixture `visit-profile-no-username.xml`.
- [x] `passing` A title or a media target is scrolled up until it shows whole before its tap or long press, as a target the bottom bar cuts to a sliver is too thin to tap.
  Run 04, step `r02-subreddit-6`: the selected post's title showed 8 pixels above the bottom bar (`read-02347-hierarchy.xml`), the phone refused the tap with "Excluded controls leave no usable touch region.", and the soak recovered.
- [x] `passing` Bars that three flicks leave hidden come back with Reddit stopped and launched again, which opens Home at its top with its bars; bars still hidden after that stop the start or the recovery as before.
  Run 04, step `r02-recover`: brought back after the Home key, Reddit showed Home with its bars hidden (`step-47-r02-recover.png`), and three flicks scrolled the feed back without bringing them back (`read-03301` to `read-03309`), so recovery found no way to the profile.
  The captures already hold that state, `feed-after-back.xml`, so the reproduction replays it with flicks that leave it as it is.

### Distribution and CI

- [x] `passing` Both distributions carry the Reddit code byte for byte, and one that holds a browsing source the checkout no longer has fails the distribution gate.
- [x] `passing` The browsing workflow lints and formats the evaluator and its test, runs the evaluator tests and the tree layout audit on Python 3.10 and 3.14, and runs on every push to `integration/reddit`.

### Device run

On the Galaxy A06, Reddit `2026.48.2`, from the community `cats`, the search `cat advice` and Home, with `--seconds 5400`; the evidence stays in ignored local storage under `tests/smoke/reddit-plan/6-release-gates/` in the main checkout.
Each run is listed, failed ones included, with what it showed; every failure was reproduced by a replay test before its fix.

- `probe-01`, 2026-12-13: failed before any input; the reservation check could not open two controller databases of a workspace that no longer exists, and the local run configuration was moved to the two that exist.
- `probe-02`, commit `bf3ead493`, a soak of one rotation of 3 posts per feed: passed in 372.5 seconds, with every operation verified and every gate held.
- `run-01`, commit `163e6071c`: failed at 580.9 seconds on `r01-home-3`, a hide reported `uncertain` although it happened; its receipt ran past the bottom of the screen.
  `probe-03` tapped the receipt's Undo and the post came back, so no change was left on the account.
  It also showed Copy link coming back `off_feed`, recovered.
- `run-02`, commit `047ca81bc`: interrupted at 316.7 seconds, between two steps, to run the Copy link fix; its cleanup, keyboard and locks held, and no change was pending.
- `run-03`, commit `89c8e6c2d`: failed at 899.9 seconds on `r02-search-1`, where recovery could not back out of the birthday prompt and the profile that failed to load under it; no change was pending, and the cleanup, keyboard and locks held.
- `run-04`, commit `b0872814a`: failed at 1349.8 seconds on `r02-recover`, where three flicks left Home's bars hidden; before that it recovered from the age gate, the profile without a username and the title cut to a sliver; no change was pending, and the cleanup, keyboard and locks held.
- `run-05`, commit `4d965dc6e`: the profile without a username and the age-gated profile were refused as planned, then the run failed at 1060 seconds on `r02-search-5` when the phone left adb; the host's lid was closed at 18:11 and the host suspended at 18:17, so the cleanup and the keyboard restore could not reach the phone and its failure capture is unavailable.
  The phone kept its uptime; once it was back, no controller had reserved it, the account lock was free, it showed the launcher, and the Samsung keyboard was selected again by hand; no change was pending, since the failed step was a visit.

- `run-06`, commit `17120665f`: passed in 3923.2 seconds with every gate held: 9 rotations, 54 post steps in each feed, no unhandled stop, a clean cleanup, the keyboard back, the locks released and no pending mutation.
  The 54 steps of each feed met 22 distinct community posts, 9 distinct search results and 45 distinct Home posts, as each rotation opens the community and the search at their top.
  Every operation was verified at least once: the vote, save, membership and Show fewer posts like this round trips 3, 2, 3 and 3 times, and `read_more` 23, `inspect_thread` 24, `inspect_profile` 5, `inspect` 25, `copy_link` 21 and `watch` 25 times.
  It refused `inspect_profile` on 13 video posts of the community and Home, whose title opens the media viewer, and 15 operations on search results (`inspect_profile` 7, `copy_link` 4, `read_more` 2, `inspect_thread` 1, save 1), where a result's detail visit can open the media viewer; the log keeps no refusal message, so those 15 are not broken down by reason.
  No failure needed a recovery, and the 9 planned recoveries after the Home key all held.
  It met 17 promoted posts and 9 community modules, skipped, and video, album, image and text posts; `not_reached` names only the `link` media type.

Every one of the 255 screenshots of `run-06` was reviewed against its step on 2026-12-13, in `docs/validation/2026-12-13-reddit.md`: none shows a wrong screen, a menu, sheet, dialog or keyboard left open, or a state its step record contradicts.
Still open: the user's look at a sample of the screenshots of `run-06`.
