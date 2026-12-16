"""Version and account verified browsing through one already-owned Phone."""

from collections import Counter
from contextlib import contextmanager
from dataclasses import replace

from taktik.core.shared.behavior.gesture_primitives import _minimum_controlled_travel
from taktik.core.shared.browsing import outcome_known
from taktik.core.shared.phone_interaction import NotInFront, read_in_front
from taktik.core.shared.ui.geometry import free_regions, intersection, screen_length
from taktik.core.social_media.facebook.services.browsing.version import (
    PACKAGE,
    FacebookError,
    VersionGuard,
)
from taktik.core.social_media.facebook.ui.account import FacebookAccount
from taktik.core.social_media.facebook.ui.lengths import (
    SPREAD_ROUNDING,
    bounds_tolerance,
)
from taktik.core.social_media.facebook.ui.overlays.system_cover import (
    context_evidence,
    source_evidence,
)
from taktik.core.social_media.facebook.ui.reel_tail import retained_modules
from taktik.core.social_media.facebook.ui.screen import read_screen
from taktik.core.social_media.facebook.ui.shared_posts import compatible_shared
from taktik.core.social_media.facebook.ui.startup import blank_startup
from taktik.core.social_media.facebook.ui.survey_tail import moving_survey_tails

ATTEMPTS = 8
MAX_GESTURES = 32
SCROLL_TRAVEL_RATIO = 0.55
HEADER_CLEARANCE = 0.0444
SHIFT_SPREAD = 0.0028
# A swipe that moves the feed less than this share of its travel has reached the end of what
# Facebook has loaded so far; the next swipe waits until Facebook can load more.
STALLED_TRAVEL = 0.5
FEED_LOAD_WAIT = 3.0


def caption_edge_shift(previous, current, edge, tolerance):
    bottom = current.bounds[3] - previous.bounds[3]
    if (
        edge is not None
        and bottom < -tolerance
        and current.bounds[1] == edge
        and previous.bounds[1] > edge
        and previous.bounds[1] + bottom < edge
        and current.bounds[3] > edge
    ):
        return bottom
    return None


def isolated_body_key(before, after):
    # Clipping cannot bypass lost or conflicting recommendation evidence.
    if len(before.navigation_modules) != 1:
        return None
    body = before.navigation_modules[0]
    matches = [module for module in after.navigation_modules if module.key == body.key]
    if (
        body.key[0] == "post_body"
        and len(matches) == 1
        and len(body.spans) == len(matches[0].spans) == 2
    ):
        return body.key
    return None


def moving_reel_tails(before, after):
    tolerance = bounds_tolerance(before.size)
    verified = set()
    for key, pairs in retained_modules(before, after, "reel_tail", 3):
        old_media, new_media = pairs[0]
        shift = new_media.bounds[3] - old_media.bounds[3]
        if shift >= -tolerance or any(
            abs(new.bounds[edge] - old.bounds[edge] - shift) > tolerance
            for old, new in pairs[1:]
            for edge in (1, 3)
        ):
            continue
        # A media resize can move both bottom controls without moving the feed.
        top = new_media.bounds[1] - old_media.bounds[1]
        if abs(top - shift) <= tolerance:
            verified.add(key)
    return verified


def retained_shared_posts(before, after):
    owners = Counter(post.navigation_key for post in before.posts)
    for previous in before.posts:
        if not previous.shared_identity or owners[previous.navigation_key] != 1:
            continue
        matches = [
            post
            for post in after.posts
            if post.navigation_key == previous.navigation_key
        ]
        if len(matches) == 1:
            yield previous, matches[0]


def shared_content_changed(before, after):
    return any(
        not compatible_shared(previous, current, scrolling=True)
        for previous, current in retained_shared_posts(before, after)
    )


def shared_headers_moved(before, after, shift):
    tolerance = bounds_tolerance(before.size)
    for previous, current in retained_shared_posts(before, after):
        if previous.author is None or current.author is None:
            continue
        old, new = previous.author.bounds, current.author.bounds
        if (
            old[0::2] != new[0::2]
            or any(abs(new[edge] - old[edge] - shift) > tolerance for edge in (1, 3))
            or abs(current.bounds[1] - previous.bounds[1] - shift) > tolerance
        ) and not shared_header_clipped(before, after, previous, current, shift):
            return False
    return True


def shared_header_clipped(before, after, previous, current, shift):
    container = previous.shared_scroll_bounds
    if (
        shift >= -bounds_tolerance(before.size)
        or container is None
        or container != current.shared_scroll_bounds
        or before.viewport is None
        or before.viewport != after.viewport
        or before.overlays != after.overlays
        or before.size != after.size
        or before.scroll_regions != after.scroll_regions
        or feed_top(before) != container[1]
        or feed_top(after) != container[1]
    ):
        return False
    edge = container[1]
    old, new = previous.author.bounds, current.author.bounds
    inset, moved_inset = previous.embedded_bounds, current.embedded_bounds
    # A top clipped at the owned native boundary stays there; every other edge translates.
    return (
        edge <= previous.bounds[1] <= old[1]
        and previous.bounds[1] + shift < edge
        and current.bounds[1] == edge
        and new[1] == max(old[1] + shift, edge)
        and new[3] > edge
        and new[0::2] == old[0::2]
        and new[3] - old[3] == shift
        and current.bounds[0::2] == previous.bounds[0::2]
        and bottom_moved(previous.bounds[3], current.bounds[3], shift, container[3])
        and inset is not None
        and moved_inset is not None
        and moved_inset[0::2] == inset[0::2]
        and moved_inset[1] - inset[1] == shift
        and bottom_moved(inset[3], moved_inset[3], shift, container[3])
    )


def bottom_moved(old, new, shift, limit):
    # A bottom clipped at the container's lower boundary only bounds how far it rose.
    if old == limit:
        return old + shift <= new <= limit
    return new - old == shift


def motion(before, after):
    if shared_content_changed(before, after):
        return None
    shift = landmark_motion(before, after)
    if shift is not None and shared_headers_moved(before, after, shift):
        return shift
    return None


def extends(earlier, later):
    """The later key only fills fields the earlier read had not reached; none of them changed."""
    return earlier[0] == later[0] and all(
        not earlier[field] or earlier[field] == later[field] for field in (1, 2)
    )


def revealed_posts(before, after):
    """Map each post that entered at the viewport bottom to the identity it was read with.

    Entering from below, a post's header and caption are read a field at a time, so its key
    grows between reads. The fields it lacked were still below the screen; a field that
    changed contradicts it.
    """
    earlier = Counter(p.navigation_key for p in before.posts if p.navigation_key)
    later = Counter(p.navigation_key for p in after.posts if p.navigation_key)
    entering = [
        post.navigation_key
        for post in before.posts
        if post.navigation_key
        and earlier[post.navigation_key] == 1
        and post.navigation_key not in later
        and post.bounds[3] >= before.viewport[3]
    ]
    result = {}
    for key, count in later.items():
        matches = [old for old in entering if extends(old, key)]
        if count == 1 and key not in earlier and len(matches) == 1:
            result[key] = matches[0]
    claimed = Counter(result.values())
    return {key: old for key, old in result.items() if claimed[old] == 1}


def landmark_motion(before, after):
    reel_tails = moving_reel_tails(before, after)
    if before.viewport is not None:
        reel_tails |= moving_survey_tails(before, after, feed_top(before))
    module_owners = {}
    for screen in (before, after):
        for module in screen.navigation_modules:
            if module.owner is not None:
                module_owners.setdefault(module.key, set()).add(module.owner)

    def anchors(screen, revealed):
        if screen.kind == "own_settings":
            return [
                ((), s, False)
                for s in screen.spans
                if s.visible and s.text not in {"Back", "Profile Settings"}
            ]
        result = []
        modules = Counter(module.key for module in screen.navigation_modules)
        for module in screen.navigation_modules:
            if (
                module.key[0] in {"reel_tail", "survey_tail"}
                and module.key not in reel_tails
            ):
                continue
            known = module_owners.get(module.key, ())
            if (
                modules[module.key] == 1
                and len({owner[0] for owner in known}) <= 1
                and len({owner[1] for owner in known if owner[1]}) <= 1
                and len({owner[2] for owner in known if owner[2:] and owner[2]}) <= 1
            ):
                result.extend(
                    (module.key, s, s.text in module.text_anchors)
                    for s in module.spans
                    if s.visible
                )
        owners = Counter(p.navigation_key for p in screen.posts if p.navigation_key)
        identities = Counter(p.content_key for p in screen.posts)
        for post in screen.posts:
            if post.navigation_key:
                if owners[post.navigation_key] != 1:
                    continue
                for span in post.navigation_spans:
                    if intersection(span.bounds, screen.viewport) and not any(
                        intersection(span.bounds, r) for r in screen.overlays
                    ):
                        result.append(
                            (
                                revealed.get(post.navigation_key, post.navigation_key),
                                span,
                                span.text in post.navigation_key[2],
                            )
                        )
                continue
            if identities[post.content_key] != 1:
                continue
            for span in post.spans:
                if not span.visible:
                    continue
                if post.caption and span.text.startswith(post.caption):
                    result.append(((post.content_key,), span, True))
                elif post.author_display_name and span.text == post.author_display_name:
                    result.append(((post.content_key,), span, False))
        return result

    def key(anchor):
        owner, span, _ = anchor
        return owner, span.text, span.bounds[0], span.bounds[2]

    previous_anchors = anchors(before, {})
    current_anchors = anchors(
        after, revealed_posts(before, after) if before.viewport is not None else {}
    )
    old_counts = Counter(key(s) for s in previous_anchors)
    new_counts = Counter(key(s) for s in current_anchors)
    old = {key(s): s for s in previous_anchors if old_counts[key(s)] == 1}
    movements = {}
    body_media_shifts = {}
    clipped_captions = []
    clipping_body = isolated_body_key(before, after)
    tolerance = bounds_tolerance(before.size)
    edge = (
        feed_top(before)
        if before.viewport is not None
        and before.viewport == after.viewport
        and before.overlays == after.overlays
        and before.size == after.size
        else None
    )
    for anchor in current_anchors:
        previous = old.get(key(anchor))
        if previous is None or new_counts[key(anchor)] != 1:
            continue
        owner, span, caption = anchor
        previous = previous[1]
        if not intersection(span.bounds, after.viewport) or not intersection(
            previous.bounds, before.viewport
        ):
            continue
        top = span.bounds[1] - previous.bounds[1]
        bottom = span.bounds[3] - previous.bounds[3]
        physical = previous.bounds, span.bounds
        body_text = owner[2] if len(owner) == 3 and owner[0] == "post_body" else None
        if top < -tolerance and abs(top - bottom) <= tolerance:
            length = len(span.text) if caption else 0
            movements[physical] = (
                top,
                max(length, movements.get(physical, (0, 0))[1]),
            )
            if body_text is not None and span.text == body_text:
                body_media_shifts.setdefault(owner, []).append(top)
        elif (
            body_text is not None
            and owner == clipping_body
            and caption
            and len(span.text) >= 32
        ):
            shift = caption_edge_shift(previous, span, edge, tolerance)
            if shift is not None:
                clipped_captions.append((owner, physical, shift))
    for owner, physical, shift in clipped_captions:
        media = body_media_shifts.get(owner, ())
        if len(media) == 1 and abs(media[0] - shift) <= tolerance:
            # Clipping alone cannot distinguish scrolling from caption reflow.
            movements[physical] = (shift, 0)
    shifts = list(movements.values())
    if not shifts or (len(shifts) < 2 and shifts[0][1] < 32):
        return None
    spread = max(s[0] for s in shifts) - min(s[0] for s in shifts)
    if spread > screen_length(before.size, SHIFT_SPREAD, at_least=SPREAD_ROUNDING):
        return None
    pairs = [(old[1], new[1]) for old, new in movements]
    if [b for _, b in sorted(pairs)] != sorted(b for _, b in pairs):
        return None
    return sum(s[0] for s in shifts) / len(shifts)


def retain_module_owners(before, after):
    retained = []
    for module in after.navigation_modules:
        previous = [m for m in before.navigation_modules if m.key == module.key]
        current = [m for m in after.navigation_modules if m.key == module.key]
        if (
            len(previous) == len(current) == 1
            and (module.owner is None or not module.owner[1])
            and previous[0].owner
        ):
            old = replace(before, posts=(), navigation_modules=(previous[0],))
            new = replace(after, posts=(), navigation_modules=(module,))
            if motion(old, new) is not None:
                module = replace(module, owner=previous[0].owner)
        retained.append(module)
    return replace(after, navigation_modules=tuple(retained))


def scroll_region(screen, *, settings=False):
    if screen.playback_prompt is not None:
        raise FacebookError.unsupported(
            "Cannot gesture through a native playback confirmation."
        )
    if screen.viewport is None:
        raise FacebookError.unsupported("No verified Facebook viewport.")
    if any(p.context.get("author_layout_pending") for p in screen.posts):
        raise FacebookError.unsupported(
            "Cannot gesture through an unsettled Reel author layout."
        )
    # Large media surfaces own scrolling. Their small nested buttons remain excluded.
    width = screen.size[0]
    surfaces = {
        (p.scroll_surface.label, intersection(p.scroll_surface.bounds, screen.viewport))
        for p in screen.posts
        if p.kind == "reel_result" and p.scroll_surface is not None
    }
    surfaces.update(
        (surface.label, intersection(surface.bounds, screen.viewport))
        for module in screen.navigation_modules
        for surface in module.surfaces
    )
    surfaces.update(
        (media.description, intersection(media.bounds, screen.viewport))
        for post in screen.posts
        for media in post.media
        if media.index is not None and media.visible
    )
    exclusions = [*screen.overlays, *screen.scroll_exclusions]
    exclusions.extend(
        c.bounds
        for c in screen.controls
        if (c.label, c.bounds) not in surfaces
        and (
            c.label == "360 photo"
            or c.bounds[2] - c.bounds[0] < width * 0.9
            or c.bounds[3] - c.bounds[1] < width * 0.2
        )
    )
    minimum_height = (
        width * 0.12
        if settings
        else _minimum_controlled_travel(screen.size[1]) / SCROLL_TRAVEL_RATIO
    )
    candidates = []
    for region in screen.scroll_regions:
        clipped = intersection(region, screen.viewport)
        if clipped:
            candidates.extend(
                r
                for r in free_regions(clipped, exclusions, width * 0.08)
                if r[3] - r[1] >= minimum_height
            )
    if not candidates:
        raise FacebookError.unsupported(
            "No native scroll region excludes Facebook controls."
        )
    return max(candidates, key=lambda r: (r[3] - r[1], r[2] - r[0])), tuple(exclusions)


def can_retry_scroll(before, after):
    region, _ = scroll_region(before)
    _, exclusions = scroll_region(after)
    return (
        intersection(region, after.viewport) == region
        and any(
            intersection(region, native) == region for native in after.scroll_regions
        )
        and not any(intersection(region, control) for control in exclusions)
    )


def feed_top(screen):
    top = min(
        [screen.viewport[1]]
        + [
            region[1]
            for region in screen.scroll_regions
            if region[0] <= screen.viewport[0] and region[2] >= screen.viewport[2]
        ]
    )
    for left, upper, right, bottom in sorted(screen.overlays, key=lambda r: r[1]):
        if (
            left <= screen.viewport[0]
            and right >= screen.viewport[2]
            and upper <= top < bottom
        ):
            top = bottom
    return top


def header_clearance(screen):
    """Room kept above a retained source header so scrolling never hides it."""
    return screen_length(screen.size, HEADER_CLEARANCE)


def header_floor(screen):
    return feed_top(screen) + header_clearance(screen)


def body_anchors(module, post):
    """Landmarks a source's body module must keep below the header floor to survive a drag."""
    if module.key[0] == "post_body" and module.key[1] in post.navigation_key[2]:
        return [s for s in module.spans if s.visible and s.text in module.text_anchors]
    # A share's inset module ends when its embedded name row is recycled, so keep the whole module.
    if (
        module.key[0] == "shared_body"
        and post.shared_identity
        and module.key[1:4] == post.shared_identity[1:]
    ):
        return [s for s in module.spans if s.visible]
    return []


def header_margins(screen, source):
    """Travel left before the source's header or body would pass the header floor."""
    margins = []
    retained = [
        p
        for p in screen.posts
        if p.navigation_key and p.navigation_key == source.navigation_key
    ]
    if len(retained) == 1:
        anchors = [s for s in retained[0].navigation_spans if s.visible]
        if anchors:
            margin = (
                max(s.bounds[1] for s in anchors)
                - screen.viewport[1]
                - header_clearance(screen)
            )
            menus = [
                c
                for c in retained[0].controls
                if c.label.startswith("More options for ")
            ]
            if len(menus) == 1:
                margin = min(margin, menus[0].bounds[3] - header_floor(screen))
            margins.append(margin)
    if source.navigation_key:
        for module in screen.navigation_modules:
            anchors = body_anchors(module, source)
            if anchors:
                margins.append(min(s.bounds[1] for s in anchors) - header_floor(screen))
    return margins


def tail_margin(screen, source):
    """Travel left before the counts and actions closing the source's card would pass the floor."""
    tails = [
        module
        for module in screen.navigation_modules
        if module.key[0] == "post_tail"
        and source.navigation_key
        and module.owner == source.navigation_key
        and all(span.visible for span in module.spans)
    ]
    if len(tails) != 1:
        return None
    return min(span.bounds[1] for span in tails[0].spans) - header_floor(screen)


def retained_margin(screen, source):
    """How far a drag may go and still leave the source evidence that proves it moved.

    The header and body are kept while a controlled drag can keep them. A post too tall to show
    its header beside a successor then hands over to the counts and actions closing its card,
    which carry its identity once the header has gone.
    """
    margins = header_margins(screen, source)
    if not margins or min(margins) < _minimum_controlled_travel(screen.size[1]):
        tail = tail_margin(screen, source)
        if tail is not None:
            return tail
    return min(margins) if margins else None


def text_geometry(spans):
    return tuple((span.text, span.bounds) for span in spans)


def module_layout_evidence(modules):
    return tuple(
        (
            module.key,
            text_geometry(module.spans),
            module.surfaces,
            module.text_anchors,
            module.owner,
        )
        for module in modules
    )


def post_layout_evidence(post):
    media = tuple(
        (item.kind, item.bounds, item.description, item.index, item.total)
        for item in post.media
    )
    return (
        post.kind,
        post.navigation_key,
        post.shared_identity,
        post.caption_complete,
        text_geometry(post.spans),
        media,
    )


def overlay_only_card_change(previous, current, changed_overlays):
    if previous.bounds != current.bounds:
        return False
    if previous.content_key == current.content_key:
        return True
    exposed = previous if previous.observable else current
    return (
        previous.observable != current.observable
        and exposed.author is not None
        and any(intersection(exposed.author.bounds, rect) for rect in changed_overlays)
        and bool(previous.navigation_key)
        and post_layout_evidence(previous) == post_layout_evidence(current)
    )


def stationary_unselected_overlay(before, after, selected):
    """Keep Home continuity when only another card loses or regains visibility."""
    changed_overlays = set(before.overlays) ^ set(after.overlays)
    if (
        selected is None
        or not selected.observable
        or before.posts.count(selected) != 1
        or after.posts.count(selected) != 1
        or (before.size, before.viewport, before.scroll_regions)
        != (after.size, after.viewport, after.scroll_regions)
        or module_layout_evidence(before.navigation_modules)
        != module_layout_evidence(after.navigation_modules)
        or len(before.posts) != len(after.posts)
        or not changed_overlays
        or any(intersection(selected.bounds, rect) for rect in changed_overlays)
    ):
        return False
    return all(
        overlay_only_card_change(previous, current, changed_overlays)
        for previous, current in zip(before.posts, after.posts)
    )


def same_query(displayed, requested):
    """Facebook may redisplay a submitted query in another letter case."""
    return displayed is not None and displayed.casefold() == requested.casefold()


class Facebook:
    def __init__(self, phone):
        self.phone = phone
        self.guard = VersionGuard(phone)
        self.verified_account = None
        self._expected = None
        self.workflow = None
        self.query = ""
        self.search_tab = "posts"
        self._screen = None
        self._post = None
        self._index = None
        self._feedback = None
        self._resumable = False
        # Whether the Facebook process, if one runs, is one this browser started.
        self._own_process = False

    @property
    def browsing_valid(self):
        return self.verified_account is not None and not self.guard.refused

    def invalidate(self):
        self.verified_account = None
        self._resumable = False

    @contextmanager
    def _operation(self):
        try:
            self.guard.check()
            yield
            self.guard.check()
        except BaseException as error:
            # Nested operations see one failure several times; the outermost decides.
            self._resumable = (
                self.browsing_valid or self._resumable
            ) and outcome_known(error)
            self.verified_account = None
            raise

    def resume(self):
        """Keep the verified account when a refusal left the selected post in place.

        Observing that same post, unmoved, in the expected context proves the
        screen is where verified browsing left it; anything else needs recover().
        """
        if not self._resumable or self._post is None:
            raise FacebookError.unsupported(
                "No Facebook refusal left its post in place; recover."
            )
        try:
            with self._operation():
                self.verified_account = self._expected
                return self.observe()
        finally:
            self._resumable = False

    def _snapshot(self, *, startup=False):
        xml, size = self._read_in_front()
        screen = read_screen(xml, size)
        if (
            startup
            and screen.kind == "unsupported"
            and screen.reason == "unrecognized native layout"
            and blank_startup(xml, size)
        ):
            screen = replace(screen, kind="startup_pending")
        return screen

    def _read_in_front(self):
        try:
            return read_in_front(self.phone, PACKAGE)
        except NotInFront as error:
            raise FacebookError(
                "Facebook lost foreground while reading."
                if error.left
                else "Facebook is not foreground."
            ) from error

    def _wait(self, predicate, description):
        for attempt in range(ATTEMPTS):
            screen = self._snapshot()
            if predicate(screen):
                return screen
            if attempt + 1 < ATTEMPTS:
                self.phone.wait(0.3, purpose="readiness")
        raise FacebookError("Cannot verify " + description + ".")

    def _wait_settled(self, predicate, description):
        """A matching read that repeats the read before it: the screen has come to rest."""
        previous = None
        for attempt in range(ATTEMPTS):
            screen = self._snapshot()
            if predicate(screen) and screen == previous:
                return screen
            previous = screen
            if attempt + 1 < ATTEMPTS:
                self.phone.wait(0.3, purpose="readiness")
        raise FacebookError("Cannot verify " + description + ".")

    def _tap(self, screen, label):
        target = screen.control(label)
        if target is None:
            raise FacebookError.unsupported(
                "Missing or ambiguous native control: " + label
            )
        self.guard.check()
        self.phone.tap(target.bounds, exclude=screen.overlays).require()
        self.phone.wait(0.3, purpose="readiness")

    def _back(self):
        self.guard.check()
        self.phone.command("back").require()
        self.phone.wait(0.3, purpose="readiness")

    def _close_detail(self, screen):
        header = screen.detail_header
        if header is None or header.close is None:
            raise FacebookError.unsupported("Missing or ambiguous native detail Close.")
        fresh = self._snapshot()
        if (
            fresh.kind != "detail"
            or fresh.detail_header != header
            or fresh.control("Close") != header.close
        ):
            raise FacebookError("Native detail header changed before recovery Close.")
        self._tap(fresh, "Close")
        return self._wait(
            lambda current: current.kind in {"home", "feed", "search_results"},
            "parent context after detail Close",
        )

    def _home(self, *, from_profile=None, startup=False):
        screen = self._snapshot(startup=startup)
        previous, settled = None, 0
        search_exit_pending = False
        detail_closed = False
        for _ in range(ATTEMPTS):
            startup = startup and screen.kind in {"missing_window", "startup_pending"}
            if from_profile is not None:
                if screen.kind not in {
                    "own_profile",
                    "home",
                    "feed",
                    "missing_window",
                    "window_moving",
                }:
                    raise FacebookError(
                        "Facebook context changed after Profile Settings."
                    )
                if screen.kind == "own_profile":
                    self._check_profile_name(screen, from_profile)
            if screen.kind == "home":
                ready = (
                    bool(screen.posts)
                    or screen.empty
                    or any(
                        span.visible
                        for module in screen.navigation_modules
                        for span in module.spans
                    )
                )
                settled = settled + 1 if ready and screen == previous else int(ready)
                if settled == 3:
                    return screen
                previous = screen
                self.phone.wait(0.3, purpose="readiness")
                screen = self._snapshot()
                continue
            if search_exit_pending:
                raise FacebookError("Facebook Home changed after Search exit.")
            previous, settled = None, 0
            if screen.kind == "detail":
                if detail_closed:
                    raise FacebookError(
                        "Native detail reappeared after recovery Close."
                    )
                screen = self._close_detail(screen)
                detail_closed = True
                continue
            if screen.kind in {"missing_window", "startup_pending", "window_moving"}:
                self.phone.wait(0.3, purpose="readiness")
                screen = self._snapshot(startup=startup)
                continue
            if screen.kind == "feed":
                before = screen
                self._gesture(screen, direction="down")
                screen = self._snapshot()
                if screen.kind != "home" and motion(screen, before) is None:
                    raise FacebookError(
                        "Cannot verify movement toward the Home toolbar."
                    )
                continue
            if screen.kind == "search_entry":
                self._tap(screen, "Back")
                screen = self._wait(
                    lambda current: current.kind == "home", "Home after Search exit"
                )
                search_exit_pending = True
                continue
            labels = [
                c.label for c in screen.controls if c.label.startswith("Home, tab ")
            ]
            if len(labels) == 1 and screen.kind not in {"account_menu", "post_menu"}:
                self._tap(screen, labels[0])
                screen = self._wait(
                    lambda current: current.kind in {"home", "feed"},
                    "Home after tab selection",
                )
                continue
            elif screen.kind in {
                "own_settings",
                "account_menu",
                "post_menu",
                "saved_sheet",
                "follow_settings",
                "page_follow_settings",
                "copy_introduction",
                "search_results",
                "profile",
                "comments",
                "reels",
                "media_viewer",
            }:
                self._back()
            else:
                raise FacebookError.unsupported(
                    "Cannot return to Home from " + screen.kind
                )
            screen = self._snapshot()
        if screen.kind == "startup_pending":
            raise FacebookError.unsupported("Cannot return to Home from unsupported")
        raise FacebookError("Facebook Home return limit reached.")

    def _check_profile_name(self, profile, expected):
        if (
            expected.display_name is not None
            and profile.display_name != expected.display_name
        ):
            raise FacebookError("Facebook own-profile display name does not match.")

    def _verify_account(self, expected):
        home = self._home(startup=True)
        profiles = [
            c.label for c in home.controls if c.label.startswith("Profile, tab ")
        ]
        if len(profiles) != 1:
            raise FacebookError.unsupported("No unique native own-profile tab.")
        self._tap(home, profiles[0])
        profile = self._wait(lambda s: s.kind == "own_profile", "own profile")
        self._check_profile_name(profile, expected)
        self._tap(profile, "More profile settings")
        # The first gesture follows; a page still sliding in would take it elsewhere.
        settings = self._wait_settled(
            lambda s: s.kind == "own_settings", "native Profile Settings"
        )
        for attempt in range(ATTEMPTS):
            if settings.profile_url:
                break
            if attempt + 1 == ATTEMPTS:
                raise FacebookError(
                    "Native canonical own-profile evidence is unavailable."
                )
            before = settings
            self._gesture(settings, settings=True)
            settings = self._snapshot()
            if settings.kind != "own_settings" or motion(before, settings) is None:
                raise FacebookError(
                    "Cannot verify movement to the native profile link."
                )
        if settings.profile_url != expected.profile_url:
            raise FacebookError(
                "Facebook canonical own-profile reference does not match."
            )
        # Android's Back has left Facebook for the launcher from this page.
        self._tap(settings, "Back")
        profile = self._wait(
            lambda s: s.kind == "own_profile", "own profile after Profile Settings"
        )
        self._check_profile_name(profile, expected)
        self._home(from_profile=expected)
        self.verified_account = expected

    def start(self, account, workflow="home", *, query="", search_tab="posts"):
        if not isinstance(account, FacebookAccount):
            raise TypeError("Facebook startup requires a canonical FacebookAccount.")
        if (
            workflow not in {"home", "search", "reels"}
            or search_tab not in {"posts", "reels"}
            or (workflow != "search" and (query or search_tab != "posts"))
            or (workflow == "search" and not query.strip())
        ):
            raise ValueError(
                "Expected Home, Reels, or an explicit Posts/Reels search query."
            )
        with self._operation():
            self.invalidate()
            self._feedback = None
            self._expected = account
            self.workflow, self.query, self.search_tab = workflow, query, search_tab
            if not self._own_process:
                # A Facebook left by someone else reopens wherever it was, often mid-feed where
                # nothing proves Home; a fresh process opens Home at its head. Later starts, at a
                # workflow switch or a recovery, find this browser's own browsing.
                self.phone.command("stop", PACKAGE).require()
                self._own_process = True
                self.phone.wait(0.5, purpose="readiness")
            self.phone.command("launch", PACKAGE).require()
            self.phone.wait(0.5, purpose="readiness")
            self._verify_account(account)
            screen = self._snapshot()
            if workflow == "reels":
                labels = [
                    c.label
                    for c in screen.controls
                    if c.label.startswith("Reels, tab ")
                ]
                if len(labels) != 1:
                    raise FacebookError.unsupported("No unique Reels tab.")
                self._tap(screen, labels[0])
                screen = self._wait(
                    lambda s: s.kind == "reels" and bool(s.posts), "dedicated Reels"
                )
            elif workflow == "search":
                screen = self._search(screen, query, search_tab)
            return self._first(screen)

    def _search(self, screen, query, tab):
        from .search_input import enter_query

        # Home's top bar sits above the content viewport; one account labels its Search button
        # "Search Facebook" and another "Search".
        entries = [
            c.label
            for c in screen.controls
            if c.bounds[3] <= screen.viewport[1]
            and (c.label == "Search" or c.label.startswith("Search "))
        ]
        if len(entries) != 1:
            raise FacebookError.unsupported("No unique Search button in the top bar.")
        self.phone.select_keyboard().require()
        self._tap(screen, entries[0])
        self._wait(lambda s: s.kind == "search_entry", "global Search")
        enter_query(self, query)
        results = self._wait(
            lambda s: s.kind == "search_results" and same_query(s.query, query),
            "submitted search query",
        )
        self._tap(results, tab.title())
        return self._wait(
            lambda s: (
                s.kind == "search_results"
                and same_query(s.query, query)
                and s.search_tab == tab
                and (bool(s.posts) or s.empty)
            ),
            "search results in the requested category",
        )

    def _context(self, screen, *, reference=None, scrolling=False):
        if not self.browsing_valid:
            raise FacebookError("Start Facebook and verify its account first.")
        expected = "search_results" if self.workflow == "search" else self.workflow
        reference = reference or self._screen
        if (
            scrolling
            and reference is not None
            and shared_content_changed(reference, screen)
        ):
            raise FacebookError("Known shared content changed during navigation.")
        if (
            scrolling
            and reference is not None
            and any(post.shared_identity for post in reference.posts)
        ):
            shift = landmark_motion(reference, screen)
            if shift is not None and not shared_headers_moved(reference, screen, shift):
                raise FacebookError(
                    "Shared content moved relative to its outer header."
                )
        if (
            screen.kind == "feed"
            and expected == "home"
            and reference is not None
            and reference.kind == "home"
        ):
            stationary = [(p.content_key, p.bounds) for p in screen.posts] == [
                (p.content_key, p.bounds) for p in reference.posts
            ]
            if (
                (scrolling and motion(reference, screen) is not None)
                or stationary
                or not scrolling
                and stationary_unselected_overlay(reference, screen, self._post)
            ):
                screen = replace(screen, kind="home")
        if screen.kind != expected or (
            self.workflow == "search"
            and (
                not same_query(screen.query, self.query)
                or screen.search_tab != self.search_tab
            )
        ):
            raise FacebookError("Facebook browsing context was lost.")
        return (
            retain_module_owners(reference, screen)
            if scrolling and reference is not None
            else screen
        )

    def _select(self, screen, index):
        screen = self._context(screen)
        self._screen, self._index = screen, index
        self._post = screen.posts[index] if index is not None else None
        return self._post

    def _matches_context(self, screen):
        try:
            self._context(screen)
        except FacebookError:
            return False
        return True

    def _first(self, screen):
        for attempt in range(ATTEMPTS):
            screen = self._context(screen)
            screen = self._settle_reel_author(screen)
            if screen.empty:
                return self._select(screen, None)
            for index, post in enumerate(screen.posts):
                if post.observable:
                    return self._select(screen, index)
            if attempt + 1 < ATTEMPTS:
                self._gesture(screen)
                after = self._snapshot()
                after = self._context(after, reference=screen, scrolling=True)
                if motion(screen, after) is None:
                    raise FacebookError("No verified movement during initial framing.")
                screen = after
        raise FacebookError.unsupported(
            "No observable Facebook post within the framing limit."
        )

    def _settle_reel_author(self, screen):
        from .playback import resume_reel

        screen = resume_reel(self, screen)
        if not any(p.context.get("author_layout_pending") for p in screen.posts):
            return screen
        if screen.kind != "reels" or len(screen.posts) != 1:
            raise FacebookError("Ambiguous pending Reel author layout.")
        source = screen.posts[0]
        for attempt in range(ATTEMPTS):
            if (
                screen.kind != "reels"
                or screen.overlays
                or screen.clipboard_text is not None
                or len(screen.posts) != 1
                or screen.posts[0].content_key != source.content_key
                or screen.posts[0].bounds != source.bounds
            ):
                raise FacebookError("The Reel changed while its author layout settled.")
            if not screen.posts[0].context.get("author_layout_pending"):
                return screen
            if attempt + 1 < ATTEMPTS:
                self.phone.wait(0.3, purpose="readiness")
                self.guard.check()
                screen = self._snapshot()
        raise FacebookError("The Reel author layout did not settle.")

    def _covered_source(self, screen):
        if not self.browsing_valid or self._screen is None:
            raise FacebookError("Start Facebook and verify its account first.")
        if screen.size != self._screen.size:
            raise FacebookError("Facebook display geometry changed under a cover.")
        evidence = screen.covered_context
        if evidence is None:
            return
        expected = "search_results" if self.workflow == "search" else self.workflow
        home_feed = (
            expected == "home"
            and evidence.kind == "feed"
            and self._screen.kind == "home"
            and evidence.sources == context_evidence(self._screen).sources
        )
        if (evidence.kind != expected and not home_feed) or (
            self.workflow == "search"
            and (
                not same_query(evidence.query, self.query)
                or evidence.search_tab != self.search_tab
            )
        ):
            raise FacebookError("Facebook browsing context changed under a cover.")
        if evidence.viewport != self._screen.viewport or (
            self._post is not None
            and evidence.sources.count(source_evidence(self._post)) != 1
        ):
            raise FacebookError(
                "The selected Facebook occurrence changed under a cover."
            )
        if self._post is None and not evidence.empty:
            raise FacebookError("The empty Facebook context changed under a cover.")

    def _source_after_cover(self, screen, post):
        selected = self._screen
        if (
            selected is None
            or screen.size != selected.size
            or screen.viewport != selected.viewport
            or source_evidence(post) != source_evidence(self._post)
        ):
            raise FacebookError(
                "The selected Facebook source geometry changed after a cover."
            )

    def observe(self):
        with self._operation():
            covered = False
            for attempt in range(ATTEMPTS):
                if attempt:
                    self.guard.check()
                screen = self._snapshot()
                if screen.kind == "system_cover":
                    self._covered_source(screen)
                    covered = True
                    if attempt + 1 < ATTEMPTS:
                        self.phone.wait(0.3, purpose="readiness")
                    continue
                screen = self._context(screen)
                if self._post is None and screen.empty:
                    return self._select(screen, None)
                candidates = [
                    (i, p)
                    for i, p in enumerate(screen.posts)
                    if self._post is not None
                    and p.content_key == self._post.content_key
                    and p.bounds == self._post.bounds
                    and compatible_shared(self._post, p)
                ]
                if len(candidates) != 1:
                    raise FacebookError(
                        "The selected Facebook occurrence changed outside navigation."
                    )
                index, post = candidates[0]
                if screen.playback_prompt is not None or post.context.get(
                    "author_layout_pending"
                ):
                    screen = self._settle_reel_author(screen)
                    index, post = 0, screen.posts[0]
                if post.observable:
                    if covered:
                        self._source_after_cover(screen, post)
                    return self._select(screen, index)
                if screen.clipboard_text is not None:
                    raise FacebookError("A clipboard receipt obscures the source.")
                if not any(intersection(post.bounds, r) for r in screen.overlays):
                    raise FacebookError("The selected Facebook post is not observable.")
                if attempt + 1 < ATTEMPTS:
                    self.phone.wait(0.3, purpose="readiness")
            raise FacebookError("The selected Facebook occurrence remains obscured.")

    def _gesture(
        self, screen, *, settings=False, page=False, direction="up", distance_limit=None
    ):
        region, exclude = scroll_region(screen, settings=settings)
        self.guard.check()
        distance = (region[3] - region[1]) * (0.75 if page else SCROLL_TRAVEL_RATIO)
        if not page and not settings:
            distance = min(distance, screen.size[1] * 0.16)
            if direction == "up" and any(
                module.key[0] == "survey_tail" for module in screen.navigation_modules
            ):
                distance = min(distance, _minimum_controlled_travel(screen.size[1]))
            if direction == "up" and self._post is not None:
                margin = retained_margin(screen, self._post)
                if margin is not None:
                    distance = min(
                        distance,
                        max(_minimum_controlled_travel(screen.size[1]), margin),
                    )
        if distance_limit is not None:
            distance = min(distance, distance_limit)
        self.phone.gesture(
            "page" if page else "scroll",
            direction,
            region,
            distance=distance,
            exclude=exclude,
        ).require()
        self.phone.wait(0.4, purpose="readiness")
        return distance

    def advance(self):
        with self._operation():
            self._feedback = None
            source = self.observe()
            if source is None:
                return None
            screen, index = self._screen, self._index
            if screen is None or index is None:
                raise FacebookError("The observed Facebook post was not selected.")
            cursor = source.bounds[1]
            pending = 0
            for _ in range(MAX_GESTURES):
                for i, post in enumerate(screen.posts):
                    if i > index and post.observable:
                        return self._select(screen, i)
                travel = self._gesture(screen, page=self.workflow == "reels")
                after = self._snapshot()
                after = self._context(after, reference=screen, scrolling=True)
                if self.workflow == "reels":
                    after = self._settle_reel_author(after)
                    active = [(i, p) for i, p in enumerate(after.posts) if p.observable]
                    if (
                        len(active) == 1
                        and active[0][1].content_key != source.content_key
                    ):
                        candidate = active[0][1]
                        if (
                            not candidate.context.get("accessibility_caption")
                            and candidate.author_display_name
                            == source.author_display_name
                        ):
                            raise FacebookError(
                                "Captionless repeated creator cannot prove a new Reel."
                            )
                        self._screen, self._post, self._index = (
                            after,
                            candidate,
                            active[0][0],
                        )
                        return self.observe()
                else:
                    shift = motion(screen, after)
                    if shift is not None:
                        if abs(shift) < travel * STALLED_TRAVEL:
                            self.phone.wait(FEED_LOAD_WAIT, purpose="readiness")
                        cursor += shift
                        slack = bounds_tolerance(after.size)
                        index = (
                            sum(p.bounds[1] <= cursor + slack for p in after.posts) - 1
                        )
                        retained = [
                            i
                            for i, p in enumerate(after.posts)
                            if p.content_key == source.content_key
                        ]
                        if len(retained) == 1:
                            index = max(index, retained[0])
                        screen, pending = after, 0
                        continue
                if not can_retry_scroll(screen, after):
                    raise FacebookError(
                        "Cannot verify a successor within the Facebook advance limit. "
                        "Refusing stale scroll geometry."
                    )
                pending += 1
                if pending >= ATTEMPTS:
                    break
            raise FacebookError(
                "Cannot verify a successor within the Facebook advance limit."
            )

    def recover(self):
        if self._expected is None or self.workflow is None:
            raise FacebookError("No previous Facebook account/context to recover.")
        return self.start(
            self._expected, self.workflow, query=self.query, search_tab=self.search_tab
        )

    def set_liked(self, selected=True):
        from .engagement import set_liked

        return set_liked(self, selected)

    def set_saved(self, selected=True):
        from .engagement import set_saved

        return set_saved(self, selected)

    def saved_state(self):
        from .engagement import get_saved

        return get_saved(self)

    def set_following(self, selected):
        from .engagement import set_following

        return set_following(self, selected)

    def following_state(self):
        from .engagement import get_following

        return get_following(self)

    def not_interested(self):
        from .engagement import not_interested

        return not_interested(self)

    def undo_feedback(self):
        from .engagement import undo_feedback

        return undo_feedback(self)

    def copy_link(self):
        from .links import copy_link

        return copy_link(self)

    def read_more(self, *, max_scrolls=4, pause_at_inline_limit=False):
        from .inspection import read_more

        return read_more(
            self, max_scrolls=max_scrolls, pause_at_inline_limit=pause_at_inline_limit
        )

    def frame_media(self, *, index=0):
        from .inspection import frame_media

        return frame_media(self, index=index)

    def inspect_media(self, *, index=0, frame_count=1, interval=1.0, max_scrolls=0):
        from .inspection import inspect_media

        return inspect_media(
            self,
            index=index,
            frame_count=frame_count,
            interval=interval,
            max_scrolls=max_scrolls,
        )

    def visit_profile(self):
        from .inspection import visit_profile

        return visit_profile(self)

    def inspect_thread(self, *, max_posts=10, max_scrolls=4, max_entry_scrolls=0):
        from .inspection import inspect_thread

        return inspect_thread(
            self,
            max_posts=max_posts,
            max_scrolls=max_scrolls,
            max_entry_scrolls=max_entry_scrolls,
        )
