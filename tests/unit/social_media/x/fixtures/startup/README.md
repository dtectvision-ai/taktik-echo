# Retained expanded-caption startup and Home reset

The twelve retained-caption/reset captures come from one bounded physical diagnostic on 20 November 2026.
The phone ran English X `12.42.0-prod.01` on Android 13 at 1080 × 2340.
`manifest.json` records original and fixture hashes from run `20261120T133655.284102Z`.
The owner is anonymized as `Fixture Owner` / `@fixture_owner`, and external windows retain only empty root geometry.
Public post text and native geometry remain unchanged.
Screenshots remain local and have not received human review.

`source` precedes one Show more tap at `[568,1478,660,1500]`.
`expanded` records the correctly rejected 3,143-character inline caption.
`launch`, `drawer`, and `returned` capture recovery with that same expanded state retained.
`frame-1` through `frame-4` exhaust the original initial framing budget.
`reveal-1` and `reveal-2` expose the native Home controls through two downward gestures.
One Home tap at `[0,2120,199,2274]` produces `reset`, where an independently observable post is available.
This establishes a new browsing position and does not read the abandoned caption or prove continuity of intervening posts.
Unlike the earlier workflow replay against a separate startup fixture, the expansion and recovery here were captured in the same physical diagnostic.
Repeated frames, wrong accounts/tabs, interruptions, and failed resets in tests are explicitly synthetic variants of this sequence.

`short-scroll` comes from the subsequent three-hour revalidation attempt `20261120T135150.651075Z`, snapshot 3.
It records the unobservable source whose partly visible media/footer needs a 103.5-pixel framing scroll in the safe region `[0,598,137,2004]`.
The real shared Phone/backend replay exercises sampling, exact-reach checks, exclusions, and transport injection for that captured X request.
The screenshot remains local and visually unreviewed.

## Synthetic drawer-tip startup

`drawer-tip.xml` models the native drawer migration tip as a second X window over the account drawer.
`drawer-tip-home.xml` provides a reduced Home layout with a fictional post and synthetic account, author, list, and count text.
Native control labels and layout geometry are retained; the System UI window contains only root geometry.
`drawer-tip-manifest.json` records only these synthetic fixture hashes.
The tests model a successful return to Home after closing the drawer; this continuation is synthetic and does not establish how a physical tip routes an outside touch.
Caller regressions use the real Phone and TaktikDevice with fake raw transport to verify account checking, tip exclusions, source selection, and conservative failure outcomes.

## Resumed Home with a text anchor shorter than the minimum drag

`resumed-home-short-anchor.xml` comes from a Galaxy A06 running English X `12.42.0-prod.01` on Android 16 at 720 × 1600.
It is the screen X kept after Home startup was refused with "Requested travel is below the minimum controlled drag."
The tab row sits partly under the status bar, the New posts pill covers the first post's handle, and that post's one-line body ends 47 pixels below the content viewport.
A 760-pixel image with its complete action row and a "Who to follow" module follow, so the body is the only text anchor in the hierarchy.
Three quarters of that anchor is 35 pixels, below the 52-pixel minimum controlled drag of this screen.
The bottom edge of the image is the anchor that lets the scroll stay verified.

`resumed-home-image-tail-before.xml` and `resumed-home-image-tail-after.xml` are two consecutive screens of one `advance()` on the same phone, before and after one upward scroll with a requested travel of 431 pixels.
The first shows a post with a body, one 760-pixel image and its action row.
The second shows what X keeps of that post once its header and body left the screen: the image, cut by the screen top, and the action row, with no avatar, header or body node.
The image and the action row moved by the same 416 pixels.

In all three files author, body, quote, suggestion, facepile and custom-tab text is synthetic, counts and ages are replaced, and the status-bar window keeps only its root geometry.
All remaining node geometry and native control labels are unchanged.
`resumed-home-manifest.json` records only the synthetic fixture hashes; the raw captures and their screenshots stay local and have not received human review.

Tests stretch these layouts to 1080 × 2340 and 1440 × 3120.
The screens that followed `resumed-home-short-anchor.xml` were not recorded, so the tests derive them and say so:

- `ResumedFeed` moves the captured list items up by the requested travel, drops what left the screen and cuts edges at the screen edge, as the captured tail shows, and lets a copy of the captured post with other text follow the module as the next post.
  For `advance()` it can also make the image taller than the viewport, keep the text of the copied post, and show the Home tabs of `navigation/preceding-complete-2.xml` after a downward scroll.
- `image_past_the_screen` extends the image past the screen bottom and drops what followed it, which leaves no anchor that allows the minimum drag.
- `image_post_after_scroll` moves the list of `resumed-home-image-tail-before.xml` further up, until the screen top cuts the action row.
- The startup replays place these screens into the captured 1080 × 2340 startup sequence and use the captured feed walk `navigation/preceding-complete-2.xml` to `-4.xml` as the screens that follow.

## Android buttons

`android-buttons-drawer.xml` and `android-buttons-search.xml` come from an Android 16 phone at 1440 × 3216, density 640, with X `12.42.0-prod.01`.
