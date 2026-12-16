# Native Facebook browsing

## Validated and not validated

[COMPATIBILITY.md](../COMPATIBILITY.md) lists the pinned build and both phones.
Other devices, interface languages and builds have no support claim.

These have never been shown to work on a phone:

- reading a long caption to its end;
- opening a gallery viewer, going through it and coming back;
- a search on the Posts tab, and a search that finds nothing;
- native Sponsored disclosure;
- recovery through a post detail's Close button, and clearing the "continue watching" prompt, which have replay evidence only.

The release waived `long_caption`, `search_posts`, the gallery, no-results, Sponsored, feedback and screenshot checks, so `scripts/eval/facebook_validation.py` reports them as failed.

Before a run, set the phone to English (United States) and turn auto-rotate off.
With English (United Kingdom) the account cannot be verified, and a rotation during startup breaks text entry.

Known limits:

- Posts is the default search tab of `start` and `transition`, but the inspected account shows only All, Reels, People, Groups, Events, Pages and Marketplace.
  Pass another `search_tab`, or the search fails as unsupported.
- An arbitrary query can still return suggested content, so content on screen does not show that the query had results.
- Not interested can open a "Why aren't you interested?" sheet with no receipt and no Undo.
  The result is then uncertain and cannot be undone from there.
- "Cannot verify movement toward the Home toolbar" after going from Reels to Home is a known intermittent refusal with an unknown cause.
  Recover, and keep the movement check.
- Some Reel windows carry Android's `SECURE` flag and give no screenshot, so the strict capture path refuses them.
- Expanding embedded posts, visiting external Shared Links and returning from nested pages are not supported.
- Stories, standalone Groups and Feeds, Marketplace, publishing, commenting, messages, friendship changes and reactions other than Like are out of scope.

## Ownership and enrollment

The caller checks controller reservations, and holds its account lock and `phone_interaction.locks.device_lock(serial)` before connecting.
Use one Phone with a deadline and a cancellation callback.
Check `Phone.close()` before releasing either lock.
`scripts/lab/facebook_capture.py` does this for captures.
Pass it `partial(check_reservations, databases=config.reservation_databases)` as its `reservation_check`, with the `LocalConfig` described in [Reddit device runs](reddit-operations.md#device-runs).
Account references stay in ignored local files.

To enroll an account, open its own-profile tab, More profile settings, then the Your profile link section of Profile Settings.
That canonical URL identifies the expected account; a display name is an optional second check.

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

Before a reversible round trip on a phone, read `saved_state(observation)` and `following_state(observation)`.
Feedback counts as a validated round trip only with a proven Undo path, which no capture has.

## Reading across phones

Read the layout from signals that hold on every tested phone and account layout, never from a table per device.
Measure heights as shares of the screen width.

## Captures

Raw XML, screenshots, enrollment and device-specific scripts stay under ignored `tests/smoke/facebook/`.
An edited fixture proves nothing about a phone, and reviewing screenshots is separate from XML and replay checks.
A later targeted check cannot turn a failed soak into a passed one.
