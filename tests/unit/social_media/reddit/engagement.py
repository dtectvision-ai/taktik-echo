"""Engagement scenarios over the Reddit replay, on the captures of 2026-12-13.

- A community feed, `engage-community`, selects a post whose vote control the screen shows. A long
  press on its title opens the post's menu, `engage-community-menu`, whose Save returns to the
  feed; once saved, the menu shows Unsave, `engage-community-saved-menu`. Back closes either menu.
  The header's `Join` control opens the welcome sheet, `engage-welcome-sheet`, whose Back shows
  the joined community, `engage-community-joined`. Its `Leave` control asks to confirm in
  `engage-leave-dialog`, whose Leave returns to `engage-community`, and whose Cancel and Back
  return to `engage-community-joined`. `engage-community-toolbar` shows the same feed scrolled
  until the header went under the toolbar, which shows the `Join` control instead.
- Home, `engage-home`, selects a post of the same community. A long press on its title opens
  `engage-home-menu`, whose Save returns to Home and whose `Show fewer posts like this` hides the
  post, `engage-home-hidden`: its receipt with an Undo control, then the next post. Undo restores
  the post, `engage-home-undone`. Its title opens its detail, `engage-home-detail`, where the
  community's icon opens the community, `engage-home-community`, which joins and leaves like the
  community feed above, through the same sheet and dialog, its joined state being
  `engage-home-community-joined`. Back on the community returns to the detail, and Back on the
  detail to Home.
- The Posts results of `TEXT_QUERY` open `detail-from-search` from their first card; its Post menu
  is `post-menu` with Save, which returns to the detail, then `engage-detail-saved-menu` with
  Unsave. With their first result moved into the community above, the community's icon in its
  detail opens `engage-home-community`, which joins and leaves as on Home, and whose Back returns
  to the detail.
- Opening a joined community may first show `engage-alerts-sheet`, whose Back shows the joined
  community.
- `receipt_in_place_of` draws the receipt of `engage-home-hidden` in place of any feed item of a
  capture, for the screens a hide shows where no capture was taken.

The replay draws each vote control in the state its `votes` holds, from the crops of the capture
phone; the vote of a post shows nowhere else. Votes, saves and memberships otherwise follow the
captures, so a repeated menu or a repeated join plays its captures in turn.
"""

from copy import deepcopy

from lxml import etree
from unit.shared.rescaled_screens import BOUNDS
from unit.social_media.reddit.home import ACCOUNT
from unit.social_media.reddit.inspection import (
    TEXT_QUERY,
    feed_replay,
    results_replay,
    selected,
    title_label,
)
from unit.social_media.reddit.replay import CAPTURED_SIZE, xml
from unit.social_media.reddit.search import COMMUNITY as SUGGESTED
from unit.social_media.reddit.search import search_replay

from taktik.core.social_media.reddit.services.browsing import RedditBrowser
from taktik.core.social_media.reddit.ui.screen import read_screen

COMMUNITY = "fixture_sub_40"
WORKFLOWS = ("home", "search", "subreddit")
JOIN = f"Join r/﻿{COMMUNITY}"
LEAVE = f"Leave r/﻿{COMMUNITY}"
SHOW_FEWER = "Show fewer posts like this"
UNDO = "Undo hide and all feed adjustments"
# The community's icon in a detail's header, which no labelled node marks.
COMMUNITY_ICON = "community icon"
# The community of the first result of `TEXT_QUERY`, which `search_membership_replay` moves into
# `COMMUNITY`, and the label a tap on that result then names.
RESULT_COMMUNITY = selected("search-text").post.community
MOVED_RESULT_TITLE = title_label("search-text").replace(RESULT_COMMUNITY, COMMUNITY)
# The joined community's own feed, through the community, or through a Home post's detail.
JOINED = {
    "engage-community": "engage-community-joined",
    "engage-home-community": "engage-home-community-joined",
}


def description(screen):
    """The description of the post a session on `screen` selects, which names it in `votes`."""
    return title_label(screen)


def with_membership(replay, community, joined):
    """Join and Leave on the community `community` and its joined state, as the device plays
    them: the welcome sheet after a join, the dialog before a leave."""
    replay.transitions |= {
        (community, JOIN): "engage-welcome-sheet",
        (joined, LEAVE): "engage-leave-dialog",
        ("engage-leave-dialog", "Leave"): community,
        ("engage-leave-dialog", "Cancel"): joined,
    }
    replay.returns |= {"engage-welcome-sheet": joined, "engage-leave-dialog": joined}
    for shown in (community, joined):
        replay.touch_targets[shown] = (JOIN, LEAVE)


def with_menus(replay, feed, menus):
    """Long presses on the title of the post `feed` selects open `menus` in turn; the Save or
    Unsave entry of a menu returns to the feed, and so does Back."""
    replay.long_presses[feed, title_label(feed)] = list(menus)
    for menu in dict.fromkeys(menus):
        replay.transitions[menu, save_entry(menu)] = feed
        replay.returns[menu] = feed


def save_entry(menu):
    return "Unsave" if menu.endswith("saved-menu") else "Save"


def community_replay(size=CAPTURED_SIZE, *, menus=None):
    """The community reached through a search suggestion, as milestone 3 reaches one, its menus
    `menus` (Save, then Unsave, by default), and the votes of its posts drawn."""
    replay = search_replay(size=size)
    replay.variants["search-typed"] = xml("search-typed").replace(
        f"r/{SUGGESTED}", f"r/{COMMUNITY}"
    )
    replay.transitions |= {
        ("search-typed", f"r/{COMMUNITY}"): "engage-community",
        ("engage-community", "Back"): "search-typed",
        ("engage-community-joined", "Back"): "search-typed",
    }
    with_membership(replay, "engage-community", "engage-community-joined")
    with_menus(
        replay,
        "engage-community",
        menus or ["engage-community-menu", "engage-community-saved-menu"],
    )
    replay.votes[description("engage-community")] = "none"
    return replay


def home_replay(size=CAPTURED_SIZE, *, menus=("engage-home-menu",)):
    """Home on `engage-home`, with its menu, its detail and the community the detail opens."""
    replay = feed_replay("engage-home", size)
    with_menus(replay, "engage-home", menus)
    replay.transitions |= {
        ("engage-home-menu", SHOW_FEWER): "engage-home-hidden",
        ("engage-home-hidden", UNDO): "engage-home-undone",
        ("engage-home", title_label("engage-home")): "engage-home-detail",
        ("engage-home-undone", title_label("engage-home")): "engage-home-detail",
        ("engage-home-detail", COMMUNITY_ICON): "engage-home-community",
        ("engage-home-detail", "Back"): "engage-home",
        ("engage-home-community", "Back"): "engage-home-detail",
        ("engage-home-community-joined", "Back"): "engage-home-detail",
    }
    replay.touch_targets["engage-home-detail"] = (COMMUNITY_ICON,)
    replay.variants["engage-home-detail"] = with_icon_named(xml("engage-home-detail"))
    with_membership(replay, "engage-home-community", "engage-home-community-joined")
    replay.votes[description("engage-home")] = "none"
    return replay


def with_icon_named(hierarchy):
    """The detail with its community icon named for the replay's touch targets: the icon is the
    unnamed node between the header's description and its metadata."""
    header = hierarchy.index('resource-id="post_header_info"')
    metadata = hierarchy.index('resource-id="post_metadata"', header)
    icon = hierarchy.rindex('resource-id=""', header, metadata)
    return (
        hierarchy[:icon]
        + f'resource-id="{COMMUNITY_ICON}"'
        + hierarchy[icon + len('resource-id=""') :]
    )


def search_save_replay(
    size=CAPTURED_SIZE, *, menus=("post-menu", "engage-detail-saved-menu")
):
    replay = results_replay(size)
    replay.transitions["detail-from-search", "Post menu"] = list(menus)
    for menu in dict.fromkeys(menus):
        replay.transitions[menu, save_entry(menu)] = "detail-from-search"
        replay.returns[menu] = "detail-from-search"
    return replay


def search_membership_replay(size=CAPTURED_SIZE):
    """The results of `TEXT_QUERY`, whose first result and its detail name `COMMUNITY` in place
    of the community they captured, so that the detail's icon opens the community of Home."""
    replay = results_replay(size)
    for name in ("search-text", "detail-from-search"):
        replay.variants[name] = moved_result(xml(name))
    replay.transitions["search-text", MOVED_RESULT_TITLE] = "detail-from-search"
    replay.variants["detail-from-search"] = with_icon_named(
        replay.variants["detail-from-search"]
    )
    replay.touch_targets["detail-from-search"] = (COMMUNITY_ICON,)
    replay.transitions |= {
        ("detail-from-search", COMMUNITY_ICON): "engage-home-community",
        ("engage-home-community", "Back"): "detail-from-search",
        ("engage-home-community-joined", "Back"): "detail-from-search",
    }
    with_membership(replay, "engage-home-community", "engage-home-community-joined")
    return replay


def moved_result(text):
    return text.replace(RESULT_COMMUNITY, COMMUNITY)


def receipt_in_place_of(hierarchy, place, community=COMMUNITY):
    """`hierarchy`, captured at `CAPTURED_SIZE`, with its feed item at index `place` drawn as the
    receipt `engage-home-hidden` shows for a post of `community`, fitted into that item's bounds."""
    root = etree.fromstring(hierarchy.encode("utf-8"))
    wanted = bounds_text(read_screen(hierarchy, CAPTURED_SIZE).items[place].bounds)
    target = next(n for n in root.iter("node") if n.get("bounds") == wanted)
    receipt = fitted(deepcopy(HIDDEN_RECEIPT), rect_of(target))
    for node in receipt.iter("node"):
        node.set(
            "content-desc", node.get("content-desc", "").replace(COMMUNITY, community)
        )
    target.getparent().replace(target, receipt)
    return etree.tostring(root, encoding="unicode")


def bounds_text(rect):
    left, top, right, bottom = rect
    return f"[{left},{top}][{right},{bottom}]"


def rect_of(node):
    return tuple(int(edge) for edge in BOUNDS.fullmatch(node.get("bounds")).groups())


def fitted(receipt, rect):
    """The receipt node with every bound mapped from its own box into `rect`."""
    left, top, right, bottom = rect_of(receipt)
    into_left, into_top, into_right, into_bottom = rect
    width = (into_right - into_left) / (right - left)
    height = (into_bottom - into_top) / (bottom - top)
    for node in receipt.iter("node"):
        x1, y1, x2, y2 = rect_of(node)
        node.set(
            "bounds",
            bounds_text(
                (
                    round(into_left + (x1 - left) * width),
                    round(into_top + (y1 - top) * height),
                    round(into_left + (x2 - left) * width),
                    round(into_top + (y2 - top) * height),
                )
            ),
        )
    return receipt


def hidden_receipt():
    root = etree.fromstring(xml("engage-home-hidden").encode("utf-8"))
    header = next(
        n for n in root.iter("node") if n.get("resource-id") == "hidden_post_header"
    )
    return header.getparent()


HIDDEN_RECEIPT = hidden_receipt()


def browser(replay):
    return RedditBrowser(replay.phone, set(WORKFLOWS))


def in_community(size=CAPTURED_SIZE, **options):
    replay = community_replay(size, **options)
    reddit = browser(replay)
    reddit.start(ACCOUNT, "subreddit", COMMUNITY)
    return replay, reddit


def on_home(size=CAPTURED_SIZE, **options):
    replay = home_replay(size, **options)
    reddit = browser(replay)
    reddit.start(ACCOUNT, "home")
    return replay, reddit


def in_results(size=CAPTURED_SIZE, **options):
    return searched(search_save_replay(size, **options))


def searched(replay):
    reddit = browser(replay)
    reddit.start(ACCOUNT, "search", TEXT_QUERY)
    return replay, reddit


def selected_key(screen):
    return selected(screen).key
