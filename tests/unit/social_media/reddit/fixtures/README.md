# Reddit native XML fixtures

`manifest.json` holds the build, the phone, the screen size, and for each fixture its raw capture, under ignored `tests/smoke/reddit-plan/`, and both hashes.
It lists the prompts shown after an upvote apart: they come from an Android 13 phone with a larger screen, and hold only the share sheet and the rating window.

How a capture enters this public repository:

- A local script replaces accounts, communities, advertisers and queries with fixture names, and stops on any value nobody reviewed.
- It replaces every word of a title, body, comment or flair with a made-up word of the same length and capital, the same word every time, and keeps digits and punctuation, which the reader uses to tell a title from a body.
- It sets the clock to `12:00` and removes notification icons.
- A person then reads every resulting value.
- App labels, counts, ages, nodes, resource IDs and bounds stay as captured.

The texts of the first captures (`home.xml`, `home-scrolled.xml`, `home-loading.xml`) were replaced by hand, in English.
Replaced text does not show what fits on the screen: only the geometry is native.

The screen-reader hierarchy of Home holds the same nodes and values as the plain one, so it gives a reader nothing more.
