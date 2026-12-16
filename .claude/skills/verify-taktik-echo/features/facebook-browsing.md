# Facebook browsing

A caller starts Facebook as an account identified by its canonical profile URL, browses Home, Search, or Reels, and reads posts with author display names and native links through `taktik.core.social_media.facebook.services.browsing.FacebookBrowser`, but only on the exact Facebook build its version guard accepts.

## Sub-features

- `fb-build-guard` reads the installed `com.facebook.katana` versionName and versionCode before launch and before touches, and refuses any other build for the rest of the session.
- `fb-account-check` verifies the account through the own-profile tab, More profile settings, and the Your profile link, then returns to a settled Home.
- `fb-home` observes a Home post and advances with verified movement.
- `fb-search` types a query with Taktik Keyboard, verifies the exact readback, and opens the chosen result category.
- `fb-reels` observes dedicated Reels.

## How to get to it (user POV)

- A caller does `FacebookBrowser(Phone.connect(serial), {workflow}).start(FacebookAccount(profile_url, display_name), workflow, target, search_tab=...)` under `device_lock(serial)`, then `observe()` and `advance()`.
- `scripts/lab/facebook_capture.py` wraps the same lifecycle for lab captures with account locks and a reservation check.

## Driving it with drive.py

Preconditions:

- `doctor.py --serial <serial> --platform facebook` ends with `READY`. Its `app facebook` check fails unless the installed build equals `VERSION_NAME` and `VERSION_CODE` in `taktik/core/social_media/facebook/ui/constants.py`.
- The user supplies the account's canonical profile URL. Display names and `/share/` links cannot identify an account.
- The phone's locale is `en-US`.

- **Build guard refusal.** On a phone with another build, run `.venv/bin/python .claude/skills/verify-taktik-echo/scripts/drive.py --serial <serial> --platform facebook --account <profile url> --workflow home`. It exits 2 before touching the phone, and `doctor.txt` in the printed evidence directory shows `FAIL app facebook` with both versions.
- **Home.** On a phone with the pinned build, run `.venv/bin/python .claude/skills/verify-taktik-echo/scripts/drive.py --serial <serial> --platform facebook --account <profile url> --workflow home --advances 1 2>&1 | tail -5`. The last line is `PASSED: evidence in <dir>`.
- **Account check.** The `reads/` hierarchies pass through the own-profile tab and Profile Settings' Your profile link, then return to Home before the `started` checkpoint.
- **Observed post.** `observations[0].author_display_name` matches the header in `01-started.png`, and `username` may be empty because Facebook exposes only a display name.
- **Search.** Run with `--workflow search --target "astronomy" --search-tab reels`. The `started` checkpoint shows the exact query and the Reels category.
- **No mutation and restored.** `action_census` has no reaction, follow, hide, or feedback, `cleanup.status` is `success`, and `still_different` is `{}`.

## Gotchas

- Blocked on the SM-A065F as of 2026-12-13: it has Facebook 589.0.0.103.55 (707827263), and the guard accepts only 587.0.0.39.55 (707414324). Never downgrade, sideload, or update the app to make it pass; report the block.
- Native evidence for this branch was captured on a Pixel 4a, Android 13, 1080 x 2340, English. Other devices have no support claim in `docs/facebook-operations.md`.
- Account verification opens Profile Settings. It only reads the profile link, but it is a settings screen on a real account, so never tap anything else there by hand.
- Search category Posts is unsupported on the inspected account and fails without success credit; choose a category the account shows.
