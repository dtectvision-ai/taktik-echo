# TikTok browsing

A caller starts TikTok as a named handle, lands on a video or photo post in the chosen workflow, reads it as a `PostObservation`, and pages to the next post through `taktik.core.social_media.tiktok.services.browsing.TikTok`.

## Sub-features

- `tt-account-check` launches TikTok, opens the Profile tab, and refuses when the visible handle differs from the expected account.
- `tt-for-you` opens Home, selects the For You tab, observes the playing post, and pages up to the next one.
- `tt-search` types a query from the Home header magnifier with Taktik Keyboard, opens the Top tab, and opens the first video result.
- `tt-profile` searches a handle, opens it from the Users tab, verifies the handle, and opens one of its posts.

## How to get to it (user POV)

- persona-engine starts a session for a persona whose `accounts.tiktok` handle is signed in on its `session.device` phone.
- Any caller does `TikTok(Phone.connect(serial), {workflow}).start(handle, workflow, target)` under `device_lock(serial)`, then `observe(frame_count, interval)` and `advance()`.

## Driving it with drive.py

Preconditions:

- `doctor.py --serial <serial> --platform tiktok` ends with `READY`.
- The doctor's `INFO expected account: tiktok:` line names the handle.
- TikTok is signed in and not showing a login, age, or update prompt.

- **For You.** Start, observe, page once. Run `.venv/bin/python .claude/skills/verify-taktik-echo/scripts/drive.py --serial <serial> --platform tiktok --account <handle> --workflow for_you --advances 1 2>&1 | tail -5`. The last line is `PASSED: evidence in <dir>`.
- **Account check.** In `<dir>/result.json`, `inputs` holds a `launch` of `com.zhiliaoapp.musically` and a tap on the Profile tab before any Home tap.
- **Observed post.** `observations[0]` has a non-empty `username` and `identity`, `platform` is `tiktok`, and `01-started.png` shows For You selected with that author's handle on the post.
- **Advance.** `observations[1].identity` differs, `action_census` includes one `gesture`, and `02-advanced-1.png` shows the new author.
- **Search.** Run with `--workflow search --target "political cartoons"`. `action_census` includes `text_entry` and `keyboard_restore`, `phone_after.default_ime` equals `phone_before.default_ime`, and the `started` checkpoint shows an opened video, not the results grid.
- **Profile.** Run with `--workflow profile --target <public handle>`. The `reads/` hierarchies show the Users tab, then a profile whose handle equals the target, then an opened post.
- **No mutation and restored.** `action_census` has no like, follow, favorite, or comment action, `cleanup.status` is `success`, and `still_different` is `{}`.

## Gotchas

- Not yet run on a device by this skill. Installed on the SM-A065F on 2026-12-13: TikTok 47.0.3. The Home header magnifier is matched by the unlabeled resource ID `com.zhiliaoapp.musically:id/k_8` for English 47.0.3, which is likely to change with the next build.
- TikTok autoplays sound. The phone was muted on 2026-12-13; do not change its volume.
- `search` and `profile` type into TikTok's search, which records the query in the account's search history.
- A photo post primes its carousel position before observing; a post that changes during frame capture fails observation rather than mixing two posts.
- Live streams and ads in For You can be excluded content. A run that lands on one should still advance to a normal post; report it if it does not.
