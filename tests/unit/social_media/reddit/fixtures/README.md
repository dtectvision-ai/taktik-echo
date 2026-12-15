# Reddit native XML fixtures

These hierarchies were captured from Reddit `2026.48.2` (`2648040`) on a Galaxy A06 (SM-A065F), Android 16, 720 x 1600, three-button navigation, English (United States).
`manifest.json` pins the build, the launcher activity the phone reported, the screen size, and for each fixture the hash of its raw capture and of the anonymized file.
The raw captures and their screenshots stay in ignored local storage in the main checkout, under the `source` path the manifest names for each fixture:

- `tests/smoke/reddit-plan/1-foundation/`: `capture-01/` for the two Home captures of 2026-12-07, `run-03/` for the loading capture of 2026-12-08;
- `tests/smoke/reddit-plan/2-home/`: the milestone 2 captures of 2026-12-09, `capture-01/` to `capture-10/`;
- `tests/smoke/reddit-plan/3-subreddit-search/`: the milestone 3 captures of 2026-12-10, `capture-01/` for the search, `capture-02/` for the community and `capture-03/` for the search that found nothing;
- `tests/smoke/reddit-plan/4-inspection/`: the milestone 4 captures of 2026-12-11 and 2026-12-12, `capture-01/` for the community post and its visits, `capture-02/` for the media viewers, `capture-03/` for the video result, `capture-04/` for the nested comments and `capture-05/` for the text result;
- `tests/smoke/reddit-plan/5-engagement/`: the milestone 5 captures of 2026-12-13, `capture-01/` for the community, its votes, menus and membership, `capture-02/` for Home, its menu, the hidden post and the community a detail opens, `capture-03/` for the detail's menu once saved, and `probe-09/` for the alerts sheet.
- `tests/smoke/reddit-plan/6-release-gates/`: the milestone 6 captures of 2026-12-13, `run-03/` for the birthday prompt and the profile that failed to load during the soak, and `run-04/` for the profile that shows no username.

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

The milestone 4 captures were anonymized by the same kind of local script, and every resulting value was then read before it entered the repository:

- the account name is replaced by `fixture_account`, each post or comment author, and each user a body names as `u/<name>`, by `fixture_author_seven` to `fixture_author_thirtytwo`, and each advertiser by `fixture_brand_02` to `fixture_brand_04`;
- each community name is replaced by `fixture_sub_33` to `fixture_sub_39`, the inspected community being `fixture_sub_33`;
- the two queries are replaced by `kabibu kod fukifa` and `fode`, everywhere they show;
- every word of a post title, a post body, a comment, a flair, a user's display name and a highlight is replaced by a made-up word of the same length and the same capital, as in milestone 2;
- the status bar clock reads `12:00`, and the status bar notification icons are removed;
- app labels such as `Quote:`, counts, ages, awards, and every node, class, resource ID and bound are kept as captured.

The fixtures of milestone 4, of the screens a visit opens and of the feeds it returns to:

- `subreddit-pinned.xml`: the community with its pinned text post selected, its body cut by the feed.
- `detail.xml`, then `detail-1.xml` to `detail-7.xml`: the post detail that the post's title opens, one capture scroll apart: the body over three screens with list items, the counts row, a promoted post, then comments down to the eighth level, with two collapsed comments in `detail-7.xml`.
- `user-profile.xml`: the profile of the post's author, opened from the author line of `detail.xml`.
- `post-menu.xml`: the menu that Post menu on `detail.xml` opens, with Copy link.
- `home-album.xml` and `viewer-album.xml`: an album post on Home and the media viewer its gallery opens.
- `home-video.xml`, `viewer-video.xml` and `home-video-back.xml`: a video post, its viewer, and the same post scrolled to the top after Back.
- `home-image.xml`, `viewer-image.xml` and `home-image-back.xml`: an image post the same way.
- `home-thread.xml`, then `thread.xml` and `thread-1.xml` to `thread-6.xml`: another album post on Home and its post detail, one capture scroll apart, with a comment longer than half a screen and three rows of more replies at three depths in `thread-6.xml`.
- `search-text.xml`, `detail-from-search.xml` and `detail-from-search-1.xml`: the Posts results of a query and the post detail their first card opens.
- `search-video.xml` and `viewer-search-video.xml`: the Posts results of another query, whose first card, a video post, opens the media viewer instead of the detail.

The milestone 5 captures were anonymized by the same kind of local script, and every resulting value was then read before it entered the repository:

- the account name is replaced by `fixture_account`, also in the welcome message that names it as `u/<name>`, each post author by `fixture_author_thirtythree` to `fixture_author_thirtyseven`, and the advertiser by `fixture_brand_05`;
- the community is replaced by `fixture_sub_40`, in its title, its Join and Leave controls, the leave dialog, the sheets and the receipt of a hidden post;
- every word of a post title, a post body, a flair, a community description and the welcome message is replaced by a made-up word of the same length and the same capital, as in milestone 2;
- the status bar clock reads `12:00`, and the status bar notification icons are removed;
- app labels, counts, ages, and every node, class, resource ID and bound are kept as captured.

The fixtures of milestone 5:

- `engage-community.xml`: the community with a post whose vote control shows, and the header's Join control.
- `engage-community-menu.xml` and `engage-community-saved-menu.xml`: the menu a long press on that post's title opens, with Save, and once saved, with Unsave.
- `engage-welcome-sheet.xml`, `engage-community-joined.xml`, `engage-leave-dialog.xml`: the welcome sheet Join shows, the joined community with its Leave control, and the dialog Leave asks in, captured alone in its window.
- `engage-community-toolbar.xml`: the community scrolled until the header went under the toolbar, which shows the Join control.
- `engage-home.xml`, `engage-home-menu.xml`, `engage-home-hidden.xml`, `engage-home-undone.xml`: Home with a post of the community, the menu a long press on its title opens, with Show fewer posts like this, the receipt that takes the post's place, and the post back after Undo.
- `engage-home-detail.xml`, `engage-home-community.xml`, `engage-home-community-joined.xml`: that post's detail, the community its icon opens, and the same community joined.
- `engage-detail-saved-menu.xml`: the Post menu of a detail once the post was saved, with Unsave.
- `engage-alerts-sheet.xml`: the sheet that offers a joined community's alerts as the community opens.

`manifest.json` also lists, under `images`, three crops of the vote control of `engage-community.xml` from the screenshots of `capture-01/`: `vote-none.png`, `vote-up.png` and `vote-down.png`, with no vote, upvoted and downvoted.
They show the two arrows and the score only, and the replay draws them into its screenshots, because no hierarchy tells the vote.

The milestone 6 captures were anonymized by the same kind of local script, and every resulting value was then read before it entered the repository:

- the account name is replaced by `fixture_account`, the author whose profile failed to load by `fixture_author_thirtyeight`, and the display name of the profile that shows no username by `fixture_author_thirtynine`;
- every word of that profile's description is replaced by a made-up word of the same length and the same capital, as in milestone 2, and its emoji is kept;
- the status bar clock reads `12:00`, and the status bar notification icons are removed;
- app labels and prompts, counts, and every node, class, resource ID and bound are kept as captured.

The fixtures of milestone 6, all met by the soak as a post's author line opened the author's profile:

- `visit-birthday-prompt.xml`: the full-screen prompt to add a birthday that Reddit showed over the profile as it opened, with Close, Save Birthday and Not Now.
- `visit-profile-error.xml`: the profile left behind once Back closed the prompt, which failed to load and offers Retry, under the profile's own top bar and the bottom navigation.
- `visit-profile-no-username.xml`: a profile with a display name, a description and its highlights, but no `u/` username line under the name.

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
- A post detail is `post_detail_scaffold` with its own `feed_lazy_column`; its header description reads `Posted by u/<author>, Posted in r/<community>, <age>, ...`, and the first child of `post_metadata` is the author line, which opens the author's profile although no node over it is clickable.
- The body of a post detail is `formatted_fbp_body` text, one node per paragraph, and a list bullet is a node of its own that may scroll off while its item still shows.
- A comment is `comment_layout`, whose `comment_header` description reads `Level <n> comment by <author>, ..., <age>, <score> votes`; a collapsed comment shows no score, body or footer.
- A row of more replies is `more_comment_row`, labelled `<n> more replies`, and indented like the comments of the depth it continues.
- The post menu is a bottom sheet of `action_item` rows, each titled by `action_item_title`.
- The media viewer is `fbp_screen`, whose `content_video_view` describes its content as `Image` or `Video`, and whose overlays hide after a moment.
- The vote control of a feed post is the first node of `post_footer`, unlabelled and not marked clickable, and no hierarchy tells the vote; the arrows fill squares as tall as the control at its two ends.
- A long press on a feed post's title opens the same `action_item` sheet as the detail's Post menu.
- A hidden post's receipt is `hidden_post_header` with `hidden_post_undo_button`, labelled `Undo hide and all feed adjustments`, and choices that name the community.
- A community's membership control is a Button described `Join r/<community>` or `Leave r/<community>`: `subreddit_join_button` in the header, and a Button inside `subreddit_toolbar` once the header scrolled under it.
- The welcome and alerts sheets are `bottom_sheet_layout`; the leave dialog is an Android dialog, `android:id/message` with `button1` Leave and `button2` Cancel.
- In a post detail, the header node between its description and `post_metadata` is the community's icon, which opens the community.
- The prompt for a birthday is `age_gating_title_testTag` with `not_now_button_testTag`, drawn in Reddit's own window over the profile it gates.
- A profile may show `profile_name` and `profile_description` with no `profile_username_text`; `profile_details_loaded_content` holds it either way.

## Prompts after an upvote

The XML fragments under `prompts/` come from Reddit 2026.48.2 (2648040) on Android 13, English, 1080 x 2340, on 2026-12-15.
Only the share sheet and the separate rating window are retained. Neither contains account or post data.
The replay scales each fragment to the fixture size and places the rating window over an existing feed capture.
The original private captures stay off the repository.

- `upvote-share.xml` from capture SHA-256 `af2d09da3611f24e96202fefa03ec073625d5dddbaf332206439ca88d7214646`.
- `rating.xml` from capture SHA-256 `7d85c1bc0f187315d7d399cea5e07694811f193c2740c0dd0e299b33c1a0f59f`.
