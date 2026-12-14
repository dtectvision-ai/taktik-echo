"""A share whose outer header leaves the feed keeps moving only on verified inset evidence."""

from copy import deepcopy

import pytest
from lxml import etree
from unit.social_media.facebook.replay import xml

from taktik.core.shared.ui.geometry import bounds
from taktik.core.social_media.facebook.services.browsing.navigation import (
    motion,
    retain_module_owners,
    scroll_region,
)
from taktik.core.social_media.facebook.ui.screen import read_screen

SIZE = (1080, 2340)
OUTER = "Fixture Outer Author"


def read(name, damage=None):
    root = etree.fromstring(xml(name).encode())
    if damage is not None:
        damage(root)
    return read_screen(etree.tostring(root), SIZE)


def node(root, label):
    return root.xpath(f'.//*[@content-desc="{label}"]')[0]


def outer_header(root):
    return node(root, f"More options for {OUTER}’s post").getparent()


def inset(root):
    return node(root, "Fixture Embedded Author profile picture").getparent().getparent()


def lower(target, pixels):
    for item in target.iter("node"):
        left, top, right, bottom = bounds(item)
        item.set("bounds", f"[{left},{top + pixels}][{right},{bottom + pixels}]")


def rename(root, old, new):
    for item in root.iter("node"):
        for attribute in ("text", "content-desc"):
            item.set(attribute, item.get(attribute).replace(old, new))


def test_recycled_outer_name_row_leaves_an_unobservable_movable_share():
    before, after = read("home-shared-tall-4"), read("home-shared-tall-5")
    post = after.posts[0]
    assert post.author is None and not post.observable
    assert post.context["destination_display_name"] is None
    assert post.context["metadata"] == "1d•Shared with: Public"
    assert post.shared_identity[1:] == before.posts[0].shared_identity[1:]
    assert post.context["shared_post"] == before.posts[0].context["shared_post"]
    _, excluded = scroll_region(after)
    assert all(rect in excluded for rect in post.embedded_exclusions)
    assert motion(before, after) == -19


def header_below_edge(root):
    lower(outer_header(root), 4)


def foreign_menu_owner(root):
    item = node(root, f"More options for {OUTER}’s post")
    item.set("content-desc", "More options for Fixture Other Author’s post")


def leftover_name(root):
    meta = node(root, "1d•Shared with: Public")
    leftover = deepcopy(meta)
    for attribute in ("text", "content-desc"):
        leftover.set(attribute, "Fixture Outer Destination")
    meta.addnext(leftover)


def other_outer_owner(root):
    rename(root, OUTER, "Fixture Other Author")


def changed_embedded_body(root):
    body = node(root, "Fixture Embedded Author profile picture").getparent()
    for item in body.getparent()[1].iter("node"):
        if item.get("text"):
            item.set("text", "A different embedded body long enough to anchor")
            item.set("content-desc", item.get("text"))


@pytest.mark.parametrize(
    "damage",
    [
        header_below_edge,
        foreign_menu_owner,
        leftover_name,
        other_outer_owner,
        changed_embedded_body,
    ],
)
def test_unverified_recycled_header_never_proves_movement(damage):
    before = read("home-shared-tall-4")
    after = read("home-shared-tall-5", damage)
    assert not any(post.observable for post in after.posts)
    assert motion(before, after) is None


def test_headless_share_moves_on_its_inset_and_keeps_the_outer_owner():
    before, after = read("home-shared-headless-0"), read("home-shared-headless-1")
    assert not any(post.shared_identity for post in after.posts)
    assert motion(before, after) == -295
    (module,) = [
        m
        for m in retain_module_owners(before, after).navigation_modules
        if m.key[0] == "shared_body"
    ]
    assert module.owner == (OUTER, ("1h•Shared with: Public",))


def changed_embedded_metadata(root):
    rename(root, "AI content•12h", "AI content•9h")


def duplicate_inset(root):
    wrapper = inset(root).getparent()
    wrapper.addnext(deepcopy(wrapper))


def foreign_inset(root):
    inset(root).set("package", "com.example.foreign")


def detached_inset(root):
    target = inset(root)
    card = target.getparent().getparent()
    card[-1].append(target)


@pytest.mark.parametrize(
    "damage",
    [changed_embedded_metadata, duplicate_inset, foreign_inset, detached_inset],
)
def test_unverified_headless_inset_never_proves_movement(damage):
    before = read("home-shared-headless-0")
    after = read("home-shared-headless-1", damage)
    assert motion(before, after) is None
