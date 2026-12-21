"""Pure interpretation of the captured English Facebook shell."""

from dataclasses import dataclass, field, replace

from lxml.etree import _Element

from taktik.core.shared.phone_interaction import (
    InteractionError,
    TextField,
    resolve_field,
    text_handles_only,
)
from taktik.core.shared.ui.geometry import (
    bounds,
    intersection,
    required_bounds,
    text_of,
)
from taktik.core.shared.ui.tree_facts import once_per_dump, remembered
from taktik.core.social_media.facebook.ui.account import canonical_profile
from taktik.core.social_media.facebook.ui.constants import PACKAGE

from .chrome.app_chrome import tab_bar_top, top_bar
from .chrome.engagement_bar import has_engagement_bar
from .chrome.system_bars import system_bars
from .clipboard import receipt
from .detail_header import detail_header
from .feed_modules import card_owners
from .inspection import comments, comments_close_present, profile_actions, profile_name
from .media import photo_sphere, photo_sphere_heading
from .menus.labels import menu_labels
from .menus.surface import menu_bounds
from .menus.tail import tail_clipped
from .models import Control, DetailHeader, Post, Rect, Screen, Span
from .modules import navigation_modules
from .nodes import controls, parse, spans, visible
from .overlays.system_cover import context_evidence, system_shade
from .playback_prompt import playback_prompt
from .posts import feed_posts, reel_posts, search_reels
from .suggestions import card_exclusions


def _query_input_ready(xml, size):
    try:
        field = resolve_field(xml, size, TextField(PACKAGE, "android:id/content"))
    except InteractionError:
        return False
    return field["focused"]


@once_per_dump
def read_screen(xml, size):
    size = tuple(size)
    root = parse(xml)
    if root is None:
        return Screen("unsupported", size, reason="malformed hierarchy")
    cover = system_shade(root, size)
    if cover is not None:
        # Excluding this proven shade recovers hidden native fields only for refusal.
        # The resulting posts and controls must never become observable or actionable.
        root.remove(cover)
        native = _read_window(root, size, xml)
        if native.kind not in {"missing_window", "unsupported"}:
            evidence = context_evidence(native)
        elif native.kind == "missing_window":
            evidence = None
        else:
            return native
        return Screen(
            "system_cover",
            size,
            overlays=((0, 0, *size),),
            covered_context=evidence,
            reason="native full-screen System UI shade",
        )
    return _read_window(root, size, xml)


class _Refusal(Exception):
    """The window cannot be read, and the message says why."""


@dataclass(frozen=True)
class _Facts:
    window: _Element
    xml: str
    size: tuple[int, int]
    viewport: Rect
    overlays: tuple[Rect, ...]
    controls: tuple[Control, ...]
    spans: tuple[Span, ...]
    labels: set[str]
    targets: set[str]
    tabs: list[_Element]
    selected: list[str]
    edits: list[_Element]
    comment_composers: list[_Element]
    follow_sheet: bool
    post_header: DetailHeader | None
    top_bar: Rect | None


@dataclass(frozen=True)
class _Reading:
    """One screen kind with everything that kind contributes to its Screen."""

    kind: str
    viewport: Rect
    controls: tuple[Control, ...]
    spans: tuple[Span, ...]
    overlays: tuple[Rect, ...]
    posts: tuple[Post, ...] = ()
    fields: dict = field(default_factory=dict)


def _read_window(root, size, xml):
    # A window holding only a text field's cursor handles belongs to that field.
    for handles in [n for n in root if text_handles_only(n)]:
        root.remove(handles)
    windows = [n for n in root if n.get("package") == PACKAGE]
    if not windows:
        return Screen("missing_window", size, reason="missing Facebook window")
    if len(windows) != 1:
        return Screen("unsupported", size, reason="ambiguous Facebook window")
    if _moving(windows[0]):
        return Screen("window_moving", size, reason="Facebook window is still moving")
    try:
        with remembered():
            return _read_native_window(root, windows[0], size, xml)
    except _Refusal as refusal:
        return Screen("unsupported", size, reason=str(refusal))


def _moving(window):
    """A window sliding in or out lays its content out at rest, past the window's own bounds."""
    outer = bounds(window)
    return outer is not None and any(
        (rect := bounds(content)) is not None
        and rect[0] < rect[2]
        and rect[1] < rect[3]
        and intersection(rect, outer) != rect
        for content in window
    )


def _window_viewport(window, size, bars):
    window_bounds = bounds(window)
    viewport = intersection(window_bounds, (0, 0, *size)) if window_bounds else None
    if viewport is None:
        raise _Refusal("invalid window geometry")
    left, top, right, bottom = bars.inset(viewport)
    content_tops = [
        content_rect[1]
        for n in window.xpath('.//*[@resource-id="android:id/content"]')
        if (content_rect := bounds(n))
    ]
    if content_tops:
        top = max(top, min(content_tops))
    return (left, top, right, bottom)


def _follow_sheet(window):
    return bool(window.xpath('.//*[@text="In your Feed"]')) and all(
        len(
            window.xpath(
                './/*[@content-desc=$label and @class="android.widget.LinearLayout" and @clickable="true"]',
                label=label,
            )
        )
        == 1
        for label in ("Unfollow", "Default", "Favorites")
    )


def _is_search_toolbar(node, viewport, size):
    rect = bounds(node)
    return (
        rect is not None
        and rect[1] == viewport[1]
        and rect[3] - rect[1] < size[0] * 0.25
        and len(node) == 1
        and node[0].get("class") == "android.widget.LinearLayout"
        and any(
            text_of(n) in {"Back", "Close"}
            or n.get("class") == "android.widget.EditText"
            for n in node.iter("node")
        )
    )


def _is_nested_layer(node, viewport, size, top_bar):
    return (
        node.get("class") == "android.widget.FrameLayout"
        and bounds(node) != top_bar
        and text_of(node) != "Tap to show video controls"
        and not photo_sphere(node)
        and not photo_sphere_heading(node)
        and not _is_search_toolbar(node, viewport, size)
        and (
            text_of(node)
            or node.get("clickable") == "true"
            or any(c.get("class") == "android.widget.TextView" for c in node)
        )
    )


def _pages(content, viewport, top_bar):
    """The content frame's pages: a view under a system bar, such as an edge-to-edge app's status
    spacer, is chrome and not a page."""
    return [
        page
        for page in content
        if bounds(page) != top_bar
        and (rect := bounds(page))
        and intersection(rect, viewport)
    ]


def _require_single_native_layer(window, viewport, size, follow_sheet, top_bar):
    content = [n for n in window if bounds(n) and intersection(bounds(n), viewport)]
    if len(content) != 1 or (
        content[0].get("class") != "android.widget.LinearLayout" and not follow_sheet
    ):
        raise _Refusal("unrecognized same-window overlay")
    if any(
        "dialog" in n.get("class", "").lower() and n.get("visible-to-user") != "false"
        for n in window.iter("node")
    ):
        raise _Refusal("unrecognized native dialog")
    for node in window.iter("node"):
        if node.get("visible-to-user") == "false":
            continue
        if _is_nested_layer(node, viewport, size, top_bar):
            raise _Refusal("unrecognized nested layer")
        if (
            node.get("resource-id") == "android:id/content"
            and len(_pages(node, viewport, top_bar)) != 1
        ):
            raise _Refusal("unrecognized native content layers")


def _read_external_windows(root, window, size, viewport, bars):
    overlays = []
    clipboard = None
    clipboard_window = None
    for other in root:
        if other is window or other in bars.windows:
            continue
        try:
            candidate = receipt(other, size)
        except ValueError as error:
            raise _Refusal(str(error)) from error
        if candidate:
            if clipboard is not None:
                raise _Refusal("duplicate clipboard receipts")
            clipboard = candidate
            clipboard_window = other
        rect = bounds(other)
        if rect is None:
            raise _Refusal("unknown external window")
        if intersection(rect, viewport):
            overlays.append(rect)
    if clipboard and any(
        bounds(other) is None or intersection(bounds(other), clipboard[1])
        for other in root
        if other is not window and other is not clipboard_window
    ):
        raise _Refusal("clipboard receipt is obscured")
    return tuple(overlays), clipboard


def _reading(facts, kind, **changes):
    return replace(
        _Reading(kind, facts.viewport, facts.controls, facts.spans, facts.overlays),
        **changes,
    )


def _try_own_settings(facts):
    if not (
        "Profile Settings" in facts.labels
        and "Your profile link" in facts.labels
        and "Activity log" in facts.labels
    ):
        return None
    urls = []
    for span in facts.spans:
        if span.visible and span.text.startswith("https://"):
            try:
                urls.append(canonical_profile(span.text))
            except ValueError:
                pass
    profile_url = urls[0] if len(urls) == 1 else None
    return _reading(facts, "own_settings", fields={"profile_url": profile_url})


def _try_follow_settings(facts):
    if (
        facts.follow_sheet
        and "In your Feed" in facts.labels
        and {"Unfollow", "Default", "Favorites"} <= facts.targets
    ):
        return _reading(facts, "follow_settings")
    return None


def _try_page_follow_settings(facts):
    if (
        "Follow Settings" in facts.labels
        and "They will not be notified you unfollowed." in facts.labels
        and {"Close", "Unfollow"} <= facts.targets
        and any(label.startswith("Feed, ") for label in facts.targets)
    ):
        return _reading(facts, "page_follow_settings")
    return None


def _try_account_menu(facts):
    drawer = "Close menu." in facts.labels and "Open profile switcher" in facts.labels
    if drawer or facts.selected == ["Menu"]:
        return _reading(facts, "account_menu")
    return None


def _try_own_profile(facts):
    if not (
        "More profile settings" in facts.targets
        and "Edit profile" in facts.targets
        and facts.selected == ["Profile"]
    ):
        return None
    switchers = facts.window.xpath(
        './/*[@content-desc="Open profile switcher" and @clickable="true"]'
    )
    names = []
    if len(switchers) == 1:
        names = [
            text_of(n)
            for n in switchers[0].getparent().iter("node")
            if n.get("class") == "android.widget.Button"
            and n.get("text")
            and n.get("clickable") == "true"
        ]
    name = names[0] if len(names) == 1 else None
    return _reading(facts, "own_profile", fields={"display_name": name})


def _try_profile(facts):
    if not (
        "More profile settings" in facts.targets
        and "Back" in facts.targets
        and bool({"Message", "Follow", "Following", "Unfollow"} & facts.targets)
    ):
        return None
    window, viewport, overlays = facts.window, facts.viewport, facts.overlays
    return _reading(
        facts,
        "profile",
        fields={
            "display_name": profile_name(window, viewport, overlays),
            "profile_actions": profile_actions(window, viewport, overlays),
        },
    )


def _try_comments(facts):
    if not (
        any("comment button. Double tap and hold" in value for value in facts.labels)
        and ("Close" in facts.targets or len(facts.comment_composers) == 1)
    ):
        return None
    composer_tops = [
        composer_rect[1]
        for n in facts.window.iter("node")
        if n.get("class") == "android.widget.AutoCompleteTextView"
        and (composer_rect := bounds(n))
    ]
    viewport = facts.viewport
    if composer_tops:
        viewport = (viewport[0], viewport[1], viewport[2], min(composer_tops))
    return _reading(
        facts,
        "comments",
        viewport=viewport,
        posts=comments(facts.window, viewport, facts.overlays),
        fields={
            "comments_close_present": comments_close_present(
                facts.window, viewport, facts.size
            )
        },
    )


def _try_copy_introduction(facts):
    if (
        "An easier way to share" in facts.labels
        and "Ok, sounds good" in facts.targets
        and any(
            value.startswith("Links you share are unique to you")
            for value in facts.labels
        )
    ):
        return _reading(facts, "copy_introduction")
    return None


def _try_saved_sheet(facts):
    if (
        "Close" in facts.targets
        and "Saved, Only me" in facts.targets
        and "Add to a collection" in facts.labels
    ):
        return _reading(facts, "saved_sheet")
    return None


def _is_post_menu(targets):
    return (
        "Copy link" in targets
        and (
            "Save reel Add this to your saved reels." in targets
            or any(t.startswith("Not interested ") for t in targets)
            or {"Go back", "Why am I seeing this post?", "Manage your Feed"} <= targets
        )
    ) or (
        {"Close", "Interested", "Not interested", "More options"} <= targets
        and (
            bool({"Save post", "Unsave post"} & targets)
            or (
                "Save reel" in targets
                and bool({"Report reel", "Report post"} & targets)
            )
            or {"Save 360 photo", "Report photo"} <= targets
        )
    )


def _try_post_menu(facts):
    if not _is_post_menu(facts.targets):
        return None
    window, viewport, overlays = facts.window, facts.viewport, facts.overlays
    owned_labels = menu_labels(window, facts.controls, facts.spans, viewport, overlays)
    return _reading(
        facts,
        "post_menu",
        fields={
            "menu_labels": owned_labels,
            "menu_tail_clipped": tail_clipped(
                window, facts.controls, facts.spans, owned_labels, viewport, overlays
            ),
            "menu_bounds": menu_bounds(window, viewport),
        },
    )


def _try_search_results(facts):
    categories = [
        n
        for n in facts.window.iter("node")
        if n.get("class") == "android.widget.TabWidget"
        and "search results, " in text_of(n)
    ]
    if not categories:
        return None
    active = [
        text_of(n).split(" search results,", 1)[0].lower()
        for n in categories
        if n.get("selected") == "true"
    ]
    tab = active[0] if len(active) == 1 else None
    controls = tuple(
        Control(c.label.split(" search results,", 1)[0], c.bounds, c.selected)
        if " search results," in c.label
        else c
        for c in facts.controls
    )
    viewport = (
        facts.viewport[0],
        max(required_bounds(n)[3] for n in categories),
        facts.viewport[2],
        facts.viewport[3],
    )
    posts = ()
    if tab == "posts":
        posts = feed_posts(facts.window, viewport, facts.overlays)
    elif tab == "reels":
        posts = search_reels(facts.window, viewport, facts.overlays)
    query = facts.edits[0].get("text") if len(facts.edits) == 1 else None
    return _reading(
        facts,
        "search_results",
        viewport=viewport,
        controls=controls,
        posts=posts,
        fields={"query": query, "search_tab": tab},
    )


def _try_search_entry(facts):
    if not facts.edits:
        return None
    if len(facts.edits) != 1:
        return _unsupported(facts)
    return _reading(
        facts,
        "search_entry",
        fields={
            "query": facts.edits[0].get("text"),
            "query_input_ready": _query_input_ready(facts.xml, facts.size),
        },
    )


def _between_chrome(facts):
    """The content viewport: below the page's top bar and above its tabs."""
    left, top, right, bottom = facts.viewport
    if facts.top_bar is not None:
        top = max(top, facts.top_bar[3])
    tabs_top = tab_bar_top(facts.tabs)
    return left, top, right, bottom if tabs_top is None else tabs_top


def _feed_reading(facts, kind, viewport):
    window, overlays = facts.window, facts.overlays
    posts = feed_posts(window, viewport, overlays)
    modules = card_owners(navigation_modules(window, viewport, overlays), posts)
    exclusions = card_exclusions(window, viewport, modules) + tuple(
        rect for post in posts for rect in post.embedded_exclusions
    )
    return _reading(
        facts,
        kind,
        viewport=viewport,
        posts=posts,
        fields={"navigation_modules": modules, "scroll_exclusions": exclusions},
    )


def _try_home(facts):
    if facts.selected != ["Home"]:
        return None
    return _feed_reading(facts, "home", _between_chrome(facts))


def _try_search_player(facts):
    # Opened search results have a Back button instead of the Reels tab strip.
    if not {"Back", "Tap to show video controls"} <= facts.targets:
        return None
    if (
        "Find related reels" not in facts.targets
        and not {"Search", "Navigate to your Reels profile", "Add a comment"}
        <= facts.targets
    ):
        return None
    cards = facts.window.xpath(
        './/*[@class="android.widget.Button" and starts-with(@content-desc, "Reel by ")]'
    )
    if len(cards) != 1 or facts.overlays:
        return None
    card = cards[0]
    author = text_of(card).removeprefix("Reel by ")
    # The player wrapper can include a separate title above the caption.
    wrapper = card.getparent()
    description = text_of(wrapper)
    captions = [
        label
        for button in wrapper.xpath(
            './/*[@class="android.widget.Button" and @clickable="true"]'
        )
        if (label := text_of(button))
        and (description == label or description.endswith("\n" + label))
        and any(c.label == label for c in facts.controls)
    ]
    if len(captions) != 1:
        return None
    caption = captions[0]
    players = card.xpath('.//*[@content-desc="Tap to show video controls"]')
    if (
        not author
        or len(players) != 1
        or len(players[0])
        or players[0].get("class") != "android.widget.FrameLayout"
    ):
        return None
    control = [c for c in facts.controls if c.label == "Tap to show video controls"]
    if len(control) != 1 or control[0].bounds != intersection(
        required_bounds(players[0]), facts.viewport
    ):
        return None
    player = Post(author, caption, control[0].bounds, kind="search_player")
    return _reading(facts, "search_player", posts=(player,))


def _try_reels(facts):
    if not (facts.selected == ["Reels"] and "Reels" in facts.labels):
        return None
    viewport = _between_chrome(facts)
    posts = reel_posts(facts.window, viewport, facts.overlays)
    try:
        prompt = playback_prompt(facts.window, viewport, facts.overlays)
    except ValueError as error:
        raise _Refusal(str(error)) from error
    reading = _reading(facts, "reels", viewport=viewport, posts=posts)
    if prompt is None:
        return reading
    return _under_prompt(reading, prompt)


def _under_prompt(reading, prompt):
    controls = tuple(
        control
        for control in reading.controls
        if control == prompt.control or not intersection(control.bounds, prompt.bounds)
    )
    spans = tuple(
        replace(span, visible=False)
        if intersection(span.bounds, prompt.bounds) and span not in prompt.spans
        else span
        for span in reading.spans
    )
    posts = tuple(
        replace(
            post,
            observable=False,
            author=None,
            controls=(),
            media=tuple(replace(media, visible=False) for media in post.media),
            spans=tuple(replace(span, visible=False) for span in post.spans),
        )
        for post in reading.posts
    )
    return replace(
        reading,
        controls=controls,
        spans=spans,
        posts=posts,
        overlays=(*reading.overlays, prompt.bounds),
        fields={"playback_prompt": prompt},
    )


def _try_detail(facts):
    near_top = facts.viewport[1] + facts.size[0] * 0.25
    has_top_close = any(
        c.label == "Close" and c.bounds[1] < near_top for c in facts.controls
    )
    has_post_title = any(
        s.visible
        and s.text.endswith("’s post")
        and not s.text.startswith("More options for ")
        and s.bounds[1] < near_top
        for s in facts.spans
    )
    if facts.post_header is None and not (has_top_close and has_post_title):
        return None
    return _reading(
        facts,
        "detail",
        posts=feed_posts(facts.window, facts.viewport, facts.overlays),
        fields={"detail_header": facts.post_header},
    )


def _try_media_viewer(facts):
    if {"Back", "More"} <= facts.targets and "Photo" in facts.labels:
        return _reading(facts, "media_viewer")
    return None


def _try_feed(facts):
    if facts.tabs or facts.edits:
        return None
    window, viewport, overlays = facts.window, facts.viewport, facts.overlays
    targets = facts.targets
    if not (
        navigation_modules(window, viewport, overlays)
        or any(value.startswith("More options for ") for value in targets)
        or has_engagement_bar(targets)
    ):
        return None
    return _feed_reading(facts, "feed", viewport)


def _unsupported(facts):
    return _reading(
        facts, "unsupported", fields={"reason": "unrecognized native layout"}
    )


# Order matters: the first kind that recognizes the window names the screen.
_SCREEN_KINDS = (
    _try_own_settings,
    _try_follow_settings,
    _try_page_follow_settings,
    _try_account_menu,
    _try_own_profile,
    _try_profile,
    _try_comments,
    _try_copy_introduction,
    _try_saved_sheet,
    _try_post_menu,
    _try_search_results,
    _try_search_entry,
    _try_home,
    _try_search_player,
    _try_reels,
    _try_detail,
    _try_media_viewer,
    _try_feed,
)


def _read_kind(facts):
    for try_kind in _SCREEN_KINDS:
        reading = try_kind(facts)
        if reading is not None:
            return reading
    return _unsupported(facts)


def _scroll_regions(window, size, unbarred):
    """Native scroll regions, without the parts the system bars cover."""
    return tuple(
        region
        for n in window.iter("node")
        if n.get("scrollable") == "true"
        and (native := bounds(n))
        and (region := intersection(native, unbarred))
        and region[3] - region[1] > size[0] * 0.7
    )


def _read_native_window(root, window, size, xml):
    try:
        bars = system_bars(root, window, size)
    except ValueError as error:
        raise _Refusal(str(error)) from error
    viewport = _window_viewport(window, size, bars)
    follow_sheet = _follow_sheet(window)
    chrome_top = top_bar(window, viewport, size)
    _require_single_native_layer(window, viewport, size, follow_sheet, chrome_top)
    overlays, clipboard = _read_external_windows(root, window, size, viewport, bars)
    all_controls = controls(window, viewport, overlays)
    all_spans = spans(window, viewport, overlays)
    tabs = [
        n for n in window.iter("node") if n.get("class") == "android.app.ActionBar$Tab"
    ]
    facts = _Facts(
        window=window,
        xml=xml,
        size=size,
        viewport=viewport,
        overlays=overlays,
        controls=all_controls,
        spans=all_spans,
        labels={s.text.strip() for s in all_spans},
        targets={c.label.strip() for c in all_controls},
        tabs=tabs,
        selected=[
            text_of(n).split(",", 1)[0] for n in tabs if n.get("selected") == "true"
        ],
        edits=window.xpath('.//*[@class="android.widget.EditText"]'),
        comment_composers=[
            n
            for n in window.xpath('.//*[@class="android.widget.AutoCompleteTextView"]')
            if text_of(n) == "Write a comment…" and visible(n, viewport, overlays)
        ],
        follow_sheet=follow_sheet,
        post_header=detail_header(window, viewport, overlays),
        top_bar=chrome_top,
    )
    reading = _read_kind(facts)
    return Screen(
        reading.kind,
        size,
        reading.viewport,
        reading.posts,
        reading.controls,
        reading.spans,
        reading.overlays,
        _scroll_regions(window, size, bars.inset((0, 0, *size))),
        clipboard_text=clipboard[0] if clipboard else None,
        clipboard_bounds=clipboard[1] if clipboard else None,
        **reading.fields,
    )
