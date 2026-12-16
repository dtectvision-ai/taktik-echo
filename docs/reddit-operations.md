# Native Reddit browsing

## Supported scope and known limits

Supported on the pinned build `2026.48.2` (`2648040`), in English:

- Home in the For You feed, with or without the For You and Following tabs, the Posts results of a search, and a community's own feed opened from its search suggestion.
- Text, image, album, video and link posts as the feed card shows them.
  Everything else is passed and logged in `navigation_gaps`.

A search or a community is opened through the search field of Home, so both need Taktik Keyboard on the phone.

Known limits:

- Device runs come from one phone, the Galaxy A06 at 720 x 1600.
  Other sizes have rescaled replays only, and the prompts after an upvote were captured on an Android 13 phone at 1080 x 2340.
- Joining from Home or from a search, and a visit that returns to another post, have replay evidence only.
- Link posts, a hidden score, and NSFW, spoiler and flair labels inside a feed card's description have no capture.
  An unknown label in a post's description stays in its title or body.
- A search result shows no author, body or media type, and offers no vote and no `inspect`.
  A video result opens the media viewer, so the detail visits are refused on it.
- Search tabs other than Posts, sort and time filters, the Popular feed and a community's own post filters are not used.
  A community that Reddit does not suggest for its name cannot be opened.
- Rows of more replies and collapsed comments are reported, never expanded, and a profile is read from its header only.
- In soak run 06, `inspect_profile` was refused on 13 Home and community posts, nearly all videos.
- The selected post can sit in the lower third of the screen, so `watch`, which sends no input, can dwell on a video that is mostly out of view.
- Votes on comments, awards, replies, commenting and posting are out of scope.

## Device runs

Raw captures and screenshots stay under ignored `tests/smoke/`, because this repository is public.
The local configuration is a JSON file there:

```json
{"serial": "<adb serial>", "account": "<username>", "account_locks": ["<lock file>"], "reservation_databases": ["<control.sqlite3>"]}
```

Only the foundation run, the default workflow, works without `account`.
Run from the repository root into a new run folder:

```sh
run="python -m scripts.eval.reddit_validation --config tests/smoke/reddit-plan/reddit-validation.json"
$run --output <new folder>
$run --workflow home --advances 12 --output <new folder>
$run --workflow subreddit-search --community cats --query cats --advances 12 --output <new folder>
$run --workflow inspection --community cats --query cats --output <new folder>
$run --workflow engagement --community cats --query "cat advice" --output <new folder>
$run --workflow soak --community cats --query "cat advice" --seconds 5400 --output <new folder>
```

- For engagement, use a query that returns text posts, such as `cat advice`.
  `cats` returns mostly videos, which open the media viewer and leave no result to save.
- After an uncertain outcome, check the account by hand.
- Keep the host awake during a soak.
  A suspended host drops adb, and cleanup then cannot restore the keyboard.

## Release gates

The gate is a one-hour mixed soak over the three feeds, judged by its coverage evaluator.
A rotation that started before the end runs to its end, so `--seconds` leaves room for one more, such as 5400 for an hour.
Each rotation meets the same first posts again, so the number of steps is not a number of distinct posts.

The driver writes the evaluation into `run.json`.
To evaluate a log again:

```sh
python -m scripts.eval.reddit_coverage <run folder>/run.json
```
