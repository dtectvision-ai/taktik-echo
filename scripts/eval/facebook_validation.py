"""Coverage accounting and reversible state assertions for owned Facebook runs."""

from collections import Counter
from dataclasses import dataclass, field
from io import BytesIO
from math import isfinite

from PIL import Image

from taktik.core.shared.phone_interaction import InteractionError, Status
from taktik.core.shared.post_urls import canonicalize

REQUIRED = frozenset(
    {
        "home",
        "search_posts",
        "search_reels",
        "reels",
        "read_more",
        "long_caption",
        "image",
        "video",
        "shared_post",
        "comments",
        "profile",
        "like_restored",
        "save_restored",
        "follow_restored",
        "feedback_undo",
        "direct_link",
        "opaque_link",
        "cleanup",
    }
)
OUTCOMES = frozenset(
    {
        "candidate",
        "eligible",
        "attempted",
        "verified",
        "restoration_failed",
        "unavailable",
        "uncertain",
    }
)


@dataclass
class Coverage:
    events: list[dict] = field(default_factory=list)

    def record(self, feature, outcome, **evidence):
        if outcome not in OUTCOMES:
            raise ValueError("Unknown Facebook coverage outcome.")
        if outcome == "verified" and not evidence:
            raise ValueError("Success credit requires native evidence.")
        self.events.append({"feature": feature, "outcome": outcome, **evidence})

    def missing(self, required=REQUIRED):
        verified = {e["feature"] for e in self.events if e["outcome"] == "verified"}
        return sorted(set(required) - verified)

    def summary(self, seconds, *, required=REQUIRED, minimum_seconds=10800):
        failures = [
            e
            for e in self.events
            if e["outcome"] in {"restoration_failed", "uncertain"}
        ]
        return {
            "passed": seconds >= minimum_seconds
            and not self.missing(required)
            and not failures,
            "seconds": seconds,
            "missing": self.missing(required),
            "outcomes": dict(Counter(e["outcome"] for e in self.events)),
            "failures": failures,
        }

    def prioritize(self, features):
        counts = Counter(
            e["feature"] for e in self.events if e["outcome"] == "verified"
        )
        scarce = {"save_restored": 0, "feedback_undo": 1, "follow_restored": 2}
        return sorted(features, key=lambda f: (counts[f], scarce.get(f, 3), f))


def state_round_trip(
    browser, observation, *, feature, initial, setter, state, coverage
):
    """Credit only verified changes and verified restoration to a known state."""
    if not isinstance(initial, bool):
        coverage.record(feature, "unavailable", reason="unknown initial state")
        return
    coverage.record(feature, "eligible", identity=observation.identity)
    coverage.record(feature, "attempted", identity=observation.identity)
    try:
        setter(observation, not initial)
        changed = browser.observe()
        if state(changed) != (not initial):
            raise RuntimeError("Native changed state was not verified.")
        setter(changed, initial)
        restored = browser.observe()
        if restored.identity != observation.identity or state(restored) != initial:
            raise RuntimeError("Native original state was not restored.")
    except InteractionError as error:
        coverage.record(
            feature,
            "uncertain"
            if error.result.status == Status.UNCERTAIN
            else "restoration_failed",
            identity=observation.identity,
            reason=str(error),
        )
        raise
    except BaseException as error:
        coverage.record(
            feature,
            "restoration_failed",
            identity=observation.identity,
            reason=str(error),
        )
        raise
    coverage.record(
        feature, "verified", identity=observation.identity, restored_state=initial
    )


def _same_source(browser, observation):
    current = browser.observe(previous=observation)
    if (current.identity, current.source_key) != (
        observation.identity,
        observation.source_key,
    ):
        raise RuntimeError("Inspection did not retain its original occurrence.")
    return current


def feedback_round_trip(browser, observation, *, coverage):
    """Restore one public feedback action before doing any other inspection."""
    source = _same_source(browser, observation)
    coverage.record("feedback_undo", "attempted", identity=source.identity)
    try:
        changed = browser.not_interested(source)
        successor = browser.observe()
        if (
            changed.advanced is not True
            or successor.workflow != source.workflow
            or successor.identity == source.identity
            or successor.source_key == source.source_key
        ):
            raise RuntimeError("Feedback did not establish an independent successor.")
        undone = browser.undo_feedback(successor)
        restored = browser.observe()
        if (
            undone.advanced is not False
            or restored.workflow != source.workflow
            or restored.source_key != source.source_key
            or restored.identity in {source.identity, successor.identity}
        ):
            raise RuntimeError(
                "Feedback did not restore its source as a new occurrence."
            )
    except BaseException as error:
        coverage.record(
            "feedback_undo",
            "uncertain"
            if isinstance(error, InteractionError)
            and error.result.status == Status.UNCERTAIN
            else "restoration_failed",
            identity=source.identity,
            reason=f"{type(error).__name__}: {error}",
        )
        raise
    report = {
        "source": {"identity": source.identity, "source_key": source.source_key},
        "successor": {
            "identity": successor.identity,
            "source_key": successor.source_key,
        },
        "restored": {
            "identity": restored.identity,
            "source_key": restored.source_key,
        },
    }
    coverage.record("feedback_undo", "verified", **report)
    return report


def _bounded_scrolls(report, maximum):
    scrolls = report.get("scrolls", 0)
    if type(scrolls) is not int or not 0 <= scrolls <= maximum:
        raise RuntimeError("Inspection exceeded its requested scroll bound.")
    return scrolls


def check_caption(
    browser, observation, *, coverage, max_scrolls=4, pause_at_inline_limit=False
):
    if type(pause_at_inline_limit) is not bool:
        raise ValueError("Inline diagnostic checkpoint flag must be a bool.")
    source = _same_source(browser, observation)
    coverage.record("read_more", "attempted", identity=source.identity)
    options = {"pause_at_inline_limit": True} if pause_at_inline_limit else {}
    report = browser.read_more(source, max_scrolls=max_scrolls, **options)
    _same_source(browser, source)
    scrolls = _bounded_scrolls(report, max_scrolls)
    viewports = report.get("reading_viewports")
    if viewports is not None and (
        type(viewports) is not int
        or not 1 <= viewports <= scrolls + 1
        or report.get("text_complete") is not True
    ):
        raise RuntimeError("Caption reading viewports contradict traversal evidence.")
    extent = report.get("text_exceeds_viewport")
    if extent is not None and (
        type(extent) is not bool
        or report.get("text_complete") is not True
        or (extent and (viewports is None or viewports < 2))
    ):
        raise RuntimeError("Caption text extent contradicts reading evidence.")
    if "scrolls" in report and (
        report.get("stop_reason")
        not in {"complete", "scroll_limit", "unverified_continuation"}
        or (report.get("text_complete") is True)
        != (report.get("stop_reason") == "complete")
        or (report.get("stop_reason") == "scroll_limit" and scrolls != max_scrolls)
    ):
        raise RuntimeError("Caption completeness contradicts its traversal evidence.")
    if report.get("expanded") is not True:
        coverage.record(
            "read_more", "unavailable", reason="no native expansion", report=report
        )
        return report
    coverage.record("read_more", "verified", identity=source.identity, report=report)
    if (
        report.get("text_complete") is True
        and viewports is not None
        and viewports > 1
        and extent is True
    ):
        if not report.get("text") or report.get("original_text_complete") is not False:
            raise RuntimeError(
                "Long-caption coverage lacks an incomplete original and readable text."
            )
        coverage.record(
            "long_caption", "verified", identity=source.identity, report=report
        )
    return report


def check_media(
    browser, observation, *, coverage, index=0, frame_count=1, interval=1, max_scrolls=0
):
    if type(max_scrolls) is not int or not 0 <= max_scrolls <= 1:
        raise ValueError("Media coverage requires 0-1 framing scrolls.")
    source = _same_source(browser, observation)
    matches = [m for m in source.post_context["media"] if m["index"] == index]
    if len(matches) != 1:
        raise RuntimeError("Media coverage requires one explicit native index.")
    media = matches[0]
    feature = "image" if media["kind"] == "image" else "video"
    coverage.record(feature, "attempted", identity=source.identity, index=index)
    report = browser.inspect(
        source,
        index=index,
        frame_count=frame_count,
        interval=interval,
        **({"max_scrolls": max_scrolls} if max_scrolls else {}),
    )
    current = _same_source(browser, source)
    if max_scrolls or any(
        key in report
        for key in ("framing_requested", "framing_scrolls", "framing_movement")
    ):
        scrolls = report.get("framing_scrolls")
        movement = report.get("framing_movement")
        if (
            type(report.get("framing_requested")) is not int
            or report["framing_requested"] != max_scrolls
            or type(scrolls) is not int
            or not 0 <= scrolls <= max_scrolls
            or (scrolls == 0 and movement is not None)
            or (
                scrolls == 1
                and (
                    isinstance(movement, bool)
                    or not isinstance(movement, (int, float))
                    or not isfinite(movement)
                    or movement >= -2
                )
            )
        ):
            raise RuntimeError("Media coverage lacks bounded native framing evidence.")
        matches = [m for m in current.post_context["media"] if m["index"] == index]
        if len(matches) != 1 or any(
            matches[0].get(key) != media.get(key) for key in ("kind", "total")
        ):
            raise RuntimeError("Framing changed the native media index ownership.")
        media = matches[0]
    crop = tuple(report["crop"])
    outer = tuple(media["bounds"])
    if (
        report["source_key"] != source.source_key
        or report["index"] != index
        or report.get("total") != media.get("total")
        or len(report["frames"]) != frame_count
        or not outer[0] <= crop[0] < crop[2] <= outer[2]
        or not outer[1] <= crop[1] < crop[3] <= outer[3]
        or report["partial"] != (crop != outer)
        or report["view"] != "visible_source"
    ):
        raise RuntimeError(
            "Media coverage lacks matching source, crop, or frame evidence."
        )
    for frame in report["frames"]:
        with Image.open(BytesIO(frame)) as image:
            image.load()
            if image.size != (crop[2] - crop[0], crop[3] - crop[1]):
                raise RuntimeError(
                    "Captured frame dimensions do not match the native crop."
                )
    coverage.record(
        feature,
        "verified",
        identity=source.identity,
        report={k: v for k, v in report.items() if k != "frames"},
    )
    return report


def check_link(browser, observation, *, coverage):
    source = _same_source(browser, observation)
    coverage.record("copy_link", "attempted", identity=source.identity)
    reference = browser.copy_link(source)
    current = _same_source(browser, source)
    if (
        reference.source_key != source.source_key
        or (current.post_url, current.native_post_id)
        != (reference.url, reference.native_post_id)
        or canonicalize("facebook", reference.url)
        != (reference.url, reference.native_post_id)
    ):
        raise RuntimeError(
            "Native link coverage lacks a matching retained source reference."
        )
    coverage.record(
        "direct_link" if reference.native_post_id else "opaque_link",
        "verified",
        identity=source.identity,
        url=reference.url,
        native_post_id=reference.native_post_id,
    )
    return reference


def check_comments(browser, observation, *, coverage, max_posts=8, max_scrolls=1):
    source = _same_source(browser, observation)
    coverage.record("comments", "attempted", identity=source.identity)
    report = browser.inspect_thread(
        source, max_posts=max_posts, max_scrolls=max_scrolls
    )
    _same_source(browser, source)
    comments = report["comments"]
    scrolls = _bounded_scrolls(report, max_scrolls)
    if (
        report.get("complete") is not False
        or report.get("stop_reason")
        not in {"scroll_limit", "post_limit", "no_progress"}
        or (report.get("stop_reason") == "scroll_limit" and scrolls != max_scrolls)
        or (report.get("stop_reason") == "post_limit" and len(comments) != max_posts)
    ):
        raise RuntimeError(
            "Bounded comments must retain explicit incomplete traversal evidence."
        )
    if (
        report["source_key"] != source.source_key
        or len(comments) > max_posts
        or any(not c.get("author_display_name") or not c.get("text") for c in comments)
    ):
        raise RuntimeError("Comment coverage lacks bounded native attribution.")
    coverage.record(
        "comments",
        "verified" if comments else "unavailable",
        identity=source.identity,
        report=report,
    )
    return report


def check_profile(browser, observation, *, coverage):
    source = _same_source(browser, observation)
    coverage.record("profile", "attempted", identity=source.identity)
    report = browser.visit_profile(source)
    _same_source(browser, source)
    if (
        not source.author_display_name
        or report["author_display_name"] != source.author_display_name
    ):
        raise RuntimeError("Profile coverage does not identify the selected author.")
    coverage.record("profile", "verified", identity=source.identity, report=report)
    return report


def check_shared_post(browser, observation, *, coverage, max_scrolls=4, capture=None):
    """Separate verified shared browsing from complete visible-text inspection."""
    source = _same_source(browser, observation)
    shared = source.post_context.get("shared_post")
    if (
        not isinstance(shared, dict)
        or not source.author_display_name
        or not shared.get("author_display_name")
        or not shared.get("destination_display_name")
        or not shared.get("metadata")
        or type(shared.get("caption_complete")) is not bool
        or (shared["caption_complete"] and not shared.get("caption"))
    ):
        raise RuntimeError("Shared-post coverage requires separate native attribution.")
    coverage.record(
        "shared_post_browsing", "attempted", identity=source.identity, shared=shared
    )
    text = browser.read_more(source, max_scrolls=max_scrolls)
    if text.get("text") != source.caption or text.get("text_complete") is not True:
        raise RuntimeError("Shared inspection did not retain the outer commentary.")
    inspected = _same_source(browser, source)
    current_shared = inspected.post_context.get("shared_post")
    if (
        current_shared is None
        or any(
            shared.get(key) != current_shared.get(key)
            for key in (
                "author_display_name",
                "destination_display_name",
                "metadata",
                "audience",
                "disclosures",
                "post_url",
                "native_post_id",
                "author_profile_url",
                "destination_url",
            )
        )
        or (
            shared.get("accessibility_caption") is not None
            and shared.get("accessibility_caption")
            != current_shared.get("accessibility_caption")
        )
    ):
        raise RuntimeError("Shared content changed during text inspection.")
    original_complete = shared["caption_complete"]
    shared = current_shared
    embedded = text.get("shared_post")
    if not isinstance(embedded, dict):
        raise TypeError("Shared text inspection is unavailable.")
    scrolls = _bounded_scrolls(embedded, max_scrolls)
    if (
        embedded.get("source_key") != source.source_key
        or embedded.get("text") != shared.get("caption")
        or embedded.get("text_complete") != shared["caption_complete"]
        or embedded.get("accessibility_text") != shared.get("accessibility_caption")
        or embedded.get("author_display_name") != shared["author_display_name"]
        or embedded.get("destination_display_name")
        != shared["destination_display_name"]
        or embedded.get("metadata") != shared["metadata"]
        or embedded.get("disclosures") != shared.get("disclosures")
        or embedded.get("view") != "visible_source"
        or embedded.get("original_text_complete") != original_complete
        or (original_complete and scrolls != 0)
        or embedded.get("stop_reason")
        not in {
            "complete",
            "scroll_limit",
            "source_header_limit",
            "expansion_unavailable",
        }
        or (embedded.get("stop_reason") == "complete") != shared["caption_complete"]
        or (embedded.get("stop_reason") == "scroll_limit" and scrolls != max_scrolls)
    ):
        raise RuntimeError("Shared text inspection lacks matching source evidence.")
    if capture is not None and embedded["text_complete"]:
        capture(inspected)
        if _same_source(browser, source).post_context.get("shared_post") != shared:
            raise RuntimeError("Shared content changed during inspection capture.")
    profile = check_profile(browser, source, coverage=coverage)
    restored = _same_source(browser, source)
    restored_shared = restored.post_context.get("shared_post")
    if (
        not isinstance(restored_shared, dict)
        or type(shared.get("metadata_complete")) is not bool
        or type(restored_shared.get("metadata_complete")) is not bool
        or {**restored_shared, "metadata_complete": shared["metadata_complete"]}
        != shared
    ):
        raise RuntimeError("Shared content changed during the outer-profile visit.")
    browser.advance()
    successor = browser.observe()
    if (
        not browser.browsing_valid
        or successor.identity == source.identity
        or successor.workflow != source.workflow
    ):
        raise RuntimeError("Shared-post traversal did not verify a successor.")
    report = {
        "source_key": source.source_key,
        "outer_author": source.author_display_name,
        "outer_caption": source.caption,
        "shared_post": shared,
        "restored_shared_post": restored_shared,
        "profile": profile,
        "text_inspection": text,
        "successor_identity": successor.identity,
        "successor_source_key": successor.source_key,
        "embedded_inspection_complete": embedded is not None
        and embedded.get("text_complete") is True
        and shared.get("metadata_complete") is True,
    }
    coverage.record(
        "shared_post_browsing", "verified", identity=source.identity, report=report
    )
    if report["embedded_inspection_complete"]:
        coverage.record(
            "shared_post", "verified", identity=source.identity, report=report
        )
    return report
