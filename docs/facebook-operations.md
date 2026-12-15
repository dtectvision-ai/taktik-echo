# Native Facebook browsing

Native milestone 7 evidence is reconciled under explicit user waivers; final offline release checks pass on Python 3.10 and 3.14.
The [current acceptance ledger](validation/facebook-current-gates.md) and [final handoff](handoffs/2026-12-02-facebook-milestone7-closure.md) supersede historical pending/next-step summaries in this guide.
Complete long-caption reading, gallery-viewer traversal/return, actual Posts search, genuine no-results handling and native Sponsored disclosure are waived and remain unvalidated.
Feedback restoration/receipt/Undo and screenshot availability/visual review are also waived.
Step 29/30 records remain `restoration_unresolved`; no restored preference or missing screenshot is claimed.
The exact 10812.593646003981-second historical soak remains `coverage_incomplete` under its original strict policy.
Final acceptance reconciles historical coverage, separately accepted checks and waivers without changing native targeting, attribution, lifecycle or restoration guards.
Discovery is stopped, cleanup is verified and the phone is released.
Public comments and one-scroll entry framing, current filter defaults, indexed partial album captures, controlled menu/source-cover clearance, shared inspection and dedicated-Reels Photo retain their separately accepted scopes.
Step 41 supplies actual prefix/refocus followed by exact astronomy readback, superseding older one-character-only diagnostic summaries below.

After an interrupted startup or workflow transition, explicit recovery retries the last accepted account and destination request through full native verification.
Only successful verification updates the public account, workflow, query, and search tab and starts a new occurrence.
Failed attempts remain invalid.
An observation from an earlier occurrence still authorizes an action when the same post is selected again; the occurrence in `identity` is bookkeeping for the consumer and gates nothing.
The production guard accepts only `com.facebook.katana` versionName `587.0.0.39.55` and versionCode `707414324`.
It reads current-user installation and both version fields through the existing Phone backend before launch, at operation boundaries, and before touches.
A refused build invalidates the browser for the rest of that Phone session.
Other platforms do not acquire a new version guard.

Native evidence comes from English Facebook on a Pixel 4a, Android 13, at 1080 × 2340 with gesture navigation.
A Galaxy A06 on Android 16 (One UI), at 720 × 1600 with three-button navigation, is read offline from 78 captured screens; it has no live run yet.
Unicode content and display names are preserved.
Other devices, interface languages, and builds have no support claim; [COMPATIBILITY.md](../COMPATIBILITY.md) lists the pinned build and both phones.
The build pin does not disable updates, install an APK, or downgrade the app.

An unavailable detail caption invalidates browsing and receives no reading or source-return credit.
Explicit recovery can leave the captured native post detail through its exposed, uniquely owned Close/title/Search toolbar.
The toolbar must belong to a static viewport layout outside authored scrolling content, and a fresh native read must preserve its title, geometry, and unique Close control.
Recovery performs one checked Close, verifies the parent context, rechecks the canonical own-profile reference, and starts a new occurrence.
Missing or unsafe ownership, uncertain input, failed return, and detail recurrence stop without another Close or Android Back fallback.
Physical Close recovery acceptance remains pending; the passing captured replay uses a labeled synthetic continuation.

Dedicated Reels recognizes the captured single-photo layout separately from video.
Native Photo geometry, pager ancestry, creator/avatar ownership, caption and action rail must agree with a supported captured layout, including the captured counterless variants.
Mixed video/Photo ownership, galleries, and malformed Photo geometry remain unsupported.
The observation exposes image media with a distinct content identity; caption completeness stays unknown and Photo caption expansion is unavailable.
Session 19 accepts native Photo selection, source-owned image identification, availability accounting, source-bound link/return and independent advancement.
Screenshot availability/review is waived; this acceptance supplies no successful capture or complete caption reading.

Inline Home inspection permits one adjacent forward hour-label refresh while preserving author, audience, source text, geometry, and return checks.
Backward refresh and other header changes refuse.
An externally covered Reel retains only unobservable identity for bounded no-input observation waits; covered controls remain unavailable.

The captured native `Are you still watching?` prompt blocks Reel observation, media capture, and gestures until its explicit `Continue watching` control is safely resolved.
The browser requires three stable target samples plus a fresh check, taps once, then verifies stable prompt clearance and the unchanged source.
Malformed ancestry, covering layers, source changes, uncertain input, cancellation, or deadline expiry refuse without a repeated tap.
Offline and compatibility gates pass; exact native clearance remains uncredited in the [playback-confirmation record](handoffs/2026-11-29-facebook-continue-watching.md).

Native Reel creators can expose a privacy-setting profile label or a verified profile label.
The verified role requires a matching avatar owner and native control geometry; verification does not reveal audience, username, or stable account identity.
Verified creators with clipped author geometry remain unavailable, while previously supported privacy-label clipping behavior remains unchanged.

## Diagnostic Comment candidate selection

The local [candidate diagnostic](handoffs/2026-12-01-facebook-comment-candidate.md) records a unique enabled source-owned native Comment unavailable when its parsed Control is exactly the bottom-only viewport crop and the exposed portion is uncovered.
It grants no tap authority to that crop.
The existing single-photo framing predicate runs next; unsupported media-empty sources are skipped through at most four public advances.
Malformed, ambiguous, disabled, foreign, otherwise clipped or visibly covered ownership refuses.
Fully exposed Comment eligibility, production framing and comments Close remain unchanged.
The runner preserves the first selection or inspection exception and permits at most two read-only inventories only with a completed strict foreground/PID sample, fresh lifecycle guards and unchanged dimensions.
An incomplete sample cannot supply that anchor; no further input follows failure before checked cleanup/Gboard.
The reviewed native sequence permits one inspection, zero comment scrolls, at most eight entry scrolls and 300/330-second operation/session bounds.
Preparation continuations remain explicitly simulated.
The sole actual 42.405-second native run accepts public Home inspection through an already-exposed Comment, five visible comments, native Close at viewport top 136 and exact original-occurrence return, with successful cleanup/Gboard.
Its 26-XML terminal replay invents no responses or return; native entry framing, bottom-clipped preselection and the historical inset Close remain unexercised.
Step 51 subsequently accepted one source-preserving entry scroll and exact source return; no further candidate-seeking run is required.

## Ownership and enrollment

The caller checks controller reservations and holds its existing account lock and `phone_interaction.locks.device_lock(serial)` before connecting.
Use one Phone with a deadline and cancellation callback.
Check `Phone.close()` before releasing either lock.
The reusable capture context in `scripts/lab/facebook_capture.py`, on the shared `scripts/lab/pinned_capture.py`, implements this lifecycle and records cleanup outcomes.
Pass it the shared `partial(check_reservations, databases=config.reservation_databases)` from `scripts/lab/controller_reservations.py` as its `reservation_check`, which refuses a phone that a controller has enabled a persona or queued a job for.
The same module's `LocalConfig` reads the serial, lock paths, and reservation databases from an ignored local JSON file, as described in [Reddit device runs](reddit-operations.md#device-runs).
Enrolled account references remain in ignored local orchestration.

Enroll through the native own-profile tab, More profile settings, and the Your profile link section of Profile Settings.
The captured canonical URL identifies the expected account; an optional display name adds a check.
Display names and opaque `/share/` tokens cannot establish account identity.
Startup and recovery repeat this native verification.
A browser's first start stops Facebook before launching it, so Home opens at its head rather than where another session left it; later starts, at a workflow switch or a recovery, launch the Facebook it already runs.
Leaving verified Profile Settings uses one unique usable native Back control.
The return must show the own profile, match the optional expected display name, and reach stable Home before account verification is committed.
A reversal to Settings or another context stops this return before further input; an uncertain tap is never retried.
Home requires a loaded post, recognized empty state, or visible evidence from a recognized feed module and must settle across three equal interpreted snapshots before its own-profile tab is used.
Module-only readiness does not supply post attribution; initial framing must still reach an observable post through verified movement.
A recognized native photo viewer is dismissed through Back before enrollment checks.

```python
from taktik.core.social_media.facebook.services.browsing import (
    FacebookAccount,
    FacebookBrowser,
)

account = FacebookAccount(expected_profile_url, expected_display_name)
browser = FacebookBrowser(phone, {"home", "search", "reels"})
browser.start(account, "home")
observation = browser.observe()
browser.advance()
browser.transition("search", target="astronomy", search_tab="reels")
```

`FacebookBrowser.connect(serial, workflows)` validates the workflows before it opens the Phone, matching the other platform adapters.
`start` also accepts the canonical profile URL in place of a `FacebookAccount`; display names and share tokens still refuse before launch.

`resume()` continues after a refusal without repeating account verification.
It is available only when the failed operation reported a known outcome, and it succeeds only by observing the same selected post, unmoved, in the expected context.
That observation proves the screen is where verified browsing left it, so the account stays verified and a new occurrence begins.
The observation made before the refusal still names that post and can be acted on.
An unknown outcome, a moved or missing post, or any other context refuses, and `recover()` remains the only way forward.

Posts is the default search category in the interface.
The inspected account currently exposes All, Reels, People, Groups, Events, Pages, and Marketplace, without Posts.
Requesting Posts therefore fails as unsupported and receives no success credit.
Mixed All results are never returned as browsable posts.
An arbitrary query can still return suggested content; this is not evidence of an empty result.
Search startup waits for interpreted results while retaining the exact query and category.
Facebook may redisplay a submitted query in different letter case, so the results and later context checks accept a case-only difference while typing readback stays exact.
Search typing disables simulated typos and may refocus once after an exact focus-loss refusal.
Continuation requires a fresh native Search entry, a nonempty matching query prefix, and its native Clear text control.
The shared Phone continuation requires a scoped field and unchanged text before refocus and every remaining chunk; it never clears the retained prefix.
At most eight reads may wait for the captured transient refocus window to clear.
Changed text/context, unresolved focus or ambiguity, uncertain typing, version drift, and lifecycle interruptions refuse without submission.
Exact full-query readback and a fresh native Search/version check are required before Enter.
The final native snapshot must also expose a focused, usable scoped field under the same window, geometry, and overlay rules used for typing.
Step 41 native reentry verifies prefix/refocus recovery and exact full astronomy query readback.
Captured Reel result surfaces permit scrolling across the grid while nested action controls remain excluded.
Leaving Search entry uses its unique visible native Back control and requires an observed Home return before account revalidation continues.
Missing or ambiguous Back controls refuse without an Android-key fallback.
The tap must succeed, and Home must appear within eight no-input reads; uncertain input or a failed return stops navigation without retry.
If Home changes to another context before its stable-state check completes, navigation refuses without another exit input.

## Observation and action contracts

`username` remains empty when Facebook exposes only a display name.
`author_display_name` carries that name, while author URL and native ID remain unknown unless native evidence supplies them.
Session occurrence identity, content fingerprints, author identity, and native post IDs are separate.
Native links never replace the local occurrence key.
Opaque Share links can populate `post_url` while leaving `native_post_id` unknown.

Stationary observation cannot silently select another post.
An action requires an observation of the selected post.
The browser rereads the screen and compares the post's public content key with the observation's `source_key`; neither the occurrence nor the browser session that made the observation is compared.
An observation of another post discards that one action with "The Facebook decision does not refer to the current post.", sends no input, and leaves browsing valid.
Two posts with the same content key cannot be told apart.
After `read_more` reveals an inline photo, the browser keeps publishing the original key, so the observation made before it still names the post.
While that binding exists, any failed operation discards it and requires recovery, an unsupported action included.
The one exception is a refusal about another post, either a discarded decision or an `observe(previous=...)` mismatch: it sends no input and keeps the binding.
Recovery rechecks the account and establishes a new occurrence.
Incomplete cards may supply navigation evidence without supplying an observable author or post.
Captured Reels suggestion trays are separate navigation modules: their native creator labels and geometry can prove movement, while the tray never becomes a post observation.
Large native tile surfaces permit scrolling, and nested Hide buttons remain excluded.
Inline recommendation prompts remain separate from captions and detail-page context; their feedback controls are excluded from gestures.
The captured prompt title and adjacent Close control also identify the prompt while its recommendation buttons are still below the viewport and absent from the hierarchy.
The no-progress limit is eight attempts and the total advance limit is 32 gestures, also bounded by Phone cancellation and deadline.
Home drags retain source-header evidence above the native scroll-container boundary and external top overlays until later content can supply movement anchors.
The boundary accounts for collapsible Home chrome, and requested travel respects Phone's shared minimum controlled-drag distance.
Normal feed scrolling derives its minimum clear region height from that shared travel minimum and the requested travel ratio.
Once a controlled drag can no longer keep the header of a photo post too tall for the screen, the drag keeps the counts and actions closing its card instead (see Reading across phones).
Short corridors retain all control, panorama, overlay, viewport, and width exclusions; a prepared path still requires independent native movement and successor evidence.
When a photo or inline Reel post's header leaves the screen, its uniquely identified visible caption and native media geometry can retain navigation evidence.
Short nonempty captions remain eligible in that native body structure, but movement still requires two independently moving physical anchors unless the existing long-caption exception applies.
A long body caption crossing the exact unchanged feed-top edge may retain movement evidence when its bottom moves with intact native media from the same body.
This exception requires a sole caption/media body in the reference and the same two-span body afterward, so it cannot bypass lost or changed recommendation evidence.
Matching text and horizontal bounds, stable viewport/overlays/dimensions, and independent media movement are required; clipping alone never proves scrolling.
Body tracking requires the caption's native interactive ViewGroup role so nearby noninteractive audience metadata cannot become a competing caption.
The same physical geometry exposed through both a post and its body module counts only once.
The captured inline Reel layout permits a native translation row between the caption and media.
Known author, audience, and timestamp evidence remains attached across header loss, and conflicting evidence refuses continuation.
Native Meta AI modules can bridge Home movement only while their identifying title is visible and their controls retain the captured layout.
Visible Facebook Plus modules likewise require their identifying title and native media/control layout; hidden labels supply no movement evidence.
Captured Meta Verified subscription promotions require their visible title, exact disclosure, native noninteractive containers, scoped controls, and ordered offer geometry.
Native 360-photo quick menus require the captured Save 360 photo / Report photo pair alongside the existing quick-menu controls before Copy link navigation.
That signature grants no 360-photo Save-state support or image-capture capability.
A fully visible native flat feedback prompt can supplement post-body movement only within the existing caption/media identity and retained owner.
Its strict title/Close/action hierarchy and noninteractive native containers grant no caption attribution, action target, or gesture surface.
Their local navigation identity retains the displayed account name and offer; changed evidence breaks continuity.
These modules supply no post attribution, engagement targets, or additional touch surfaces.
Wrapped native interest prompts keep their title and feedback labels separate from authored captions when native ownership, control roles, ancestry, and geometry match.
The wrapped title/Close fragment is recognized before feedback actions appear only when both controls and their module clip at the native feed container's bottom boundary.
Two empty feedback slots may also identify that clipped fragment when their exact noninteractive nested structure aligns below the native title/Close header and ends at the same feed boundary.
Authored lookalike wording outside the recognized prompt remains part of the caption.
Panoramic-photo rendering layers and their native compass remain inside one excluded media surface.
After the author header disappears, a unique native Share footer can preserve container recognition without author attribution or movement credit.
Navigation still requires independent visible anchors, and an invalid present header cannot use that fallback.
Unchanged screens consume the existing no-progress budget; a successful gesture alone never proves movement.

A native Reel comment preview can shift the author row before two anonymous parent bounds update.
The captured mismatch supplies pending source evidence only: its author is not a usable control, the post is not observable, and gestures are refused.
Stationary observation, initial framing, and pager verification may take at most eight read-only samples for the same source and bounds to regain fully exposed author geometry.
Persistent clipping, changed identity, ambiguity, overlays, version drift, foreground loss, or interruption invalidate the operation.
The normal ancestor-containment rule still governs every successful observation and author target.

Collapsed Reel captions often expose an accessibility description longer than the rendered caption.
Reel expansion is verified by caption-button height growth or a newly visible publication-date sibling inside the caption container as that container grows upward.
The latter supports short captions whose button height does not change.
Publication metadata must be native, visible, noninteractive, and scoped to the same source; existing metadata or a position shift alone cannot establish expansion.
Absolute dates and relative-age labels remain metadata and do not establish visible-text completeness.
That description is recorded separately and never establishes complete reading.
Caption expansion can be verified while text completeness remains unknown.
Explicit media inspection captures the visible source region with its crop and partial-visibility metadata; native video letterboxing may remain inside that source region.
Comment sheets with a native Close at the top of their short header return through that control after a fresh comments-context check.
Once that header is observed, lost, unusable, or ambiguous Close controls refuse without an Android-key fallback.
Authored comment text saying Close is not a header exit target.
The separately captured comments layout without a Close header retains its checked Android Back return.
Both return paths still require the original source occurrence before any inspection report is credited; uncertain input stops without retry.
Native paint layers cannot supply movement evidence or qualify covered media for capture.
The captured inline Reel tail can retain navigation after its caption disappears, using its native media, sound control, and counted five-button footer.
All three landmarks must translate together without media resizing or clipping; footer motion alone is insufficient.
A following Facebook Plus module can provide separate navigation evidence when its native title is partially visible at the bottom viewport edge and its header controls remain fully visible.
That partial title remains unreadable and supplies no post or inspection credit.
The captured native 360-photo container is recognized only with its exact child signature, post ownership, and valid visible ancestor geometry.
Its interactive panorama is excluded from feed gestures and remains unavailable for image capture.
Media visibility and crop geometry are checked before and after every screenshot.
The shared Phone reader fully decodes native capture data and disables the ADB client's generated black-image fallback.
Capture reads may retry at most three times within the Phone deadline and cancellation checks; exhausted failures receive no image credit.
Actual encoded black screenshots remain valid images and are not rejected by a pixel-color heuristic.
Captured Home albums expose native zero-based inspection indices and an explicit total count in `post_context`.
Only explicitly numbered, visible members are capturable; missing members and conflicting totals remain unavailable.
Those validated photo tiles can supply feed drag surfaces while nested controls remain excluded.
Album controls and count overlays do not enter authored text or change source identity as more tiles appear.
This supports visible source crops; full gallery traversal remains unverified.
`inspect(observation, index=0, max_scrolls=1)` optionally makes at most one controlled upward scroll to frame a bottom-clipped Home album member.
The default `max_scrolls=0` preserves capture at the existing visible geometry.
Framing uses the native feed's safe surfaces and exclusions, retains the author header, and requires independently measured motion with the same source and numbered media ownership.
The original public occurrence remains selected, while its crop geometry may change.
Reports record the requested bound, performed framing scrolls and measured movement separately from the resulting visible crop and `partial` flag.
Insufficient exposure, unavailable framing and gallery actionability remain separate outcomes; framing never establishes gallery entry, traversal or return.
`inspect_thread(observation, max_scrolls=0, max_entry_scrolls=4)` optionally frames a bottom-clipped single-photo Home source before opening its own Comment control.
`max_entry_scrolls` accepts integers from zero through eight and defaults to zero, preserving inspection at the current geometry.
Its budget is separate from `max_scrolls`, which continues to limit scrolling inside comments.
Entry framing retains the original occurrence and complete author, publication metadata and caption through independently verified ordinary scrolls.
Albums, shared posts, incomplete headers, changed ownership, source covers and insufficient header clearance refuse framing.
A uniquely identified Comment clipped only at the viewport bottom can consume another entry scroll while budget and header clearance remain.
Ambiguous geometry and other clipping refuse, and an eligible target changing during the final fresh sample does not restart framing.
The fresh Comment must be fully exposed, enabled through its native ancestry and free of overlapping independent actions.
Opt-in framing clears previously retained reports and media frames; a successful report adds `entry_scrolls`, `entry_movements` and `entry_requested` alongside the existing comment `scrolls` and incomplete-result fields.
Captured public replays support four source-retaining movements, while their comments response and return are simulated.
Native source-preserving entry framing is accepted at Step51's captured single-photo one-scroll scope, after Step50 accepted exposed-Comment inspection with zero entry scrolls.
The diagnostic supports `--require-framing` to skip already-exposed Comments through at most four public advances and select only existing supported photo-framing sources.
That explicit acceptance mode requires one through eight entry scrolls and exact original-occurrence return from its sole public inspection; default diagnostic behavior still accepts exposed Comments.
Step51's native operation independently measured minus336.0 pixels, read four comments with zero comment scrolls and returned to the exact original occurrence.
Its complete terminal replay preserves all 27 actual XML bytes; bottom-clipped Comment recurrence and the historical inset Close147 remain physically unexercised.
Preparation replays and simulated continuations retain their separate nonphysical scopes.
The existing comments Close geometry is unchanged.
Profile, detail, and comment visits must return to the original occurrence.
Comments retain separate attribution and bounded, incomplete-result reporting.
Captured Home captions can expand in place.
That path reads only fully visible text, keeps the source author in view during bounded traversal, then taps the native caption to collapse and verifies the original content identity.
When embedded controls are present, collapse uses only the top 32 pixels of a nonblank native leading region above every competing control.
The first text row and native caption top must be visible; a blank first line or clipped top refuses collapse input.
Whitespace beside or below hashtag bounds, and lower leading text rows above those bounds, are not safe collapse targets.
Caption descendants must retain contained, exposed, enabled geometry; unknown geometry and ambiguous targets refuse before collapse input.
The final expanded post must remain identical, and source return must be verified before the inspection receives credit.
A newly revealed full-width link can leave no safe collapse column even when expansion was eligible.
When the unchanged expanded post has no safe collapse target, `read_more` raises `Status.UNSUPPORTED`, invalidates browsing, and returns no inspection report or source-return credit.
Callers may explicitly recover through account verification to begin a new occurrence; an observation of the abandoned post authorizes nothing unless that post is selected again.
Changed source evidence and a computed collapse region outside its target remain failures.
Stable layouts with unknown descendant geometry can also lack a safe region and remain unsupported.
A clipped expanded body remains incomplete even when accessibility exposes its full string.

`post_context["available_engagement_actions"]` lists the engagements whose native entry control is observed on the source.
Like is listed only for one Like control in the known unreacted state.
Save and Not interested are listed for one More options control, and Follow and Unfollow for a safe author control.
Their saved, feedback and relationship state stays unknown until the menu or profile opens, so a listed action can still be a verified no-op or refuse.
Like, Save, and Follow setters require known native states, verify no-ops, and verify outcomes after one attempt.
Use `saved_state(observation)` and `following_state(observation)` to read those relationships through their native menu/profile before a reversible validation round trip.
The Reel Save rail reports a count and does not distinguish saved from unsaved.
Save therefore uses the source menu's explicit Save reel/Unsave reel action, handles the collection sheet, and reopens the menu to verify the result.
Home Save uses the quick menu's explicit Save post/Unsave post state.
The native Home Copy link entry is one level deeper under More options.
Both paths verify source return even when Home chrome is collapsed.
Follow uses the selected author's native primary profile action row.
Profile entry refreshes the selected occurrence and excludes neighboring input controls from the author target, including overlapping Reel audio/location controls.
A fully covered author is unavailable and receives no tap.
Relationship reads require three consecutive explicit states because the profile can briefly show stale Follow text after a successful change.
Setters recheck the relationship after returning to the source and reopening the same profile, without repeating the mutation.
If a reopened profile settles to stale relationship text, verification may revisit that profile up to eight times, checking the original source on every return.
Unfollow uses the selected Unfollow option in the native In your Feed sheet and verifies the relationship and original source afterward.
The captured Page Follow Settings sheet instead supplies a direct Unfollow button; that path verifies the returned profile relationship.
Both Unfollow sheets must settle across three matching control, overlay, and viewport snapshots before the single tap uses the final target geometry.
After the In your Feed sheet confirms selected Unfollow, an uncertain Back acknowledgement can be reconciled only through a fresh same-author profile with three settled off-state reads.
The return to the original source and reopened-profile verification are still required; neither Back nor Unfollow is repeated.
An unsettled or disappeared target refuses before mutation.
Other reactions, ambiguous authors, friendship controls, Page Like, and uncertain transport never authorize a blind retry.
The feedback implementation accepts only the exact Not interested action and a native receipt.
Live feedback validation requires an evidenced Undo path before it can receive round-trip credit.
Step 54 waives that release acceptance gate, not these implementation guards or the evidence needed to claim an actual round trip.
`ActionResult.advanced` requires a separately observed successor.
Unknown outcomes after mutation raise `Status.UNCERTAIN` and invalidate browsing.
Cancellation and deadline exceptions retain their original types.
`undo_feedback(observation)` requires the retained action, its selected successor, and a still-visible native Undo receipt.
It restores the source as a new occurrence and does not credit a forward advance.

Native Copy link uses a fresh Android clipboard receipt, including the first-copy introduction when present.
Old clipboard contents, arbitrary toast text, and obscured receipts cannot supply link evidence.
Initial and expanded post menus require three stable samples within eight reads before action.
Settling permits a common vertical translation, or independent vertical row movement when all text belongs to one control and moves with it.
Rows must retain their order, sizes, horizontal geometry, and disjoint bounds; standalone text prevents the additional reflow path.
Changed labels, selection, text, geometry within a row, viewport, or clipboard evidence stop the operation.
When an external notification obscures a previously identified menu, readiness waits without input for clearance and requires three stable uncovered samples within each eight-read pass.
The last uncovered menu remains the reference; only control clipping and span visibility explained by the actual overlay geometry may differ while covered.
Other observed changes refuse immediately, and an initially obscured menu without an uncovered reference remains refused.
A notification wholly outside an intact native menu sheet may seed that same bounded wait from the complete observed menu.
The sheet's native ownership, ancestry, visibility, and geometry must be proven; unknown or intersecting geometry refuses.
The notification still must clear before three stable samples and the final target refresh permit any menu action.
The final refresh preserves the selected action geometry, source identity, foreground/version checks, cancellation, and the Phone deadline.
The action uses the settled bounds after a strict immediate refresh; uncertain actions are never retried.

Reel caption expansion excludes competing clickable native controls across the current Facebook window, including embedded hashtags and controls outside the Reel card.
Unknown target geometry or an insufficient free touch area makes expansion unavailable before input.
Successful expansion still requires the same source and native expansion evidence; accessibility text alone does not establish visible completeness.

Home return and startup tolerate a temporarily absent Facebook window only through bounded read-only readiness checks.
The reader excludes the system bars from the app content viewport; [Reading across phones](#reading-across-phones) says how it finds them.
A status-bar background inside Facebook's window counts only when its direct-window ancestry, standard Android ID, leaf View class, noninteractive state, and top-edge geometry match the captured layout.
Other overlays and malformed status-bar variants remain unsupported; recognizing a bar supplies no loaded-post or account evidence.
Every check verifies foreground, and navigation still requires settled Home and canonical account evidence.
Ambiguous windows and absent windows during ordinary source observation remain refusals.
When an external overlay makes one otherwise matching stationary post unobservable, observation performs at most eight read-only checks for clearance.
It requires unchanged source identity, bounds, and browsing context on every check and a fresh observable match before returning.
Persistent obstruction, ambiguity, source loss, foreground loss, and obscuring clipboard receipts remain refusals.
Clipboard receipts are excluded from this waiting path so Copy link cannot hide changed receipt evidence.

## Reading across phones

The reader takes its layout from signals that hold on both tested phones and on both account layouts they show, never from a per-device table.
Heights are measured as shares of the screen width, so density and screen size need no adjustment.

The status and navigation bars are System UI windows that are full width, anchored to the top or bottom edge, and shorter than a quarter of the width.
On Android 16 Facebook draws edge to edge, so those windows are the only evidence of the bars; on the Pixel an in-window bar background can also say where the status bar ends.
The window viewport is inset by both bars, scroll regions lose the parts the bars cover, and bar windows are never overlays.
Any other window over the viewport, such as a keyboard or a heads-up notification, is still an overlay.
The notification shade is the one full-display System UI window holding a full-display notification panel, whichever bars stay drawn beside it.
The blank startup shell needs a status bar from either source, and its only other windows may be bars.

Facebook's top bar is the full-width strip, shorter than a quarter of the width, that holds a control, lies outside the page's lists, and starts at the top of its page or of the viewport.
Home and Reels read their content between its bottom and the top of the tab row.
Its wrapper class and its buttons differ between accounts: one has Menu and "Search Facebook", another no Menu and "Search".
Search starts from the top-bar control, above the content viewport, labelled "Search" or starting with "Search ".
The account menu is the header drawer on one account and the page under a selected Menu tab on another.
Any other clickable layer, or a second page beside the top bar, is refused.

The engagement bar is a Comment button, labelled "Comment" or "Comment, …", beside the Share button.
Comments open through the comment count: inside the Comment button on one layout, in a counts row above a plain "Comment" button on another.
A plain "Comment" button opens the composer with the keyboard and is never the comments entry.
A comment is the clickable author button named like its avatar and the one passive text button, anywhere in the avatar's row, side by side or nested in a bubble.
A profile's name lies above its action row, the first top cell whose controls are all profile actions, with or without a biography between.

A photo post can be too tall for the screen to show its header beside a successor, as most photo posts are on the Galaxy A06.
Its card closes with a counts row, one labelled row or one labelled button per count, directly above the action row with the Share button.
That tail is keyed by the counts' text and owned by the post read from the same card while its header is there; once the header has gone it carries the post's identity, so its rows moving together prove the feed moved.
Home drags keep the source's header and body while a controlled drag can keep them, and then keep the tail instead, so a tall post is passed at the normal step.
A different author, audience, timestamp or caption read over the same tail refuses continuation, and changed counts prove nothing.
Cards with a Reel or video are left out: playing media can change height and carry the rows below it without a scroll.
A caption sits on its media within bounds rounding, as the Galaxy A06 lays it out a pixel above, so a post's body keeps proving movement after its header has left the top.
A post entering at the viewport bottom is read a field at a time: its name, then its audience, then its caption.
Across one swipe it remains the same post while it only fills fields the earlier read had not reached, so the name and audience it already showed prove movement as its caption appears.
A changed author, audience or caption makes it another post, which proves nothing.

A Facebook window whose content extends past the window's own bounds is still sliding and reads as `window_moving`; Home return waits for it, and Profile Settings must read the same twice before its first scroll.
A window made only of text-handle views belongs to the focused field: the reader and the text-field resolver ignore it, and taps on the field avoid it.

## Captures and validation

Raw XML, screenshots, account enrollment, and device-specific scripts stay under ignored `tests/smoke/facebook/` storage.
Capture records contain the Git revision, source file hashes, operation sequence, dimensions, app metadata, cleanup result, and a separate visual-review status.
Versioned XML fixtures are anonymized and carry SHA-256 integrity manifests.
Synthetic fixture changes in tests are explicitly constructed as variants and do not establish physical support.
Native screenshot review is separate from XML/replay checks.
Under Step 54, screenshot availability and review are optional acceptance evidence, including protected checkpoints and Photo image artifacts.
Remaining functional predicates still require native behavior evidence, and an unobserved capture cannot receive image-success credit.
Suggested Pages, People you may know, and Suggested for you group headers can provide scoped Home movement evidence without becoming posts.
Group cards and Join/Remove controls remain excluded from gestures; this does not add Group workflows or actions.
Anonymous recommendation controls remain excluded from scrolling, including after a Page header clips.
Partly parent-clipped recommendation controls retain their visible touch area as a scroll exclusion without becoming eligible action targets.
Unknown control or ancestor geometry blocks scrolling; hidden or wholly clipped cards provide no touch surface.
Large native People-card portraits can provide gesture surfaces only with matching card identity; profile-name and social-action controls remain excluded.
Some native Reel windows carry Android's `SECURE` flag and produce no screenshot data.
The strict capture path refuses those results.
The device-specific soak runner can record such failures as unavailable only with explicit current native policy evidence; it preserves XML without substituting it for visual evidence and keeps the final coverage result incomplete.
That unchanged strict runner behavior and all historical results remain intact; the release report applies the screenshot waiver separately so unavailable capture no longer blocks milestone 7.

`scripts/eval/facebook_validation.py` separates candidates, eligible opportunities, attempts, verified successes, unavailable cases, uncertainty, and restoration failures.
Its reusable caption, media, link, profile, and comment checks verify source return before crediting results.
Shared inspection reports retain the inspected `shared_post` snapshot and record current visibility after the outer-profile return in `restored_shared_post`.
A boolean `metadata_complete` change alone may reflect restored Home tabs clipping unchanged metadata; every other shared field must remain exactly equal.
Complete shared credit uses the source-bound inspection snapshot and still requires an independently verified successor.
Caption and comment reports must stay within the requested scroll bounds and preserve consistent completeness and stopping evidence.
Caption `reading_viewports` records the minimum number of sampled views needed to read every complete native text span, separately from scroll count.
Long-caption credit also requires `text_exceeds_viewport`: fully visible text spans aligned by verified movement must consistently exceed one native viewport.
A short caption scrolled into view or sampled across multiple positions receives expansion credit only.
Incomplete text and inconsistent native span or viewport geometry cannot establish long-caption coverage.
Media credit requires decoded frames matching the native crop, and empty comment visits receive no comment-coverage credit.
Its soak evaluation requires feature evidence as well as three elapsed hours.
The current device-specific mixed runner additionally requires verified advancement from a Photo in dedicated Reels and a source-bound image capture there.
Home image coverage cannot satisfy either Photo requirement.
Targeted checks cannot rewrite an earlier failed soak result.
Those are the existing evaluator/runner requirements, not the revised release scope.
The final scope waives `long_caption`, `search_posts`, gallery, no-results and Sponsored checks, in addition to the earlier feedback and screenshot waivers.
Dedicated-Reels Photo and complete shared inspection are separately accepted in sessions 19 and 32.
The final reconciliation preserves strict evaluator outcomes and historical unavailable evidence, with no missing unwaived native categories.

```bash
python -m pytest -o addopts='' -q \
  tests/unit/shared tests/unit/social_media/facebook tests/unit/social_media/x \
  tests/unit/social_media/instagram/services tests/unit/social_media/tiktok/services \
  tests/unit/scripts/build tests/unit/scripts/eval tests/unit/scripts/lab/test_facebook*.py \
  tests/unit/test_package_metadata.py tests/unit/test_package_requirements.py
python scripts/audits/audit_tree_layout.py
python -m build --no-isolation
python scripts/build/verify_browsing_distribution.py dist/*.whl dist/*.tar.gz
```

After selecting the native Home tab, the browser waits for a recognized Home/feed frame before another interaction.
The wait allows at most eight reads and never repeats the tab tap.
Unsupported transition frames remain untrusted; successful return still requires settled Home and canonical account verification.
A persistent unsupported frame, lost foreground, cancellation, or deadline stops the operation.

Run compatibility checks on Python 3.10 and 3.14.
The browsing workflow includes Facebook source and pin constants in source-distribution and wheel verification.
See [the implementation checklist](facebook-checklist.md) for outstanding evidence and capability gaps.

Stories, standalone Groups/Feeds workflows, Marketplace, publishing, commenting, messages, friendship changes, non-Like reactions, and Persona Engine integration remain outside this extension.

Home parent-caption expansion requires a safe native region and taps only inside it.
A sole direct native more control may share the expansion intent; other competing descendants retain strict geometry checks, and final collapse checks remain unchanged.

Captured inset shared posts keep outer author, destination, commentary, and metadata separate from `post_context.shared_post` attribution, destination, authored text, and disclosures.
Unknown embedded URLs, profile references, and post IDs remain unknown.
Native clipped or collapsed text remains incomplete; an accessible description does not establish complete visible reading.

`read_more` returns outer commentary in its existing fields and shared text in a separate `shared_post` inspection report bound to the same `source_key`.
For an already complete outer caption, it can reframe the shared body within the current feed up to the requested scroll bound.
Every step requires independently verified movement, unchanged outer and embedded attribution, preservation of any already-known embedded body, and a visible outer author.
When the shared card's top reaches or already sits at its verified native scroll-container top, the card top stays at that boundary.
The author top, at or below the card top, translates exactly with the independently established movement or stops at that boundary once the movement carries it past.
The container, viewport, overlays, and scroll regions must remain unchanged, while the author bottom, card bottom, and both inset edges must translate exactly with that movement.
This captured exception supplies no movement or successor evidence itself and does not permit owner-relative reflow or a clipped top leaving the boundary.
A card or inset bottom already clipped at the container's lower boundary may rise by at most the established movement.
The browser retains the same occurrence through its own verified framing and rechecks that occurrence before returning the report.
It stops incomplete at the scroll bound or the outer-header retention limit.
Home advance needs no visible outer author, because it only moves past the card and never attributes or acts on it.
Scrolling under the feed top recycles the outer name row first, then the post menu, then the metadata.
While the profile picture still sits at the verified scroll-container top, the card keeps its parse with an unknown outer destination and stays unobservable.
That clipped header may hold only the picture, metadata, post menu, and Hide post, and the picture must name the menu's author.
Like a native post body, the verified inset supplies navigation evidence that survives the outer header leaving the hierarchy: its embedded header controls, metadata, and body text must translate together.
The outer author and metadata stay attached while the post menu remains and carry forward only through verified movement.
Recycling the embedded name row ends that evidence, so Home drags keep the source's inset landmarks below the header floor, as for a native post body, until later content supplies movement anchors.
A different outer owner, changed embedded identity or body, or an ambiguous, foreign, or detached inset refuses continuation.
An embedded native more marker stops with `expansion_unavailable`; uncaptured embedded expansion, external Shared Link visits, and nested-page return layouts remain unavailable.

Embedded author, destination, disclosure, link, Buy, and other clickable controls stay excluded from gestures and outer-post actions.
Only an owned preview made wholly of unnamed leaf ImageView tiles provides an embedded drag surface: one image, a pair, or a collage spanning the inset's width, with native ancestry, role, visibility, containment, disjoint tiles, and at least 95% tile coverage.
Unknown or foreign control geometry blocks scrolling, and ambiguous nested attribution cannot create an observable embedded or flattened outer post.
These preview surfaces do not add embedded media-opening or purchase actions.

The shared-post evaluator checks inspection against the final verified source while preserving initial attribution and any already-known body.
It records `shared_post_browsing` only after the outer-author profile visit returns to that occurrence and public advancement verifies a successor.
The required `shared_post` category additionally requires complete source-bound embedded text and metadata.
A capture callback can save the complete inspected source before the profile visit; its source is rechecked afterward, and screenshot review remains separate.
Targeted evidence cannot rewrite the historical three-hour `coverage_incomplete` result.
