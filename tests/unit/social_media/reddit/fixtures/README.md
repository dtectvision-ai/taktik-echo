# Reddit native XML fixtures

These hierarchies were captured from Reddit `2026.48.2` (`2648040`) on a Galaxy A06 (SM-A065F), Android 16, 720 x 1600, three-button navigation, English (United States).
`manifest.json` pins the build, the launcher activity the phone reported, the screen size, and for each fixture the hash of its raw capture and of the anonymized file.
The raw captures and their screenshots stay in ignored local storage in the main checkout, under the `source` path the manifest names for each fixture:

- `tests/smoke/reddit-plan/1-foundation/`: `capture-01/` for the two Home captures of 2026-12-07, `run-03/` for the loading capture of 2026-12-08;
- `tests/smoke/reddit-plan/2-home/`: the milestone 2 captures of 2026-12-09, `capture-01/` to `capture-10/`;
- `tests/smoke/reddit-plan/3-subreddit-search/`: the milestone 3 captures of 2026-12-10, `capture-01/` for the search, `capture-02/` for the community and `capture-03/` for the search that found nothing.

Every text value of the milestone 1 captures was anonymized by hand and read value by value before it entered the repository:

- the account name is replaced by `fixture_account`;
- each community name is replaced by `fixture_sub_one`, `fixture_sub_two` or `fixture_sub_three`, the same name in both captures;
- each post title and body is replaced by fixture text of similar length that keeps its punctuation, and the body keeps the trailing `– the ` where the feed cut the preview;
- the status bar clock reads `12:00`, and the status bar notification icons are removed;
- app labels, counts, ages and every node, class, resource ID and bound are kept as captured.

Substituted text does not establish what fits on the screen, because only the geometry is native.

The milestone 2 captures were anonymized by a local script that stops on any value nobody reviewed, and every resulting value was then read before it entered the repository:

- the account name is replaced by `fixture_account`, and the two post authors that show by `fixture_author_one` and `fixture_author_two`;
- each community name is replaced by `fixture_sub_` and a number, the same number in every capture, and the advertiser of the promoted post by `fixture_brand_01`;
- every word of a post title, a post body, a community description, an interactive post and the inbox rows is replaced by a made-up word of the same length and the same capital, the same word every time;
- so every title and body keeps its length, its digits, its punctuation and its `, ` separators, which the reader uses to tell the title from the body;
- the status bar clock reads `12:00`, and the status bar notification icons are removed;
- app labels, counts, ages, the featured games of the community menu, and every node, class, resource ID and bound are kept as captured.

The fixtures of milestone 1 of the [Reddit plan](../../../../../docs/reddit-plan.md):

- `home.xml`: Home right after the app was opened, with its top bar, a text post, the head of a video post, and the bottom navigation.
- `home-scrolled.xml`: the same Home after one upward swipe, where the top bar and the bottom navigation have scrolled away, the video post is in full view, and an image post starts below it.
- `home-loading.xml`: Home of a freshly started app on a phone without internet, where the top bar, the For You and Following tabs and the bottom navigation are shown, the feed is not, and `Loading…` stands in its place; it holds no account, community or post text to replace.

The fixtures of milestone 2, all of the For You feed in the layout of 2026-12-09, with For You and Following tabs:

- `home-tabs.xml`: Home right after the app was opened, with an image post, then an interactive app post.
- `feed-app-post.xml`, `feed-promoted.xml`, `feed-after-promoted.xml` and `feed-body.xml` follow `home-tabs.xml` in feed order, one upward swipe apart: the app post, then a short text post, a promoted post, a text post with a comma in its title, and a text post whose body the feed cut.
- `feed-before-communities.xml`, `feed-communities.xml` and `feed-after-communities.xml`: a video post, then the Suggested communities module, then an image post.
- `feed-full-body.xml`: a text post whose whole body is shown, with commas in its title and its body.
- `feed-truncated-body.xml`: a text post whose body the feed cut.
- `feed-gallery.xml`: an image gallery post.
- `feed-video.xml`: video posts and a text post marked as translatable.
- `feed-bars.xml`: Home in the middle of the feed after a downward swipe brought the top bar and the bottom navigation back.
- `feed-after-back.xml`: Home in the middle of the feed after Back closed a full-screen video, with both bars hidden.
- `profile.xml`: the own profile that the You tab opens, which names the account as `u/<name>`.
- `following.xml`: the Following tab of an account that joined no community, with its community recommendations.
- `community-menu.xml`: the community menu drawer open over Home.
- `inbox.xml`: the Inbox tab.
- `video-player.xml`: the full-screen video player that a tap on a video post opens.

The milestone 3 captures were anonymized by the same kind of local script, and every resulting value was then read before it entered the repository:

- the account name is replaced by `fixture_account`, and the post authors of the community by `fixture_author_three` to `fixture_author_six`;
- the searched community and each community the results or the suggestions name are replaced by `fixture_sub_27` to `fixture_sub_32`;
- the query is replaced by the made-up word `bagi`, everywhere it shows, and the query that found nothing by `"dofobegabifidu"`, quotes kept;
- every word of a post title, a post body, a flair, a community description, a recent search and a related search is replaced by a made-up word of the same length and the same capital, as in milestone 2;
- the status bar clock reads `12:00`, and the status bar notification icons are removed;
- app labels, counts, ages, the keyboard window and every node, class, resource ID and bound are kept as captured.

The fixtures of milestone 3, of the search screens and of a community's own feed:

- `search-entry.xml`: the empty search field that Search Reddit on Home opens, focused, with Taktik Keyboard in its own window.
- `search-typed.xml`: the same field after the query was typed, with community suggestions below it.
- `search-all.xml`: the results of the query, on the All tab that Send opens.
- `search-posts.xml`, then `search-posts-1.xml` to `search-posts-4.xml`: the Posts tab of the results in feed order, one capture scroll apart, with a module of related searches between two results from `search-posts-2.xml` on.
- `search-empty-all.xml` and `search-empty.xml`: the All and Posts tabs of a search that found nothing.
- `subreddit.xml`, then `subreddit-1.xml` to `subreddit-6.xml`: the community opened from its suggestion, with its highlights module first, then its posts in feed order, one capture scroll apart, with the header collapsed into a toolbar once scrolled.

What the captures showed about the hierarchy:

- Reddit is Jetpack Compose, and the plain hierarchy exposes its test tags as resource IDs, for example `post_unit`, `post_header`, `post_join_button`, `post_overflow`, `feed_lazy_column` and `bottom_nav_button`.
- A post's visible title, body, score and comment count are not separate text nodes: they are merged into one content description on the post, of the form `From <community>, Posted <age>, <title>, <body>, <score> upvotes, <comments> comments, Reposted <n> times`.
- The screen-reader hierarchy of the same Home screen holds the same nodes and values as the plain one, in a different window order, so it is not kept as a separate fixture.
- On 2026-12-09 the post header of a regular post has no test tag; only promoted posts still tag `post_header` and `post_overflow`.
- A post's description holds at most the first 300 characters of its body, so a body of exactly 300 characters is cut, and the title is the text before it.
- The description gives the score in full and the age in words, such as `24526 upvotes` and `Posted 6 days ago`, where the screen shows `24.5k` and `6d`.
- Promoted posts are `promoted_post_unit`, interactive app posts hold `post_dev_platform_custom_post`, and the Suggested communities module is `communities_grid`.
- A post cut by the top edge keeps its description, but its first child then starts at the description's own top, while a post that starts on screen has its header below that top.
- A search result is one `search_post_section` with one description of the form `<title>, Posted in r/<community> <age>, <score> upvotes • <comments> comments`; it shows no body, no author and no media type, and its counts are cut when the card is cut at the bottom.
- A search result has no header node, so a result cut by the top edge and a result that starts exactly there have the same bounds.
- A community's own feed names each post's author where Home names its community: `From <author>[, a mod], Posted <age>, <title>, Flair: <flair>, <body>, ...`.
- The community title reads `r/` and an invisible U+FEFF before the name; it is `subreddit_header_title`, or `subreddit_toolbar_title` once the header has collapsed.
- On a scrolled community, the collapsed toolbar is drawn over the header nodes scrolled beneath it, which the hierarchy still lists.
