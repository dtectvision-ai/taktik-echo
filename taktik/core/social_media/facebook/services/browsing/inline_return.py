"""Verify the captured inline collapse that reveals a previously absent Photo."""

from dataclasses import replace

from taktik.core.shared.ui.geometry import intersection


def body_bounds(post):
    if len(post.navigation_key) != 3 or len(post.navigation_key[2]) != 1:
        return None
    body = post.navigation_key[2][0]
    spans = [span for span in post.spans if span.text == body]
    return spans[0].bounds if len(spans) == 1 else None


def translated(rect, displacement):
    return rect[0], rect[1] + displacement, rect[2], rect[3] + displacement


def header_controls(post, body):
    return tuple(
        (control.label, control.bounds)
        for control in post.controls
        if control.bounds[3] <= body[1]
    )


def header_spans(post):
    labels = (post.navigation_key[0], *post.navigation_key[1])
    spans = [span for span in post.navigation_spans if span.text in labels]
    if len(spans) != len(labels) or any(not span.visible for span in spans):
        return ()
    return tuple((span.text, span.bounds) for span in spans)


def retained_header(source, expanded, current, displacement):
    original_body, expanded_body, current_body = map(
        body_bounds, (source, expanded, current)
    )
    if original_body is None or expanded_body is None or current_body is None:
        return False
    original_spans = header_spans(source)
    expected_spans = tuple(
        (text, translated(rect, displacement)) for text, rect in original_spans
    )
    original_controls = header_controls(source, original_body)
    expected_controls = tuple(
        (label, translated(rect, displacement)) for label, rect in original_controls
    )
    return (
        displacement < 0
        and source.author is not None
        and expanded.author is not None
        and current.author == expanded.author
        and expanded.author.bounds == translated(source.author.bounds, displacement)
        and current.bounds[:3]
        == expanded.bounds[:3]
        == (source.bounds[0], source.bounds[1] + displacement, source.bounds[2])
        and original_spans
        and header_spans(expanded) == header_spans(current) == expected_spans
        and original_controls
        and header_controls(expanded, expanded_body) == expected_controls
        and header_controls(current, current_body) == expected_controls
        and expanded_body[:3]
        == current_body[:3]
        == (original_body[0], original_body[1] + displacement, original_body[2])
    )


def retained_photo(expanded, current, screen):
    if len(expanded.media) != 1 or len(current.media) != 1:
        return False
    before, after = expanded.media[0], current.media[0]
    if any(
        media.kind != "image"
        or media.description
        or media.index is not None
        or media.total is not None
        or not media.visible
        for media in (before, after)
    ):
        return False
    old_body, new_body = body_bounds(expanded), body_bounds(current)
    if old_body is None or new_body is None:
        return False
    contraction = old_body[3] - new_body[3]
    return (
        contraction > 0
        and before.bounds[0::2] == after.bounds[0::2]
        and before.bounds[3] == after.bounds[3] >= screen.viewport[3]
        and before.bounds[1] - old_body[3] == after.bounds[1] - new_body[3] > 0
        and after.bounds[1] < screen.viewport[3]
    )


def revealed_photo_return(screen, source, expanded, displacement):
    if (
        screen.kind not in {"home", "feed"}
        or source.kind != "post"
        or source.media
        or source.shared_identity
        or source.context.get("shared_post")
        or source.context.get("album_count")
        or source.caption_complete is not False
        or screen.clipboard_text is not None
    ):
        return None
    candidates = [
        (index, post)
        for index, post in enumerate(screen.posts)
        if post.navigation_key == source.navigation_key
    ]
    if len(candidates) != 1:
        return None
    index, current = candidates[0]
    metadata = ("album_count", "audience", "translation", "advertising", "shared_post")
    if (
        not current.observable
        or current.caption_complete is not False
        or current.shared_identity
        or expanded.navigation_key[:2] != source.navigation_key[:2]
        or any(
            post.context.get(key) != source.context.get(key)
            for post in (expanded, current)
            for key in metadata
        )
        or replace(current, media=()).content_key != source.content_key
        or any(intersection(current.bounds, cover) for cover in screen.overlays)
        or not retained_header(source, expanded, current, displacement)
        or not retained_photo(expanded, current, screen)
    ):
        return None
    return index
