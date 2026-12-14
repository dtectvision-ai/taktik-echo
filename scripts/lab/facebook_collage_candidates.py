"""Source-owned unindexed collage leads, without viewer or media-index authority."""

import hashlib

from lxml import etree

from taktik.core.shared.ui.geometry import bounds, intersection, text_of
from taktik.core.social_media.facebook.ui.nodes import native, parse
from taktik.core.social_media.facebook.ui.posts import (
    album_counter,
    feed_posts,
    unlabeled_collage_counter,
)


def passive(node):
    return all(
        node.get(attribute) == "false"
        for attribute in ("clickable", "long-clickable", "checkable", "scrollable")
    )


def image_tile(node):
    return (
        native(node)
        and node.get("enabled") == "true"
        and node.get("class") == "android.widget.ImageView"
        and not text_of(node)
        and not len(node)
        and node.get("clickable") == "true"
        and all(
            node.get(attribute) == "false"
            for attribute in ("long-clickable", "checkable", "scrollable")
        )
    )


def counter_tile(node):
    return (
        native(node)
        and node.get("long-clickable") == "false"
        and node.get("checkable") == "false"
        and len(node) == 2
        and all(passive(child) for child in node)
        and album_counter(node[1])
        and unlabeled_collage_counter(node[1])
    )


def collage_members(node):
    if (
        not native(node)
        or node.get("class") != "android.view.ViewGroup"
        or text_of(node)
        or not passive(node)
    ):
        return []
    images = [child for child in node if image_tile(child)]
    counters = [child for child in node if child not in images]
    if (
        len(images) < 2
        or len(counters) > 1
        or any(not counter_tile(child) for child in counters)
    ):
        return []
    rectangles = [bounds(child) for child in node]
    if any(
        intersection(rectangle, other)
        for index, rectangle in enumerate(rectangles)
        for other in rectangles[index + 1 :]
    ):
        return []
    return images


def owner_menu(target, post):
    ancestors = list(target.iterancestors("node"))
    if any(
        not native(node)
        or node.get("enabled") != "true"
        or any(
            node.get(attribute) != "false"
            for attribute in ("clickable", "long-clickable", "checkable")
        )
        for node in ancestors
    ):
        return None
    cards = [node for node in ancestors if bounds(node) == post.bounds]
    if not cards or any(
        node.get("class") != "android.view.ViewGroup" or text_of(node) for node in cards
    ):
        return None
    inner_ancestors = ancestors[: ancestors.index(cards[-1]) + 1]
    if any(node.get("scrollable") != "false" for node in inner_ancestors):
        return None
    menus = [
        node
        for node in cards[-1].iter("node")
        if text_of(node).startswith("More options for ")
    ]
    if (
        len(menus) != 1
        or not native(menus[0])
        or menus[0].get("class") != "android.widget.Button"
        or menus[0].get("clickable") != "true"
        or text_of(menus[0])
        not in {
            f"More options for {post.author_display_name}’s post",
            f"More options for {post.author_display_name}'s post",
        }
    ):
        return None
    return cards[-1], menus[0]


def post_candidates(root, post):
    if (
        not post.observable
        or post.author is None
        or post.media
        or post.context.get("album_count") is not None
        or post.context.get("shared_post")
        or post.embedded_bounds is not None
    ):
        return []
    found = []
    groups = 0
    for node in root.iter("node"):
        images = collage_members(node)
        if not images:
            continue
        owners = [
            owner for image in images if (owner := owner_menu(image, post)) is not None
        ]
        if len(owners) != len(images):
            continue
        groups += 1
        if groups > 1:
            return []
        for image, (card, menu) in zip(images, owners):
            found.append(
                {
                    "case": "gallery",
                    "acquisition": "unindexed_collage",
                    "basis": "independent native clickable image leaves in one attributed collage; viewer response unknown",
                    "native_source_key": post.content_key,
                    "native_index": None,
                    "native_total": None,
                    "control": dict(image.attrib),
                    "node_path": root.getroottree().getpath(image),
                    "collage_bounds": bounds(node),
                    "collage_sha256": hashlib.sha256(etree.tostring(node)).hexdigest(),
                    "owner": {
                        "container": dict(card.attrib),
                        "menu": dict(menu.attrib),
                    },
                    "tentative": True,
                    "input_authority": False,
                }
            )
    return found


def unindexed_collages(xml, viewport):
    root = parse(xml)
    if root is None:
        return []
    windows = [node for node in root if node.get("package") == "com.facebook.katana"]
    if len(windows) != 1:
        return []
    return [
        candidate
        for post in feed_posts(windows[0], viewport, ())
        for candidate in post_candidates(root, post)
    ]
