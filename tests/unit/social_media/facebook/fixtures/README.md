# Facebook native XML fixtures

These anonymized hierarchies originate from native captures of Facebook `587.0.0.39.55` (`707414324`) at 1080 × 2340 with English chrome.
The integrity manifest records the original capture hash and anonymized fixture hash.
Account references, author names, and selected content are replaced with fixture values; unrelated system notification windows are removed.
Native geometry and hierarchy are retained, but substituted text does not establish pixel visibility.
Screenshots and device-specific metadata remain in ignored local capture storage.

The fixtures cover Home, collapsed Home, account enrollment, a native detail page, an author profile, comments, dedicated Reels, caption expansion, a Reel menu, search entry, mixed All results, and Reels results.
Further native captures cover image-only Home movement, pressed/unpressed Like, Save/Unsave menu states and the collection sheet, a creator's primary Follow/Following row, native follow settings, the first-copy introduction, and an opaque Android clipboard receipt.
Search captures also include the selected Reels category before results load and result cards with native verified-creator badges.
The Page Follow Settings capture supplies a direct Unfollow action, separately from the In your Feed selection sheet.
Separate opening and settled Page sheet captures preserve the native animation that moved Unfollow above an already sampled tap.
The Reel author-overlap capture and native metadata sheet preserve an audio/location button that overlaps the profile target, including when that button has no own label.
The Reel comment sheet lacks a labeled Close control and includes a commenter with an unseen-story avatar label; its replay returns through Android Back.
Home captures include the quick menu, its expanded options level, and an album before and after another photo tile appears.
The album count overlay is separate from authored text, and native Photo indices remain stable as tiles appear.
Additional captures cover early Home loading, inline Reel playback completion controls, and a native photo viewer used only for startup return.
The native Home Unsave quick menu and image-card transition into a Reels suggestion tray have separate captured fixtures.
Inline caption fixtures separately capture collapse, clipped expansion, full visible expansion, and the collapsed source after scrolling.
A further album capture provides native photo-tile drag surfaces and a nested Unmute control.
An embedded native recommendation prompt has before/after feed captures and remains separate from authored text and detail context.
Separate captures cover that prompt entering below the viewport with its title and Close button present before either recommendation action appears in the hierarchy.
The anchor-loss pair records a source header disappearing before its successor becomes observable; its status-bar window is retained as an obstruction with notification contents removed.
Home traversal tests explicitly synthesize intermediate scroll geometry from that pair; those intermediate frames are not physical captures.
Tests explicitly create additional synthetic variants for ambiguity, stale state, new Reel content, and incompatible builds.
Those variants exercise refusal and navigation logic; they are not additional physical evidence.

A short Reel caption has separate collapsed and expanded captures.
The caption button keeps its height while its parent grows upward and a publication-date sibling appears below it.
The date remains metadata and does not establish caption completeness.
A separate native capture supplies the relative publication label `1 week ago`; tests explicitly construct short-caption variants of relative-date metadata.

A Reel has separate captures before Copy link, with its native clipboard receipt, and with an external notification covering the video after the receipt clears.
The notification window retains its native geometry with anonymized content.
Replay tests explicitly sequence the earlier clear frame after the covered frame to model a transient notification; that clearing order is synthetic.

Nineteen consecutive Home captures follow a photo post through a Meta AI recommendation module and a Reels tray to the next attributed post.
Five further captures preserve the original failed Home traversal as its author header disappears and its caption is clipped.
The final frame contains an offscreen Facebook Plus prompt; it does not establish a visible Plus traversal.
Seven captures from a separate public Home failure preserve an inline Reel with a Hebrew caption and native translation row as its header disappears.
Seven further diagnostic captures establish visible Facebook Plus module movement into a Reels tray.
Those diagnostic frames do not verify entry from the preceding post or arrival at an attributed successor.
The `home-compass` pair captures an attributed panoramic photo loading its native heading control during a public Home advance.
Both its placeholder and loaded variants remain excluded from gestures and image-capture credit.
The inset fixture records a persistent native noninteractive layer within the same panorama, and the rendering pair records its additional full-surface blank layer.
These fixtures broaden native layout recognition without assigning a semantic loading state or providing capture evidence.
Navigation regressions use those native movements, with synthetic variants separately covering hidden titles, overlays, duplicate modules, and changed owner or header evidence.
Body-only photo and inline Reel modules supply movement evidence and never supply post attribution or social targets.

A failed Reels-to-Home return preserves a panorama whose native render layers are shifted two pixels above their owner.
The reader still rejects that geometry.
A later diagnostic captures the same post with matching layer bounds and visible Home chrome.
The Home-readiness regression sequences those two separate captures to model clearance; this clearing sequence is synthetic, not a captured consecutive transition.
A subsequent physical tab-return diagnostic found the settled layout on all twelve reads and did not reproduce the mismatch.

A Home inline Reel has separate native source, quick-menu, and expanded-menu fixtures.
Its quick menu offers `Save reel` and `Report reel`; its expanded menu offers `Copy link`.
The expanded-menu diagnostic returned to the original captured source with one Android Back.
Public link regressions combine these captures with an explicitly synthetic Android clipboard receipt and test unchanged occurrence identity on return.
Quick-menu recognition does not establish support for Save or feedback mutations on this layout.

The short-body pair captures a photo and short caption moving together after the author header disappears.
The public replay stops at the captured boundary without claiming an unseen successor.
Synthetic covering-window variants isolate duplicate representations of one caption and require refusal of that single physical anchor.
The module-startup fixture captures settled Home chrome and a native Reels tray without an observable post.
Its startup replay still verifies the canonical account, and hidden module evidence cannot authorize startup.

A cold-start Home capture includes a shifted native `android:id/statusBarBackground` above an unloaded feed.
The system background retains its native class, noninteractive flags, direct-window ancestry, and geometry.
External system notification windows are removed from the fixture.
Public readiness tests append a separately captured loaded Home fixture in an explicitly synthetic order and still require settlement and canonical account verification.
A later read-only restart probe loaded Home without reproducing the shifted bar, so its clearing sequence is not claimed as physical evidence.

Thirty ordered Home captures follow an inline Reel into Suggested Pages and People you may know, then reach an observable successor.
They combine the public failure and subsequent exploratory traversal within one diagnostic run, including repeated boundary reads.
Page/person names, source/successor names, story names, captions, and audio metadata are anonymized; geometry and anonymous clickable card controls remain intact.
The public replay injects those frames after simulated gestures and uses synthetic startup chrome/account navigation.
It checks movement, attribution, and touch exclusions without claiming physical success for the repaired production gestures.

Nine further fixtures cover a wrapped interest prompt: the original one-drag failure pair and seven consecutive frames from a separate native continuation probe.
The feedback actions are clickable ViewGroups beneath a four-part prompt container, while Close remains a nested Button.
Source, successor, and previous author names and their captions are anonymized.
Public regressions preserve the original source at the failed boundary and separately traverse the probe frames to their captured successor.
Their synthetic startup and gesture injection do not establish success for the repaired production code on the phone.

Twenty Suggested for you fixtures cover the original captionless-photo boundary and a later single-session public failure followed by exploratory group-tray continuation.
They retain Join, Remove, Discover more groups, anonymous card ownership, and native header geometry while anonymizing source/successor/group names and captions.
Eighteen continuation frames include repeated boundary reads; public replay injects them after simulated gestures and never claims uncaptured movement or native production success.
The tray remains non-post navigation content, and every card/control stays outside the emitted gesture path.

The menu-tail pair captures consecutive frames while a Home photo menu opens.
The last More options row begins clipped at the native viewport bottom without a child label, then moves upward with the other rows and exposes its passive matching label.
SystemUI notification text is anonymized; tree structure, geometry, and all non-text attributes remain unchanged.
Public regressions use an existing captured source with synthetic account startup, expanded-menu continuation, clipboard receipt, and source return.
These regressions do not establish physical clearance or source-return acceptance.

The single-parent Reel pair captures an exposed source followed by inline comment-preview geometry after a native comment return.
The creator moves above one passive parent's top bound; its caption remains separate from the comment preview.
Names, caption, comment, and SystemUI notifications are anonymized while native structure and non-text attributes remain intact.
Clearing sequences reuse the earlier exposed frame in a synthetic order and do not establish uninterrupted physical clearance.

The Search prefix series captures initial entry, retained `a` with lost focus, a transient refocus window, a uniquely focused `a`, and native one-character continuation to `as`.
The source is `search-prefix-readiness-1795865367664602792`, with original hashes in the manifest.
Names and notifications are anonymized; native hierarchy, geometry, and non-text attributes remain unchanged.
Full-query completion and altered query/context/lifecycle sequences in the tests are explicitly synthetic and provide no native completion credit.

The initial expanded-menu notification fixture captures a Home menu whose complete native sheet lies below a newly arrived external notification.
Only the notification creator and body are anonymized; all geometry, hierarchy, and non-text attributes remain native.
Tests remove the external notification to model clearance and combine the menu with a synthetic clipboard/source-return sequence.
That continuation grants no physical notification-clearance acceptance.

The playback-confirmation fixture captures a native Reel covered by `Are you still watching?` and its explicit `Continue watching` control after a two-hour soak.
Creator, caption, and notification text are anonymized; native tree, geometry, and non-text attributes remain intact.
The original trace retained the prompt through eight gestures and did not establish a successor.
Offline positive continuations remove that captured layer synthetically and require unchanged-source clearance before observation or advancement credit.
A later diagnostic found a different Reel without the prompt and supplies no native dismissal evidence.

The paid-partnership fixture captures a native disclosure row below the authored caption, with creator and overlapping comment-preview metadata kept separate.
Creator, partner display text, caption, preview authors, audio metadata, and notification content are anonymized; native hierarchy and non-text attributes remain unchanged.
The partner is retained only in the disclosure string and does not establish an account identity or profile link.
The public pager regression uses a separate captured Reel as a synthetic successor and provides no physical transition or screenshot-quality claim.
Removing the row is an explicitly synthetic absence check and never establishes organic content.

## Galaxy A06

The `galaxy-a06` folder holds 53 captures of the same Facebook build on a second phone: a Samsung Galaxy A06 on Android 16 (One UI), 720 × 1600 at density 300, with three-button navigation and English chrome.
Each is a uiautomator2 `dump_hierarchy()` taken during a read-only survey; its own `manifest.json` records the capture and fixture hashes and the screen size.
Facebook runs edge to edge there, so the status and navigation bars exist only as separate System UI windows, and its content starts at the top of the display.
The account on that phone shows a separate counts row above its engagement bar, bubble comments, and Menu as a tab page instead of a header drawer.
Only the phone's own account is replaced: its display name reads `Fixture Account` and its profile id `100000000000001`.
Public authors, captions and Pages from the feed and System UI notification app names are kept as captured; nothing structural is removed.
`search-handle-window.xml` was captured in-process on the first focus of Search, without a screenshot; it holds the extra Facebook window made only of the text cursor's insertion handle.
`account-verification-0` to `-5` are consecutive reads of one account verification: the own profile, a frame of the settings page sliding in over it, the settled settings page and three scrolls to the profile link.
`own-settings-sliding-in.xml` comes from another run: Facebook's window sits at x = 299 while its content is laid out at rest from x = 0; replay tests that put it before the verification frames use a synthetic order.
No capture in this folder is synthetic.
