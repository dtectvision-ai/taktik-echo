# Facebook native XML fixtures

Each `manifest.json` holds the build, the screen size, and the hash of each raw capture and of its fixture.
The interface is in English on both phones.
Screenshots stay in ignored local storage.

Orders that the tests make out of separate captures, and the variants they edit, test refusals and navigation only.
They prove nothing about a phone.

## Pixel 4a

This is the top folder, captured on Android 13.
Account references, author names and content are replaced with fixture values, and unrelated notification windows are removed.
The tree, geometry and other attributes are native, so replaced text does not show what fits on the screen.

## Galaxy A06

This is `galaxy-a06/`, captured during read-only surveys.
Only the phone's own account is replaced, by `Fixture Account` and the profile id `100000000000001`.
Public authors, captions and Pages are kept as captured, although the manifest marks each file `anonymized`.

- `search-handle-window.xml` was captured in-process on the first focus of Search, without a screenshot.
- `account-verification-0` to `-5` are consecutive reads of one account verification.
- `own-settings-sliding-in.xml` comes from another run, so playing it before them is a synthetic order.
