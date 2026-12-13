# Native Reddit browsing

This guide states what the Reddit platform supports today and how its evidence is captured.
The [Reddit plan](reddit-plan.md) is the specification, and the [Reddit checklist](reddit-checklist.md) holds the state of each acceptance item.

Milestone 1 (foundation) is in place: the pinned build, its version guard, the app catalog entry, the capture script, the device-run driver, the fixtures and their replay.
Milestone 2 adds read-only browsing of the Home feed: the `home` workflow with the actions `skip` and `watch`.
Milestone 3 adds read-only browsing of a search and of a community's own feed: the `search` and `subreddit` workflows, and `transition` between the three.
Milestone 4 adds inspection: visits that read the selected post's full body, its comments, its author's profile, its media and its link, and come back.
Milestone 5 adds engagement: the post's vote, its save, the membership of its community, and Show fewer posts like this on Home, with `undo_feedback`.
Milestone 6 adds the release gates: a one-hour mixed soak over the three feeds, its coverage evaluator, and the checks of [Release gates](#release-gates).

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
Its workflows are `home`, `search` and `subreddit`.
Its actions are `skip` and `watch`, which send no input, the visits of [Inspection](#inspection), and the engagements of [Engagement](#engagement), the only calls that change the account.
Any other workflow is refused with "Reddit supports Home, Search and Subreddit.", and any other action is unsupported before the screen is read.

Use case flow, for one Home session:

1. `start(account, "home")` checks the build, brings Reddit to the front through its catalog entry when it is not, and leaves a community menu, a full-screen post or another tab with one Back or the bottom navigation.
   Bars hidden by an earlier scroll are brought back with a downward flick, up to three times; when they stay hidden, Reddit is stopped and launched again, which opens Home at its top with its bars.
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

## Inspection

Each inspection is a visit: it opens a screen from the selected post, reads it, and comes back.
`inspection.py` holds the visits and `links.py` the copied link; the navigator runs each one as one operation.

| Call | Action | Opens | Reports |
| --- | --- | --- | --- |
| `read_more(observation, *, max_scrolls=4)` | `read_more` | the post detail, from the post's title | the body in whole paragraphs, whether it reached the counts row, the scrolls |
| `inspect_thread(observation, *, max_posts=10, max_scrolls=4)` | `inspect_thread` | the post detail | comments in thread order, collapsed comments and rows of more replies, why the reading stopped |
| `visit_profile(observation)` | `inspect_profile` | the author's profile, from the author line of the post detail | username, display name, karma, contributions, account age, communities active in |
| `inspect(observation, *, frame_count=1, interval=1.0)` | `inspect` | the media viewer, from the post's media | the viewer's media type, its title, body and author, JPEG frames, and whether overlays covered part of them |
| `copy_link(observation)` | - | the post detail, then its Post menu | a `PostLink` with the canonical URL and the native ID |

Use case flow, for one visit:

1. The call checks that `observation` is of the selected post and that its budgets are counts, before any input.
2. It taps where the selected post shows its title, the top quarter of its media, or for a search result the middle of the card's title band, and waits for the post detail or the media viewer.
   A post whose title or media the bottom bar covers, wholly or in part, is scrolled up until the tapped part shows whole, since a sliver above the bar is too thin to tap.
   A feed video that played to its end, as one does once its viewer was left, draws a replay control over the middle of its media that takes taps there and opens nothing, so the media is tapped near its top.
3. It checks that the opened screen names the same post: the community and title of the detail, the author where the feed names one, or the title on the viewer while its overlays show.
4. It reads, scrolling down at most `max_scrolls` times; nothing on the visited screen is tapped other than the author line, Post menu and Copy link.
5. It presses the Back control of the visited screen, or the Back key where it shows none or where the control left nothing, until the screen is no visited one, within five moves; start and recover leave the screens stacked over the app's tabs the same way.
6. It reads the feed it landed on, and the report's `returned` names the outcome:
   - `same_post`: the post is still selected, and later observations of it carry the report;
   - `other_post`: another post is selected as a new occurrence, what was retained is dropped, and `act` returns `ActionResult(advanced=True)`;
   - `off_feed`: no feed shows, or the visit could not leave; the report is still returned, and the next call needs `recover()`.

Later observations of the same post carry the reports in `post_context` as `text_inspection`, `thread_inspection`, `profile_inspection` and `media_inspection`, the media frames as `frames`, and the link as `post_url` and `native_post_id`.
An advance, a transition, a start or a recovery drops them.

Comments carry their depth, author, age, score and body; a comment longer than half a screen is scrolled to the top before it is read whole.
Collapsed comments and rows of more replies are reported, with their depth, and never tapped, and the report never claims the whole thread.
The body keeps whole paragraphs; list bullets are left out, because Reddit draws each as its own node, which may scroll off while its item still shows.
A video gives `frame_count` frames, at most 10, `interval` seconds apart; an image or an album gives one, of the image the viewer shows.
The viewer's content spans the screen under its header, its author line, its title, its action rail and the status bar, and no node gives the bounds of the image itself.
The viewer slides in from the right, so frames wait until two reads in a row show it the same.
Each frame then shows the largest part of the content that no control, label or system bar covers, as that read found it, and the report's `partial` says whether overlays covered part of the content then.
The overlays hide a few seconds after the viewer opens, but waiting for that would depend on Reddit's timer, so frames do not wait.

Copy link puts a new share link on the clipboard each time, so a copy counts only when the clipboard changed.
`canonicalize("reddit", url)` in `taktik/core/shared/post_urls.py` keeps a share link as `https://www.reddit.com/r/<community>/s/<token>`, with no native ID, and turns a comments link into `https://www.reddit.com/r/<community>/comments/<id>/`, with `<id>` as the native ID.
A link of another community than the post's is refused.

What is refused, as `UNSUPPORTED`:

- a visit to a post whose title does not show, a media inspection of a post without media, and `inspect` on a search result, whose card shows no media: before any input;
- a detail visit to a search result that opens the media viewer, a video post, and `inspect_profile` on a detail that shows no author line: after the visit came back;
- `inspect_profile` on a profile behind Reddit's age gate, which asks for a birthday that browsing never gives, and on a profile that shows no `u/` username to check against the author: after the visit came back, through the gate and the profile that failed to load under it.

A refusal after the visit opened carries `returned` as a report does, and lands the same way: another post selected is a new occurrence, and no feed needs `recover()`.
A refusal leaves browsing valid when it lands on a feed.
Any other failure ends browsing until `recover()`, which leaves a post detail, a post menu or a profile with their Back controls.

## Engagement

`engagement.py` holds the engagements; the navigator runs each one as one operation.
Each change is sent once and verified by bounded rereads.
What a feed offers is a rule of its class in `feeds.py`: the actions it refuses, whether its posts show a vote control, whether a long press opens a post's menu, and whether it shows its community's membership.

| Call | Action | Uses | Verified by |
| --- | --- | --- | --- |
| `set_vote(observation, direction)` | `like` (`"up"`), `downvote` (`"down"`) | the arrows of the post's vote control | the colors of the arrows in screenshots |
| `set_saved(observation, selected=True)` | `save` | the menu a long press on the post's title opens; for a search result, the Post menu of its detail | Unsave or Save in the menu opened again |
| `saved_state(observation)` | - | the same menu | - |
| `follow(observation)`, `unfollow(observation)` | `follow`, `unfollow` | Join or Leave of the community's own feed; elsewhere, of the community the icon in the post's detail opens | the community's control |
| `not_interested(observation)` | `not_interested` | Show fewer posts like this in the post's menu, on Home | the post gone and its receipt in its place |
| `undo_feedback(observation)` | - | the Undo control of that receipt | the post back on screen |

`direction` is `"up"`, `"down"` or `None`, which clears the vote.
Observations of a feed post carry `post_context["vote"]`: `up`, `down`, `none`, or `unknown` while the post's vote control does not show whole or cannot be read.
Observations in a community's own feed carry `post_context["joined"]`.
`post_context["available_actions"]` leaves out what the post refuses for certain.

Use case flow, for a vote:

1. The call checks that `observation` is of the selected post and that `direction` is one of the three, before any input.
2. It scrolls the post up until its whole vote control shows, as the inspections scroll a title into view.
   Reddit draws a post's footer, and its vote control with it, only once the post scrolled far enough into view.
3. It reads the vote from a screenshot, and reads the screen again to be sure the feed did not move in between; a moved feed or a screenshot of another size reads as `unknown`, which refuses the vote.
4. A vote that already matches is a verified no-op: no input is sent.
5. It taps the one arrow the change needs: the arrow of the wanted vote, or to clear a vote, the arrow of the vote it clears.
6. It rereads the screen and a screenshot until the vote shows, within 20 rereads half a second apart; Reddit may first show a rating toast in a window of its own for a few seconds, which the rereads wait out.

No hierarchy tells the vote, and the score of the post's description lags behind it, so the vote is read from the screen: an upvote fills the up arrow orange, a downvote the down arrow violet, and without a vote both arrows are outlines.
The arrows are squares as tall as the control at its two ends, so no position comes from the capture phone.

A save in a feed opens the post's menu with a long press on its title, taps Save or Unsave, opens the menu again to read the new entry, and closes it with Back.
A menu opened again that still shows the old entry, or neither entry yet, is closed and opened again, at most three times.
A search result's card opens no menu on a long press, so its save opens the post's detail, its Post menu, and comes back like a visit.

A membership in the community's own feed uses its Join or Leave control: the toolbar's once the header scrolled under the toolbar, else the header's.
Join shows a welcome sheet, which gets one Back; Leave asks in a dialog, whose Leave the call taps.
On Home and in a search, the call opens the post's detail, taps the community's icon left of the author line, checks that the community is the post's, changes its membership, and comes back through the community and the detail like a visit.
Starting on a joined community may first show a sheet offering its alerts, which gets one Back.

Show fewer posts like this hides the post in place: a receipt with an Undo control takes its place.
The call then selects the first post that starts on screen below the receipt, without scrolling, so that the receipt stays on screen for `undo_feedback`; only when none starts on screen does it scroll to the next one.
`act` returns `ActionResult(advanced=True)`.
`undo_feedback` takes the receipt right above that post, since a post of the same community hidden earlier leaves a receipt of the same text, checks that it names the hidden post's community, taps its Undo while it shows, and selects the post it brings back as a new occurrence.

What is refused, as `UNSUPPORTED`, before any change is sent:

- `like` and `downvote` on a search result, whose card shows no vote control, on a post whose vote control does not show whole even at the top of the screen, and on a vote the screenshot does not show;
- `not_interested` outside Home, and on a menu that does not offer Show fewer posts like this, which is closed first;
- `follow` and `unfollow` on a post of a user's profile, and on a community that shows no Join or Leave control;
- `save` on a menu that offers neither Save nor Unsave, which is closed first, and on a search result that opens the media viewer, after the visit came back;
- `undo_feedback` without a hidden post, or when the receipt's Undo does not show.

A refusal leaves browsing valid when it lands on a feed.
Once a change was sent, a failure to verify it raises `RedditError` with `Status.UNCERTAIN` and the message `do not repeat it`: the change may have happened, so it is never sent again, and browsing needs `recover()`.

## Captures and fixtures

`scripts/lab/reddit_capture.py` is the capture session for the pinned build, on the shared `scripts/lab/pinned_capture.py` that Facebook also uses.
Use case flow: the device-run driver (`scripts/eval/reddit_validation.py`, see [Device runs](#device-runs)) passes its account lock paths and the shared reservation check of `scripts/lab/controller_reservations.py` to `capture_session`, which takes the account locks and the device lock, runs the reservation check, connects one `Phone` with a deadline, and checks the build before it hands over the session.
The driver does not take those locks itself, because a second take of the same lock in one process is refused.
Each `snapshot(label)` checks the build again, then stores the hierarchy and the screenshot and records the label, the screen size and the build.
The record also names the Git revision and the hash of every Python file under `taktik/core/social_media/reddit` and `taktik/core/shared`, of `scripts/lab/reddit_capture.py`, `scripts/eval/reddit_validation.py`, `scripts/eval/device_run.py`, `scripts/eval/reddit_steps.py`, `scripts/eval/reddit_soak.py`, `scripts/eval/reddit_coverage.py`, `scripts/lab/pinned_capture.py` and `scripts/lab/controller_reservations.py`, and ends with the checked cleanup result.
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
The `home`, `subreddit-search`, `inspection`, `engagement` and `soak` workflows also need the account to verify, as an optional `"account": "<username>"` key of the same file; a run of them without it is refused before it connects.
The file holds exactly these keys, so the account never comes from the command line or the log.

Run it from the repository root into a new run folder:

```sh
python -m scripts.eval.reddit_validation --config tests/smoke/reddit-plan/reddit-validation.json --output tests/smoke/reddit-plan/1-foundation/run-05
python -m scripts.eval.reddit_validation --config tests/smoke/reddit-plan/reddit-validation.json --workflow home --advances 12 --output tests/smoke/reddit-plan/2-home/run-06
python -m scripts.eval.reddit_validation --config tests/smoke/reddit-plan/reddit-validation.json --workflow subreddit-search --community cats --query cats --advances 12 --output tests/smoke/reddit-plan/3-subreddit-search/run-06
python -m scripts.eval.reddit_validation --config tests/smoke/reddit-plan/reddit-validation.json --workflow inspection --community cats --query cats --output tests/smoke/reddit-plan/4-inspection/run-01
python -m scripts.eval.reddit_validation --config tests/smoke/reddit-plan/reddit-validation.json --workflow engagement --community cats --query "cat advice" --output tests/smoke/reddit-plan/5-engagement/run-04
python -m scripts.eval.reddit_validation --config tests/smoke/reddit-plan/reddit-validation.json --workflow soak --community cats --query "cat advice" --seconds 5400 --output tests/smoke/reddit-plan/6-release-gates/run-01
```

The home run starts on the account, observes, advances `--advances` times (12 by default) with an observation after each, presses the Home key, and recovers.
It logs each observed post by the first 12 hex digits of a hash of its content key, with its media type and the kinds of items passed before it, and the foreground app after the Home key.
A start on another account fails the run, and nothing more runs.

The community and search run selects Taktik Keyboard first, starts on the community `--community`, advances `--advances` times, transitions to the search `--query` and advances as often, presses the Home key, recovers the search, transitions to `--empty-query` and expects `FeedEmpty` from both observe and advance, and ends with a transition to Home.
The empty query is a quoted made-up word by default, because Reddit's search corrects a bare one into results.
The log names neither the community nor the queries.

The inspection run selects Taktik Keyboard first, starts on the community `--community`, and runs `read_more`, `inspect_thread`, `visit_profile` and `copy_link` on its first post, each of which must come back to that post.
`inspect_thread` gets budgets of 60 comments and 16 scrolls, which reach past the first screens of a long thread, where collapsed comments and rows of more replies show.
It then transitions to the search `--query` and runs `read_more` on its first result, which must come back to it, as a read or as a refusal.
It then transitions to Home and runs `inspect` on the first post with media, within `--advances` advances, and then on the next video post within as many advances, which is logged as not encountered when none shows.
It snapshots each visited screen right before the visit leaves it, as `<n>-<step>-visit.xml` and `.png`, and saves the frames as `media-frame-<n>.jpg` and `video-frame-<n>.jpg`.
The log keeps counts and outcomes only: the paragraphs, the kinds and depths of the comments, which profile highlights showed, whether the link was a share or a comments link, whether the search result was refused, and the frames and whether they were partial.

The engagement run changes the account only in round trips that end on the state they started from.
It selects Taktik Keyboard first, starts on the community `--community`, and on its first post:

1. sets the vote it shows again, which must send nothing, then goes through the two other votes and back, and through them the other way round: each of the six transitions once;
2. saves the post if it is not saved, else unsaves it, reads the new state, does it again as a no-op, restores the first state, and reads it;
3. joins the community if the account has not, else leaves it, does it again as a no-op, and restores the first membership.

It then transitions to the search `--query` and runs the save round trip on the first result that opens its detail, within `--advances` advances, and transitions to Home, where it hides the first post that offers Show fewer posts like this and brings it back with `undo_feedback`.
Each state on the way is snapshotted as `<n>-<step>-<state>.xml` and `.png`.
A save's state shows only in the post's menu, so each menu a save reads is snapshotted while it shows, as `<n>-<step>-menu-<saved, unsaved or neither>`.
A round trip whose last state differs from its first fails the run, and so does an uncertain outcome, after which the account needs to be checked by hand.
A refusal after a round trip may have changed the account fails the run too, instead of passing on to the next post.
A query whose results are mostly videos, such as `cats`, opens the media viewer for each of them and leaves no result to save; `cat advice` returns text posts.
The log keeps the states and the hashes of the posts, and names neither the community nor the queries.

The soak is described under [Mixed soak](#mixed-soak).

## Screen sizes

Reader and driver code must work on any phone, not only on the capture phone.
`tests/unit/social_media/reddit/replay.py` plays the captures through the real `Phone`, at the captured size or rescaled to another size by `tests/unit/shared/rescaled_screens.py`.
Replay tests use 540 x 1170 and 1440 x 3120 besides the captured 720 x 1600.
A rescaled capture changes geometry only; it cannot show a layout that another phone would arrange differently.
`tests/unit/social_media/reddit/test_device_independence.py` fails when production Reddit code holds the captured width or height, as a number or inside text.

## Release gates

The plan releases the Reddit platform once every milestone is done and one mixed soak of an hour passes.

### Mixed soak

The soak is the `soak` workflow of `scripts/eval/reddit_validation.py`, written in `scripts/eval/reddit_soak.py`; it plays the round trips of the engagement run from `scripts/eval/reddit_steps.py`.
It browses the way a consumer does, across the three feeds, for `--soak-seconds` (3600 by default), and changes the account only in round trips that end on the state they started from.

Use case flow:

1. It selects Taktik Keyboard, then plays rotations until the soak lasted its duration; a rotation that started before the end runs to its end, so `--seconds`, the session's deadline, leaves room for one more, such as 5400 for an hour.
2. A rotation opens the community `--community`, the search `--query` and Home in turn, with `start` the first time and `transition` after.
3. In each feed it browses `--soak-posts` posts (6 by default): it advances to the next post, observes it and runs one operation on it.
   The operation is the one the post offers that ran least so far, round trips first on a tie: the vote, save, membership and Show fewer posts like this round trips of the engagement run, `read_more`, `inspect_thread`, `inspect_profile`, `inspect` (on a post with media), `copy_link`, or `watch`.
   Each round trip runs at most 3 times in a soak, since it changes the account for a moment.
4. It ends each rotation by leaving Reddit with the Home key and calling `recover()`.
   The community and the search open at their top in each rotation, so a rotation browses their first posts again, each with the operation that ran least by then; Home comes back where the recovery left it, whose flick back to the bars selects an earlier post, so Home's first post may be one browsed before.
5. The last step, `soak`, counts the rotations and the seconds browsed.

What the soak handles, and goes on after:

- a refusal, logged as `refused`;
- a visit that comes back to another post, which is then the next post, with no advance;
- a visit that lands on no feed, or a failure that ends browsing, which gets one `recover()`; each recovery of a post adds its cause to the post's `recovered_from` list, `off_feed` or the error's type and status only;
- a search that found no posts, which ends the browsing of that feed; a feed that runs out after showing posts fails its next advance, which is recovered like any failure.

What stops the soak: a recovery that fails, an `uncertain` outcome, and any failure of a round trip once it may have changed the account.
The log of a post notes its operation before it runs, so a round trip that did not end shows in the log even when it raised.

Every failure keeps its evidence in the run folder before anything moves away from it: the screen as `failure-<n>-<step>.png` and its hierarchy as `failure-<n>-<step>.xml`, named after the step's number and name, and listed in the step's `failure_evidence`.
That holds for a failure that stops the run and for one the soak recovers from, where the capture comes before `recover()`, so a replay fixture for the failure can start from what the phone showed.

### Coverage evaluator

`scripts/eval/reddit_coverage.py` evaluates a soak's log; the driver writes its report into `run.json` as `soak`, and it can read a run log again:

```sh
python -m scripts.eval.reddit_coverage tests/smoke/reddit-plan/6-release-gates/run-01/run.json
```

The soak passes only on its gates, each in `soak.gates`:

| Gate | Holds when |
| --- | --- |
| `duration` | the `soak` step browsed at least `--minimum-seconds` (3600 by default) |
| `no_unhandled_stop` | the run ended without a failure |
| `cleanup`, `keyboard_restored`, `locks_released` | the session's checks held |
| `no_pending_mutation` | every round trip that started also ended |

The coverage is reported and gates nothing, since rare content may not show in an hour: the rotations, the posts of each feed, their media and caption types, the kinds of items skipped, the outcomes of each operation, the recoveries after a failure and the planned ones, the visits that landed elsewhere, and the posts whose title and body split was a guess.
`not_reached` names each feed, media type and operation that no post showed or verified.

### Checks

- The browsing workflow in `.github/workflows/browsing.yml` runs on every pull request and on every push to `main`, the platform branches and `integration/reddit`.
  It runs the Reddit tests on Python 3.10 and 3.14, and lints and formats the Reddit code, the capture scripts, the run driver, the coverage evaluator and their tests.
- Its audits job runs the script tests, the tree layout audit among them, on both Pythons.
- `scripts/build/verify_browsing_distribution.py` requires the Reddit package in both distributions, byte for byte as in the checkout, and refuses a distribution that holds a browsing source the checkout no longer has, such as a module a stale `build/` folder kept.

## Supported scope and known limits

Supported on the pinned build `2026.48.2` (`2648040`), in English:

- Home in the For You feed, with or without the For You and Following tabs, the Posts results of a search, and a community's own feed opened from its search suggestion.
- Text, image, album, video and link posts as the feed card shows them; promoted posts, interactive app posts, crossposts, the Suggested communities module, community highlights, related searches and anything else unrecognized are passed and logged in `navigation_gaps`.
- The inspections, the engagements and their refusals of [Inspection](#inspection) and [Engagement](#engagement).

Known limits:

- Only the pinned build is accepted; any other build is refused before any input.
- Labels are English only.
- Physical evidence comes from one phone, the Galaxy A06 at 720 x 1600; other sizes are covered by rescaled replays only.
- Crossposts are passed, not read, and the related searches between results are passed as unknown items.
- Link posts, a hidden score, NSFW, spoiler and flair labels inside a feed card's description have no capture.
- A search result shows no author, body or media type, offers no vote and no `inspect`, and a video result opens the media viewer, so the detail visits are refused on it.
- Search tabs other than Posts, sort and time filters, the Popular feed, and a community's own post filters are not used; a community Reddit does not suggest for its name cannot be opened.
- Rows of more replies and collapsed comments are reported, never expanded, and the thread report never claims the whole thread; a profile is read from its header only.
- A share link names no native post ID; only a comments link does.
- Votes on comments, awards, replies, commenting and posting are out of scope.
- The vote is read from the colors of the vote control in a screenshot, as no hierarchy tells it.
- A post is framed only until its header, title and media type read, so in a community feed the selected post can sit in the lower third of the screen with most of its media below it; `watch`, which sends no input, then dwells on a video that is mostly out of view.
