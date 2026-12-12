# Reddit platform spec for taktik-echo

## Context

Taktik Echo exposes account-verified native Android browsing to an outside consumer (Persona Engine).
X and Facebook already follow one design: pure `ui/` readers, a stateful navigator plus a thin browser in `services/browsing/`, and entries in the static registry in `taktik/core/shared/browsing.py`.
The browser interface is only a naming convention today, and each browser re-implements the same guards by hand.
This plan first extracts a shared browser base class, then defines a Reddit platform that follows the Facebook template on top of it.

Decisions made with the user:

- Workflows are Home, Search and Subreddit feed.
- A new `downvote` action is added.
- `follow` means joining the post's subreddit.
- `caption` holds the post body only, and the title gets its own field.
- The subreddit name gets its own field and is never placed in `username`.
- The base class refactor is in scope and comes before any Reddit code.
- Every platform, including X and Facebook, moves to the content comparison guard as part of those base steps.
- Tests are designed and written before each milestone's implementation.
- Unrecognized content is skipped by default instead of stopping browsing.
- Screen-reading logic is device-independent and never specific to the phone used for testing.
- Visit-and-return actions succeed without proving a return to the same post.

- Work ships as one pull request per milestone into `main`, opened as a draft with tests first, and finished with device evidence.

The first step is to write this spec into the repo as `docs/reddit-plan.md`, in the pull request for step 0a.

## Base steps: one browser base class, one guard mechanism

These steps come before any Reddit code.
The user decided that every platform uses content comparison, so X and Facebook move off occurrence identity.

### The single guard: content comparison

When `act(action, observation)` is called, the browser reads the screen again and checks that the selected post has the same content as the observation.
If it matches, the action runs, no matter how the feed got there.
If it does not match, that one action is discarded with an error, and browsing stays valid.
There is no "stale occurrence" refusal and no forced `recover()` after a mismatch.

Accepted trade-off: two posts with the same author and text cannot be told apart, and a decision made earlier can be applied later if the post is on screen again.

### Step 0a: `PlatformBrowser` base class

New module `taktik/core/shared/platform_browser.py` with one abstract class.

- It declares the interface all browsers share: `name`, `connect`, `start`, `transition`, `observe`, `act`, `advance`.
- It owns the checks every browser repeats today: enabled workflows must be a non-empty subset of `PLATFORM_WORKFLOWS[name]`, and an action must be in `PLATFORM_ACTIONS[name]`.
- `connect` checks the workflows before it opens the phone, so a refused request leaves no open session behind.
- It owns the guard as a template method, `_current(observation)`, which calls one per-platform hook that answers "is this observation the post on screen".
- Platform differences stay behind small hooks: the error type and message, and the content comparison itself.

`Instagram` and `TikTok` adopt it first.
Their hooks wrap the existing `same_content` and `same_post` readers, so the guard itself does not change.

Two existing leniencies are kept, because a consumer may rely on them:

- Both accept an empty workflow set, which is how the logged-in account is read through `start_current_account`.
- Instagram does not check workflow names at construction; an unknown name is only refused at `transition`.
  Its `connect` therefore refuses nothing before it opens the phone.

One behavior changes on purpose: an action outside the registry is refused before the screen is read.
Today Instagram and TikTok first reread the screen, and Instagram first closes an open caption.
The error message and status stay the same.

### Step 0b: migrate X to content comparison

- `XBrowser` subclasses `PlatformBrowser`.
- Its hook compares the observation's `source_key` with the current post's content key, and keeps the existing allowance for a caption expanded by `read_more`.
- `observe(previous=...)` uses the same comparison while gathering extra frames.
- A mismatch no longer sets the browser invalid.

### Step 0c: migrate Facebook to content comparison

- Same change for `FacebookBrowser`, keeping its inline-source binding as the allowance for expanded captions.

### What stays the same in 0b and 0c

- The `identity` string on `PostObservation` keeps its current format on every platform, because the consumer may store it.
  It just no longer gates actions.
- Account verification, the Facebook version guard, single-attempt mutations, and `Status.UNCERTAIN` handling are untouched.
- Retained inspection reports and links are still dropped when the selected post's content changes.
- `resume()` and `recover()` keep their navigator-level meaning: they restore a browser whose own operation failed.
  They are no longer needed after a discarded action, because a mismatch leaves browsing valid.

### Consequences to plan for

- Existing X and Facebook tests that assert a stale observation is refused describe the old contract and must be rewritten to the new one, tests first.
- `docs/verified-browsing.md`, `docs/x-operations.md` and `docs/facebook-operations.md` state the old rule and must be updated.
- X and Facebook each need a bounded physical run of observe, act and advance after the change, because the guard on live mutations changed.

## Reddit public contract

### Shared type and registry changes in `taktik/core/shared/browsing.py`

- `PostObservation` gains two optional fields at the end: `title: str | None = None` and `community: str | None = None`.
  Both default to `None`, so the four existing platforms are unaffected.
- `PLATFORM_WORKFLOWS["reddit"] = ["home", "search", "subreddit"]`.
- `PLATFORM_ACTIONS["reddit"] = [*ACTIONS, "downvote", "inspect_thread", "inspect_profile"]`.
- `ACTIONS` itself stays untouched, so `downvote` exists only for Reddit.

### `RedditBrowser(PlatformBrowser)`

| Method | Reddit meaning |
|---|---|
| `start(username, workflow, target="", *, search_tab="posts")` | Verify the logged-in account, then open the feed. |
| `transition`, `recover`, `advance`, `browsing_valid` | Same semantics as Facebook. |
| `observe(frame_count=1, interval=1.0, previous=None)` | Return a `PostObservation` for the selected post. |
| `act(action, observation)` | Dispatch to the setters below after the content comparison check. |
| `set_vote(observation, direction)` | `direction` is `"up"`, `"down"` or `None` (clear the vote). |
| `set_saved(observation, selected=True)` | Save or unsave through the post overflow menu. |
| `follow` / `unfollow` | Join or leave the subreddit that owns the post. |
| `not_interested(observation)` | "Show fewer posts like this" on Home only. |
| `read_more`, `inspect`, `inspect_thread`, `visit_profile`, `copy_link` | Same roles as on Facebook. |

Workflow `target`:

- `home`: must be empty.
- `search`: the query string, and only `search_tab="posts"` is supported in the first version.
- `subreddit`: the community name without the `r/` prefix, validated before any device interaction.

Account: a Reddit username string, like X, verified from the native profile drawer.

### `PostObservation` mapping

| Field | Reddit source |
|---|---|
| `platform` | `"reddit"` |
| `community` | Subreddit name without `r/`. On Home this is the only identification the card shows. |
| `username` | Author handle without `u/` when the card shows it, otherwise empty. Never the subreddit. |
| `title` | The post title. |
| `caption` | The post body only. Empty for link and image posts with no body. |
| `caption_type` | `full`, `truncated` or `unknown`, describing the body. |
| `like_count` | Native score as an integer. Abbreviated labels are expanded, so "1.2k" gives 1200 and "3.4m" gives 3400000. `None` only when the score is hidden. |
| `date_label` | The native age label as shown, for example "5h". Same use as X. |
| `post_time` | Absolute time derived from the age label and the capture time, following the Instagram reader's `captured_at` convention. |
| `source_key` | Content key built from community, author, title and body. This is what the guard compares. |
| `identity` | `reddit:{session_id}:{occurrence}:{source_key}` (Facebook format), for the consumer's own bookkeeping only. |
| `media_type` | `text`, `image`, `album`, `video` or `link`. |
| `native_post_id`, `post_url` | Only after an explicit `copy_link`. |
| `post_context` | `score_label` (raw native text), `flair`, `comment_count`, `repost_count`, `translation_available`, `title_split` (`ambiguous` when the title and body split is a guess), `vote` (`up`/`down`/`none`/unknown), `joined`, `nsfw`, `spoiler`, `crosspost` source, `available_actions`, `navigation_gaps`, and for search `search_query` and `search_tab`. |

Title and body are no longer duplicated in `post_context`.

### Action mapping

- `like` calls `set_vote("up")` and `downvote` calls `set_vote("down")`.
- The vote is one tri-state value, so the navigator has one setter instead of two toggles.
- An already matching state is a verified no-op.
- `follow` on a post with no owning subreddit (a post on a user profile) returns `Status.UNSUPPORTED` without tapping.
- `inspect_profile` visits the author profile (`u/name`) from the author line of the post detail, so it also works on Home and on search results, whose cards name no author, and is `Status.UNSUPPORTED` when the detail shows no author line.
- `not_interested` outside Home returns `Status.UNSUPPORTED`.
- Every mutation is issued once and then verified by bounded rereads.
  An unknown outcome raises `Status.UNCERTAIN` with no retry.

### Visit-and-return actions

This applies to `inspect_thread`, `visit_profile` and the full-screen media viewer in `inspect`.

- The action succeeds as soon as its content has been read.
- It then uses the native Back control when one is present, and the system Back command otherwise.
- It does not have to prove that it landed on the same post.
- After Back it rereads the screen once.
  If the source post is selected again, the report is attached to later observations and the old observation can still be acted on.
  If a different post is selected, `ActionResult.advanced` is true and the caller observes again.
  If the screen is not a recognized feed, the report is still returned and the next call needs `recover()`.

### Comments through `inspect_thread`

- `inspect_thread(observation, *, max_posts=10, max_scrolls=4)` opens the post detail and reads comments.
- Each comment carries author, body, score, age label and `depth`, so nesting is preserved.
- Collapsed threads and "load more" rows are reported as such and are not expanded in the first version.
- The result never claims complete thread coverage.

### Skip by default

- Any feed item the reader does not recognize is scrolled past, and a `navigation_gaps` entry records the skip.
- Promoted posts, community suggestion carousels, onboarding prompts, and live or chat modules are skipped the same way.
- An unrecognized item is never tapped and never receives engagement.
- An unexpected dialog or overlay gets one Back attempt before browsing continues.
- Browsing stops only when skipping is not possible: the app is not on a feed after that Back attempt, or the bounded number of skip gestures is used up without finding a recognized post.

## Implementation constraint: device-independent screen logic

Any logic that identifies a layout, a post, a control or a screen state must work on any phone, and not only on the phone used for testing.
The test device is where evidence is collected; it is never an input to the logic.

Rules for readers and drivers:

- No literal pixel coordinate, screen size, density, status bar height or navigation bar height appears in production code.
- Elements are recognized by structure, role, class, resource ID, and label, and by their position relative to other nodes.
- Every distance or threshold is derived from the screen size read from the phone, or from the bounds of a related node.
- The usable area is derived from the system bars actually present in the hierarchy, so gesture navigation and three-button navigation both work.
- Gesture regions and tap targets are computed from the observed bounds of the element they act on.
- Recognition never depends on how many posts fit on one screen, or on whether an element happens to be fully visible on the test device.

How this is tested:

- Milestone 1 adds a fixture transform that rescales every bound of a captured hierarchy to another screen size and aspect ratio.
- Reader and driver replay tests run at the captured size and at a smaller and a larger size (for example 720 x 1600 and 1440 x 3120), and must return the same content.
- A test fails the build if production Reddit code contains the captured device's screen dimensions.

Limits of this constraint:

- Physical evidence still comes from one device, so other devices are covered by replay and are not claimed as physically validated.
- Interface language is a separate axis; the first version supports English labels only, and all label text lives in one module per reader so that another language is an addition and not a rewrite.
- A rescaled capture changes geometry only; it cannot show a layout that a different device would arrange differently, which skip-by-default handles at run time.

This applies to all new code in this plan.

It also applies to existing platforms when such code is come across.
Device-specific logic found in X, Facebook, Instagram or TikTok is refactored to follow the rules above, in its own pull request.
That refactor must not change behavior: every literal is replaced by a value that is identical on the captured screens, and the existing tests of the platform pass without edits.
Where the code has no test, a test over a captured screen is written first.

The first finding is tracked in its own issue: X and Facebook readers and drivers hold literal pixel margins and tolerances (for example 24, 48, 64 and 128), which are only correct at the capture density.
They become shares of the screen's shorter side through `screen_length` in `taktik/core/shared/ui/geometry.py`, or are derived from the bounds of a related node.

## Code layout

New package `taktik/core/social_media/reddit/`, mirroring Facebook's small-module split.

- `ui/constants.py`: `PACKAGE = "com.reddit.frontpage"`, `ACTIVITY`, `VERSION_NAME`, `VERSION_CODE`.
  The activity and version values are read from the test device in milestone 1 and are not guessed here.
- `ui/models.py`, `ui/nodes.py`, `ui/screen.py` (`read_screen(xml, size)`), plus focused readers: `posts.py`, `votes.py`, `counts.py`, `communities.py`, `media.py`, `comments.py`, `search.py`, `account.py`, `promoted.py`, `modules.py`, `menus/`, `overlays/`.
- `services/browsing/version.py`: `RedditError(InteractionError)` and a `VersionGuard` like Facebook's.
- `services/browsing/navigation.py`: class `Reddit` (account verification, start, observe, advance, skip, recover).
- `services/browsing/engagement.py`, `inspection.py`, `links.py`, `search_input.py`, `browser.py`.
- `services/browsing/__init__.py` exports `Reddit`, `RedditBrowser`.

Rule kept from Facebook: `ui/` has no device access and never imports from `services/`.

### Shared code to reuse

- `Phone`, `Result`, `Status`, `TextField`, `AppInfo` from `taktik/core/shared/phone_interaction/`.
- `taktik/core/shared/ui/geometry.py` for bounds and node lookup.
- `taktik/core/shared/behavior/gesture_primitives.py` and `tap.py`.
- `taktik/core/shared/vision/ocr.py` only if a control has no native node.
- `Phone.read("screen_reader_hierarchy")` for text the plain hierarchy omits.
- `read_in_front(phone, PACKAGE)` for a hierarchy and size read that proves Reddit stayed in front, as Facebook and X read every screen.

### Shared files to edit

- `taktik/core/shared/browsing.py`: the two new fields and the two registry entries.
- `taktik/core/shared/device/apps.py`: a `reddit` entry.
- `taktik/core/shared/post_urls.py`: a `_reddit_url` branch in `canonicalize`.
  It accepts `reddit.com/r/{sub}/comments/{id}/...` and yields `native_post_id = id`.
  Short share links (`/s/{token}`) stay opaque with no native ID, because resolving them needs a network call.
- `scripts/build/verify_browsing_distribution.py`: add `social_media/reddit`.
- `.github/workflows/browsing.yml`: add the Reddit test paths and Reddit to the ruff steps.
  No branch is added, because milestone PRs target `main`, which `push.branches` already lists.
  If a long-lived Reddit integration branch is ever created, add it to `push.branches` at that point.
- `docs/verified-browsing.md`: describe the base class and add a short Reddit section.

### Scripts, tests and docs

- `scripts/lab/reddit_capture.py` and `scripts/eval/reddit_validation.py`, modeled on the Facebook ones.
- `tests/unit/social_media/reddit/` with `replay.py`, anonymized `fixtures/` plus hash manifests, `ui/` and `services/browsing/` tests.
- `tests/unit/shared/test_platform_browser.py` for the base class.
- `docs/reddit-plan.md` (this spec), `docs/reddit-operations.md`, `docs/reddit-checklist.md`, `docs/validation/<date>-reddit.md`.

## Milestones

Every milestone runs in the same three phases.

1. **Test design.**
   Capture and anonymize the needed screens, write the acceptance list for the milestone, and write the tests.
   The tests must fail for the right reason before any production code exists.
   The user reviews the acceptance list and tests before phase 2 starts.
2. **Implementation.**
   Write readers, then drivers, until the tests pass on Python 3.10 and 3.14.
3. **Physical validation.**
   Run the milestone's behavior on the pinned device build and record the evidence.

| # | Milestone | Tests written first |
|---|---|---|
| 0a | `PlatformBrowser` base class | Unit tests for the base class, plus Instagram and TikTok tests over captured screens that pin their current workflow, action and guard behavior. |
| 0b | X content comparison | Rewritten X guard tests: matching content is accepted after a feed movement, a mismatch discards the action and keeps browsing valid, expanded captions still match. |
| 0c | Facebook content comparison | The same rewritten guard tests for Facebook, including the inline-source binding case. |
| 1 | Foundation | Version guard refusal and permanence, app catalog entry, capture script, fixture manifest integrity, replay harness, the fixture rescaling transform, and the check that no device dimension is hard-coded. |
| 2 | Home read-only | Account verification, Home startup, field mapping (community, title, body, score parsing, age), `advance`, `recover`, skip-by-default over promoted and unknown items. |
| 3 | Subreddit and search | Name validation, subreddit startup, query entry, Posts results, empty results, `transition`. |
| 4 | Inspection | `read_more`, media frames, nested comment reading, profile visit, the three Back outcomes, `copy_link` and URL canonicalization. |
| 5 | Engagement | Vote tri-state transitions, save, join and leave, `not_interested`, no-op on matching state, uncertain outcomes without retry. |
| 6 | Release gates | Coverage evaluator, mixed soak accounting, distribution contents. |

## Implementation workflow

One pull request per milestone, each branched from `main` after the previous milestone is merged.
Base steps 0a to 0c therefore land on `main` first, independently of Reddit.
The spec itself (`docs/reddit-plan.md`) is committed with the 0a pull request.

Each milestone follows these steps in order.

1. **Capture.**
   Record the needed screens from the phone with the capture script, anonymize them, and commit them as fixtures with a hash manifest.
2. **Test design.**
   Write the milestone's acceptance list into `docs/reddit-checklist.md`, including the search budget for rare content, then write the tests against the fixtures.
3. **Red check.**
   Run the tests and confirm each fails because the behavior is missing, and not because of an import or setup error.
4. **Draft PR, first review point.**
   Open the PR as a draft holding only fixtures, acceptance list and failing tests.
   No production code is written until the user approves this.
5. **Implementation.**
   Push readers, then drivers, to the same PR until the tests pass on both Python versions.
6. **Physical run.**
   Run the milestone's behavior on the phone through the eval script, which records a run log and a screenshot per step.
7. **Ready PR, second review point.**
   Add the evidence, mark the PR ready, and the user merges it.

### Evidence in each PR

- Run artifacts are written under `tests/smoke/reddit-plan/<milestone>/run-<n>/` in the main checkout, next to the existing X and Facebook evidence.
- Screenshots stay local, because `tests/smoke/` is ignored by git and this repository is public.
  Decided by the user on 2026-12-06: the pull request names the local path of each screenshot, so the reviewer knows which file to open for which step.
- The PR description has an "Evidence on device" section with one row per acceptance item: the local path of its screenshot, the matching run-log entry, and the result.
- The run log names posts by a hash of their key and holds no post text and no account name.
- Each mutation shows a before, an after, and a restored screenshot.
- The section states the pinned build, device, commit hash, run duration, and cleanup result.
- Items not found within their search budget are listed as "not encountered", with no screenshot claimed.
- Screenshots are kept as captured, without redaction; XML fixtures stay anonymized as on Facebook.
- A run that enters text selects Taktik Keyboard as its first step, through the session, and gets the phone's own keyboard back in the session's cleanup.
- Step 0a has no device behavior, so its PR carries test results only.

### Needed from the user

- The phone connected and logged into the test Reddit account for steps 1 and 6 of every Reddit milestone.
- The same for X during 0b and for Facebook during 0c.

## Progress tracking

Three layers, each with one job.

### GitHub issues: where the work stands

- One GitHub issue per milestone, nine in total (0a, 0b, 0c, 1 to 6), grouped under a GitHub milestone named "Reddit platform".
- Each issue states its acceptance scope, names the issue it depends on, and is closed by its pull request.
- The issues are created right after the spec is committed, before work on 0a starts.
- This fits the existing `/ticket` and `/orchestrate` skills, which work from GitHub issues.

### `docs/reddit-checklist.md`: what is done

- One section per milestone, one checkbox per acceptance item.
- Each item has a status: `pending`, `test written`, `passing`, `validated on device`, or `not encountered`.
- A box is ticked in the same commit that adds its evidence, so the checklist never runs ahead of the code.
- It holds current state only; history stays in git and the pull requests.

### The pull request: the milestone in flight

- The draft PR description has a task list of the seven workflow steps, ticked as they complete.
- Draft state means "tests awaiting review", and ready state means "evidence awaiting review".

### Across sessions

- At the end of each working session a short handoff note goes into `docs/handoffs/`, as the repo already does: what finished, what is next, what is blocked.
- A new session starts by reading the checklist, the open PR, and the latest handoff.

## Definition of done

### Per milestone

A milestone is done only when all of these hold.

1. The acceptance list and the tests were written and reviewed by the user before implementation started.
2. All of the milestone's tests pass on Python 3.10 and 3.14.
3. The full CI path list in `.github/workflows/browsing.yml` is green, so no other platform regressed.
4. Ruff check and format, the tree layout audit, both distribution builds, and the distribution verifier pass.
5. Every behavior in the acceptance list has a replay test over a captured fixture.
6. The milestone as a whole passes one bounded physical run on the pinned build.
7. Each mutation in the milestone (vote, save, join) has one physical round trip that restores the original state.
8. The physical run ends clean: phone closed, keyboard restored, locks released, no pending mutation.
9. Every screenshot from the physical run is inspected by the implementer with per-file findings, and the user confirms a sample of about ten.
10. The checklist and operations guide state what is supported and what is refused.
11. Standards review and Spec review are done, and material findings are fixed.
12. The PR description contains the "Evidence on device" section, backed by the committed run artifacts.
13. Every new reader and driver test that depends on geometry passes at the captured screen size and at the rescaled sizes.

Steps 0a to 0c have no new device behavior to capture, so item 5 means the rewritten guard tests, and item 6 means the bounded X and Facebook runs listed under Verification.

### Whole platform

- Milestones 0a to 6 are done by the rules above.
- One mixed soak of one hour across Home, Search and Subreddit completes with no unhandled stop, clean cleanup, and no pending mutation.
- Feature coverage during the soak is reported and does not gate the result.
- The PR description lists the pinned build, the supported layouts, and every known limit.

### Rules that keep "done" stable

- Only behaviors in the reviewed acceptance list can block a milestone.
  A layout discovered mid-run becomes a follow-up item.
- Each acceptance item that depends on finding rare content carries a search budget agreed in that list.
- When the budget runs out, the item is recorded as "not encountered" with replay evidence only.
  It is not credited as physically validated, it does not block, and it needs no waiver.
- A failed run stays recorded as failed; a later passing run does not relabel it.

## Risks to resolve in milestone 1

- The Reddit Android app is largely Jetpack Compose, so the hierarchy may expose few resource IDs.
  Readers must then rely on structure, content descriptions and the screen-reader hierarchy.
- The clipboard format of "Copy link" (full comments URL or short `/s/` link) is unknown until captured.
- Reddit runs many layout experiments per account, which is why skip-by-default matters here.
- Skip-by-default must never hide a wrong account or a wrong app; those still stop browsing.

## Out of scope

- Commenting, replying, posting, chat, awards, and comment voting.
- Popular feed, feed sort selection, and search tabs other than Posts.
- Any change to Persona Engine.
  It must learn `downvote`, the `subreddit` workflow, the `title` and `community` fields, and the Reddit `follow` meaning separately.

## Verification

- `python -m pytest -o addopts='' -q` over the full path list in `.github/workflows/browsing.yml` plus `tests/unit/social_media/reddit`, on Python 3.10 and 3.14.
- After step 0a, the Instagram and TikTok suites pass with no edits to tests that existed before it.
- After steps 0b and 0c, the X and Facebook suites pass, with edits limited to the tests that asserted the old stale-observation refusal.
- One bounded physical run each on X and Facebook covering observe, a restored Like round trip, and advance.
- `ruff check --isolated` and `ruff format --isolated --check` on the Reddit paths and the new base module.
- `python scripts/audits/audit_tree_layout.py`.
- `python -m build --no-isolation`, then `python scripts/build/verify_browsing_distribution.py dist/*.whl dist/*.tar.gz`.
- Physical runs on the connected test phone (since 0b a Galaxy A06, Android 16, 720 x 1600, English; earlier X and Facebook evidence is from a Pixel 4a, Android 13, 1080 x 2340) through `scripts/eval/reddit_validation.py`: bounded browsing per workflow, one restoration round trip per mutation, cleanup and keyboard restoration checked.
