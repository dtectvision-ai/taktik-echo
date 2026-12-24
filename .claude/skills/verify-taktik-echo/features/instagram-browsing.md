# Instagram browsing

A caller starts Instagram as a named account, lands on a post in the chosen workflow, reads it as a `PostObservation` (author, caption, identity, counts, a cropped frame), and moves to the next post, all through `taktik.core.social_media.instagram.services.browsing.Instagram`.

## Sub-features

- `ig-account-check` launches Instagram, opens the own-profile tab, and refuses when the visible handle differs from the expected account.
- `ig-home` opens the Home feed tab, frames a post header, observes it, and scrolls to the next post.
- `ig-reels` opens the Reels tab, observes the playing reel, and pages to the next one.
- `ig-explore` opens the Search tab grid and opens an unseen thumbnail as the post to observe.
- `ig-search` types a query into the search field with Taktik Keyboard, submits it, and opens an unseen result.
- `ig-profile` opens `https://www.instagram.com/<handle>/` and opens an unseen grid post.

## How to get to it (user POV)

- persona-engine starts a session for a persona whose `accounts.instagram` handle is signed in on its `session.device` phone, with `session.workflows[0]` as the first workflow and `session.start_target` as the query or handle.
- Any caller does `Instagram(Phone.connect(serial), {workflow}).start(handle, workflow, target)` under `device_lock(serial)`, then `observe(frame_count, interval)` and `advance()`.

## Driving it with drive.py

Preconditions:

- `doctor.py --serial <serial> --platform instagram` ends with `READY`.
- The doctor's `INFO expected account: instagram:` line, or the user, names the signed-in handle.
- Instagram is signed in and not showing a login, update, or permission screen. Look at the phone if unsure.

- **Home, the proven path.** Start as the account, observe, advance once. Run `.venv/bin/python .claude/skills/verify-taktik-echo/scripts/drive.py --serial <serial> --platform instagram --account <handle> --workflow home --advances 1 2>&1 | tail -5`. The last line is `PASSED: evidence in <dir>`.
- **Account check.** Open `<dir>/result.json`. `inputs` holds a `launch` of `com.instagram.android`, then a `tap` on the bounds of `com.instagram.android:id/profile_tab` and a `tap` on `com.instagram.android:id/feed_tab`, which you can find in the `reads/` hierarchies just before each tap.
- **Observed post.** `observations[0]` has a non-empty `username` and `identity`, `workflow` is `home`, and `01-started.png` shows that author's post at the top with the Home tab selected.
- **Advance.** `observations[1].identity` differs from `observations[0].identity`, and `02-advanced-1.png` shows `observations[1].username` in a post header.
- **No mutation.** `action_census` lists only `launch`, `tap`, `tap_geometry`, `taktik_land_on_post_header`, `taktik_scroll_feed_to_next_post`, `keyboard_restore`, and `home`. A like, follow, save, or text entry fails the run.
- **Restored.** `cleanup.status` is `success`, `still_different` is `{}`, and `phone_after.foreground` matches `phone_before.foreground`.
- **Reels.** Run the same command with `--workflow reels`. The `started` checkpoint shows the Reels tab, and each advance pages to a reel with a new identity.
- **Explore.** Run with `--workflow explore`. The `started` checkpoint shows an opened post from the Search tab grid, not the grid itself.
- **Search.** Run with `--workflow search --target "political cartoons"`. `action_census` includes `text_entry` and `keyboard_restore`, `phone_after.default_ime` equals `phone_before.default_ime`, and the `started` checkpoint shows an opened result.
- **Profile.** Run with `--workflow profile --target <public handle>`. `inputs` holds a `command` `open_url` for that handle, and the `started` checkpoint shows one of its posts.

## Gotchas

- Home was proven three times on SM-A065F, Android 16, 720x1600, Instagram 458.0.0.58.163, en-US, on 2026-12-13, under `.claude/proofs/device/` as three `20261213T…-instagram-home/` runs. Reels, Explore, Search, and Profile have recipes but no device run yet.
- `like_count` comes from the media's accessibility label first. On 2026-12-13 a post showed 224 likes on screen while its label read `0 likes`, so the observation said `like_count: 0`. Compare counts against the screenshot before trusting them.
- One `advance()` on Home can pass several posts. In the proven run it passed two posts and a "Suggested for you" carousel in three flicks, and the second run passed a video post. Assert a new identity, not the immediate next post, and report skipped posts if the caller needs every post.
- An observation can have an empty caption when the caption is below the fold or under Instagram's floating tab bar. That is expected, not a reader failure.
- An ad is observed with `excluded: true` and no frame. The label is known from feed posts only: no Reels ad has been captured yet.
- The `started` checkpoint can show the observed post's header clipped under the status bar. Match the author by the observation and the post below the header.
- `go_tab` presses Back up to ten times when it cannot find exactly one tab. On a composer or draft screen that can discard work, so look at the phone before a run if the doctor's `foreground` is Instagram.
- `search` types the query for real, so it lands in the account's recent searches. Use neutral, persona-consistent queries.
- Each Home run scrolls a real feed and counts as real viewing for the account's recommendations. Keep `--advances` small.
