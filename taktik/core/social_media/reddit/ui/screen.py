"""What a Reddit hierarchy shows: which screen, its controls, and the items of its feed."""

from dataclasses import dataclass, field, replace
from functools import partial
from typing import Protocol

from lxml import etree

from taktik.core.shared.ui.geometry import (
    bounds,
    free_regions,
    intersection,
    required_bounds,
)
from taktik.core.social_media.reddit.ui.constants import PACKAGE
from taktik.core.social_media.reddit.ui.detail import Detail, read_detail
from taktik.core.social_media.reddit.ui.labels import (
    ACCOUNT_PREFIX,
    BACK,
    CANCEL,
    COMMUNITY_PREFIX,
    INVISIBLE,
    JOIN_CONVERSATION,
    LEAVE,
    LEAVE_QUESTION,
    MEMBERSHIP,
    NEXT_COMMENT,
    POST_MENU,
    RATING_CHOICES,
    RATING_QUESTION,
    SEND,
    YOU,
)
from taktik.core.social_media.reddit.ui.posts import APP_POST, Post, Receipt, read_item
from taktik.core.social_media.reddit.ui.results import read_result
from taktik.core.social_media.reddit.ui.visits import (
    PROFILE_LOADED,
    USERNAME,
    UserProfile,
    Viewer,
    read_user_profile,
    read_viewer,
)

# Kinds that browsing leaves with one Back: they cover the feed instead of replacing a tab.
OVERLAYS = frozenset(
    {
        "community_menu",
        "media_viewer",
        "post_menu",
        "sheet",
        "share_nudge",
        "leave_dialog",
        "age_gate",
        "unknown",
    }
)
# Screens an inspection opens from a post, which browsing leaves through their Back control.
VISITS = {"post_detail", "user_profile"}
AGE_GATE = "age_gating_title_testTag"
SYSTEM_NAVIGATION = "com.android.systemui:id/navigation_bar_frame"
STATUS_BAR = "com.android.systemui:id/status_bar"
COMMUNITY_MENU = "com.reddit.frontpage:id/community_drawer_container"
TOP_BAR = "home_revamp_m1_app_bar"
SHEET = "bottom_sheet_layout"
SHARE_NUDGE = "upvote_share_nudge_content"
TOAST = f"{PACKAGE}:id/toast"
DIALOG_MESSAGE = "android:id/message"
COMMUNITY_TOOLBAR = "subreddit_toolbar"
HEADER_MEMBERSHIP = "subreddit_join_button"
DETAIL_BAR = "post_detail_app_bar"
MENU_ITEM = "action_item"
MENU_ITEM_TITLE = "action_item_title"
BOTTOM_BAR = "bottom_nav"
NAV_BUTTON = "bottom_nav_button"
NAV_LABEL = "bottom_nav_button_label"
TABS = ("home_tab_home", "home_tab_following")
SEARCH_BAR = "main_top_app_bar_search"
SEARCH_TABS = "search_tabs"
SEARCH_TAB = "tab_unit"
SUGGESTION = "typeahead_suggestion_item"
SUGGESTION_LABEL = "typeahead_suggestion_item_label"
EMPTY_RESULTS = "adjust_empty_results"
COMMUNITY_TITLES = ("subreddit_header_title", "subreddit_toolbar_title")
# Screens of the search and of a community, which browsing leaves through their own Back control.
SEARCH_SCREENS = {"search_entry", "search_results", "subreddit"}
# The controls a screen offers by their description, besides its navigation and its tabs.
DESCRIBED_CONTROLS = {
    **dict.fromkeys(SEARCH_SCREENS, (BACK, SEND)),
    "post_detail": (BACK, POST_MENU),
    "user_profile": (BACK,),
    "media_viewer": (BACK,),
    "leave_dialog": (LEAVE, CANCEL),
}
# The surface of each screen that shows a feed; until its feed column shows, it is loading.
SURFACES = {
    "home_screen_surface": "feed",
    "search_screen_surface": "search_results",
    "subreddit_screen_surface": "subreddit",
}
FEEDS = set(SURFACES.values())


class FeedEntry(Protocol):
    """An item of a feed column, as `Screen` and the navigator read it: a `FeedItem` of Home or a
    community, or a `ResultCard` of the search results, each with its own rule of being on
    screen."""

    kind: str
    bounds: tuple
    post: Post | None

    @property
    def key(self) -> str | None: ...

    @property
    def description_top(self) -> int | None: ...

    @property
    def title_bounds(self) -> tuple | None: ...

    @property
    def media_bounds(self) -> tuple | None: ...

    @property
    def vote_bounds(self) -> tuple | None: ...

    @property
    def receipt(self) -> Receipt | None: ...

    def starts_within(self, top: int, bottom: int) -> bool: ...

    def starts_above(self, top: int, bottom: int) -> bool: ...


@dataclass(frozen=True)
class Membership:
    """Whether the account joined the community whose feed shows, and the control that changes it:
    Join while it has not, Leave once it has."""

    joined: bool
    bounds: tuple


@dataclass(frozen=True)
class Screen:
    """`kind` is `feed` (the For You feed), `loading`, `following`, `profile` (the own profile),
    `inbox`, `community_menu`, `media_viewer`, `search_entry` (the search field and its
    suggestions), `search_results`, `subreddit` (a community's own feed), `post_detail`,
    `post_menu` (the menu of a post, from its detail or a long press on its title), `sheet` (a
    bottom sheet such as the welcome of a joined community), `leave_dialog` (the question before
    leaving a community), `user_profile` (another user's profile), `age_gate` (the prompt for a
    birthday Reddit shows before mature content), `share_nudge` (the share sheet after an upvote),
    `rating_prompt` (the floating app rating question) or `unknown`.

    `controls` maps the label of each clickable control browsing may use to its bounds: the
    bottom navigation, the Home tabs, the search bar, the search tabs, the suggested communities as
    `r/<name>`, the Back and Send controls of the search and community screens, the Back control
    of a visit and of the media viewer, the Post menu of a post detail, the entries of a post's
    menu, and the Leave and Cancel buttons of the leave dialog.
    `query` is the text of the search field, `tab` the selected search tab, `community` the
    community whose feed shows or that the leave dialog names, `membership` the control that joins
    or leaves the community whose feed shows, and `empty` whether the search found nothing.
    `viewport` is the part of a feed or a post detail that no bar covers, and `interactive` the
    bounds of the posts and the buttons that take their own touches there.
    `detail`, `user` and `viewer` hold what a post detail, another user's profile and the media
    viewer show.
    """

    kind: str
    size: tuple
    controls: dict = field(default_factory=dict)
    account: str | None = None
    query: str | None = None
    tab: str | None = None
    community: str | None = None
    membership: Membership | None = None
    empty: bool = False
    items: tuple[FeedEntry, ...] = ()
    viewport: tuple | None = None
    interactive: tuple = ()
    detail: Detail | None = None
    user: UserProfile | None = None
    viewer: Viewer | None = None

    @property
    def feed_viewport(self):
        """The viewport of a feed screen, which every feed reading needs."""
        if self.viewport is None:
            raise ValueError(f"A Reddit {self.kind} screen has no feed viewport.")
        return self.viewport

    def posts_within(self, items=None):
        """The posts whose header the viewport shows, in feed order."""
        top, bottom = self.feed_viewport[1], self.feed_viewport[3]
        return [
            item
            for item in (self.items if items is None else items)
            if item.kind == "post" and item.starts_within(top, bottom)
        ]

    def after(self, key):
        """The items below the post of `key`, or every item when the feed does not hold it.

        Only posts have a key, so `None` names no item and gives every item.
        """
        keys = [item.key for item in self.items]
        if key is None or key not in keys:
            return self.items
        return self.items[keys.index(key) + 1 :]

    def next_post(self, key):
        """The first post below the post of `key` whose header the viewport shows."""
        return next(iter(self.posts_within(self.after(key))), None)

    def passed(self, key):
        """The kinds of the items between the post of `key` and the next post that does not start
        above the viewport."""
        top, bottom = self.feed_viewport[1], self.feed_viewport[3]
        kinds = []
        for item in self.after(key):
            if item.kind != "post":
                kinds.append(item.kind)
            elif not item.starts_above(top, bottom):
                break
        return kinds

    def layout(self):
        """What changes when the feed moves."""
        return tuple((item.kind, item.key, item.bounds) for item in self.items)

    def scroll_region(self, narrowest):
        """The tallest part of the viewport that no interactive post covers, at least `narrowest`
        wide."""
        regions = free_regions(self.feed_viewport, self.interactive, narrowest)
        return max(regions, key=lambda r: (r[3] - r[1], r[2] - r[0]), default=None)


def account_name(text):
    """A username without its `u/` prefix."""
    name = text.strip()
    if name[: len(ACCOUNT_PREFIX)].casefold() == ACCOUNT_PREFIX:
        name = name[len(ACCOUNT_PREFIX) :]
    return name


def community_name(text):
    """A community name without its `r/` prefix and the invisible mark Reddit may draw after it."""
    name = text.strip().replace(INVISIBLE, "")
    if name[: len(COMMUNITY_PREFIX)].casefold() == COMMUNITY_PREFIX:
        name = name[len(COMMUNITY_PREFIX) :]
    return name


def read_screen(xml, size):
    root = etree.fromstring(xml.encode("utf-8"))
    ids = {node.get("resource-id"): node for node in root.iter("node")}
    kind = screen_kind(root, ids)
    if kind == "rating_prompt":
        return Screen(kind, tuple(size))
    screen = Screen(kind, tuple(size), controls(root, ids, kind))
    if kind == "profile":
        username = ids.get(USERNAME)
        name = account_name(username.get("text", "")) if username is not None else None
        return replace(screen, account=name or None)
    if kind == "user_profile":
        return replace(screen, user=read_user_profile(ids))
    if kind == "media_viewer":
        return replace(screen, viewer=read_viewer(root, ids, system_bars(ids)))
    if kind == "post_detail":
        return detail_screen(screen, root, ids)
    if kind in ("search_entry", "search_results"):
        screen = replace(
            screen,
            query=search_query(root),
            tab=selected_tab(ids),
            empty=EMPTY_RESULTS in ids,
        )
    if kind == "leave_dialog":
        return replace(screen, community=leave_community(ids))
    if kind == "subreddit":
        screen = replace(
            screen, community=shown_community(ids), membership=membership(ids)
        )
    if kind not in FEEDS:
        return screen
    return replace(
        screen,
        items=feed_items(ids["feed_lazy_column"], kind, screen.community),
        viewport=viewport(ids, size),
        interactive=tuple(
            bounds(n) for n in root.iter("node") if n.get("resource-id") == APP_POST
        ),
    )


def screen_kind(root, ids):
    if leave_community(ids):
        return "leave_dialog"
    if AGE_GATE in ids:
        return "age_gate"
    if dialog_shown(root):
        return "rating_prompt" if rating_prompt(ids) else "unknown"
    if shown(ids.get(COMMUNITY_MENU)):
        return "community_menu"
    if "fbp_screen" in ids:
        return "media_viewer"
    if "action_item_list" in ids:
        return "post_menu"
    if SHEET in ids:
        return "share_nudge" if SHARE_NUDGE in ids else "sheet"
    if "post_detail_scaffold" in ids:
        return "post_detail" if "feed_lazy_column" in ids else "loading"
    # Some profiles show a display name and a description but no `u/` username line.
    if USERNAME in ids or PROFILE_LOADED in ids:
        return "profile" if own_profile(ids) else "user_profile"
    if "inbox_screen" in ids:
        return "inbox"
    following = ids.get("home_tab_following")
    if "following_screen_surface" in ids or (
        following is not None and following.get("selected") == "true"
    ):
        return "following"
    for surface, kind in SURFACES.items():
        if surface in ids:
            return kind if "feed_lazy_column" in ids else "loading"
    if "expanded_search_field" in ids:
        return "search_entry"
    return "unknown"


def leave_community(ids):
    """The community the leave dialog's question names, or None where no such dialog shows."""
    message = ids.get(DIALOG_MESSAGE)
    found = (
        LEAVE_QUESTION.fullmatch(message.get("text", ""))
        if message is not None
        else None
    )
    return found["community"] if found else None


def membership(ids):
    """The community's membership control: the toolbar's, which shows once the header scrolled
    under the toolbar, else the header's while the toolbar leaves it uncovered."""
    toolbar = ids.get(COMMUNITY_TOOLBAR)
    candidates = [
        *membership_buttons(toolbar),
        *(
            button
            for button in membership_buttons(ids.get(HEADER_MEMBERSHIP))
            if toolbar is None
            or required_bounds(button)[1] >= required_bounds(toolbar)[3]
        ),
    ]
    if not candidates:
        return None
    control = candidates[0]
    return Membership(
        joined=membership_action(control) == LEAVE, bounds=required_bounds(control)
    )


def membership_buttons(scope):
    if scope is None:
        return []
    return [
        node
        for node in scope.iter("node")
        if membership_action(node) is not None and shown(node)
    ]


def membership_action(node):
    """The action a membership control offers, or None for a node that is no such control."""
    found = MEMBERSHIP.fullmatch(node.get("content-desc") or "")
    return found["action"] if found else None


def rating_prompt(ids):
    """Only the floating app rating question. Back would act on the screen behind it."""
    toast = ids.get(TOAST)
    if toast is None:
        return False
    labels = {node.get("resource-id"): node.get("text") for node in toast.iter("node")}
    return (
        labels.get(f"{TOAST}_message") == RATING_QUESTION
        and (labels.get(f"{TOAST}_button_1"), labels.get(f"{TOAST}_button_2"))
        == RATING_CHOICES
    )


def dialog_shown(root):
    """Whether a second Reddit window, such as a dialog or a sheet, covers the first."""
    windows = [n for n in root.iterchildren("node") if n.get("package") == PACKAGE]
    return len(windows) > 1


def own_profile(ids):
    """Whether the profile shown is the own one: the bottom navigation has You selected."""
    return any(
        button.get("selected") == "true" and label_of(button, NAV_LABEL) == YOU
        for button in navigation_buttons(ids)
    )


def shown(node):
    rect = bounds(node) if node is not None else None
    return rect is not None and rect[0] < rect[2] and rect[1] < rect[3]


def controls(root, ids, kind):
    found = {}
    for button in navigation_buttons(ids):
        add_control(found, button, label_of(button, NAV_LABEL))
    for tab in (ids.get(name) for name in (*TABS, SEARCH_BAR)):
        if tab is not None:
            add_control(found, tab, label_of(tab))
    for tab in search_tabs(ids):
        add_control(found, tab, label_of(tab))
    for suggestion in nodes_with_id(root, SUGGESTION):
        add_control(found, suggestion, label_of(suggestion, SUGGESTION_LABEL))
    for item in nodes_with_id(root, MENU_ITEM):
        add_control(found, item, label_of(item, MENU_ITEM_TITLE))
    for control in described_controls(root, DESCRIBED_CONTROLS.get(kind, ())):
        add_control(found, control, described(control))
    return found


def search_tabs(ids):
    bar = ids.get(SEARCH_TABS)
    return [] if bar is None else nodes_with_id(bar, SEARCH_TAB)


def selected_tab(ids):
    return next(
        (label_of(tab) for tab in search_tabs(ids) if tab.get("selected") == "true"),
        None,
    )


def search_query(root):
    fields = [
        node
        for node in root.iter("node")
        if node.get("package") == PACKAGE
        and node.get("class") == "android.widget.EditText"
    ]
    return fields[0].get("text", "") if len(fields) == 1 else None


def shown_community(ids):
    titles = [ids[name] for name in COMMUNITY_TITLES if name in ids]
    return community_name(titles[0].get("text", "")) if titles else None


def nodes_with_id(scope, resource_id):
    return [
        node for node in scope.iter("node") if node.get("resource-id") == resource_id
    ]


def described_controls(root, labels):
    """The clickable Reddit nodes whose first description or text is one of `labels`."""
    return [
        node
        for node in root.iter("node")
        if node.get("package") == PACKAGE
        and node.get("clickable") == "true"
        and described(node) in labels
    ]


def described(node):
    for child in node.iter("node"):
        if label := child.get("text") or child.get("content-desc"):
            return label
    return None


def navigation_buttons(ids):
    bar = ids.get(BOTTOM_BAR)
    nodes = bar.iter("node") if bar is not None else ()
    return [node for node in nodes if node.get("resource-id") == NAV_BUTTON]


def add_control(found, node, label):
    if label and node.get("clickable") == "true" and shown(node):
        found[label] = bounds(node)


def label_of(node, resource_id=None):
    for child in node.iter("node"):
        if resource_id in (None, child.get("resource-id")) and child.get("text"):
            return child.get("text")
    return None


def feed_items(column, kind, community):
    read = (
        read_result
        if kind == "search_results"
        else partial(read_item, community=community)
    )
    return tuple(item for child in column.iterchildren("node") if (item := read(child)))


def viewport(ids, size, top_bar=TOP_BAR):
    """The part of the feed that no bar covers."""
    screen = (0, 0, *size)
    feed = intersection(required_bounds(ids["feed_lazy_column"]), screen)
    if feed is None:
        raise ValueError("The Reddit feed column is off the screen.")
    left, top, right, bottom = feed
    if shown(ids.get(top_bar)):
        top = max(top, required_bounds(ids[top_bar])[3])
    for lower in (BOTTOM_BAR, SYSTEM_NAVIGATION):
        if shown(ids.get(lower)):
            bottom = min(bottom, required_bounds(ids[lower])[1])
    return left, top, right, bottom


def system_bars(ids):
    """The bounds of the status bar and the navigation bar, where they show."""
    return [
        bounds(ids[bar])
        for bar in (STATUS_BAR, SYSTEM_NAVIGATION)
        if shown(ids.get(bar))
    ]


def detail_screen(screen, root, ids):
    """`screen` with what its post detail shows, the part no bar covers, and the floating Next
    comment button, which takes its own touches."""
    return replace(
        screen,
        detail=read_detail(ids["feed_lazy_column"]),
        viewport=detail_viewport(root, ids, screen.size),
        interactive=tuple(bounds(n) for n in described_controls(root, (NEXT_COMMENT,))),
    )


def detail_viewport(root, ids, size):
    """The part of a post detail that neither its app bar nor its comment field covers."""
    left, top, right, bottom = viewport(ids, size, DETAIL_BAR)
    for comment_field in described_controls(root, (JOIN_CONVERSATION,)):
        bottom = min(bottom, required_bounds(comment_field)[1])
    return left, top, right, bottom
