# Native X browsing

## Validated and not validated

Every X feature was exercised only on English X `12.42.0-prod.01`, on a Pixel 4a with Android 13 at 1080 × 2340.
An Android 16 phone at 1440 × 3216 with the same version completed a live search start.
On a Galaxy A06 (Android 16, 720 × 1600) only the content comparison guard ran, through `scripts/eval/guard_validation.py` on a search.
`12.41.0-prod.01` is covered by fixtures only.
The native reader needs Android API 26; that is a binary limit, not a claim that X browsing works on every version since.
No complete run of all features on a phone is recorded in this repository.

Known limits:

- No capture shows a native promoted post, so a missing disclosure does not prove organic content.
- Inline `read_more` needs the optional local Tesseract, and supports only an unquoted post whose expanded body fits the viewport.
  Read longer captions with `inspect_thread`, which needs no OCR.
- A caption without native character positions, or longer than 20,000 UTF-16 units, stays partial.
- Copy link was validated only with the English Share sheet and the Android 13 clipboard receipt.
  Without a recognized receipt it yields no link.
- A tall image with no caption and no description gives no anchor, so `advance()` is refused and needs `recover()`.
- Do not long-press post text to select it: the selection is unreliable and the press can follow a link.

## Session lifecycle

The consumer checks controller reservations, and holds its account lock and `phone_interaction.locks.device_lock(serial)` before connecting.
Create one `Phone` with a deadline and a cancellation callback, and pass it to the browser.
Close it and check its cleanup result before releasing the locks.
An uncertain cleanup needs an operator: the original keyboard or service may not be restored.

```python
from taktik.core.social_media.x.services.browsing import XBrowser

browser = XBrowser(phone, {"for_you", "following", "search"})
browser.start(account, "search", target="astronomy")
observation = browser.observe()
browser.advance()
next_observation = browser.observe()
```

Never repeat an action that ended with `Status.UNCERTAIN`.
`recover()` checks the account again and starts at a new position.
After a lost network, call `resume()` or `recover()` once it is back; if `start` failed that way, start again.

## Validation

Validate captions with `check_caption` in `scripts/eval/x_caption_validation.py`.
A soak of all features must show both `read_more` and `native_long_caption`.
Screenshots stay local for human review, which XML and replay checks do not replace.

Publish the tested commit before a consumer pins it.
The missing promoted-post capture and the human review stay open at a release even when every check passes.
