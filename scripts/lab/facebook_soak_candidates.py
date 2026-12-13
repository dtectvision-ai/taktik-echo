"""Read-only opportunity inventory, without granting navigation or coverage authority."""

import hashlib
import json
import os
import re
import tempfile
from dataclasses import asdict
from pathlib import Path
from xml.etree import ElementTree as ET

PACKAGE = "com.facebook.katana"
TAB = re.compile(r"^(\w+) search results, .+$")
POST_MENU = re.compile(r"^More options for .+[’']s post$")
GALLERY = re.compile(
    r"^(?:View (?:all )?photos|Open (?:photo|gallery)|\+\d+ photos)$", re.IGNORECASE
)
EMPTY = {
    "no results found",
    "no results",
    "we couldn't find any results",
    "no results for your search",
}


def atomic_json(path, value):
    """Publish a complete document to readers in other processes."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix="." + path.name, dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as output:
            json.dump(value, output, indent=2, ensure_ascii=False)
            output.write("\n")
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _label(node):
    return (node.get("text") or node.get("content-desc") or "").strip()


def _rect(node):
    match = re.fullmatch(
        r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]", node.get("bounds", "")
    )
    if not match:
        return None
    rect = tuple(map(int, match.groups()))
    return rect if rect[2] > rect[0] and rect[3] > rect[1] else None


def _native_rect(node):
    """The rectangle of a node `_native` accepted, which always has one."""
    rect = _rect(node)
    if rect is None:
        raise ValueError(f"A {node.get('class')} node has no positive bounds.")
    return rect


def _contains(outer, inner):
    return (
        outer is not None
        and inner is not None
        and outer[0] <= inner[0] < inner[2] <= outer[2]
        and outer[1] <= inner[1] < inner[3] <= outer[3]
    )


def _native(node):
    return (
        node.get("package") == PACKAGE
        and node.get("visible-to-user") != "false"
        and node.get("enabled") == "true"
        and _rect(node) is not None
    )


def _actionable(node):
    if not _native(node) or node.get("clickable") != "true":
        return False
    # Reader metadata, if present, must not contradict ordinary clickability.
    actions = node.get("actions") or node.get("action-ids")
    return (
        actions is None
        or "ACTION_CLICK" in actions
        or "16" in re.findall(r"\d+", actions)
    )


def _metadata(node):
    return dict(node.attrib)


def _owner(node, parents):
    """Find a bounded source subtree containing exactly one native post-menu control."""
    current = parents.get(node)
    while current is not None:
        if (
            current.tag == "hierarchy"
            or current.get("scrollable") == "true"
            or current.get("resource-id") == "android:id/content"
        ):
            return None
        if any(
            item.get("class")
            in {"android.app.ActionBar$Tab", "android.widget.TabWidget"}
            for item in current.iter("node")
        ):
            return None
        menus = [
            item
            for item in current.iter("node")
            if POST_MENU.fullmatch(_label(item))
            and item.get("class") == "android.widget.Button"
            and _actionable(item)
        ]
        if len(menus) > 1:
            return None
        if menus:
            if _contains(_rect(current), _rect(node)) and _contains(
                _rect(current), _rect(menus[0])
            ):
                return {"container": _metadata(current), "menu": _metadata(menus[0])}
            return None
        current = parents.get(current)
    return None


def _search_context(nodes):
    tabs = [
        node
        for node in nodes
        if node.get("class") == "android.widget.TabWidget"
        and _tab_category(node) is not None
        and _actionable(node)
    ]
    edits = [
        node
        for node in nodes
        if node.get("class") == "android.widget.EditText" and _native(node)
    ]
    selected = [node for node in tabs if node.get("selected") == "true"]
    if len(edits) != 1 or not edits[0].get("text") or len(selected) != 1:
        return None
    return {
        "query": edits[0].get("text"),
        "category": _tab_category(selected[0]),
        "tabs": [_metadata(node) for node in tabs],
        "available_tabs": [_tab_category(node) for node in tabs],
        "query_control": _metadata(edits[0]),
    }


def _tab_category(node):
    match = TAB.fullmatch(_label(node))
    return match.group(1).lower() if match else None


def _empty_candidate(nodes, search):
    if search is None:
        return None
    bottom = max(_rect_from_attributes(tab)[3] for tab in search["tabs"])
    body = [node for node in nodes if _native(node) and _native_rect(node)[1] >= bottom]
    empty_labels = [
        node
        for node in body
        if node.get("class") in {"android.widget.TextView", "android.view.ViewGroup"}
        and node.get("clickable") != "true"
        and _empty_label(_label(node))
    ]
    if len(empty_labels) != 1:
        return None
    # An empty label beside an actionable result or suggestion is not an empty feed.
    result_signals = [
        node
        for node in body
        if _actionable(node)
        or node.get("class") in {"android.widget.ImageView", "android.widget.VideoView"}
        or POST_MENU.fullmatch(_label(node))
        or re.search(
            r"(?:suggested|suggestions|related searches|people you may know)",
            _label(node),
            re.IGNORECASE,
        )
    ]
    other_text = [
        node
        for node in body
        if _label(node)
        and node not in empty_labels
        and not _label(node)
        .casefold()
        .startswith(("try ", "check your spelling", "make sure ", "use different "))
    ]
    if result_signals or other_text:
        return None
    return {
        "case": "no_results",
        "basis": "native empty label in exact query/category with no exposed result or suggestion controls",
        "search": search,
        "empty_control": _metadata(empty_labels[0]),
        "result_controls": [],
        "tentative": True,
    }


def _rect_from_attributes(attributes):
    return _native_rect(ET.Element("node", attributes))


def _empty_label(label):
    label = label.casefold().replace("’", "'").rstrip(".! ")
    return (
        label in EMPTY
        or len(label) < 250
        and re.fullmatch(
            r"(?:no results (?:found )?for .+|we (?:couldn't|didn't) find (?:any results|anything)(?: for .+)?)",
            label,
        )
        is not None
    )


def _gallery_label(label):
    member = re.fullmatch(r"Photo (\d+) of (\d+)(?:, expand photo)?", label)
    return bool(
        member
        and 1 <= int(member[1]) <= int(member[2])
        and int(member[2]) > 1
        or GALLERY.fullmatch(label)
    )


def _content_viewport(window, parents):
    rect = _rect(window)
    content = [
        node
        for node in window.iter("node")
        if node.get("resource-id") == "android:id/content"
    ]
    previous = window
    for node in content:
        ancestor = parents.get(node)
        while ancestor is not None and ancestor is not previous:
            ancestor = parents.get(ancestor)
        current = _rect(node)
        if ancestor is None or not _contains(rect, current):
            return None
        rect = current
        previous = node
    return rect


def _shared_candidates(xml, viewport):
    """Reuse native shared attribution without creating a public occurrence."""
    from taktik.core.social_media.facebook.ui.nodes import parse
    from taktik.core.social_media.facebook.ui.posts import feed_posts

    root = parse(xml)
    if root is None:
        return []
    windows = [node for node in root if node.get("package") == PACKAGE]
    if len(windows) != 1:
        return []
    candidates = []
    for post in feed_posts(windows[0], viewport, ()):
        shared = post.context.get("shared_post")
        if (
            not isinstance(shared, dict)
            or not post.author_display_name
            or not shared.get("author_display_name")
            or not shared.get("destination_display_name")
            or not shared.get("metadata")
            or post.embedded_bounds is None
        ):
            continue
        menus = [
            control
            for control in post.controls
            if control.label
            in {
                f"More options for {post.author_display_name}'s post",
                f"More options for {post.author_display_name}’s post",
            }
        ]
        if len(menus) != 1:
            continue
        candidates.append(
            {
                "case": "shared_post",
                "basis": "maintained pure shared parser verified native inset and outer action ownership before public adoption",
                "native_source_key": post.content_key,
                "outer": {
                    "author_display_name": post.author_display_name,
                    "caption": post.caption,
                    "caption_complete": post.caption_complete,
                    "destination_display_name": post.context.get(
                        "destination_display_name"
                    ),
                    "metadata": post.context.get("metadata"),
                    "audience": post.context.get("audience"),
                },
                "shared_post": shared,
                "outer_bounds": post.bounds,
                "embedded_bounds": post.embedded_bounds,
                "outer_menu": asdict(menus[0]),
                "outer_controls": [asdict(control) for control in post.controls],
                "parser_observable": post.observable,
                "public_adoption": False,
                "input_authority": False,
                "tentative": True,
            }
        )
    return candidates


def _reels_photo_owner(photo, parents):
    owner = parents.get(photo)
    pager = None
    while owner is not None:
        if not _native(owner):
            return None
        pager = parents.get(owner)
        if (
            pager is not None
            and pager.get("class") == "androidx.recyclerview.widget.RecyclerView"
        ):
            break
        owner = pager
    if (
        owner is None
        or pager is None
        or not _native(owner)
        or owner.get("class") != "android.view.ViewGroup"
        or not _native(pager)
        or pager.get("scrollable") != "true"
        or _rect(owner) != _rect(photo)
        or owner.get("clickable") != "false"
        or _label(owner)
    ):
        return None
    return owner


def _reels_photo_candidate(nodes, parents, viewport):
    selected = [
        node
        for node in nodes
        if re.fullmatch(r".+, tab \d+ of \d+(?:, .+)?", _label(node))
        and node.get("selected") == "true"
        and _actionable(node)
    ]
    photos = [
        node
        for node in nodes
        if node.get("class") == "android.widget.ImageView"
        and _label(node) == "Photo"
        and node.get("clickable") == "false"
    ]
    if (
        len(selected) != 1
        or not _label(selected[0]).startswith("Reels, tab ")
        or len(photos) != 1
        or not _contains(viewport, _rect(photos[0]))
    ):
        return None
    photo = photos[0]
    owner = _reels_photo_owner(photo, parents)
    if owner is None:
        return None
    return {
        "case": "reels_photo",
        "basis": "native Photo image in one pager card with dedicated Reels selected",
        "workflow": "reels",
        "photo": _metadata(photo),
        "owner": _metadata(owner),
        "selected_tab": _metadata(selected[0]),
        "public_adoption": False,
        "input_authority": False,
        "tentative": True,
    }


def inventory(xml):
    """Inspect raw XML before a public parser can reject an unfamiliar layout.

    Returned candidates are evidence leads only. They authorize no input and never
    establish successful public recognition, inspection, return or advancement.
    """
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as error:
        return {"search": None, "candidates": [], "parse_error": str(error)}
    windows = [node for node in root if node.get("package") == PACKAGE]
    if len(windows) != 1:
        return {"search": None, "candidates": [], "reason": "no unique Facebook window"}
    window = windows[0]
    # An overlapping foreign window removes visibility authority for discovery too.
    parents = {child: parent for parent in window.iter() for child in parent}
    rect = _content_viewport(window, parents)
    if rect is None or any(
        _overlaps(rect, _rect(other)) for other in root if other is not window
    ):
        return {"search": None, "candidates": [], "reason": "covered Facebook window"}
    nodes = [
        node
        for node in window.iter("node")
        if _native(node) and _visible_ancestors(node, parents)
    ]
    search = _search_context(nodes)
    from scripts.lab.facebook_collage_candidates import unindexed_collages

    candidates = unindexed_collages(xml, rect) if search is None else []
    photo = _reels_photo_candidate(nodes, parents, rect) if search is None else None
    if photo is not None:
        candidates.append(photo)
    for node in nodes:
        label = _label(node)
        gallery = _gallery_label(label) and _actionable(node)
        ad_control = (
            label in {"Why am I seeing this ad?", "Ad preferences"}
            and node.get("class") == "android.widget.Button"
            and _actionable(node)
        )
        disclosure = label == "Sponsored" and (
            re.search(
                r"(?:sponsor|disclosure|ad_label)",
                node.get("resource-id", ""),
                re.IGNORECASE,
            )
            or node.get("content-desc") == "Sponsored"
            and node.get("class") == "android.widget.Button"
            and _actionable(node)
        )
        if not (gallery or ad_control or disclosure):
            continue
        owner = _owner(node, parents)
        if owner and gallery:
            candidates.append(
                {
                    "case": "gallery",
                    "basis": "actionable native media control under one source-owned post menu",
                    "control": _metadata(node),
                    "owner": owner,
                    "tentative": True,
                    "input_authority": False,
                }
            )
        if owner and (ad_control or disclosure):
            candidates.append(
                {
                    "case": "sponsored",
                    "basis": "native ad control/disclosure with source-owner clues",
                    "control": _metadata(node),
                    "owner": owner,
                    "tentative": True,
                }
            )
    if search and "posts" in search["available_tabs"]:
        candidates.append(
            {
                "case": "search_posts",
                "basis": "actual enabled native Posts category",
                "search": search,
                "tentative": True,
            }
        )
    empty = _empty_candidate(nodes, search)
    if empty:
        candidates.append(empty)
    pictures = [
        node
        for node in nodes
        if node.get("class") == "android.widget.ImageView"
        and _label(node).endswith(" profile picture")
    ]
    if len(pictures) >= 2:
        candidates.extend(_shared_candidates(xml, rect))
    return {"search": search, "candidates": candidates}


def _visible_ancestors(node, parents):
    current = parents.get(node)
    while current is not None:
        if current.get("visible-to-user") == "false" or not _contains(
            _rect(current), _rect(node)
        ):
            return False
        current = parents.get(current)
    return True


def _overlaps(first, second):
    return (
        second is not None
        and first[0] < second[2]
        and second[0] < first[2]
        and first[1] < second[3]
        and second[1] < first[3]
    )


class CandidateStore:
    """Publish immutable copies before exposing a candidate to campaign workers."""

    def __init__(self, capture, registry, binding):
        self.capture = capture
        self.registry = registry
        self.binding = binding
        self.seen = set()
        self.search = None
        self.search_history = {}
        self.count = 0
        self.raw_samples = {}
        self.current_candidates = []

    def raw(self, xml, entry):
        found = inventory(xml)
        self.current_candidates = found["candidates"]
        self.search = found["search"]
        if self.search:
            prior = self.search_history.get(self.search["query"], {})
            self.search_history[self.search["query"]] = {
                **self.search,
                "available_tabs": sorted(
                    set(prior.get("available_tabs", ()))
                    | set(self.search["available_tabs"])
                ),
            }
        for candidate in found["candidates"]:
            key = json.dumps(candidate, sort_keys=True, ensure_ascii=False)
            digest = hashlib.sha256(xml.encode("utf-8")).hexdigest()
            samples = self.raw_samples.setdefault(key, set())
            if digest in samples or len(samples) >= 3:
                continue
            samples.add(digest)
            self.publish(
                candidate["case"], {**candidate, "raw_sha256": digest}, [entry]
            )

    def publish(self, case, detail, reads):
        signature = hashlib.sha256(
            json.dumps([case, detail], sort_keys=True, ensure_ascii=False).encode()
        ).hexdigest()
        if signature in self.seen:
            return False
        self.seen.add(signature)
        directory = self.capture.output / "candidates" / f"{self.count:05}-{case}"
        directory.mkdir(parents=True)
        files = {}
        for read in reads:
            if "file" not in read:
                continue
            source = self.capture.output / read["file"]
            destination = directory / source.name
            destination.write_bytes(source.read_bytes())
            files[destination.name] = sha256(destination)
        evidence = {
            "case": case,
            "tentative": True,
            "coverage_credit": False,
            "run": str(self.capture.output),
            "binding": self.binding,
            "detail": detail,
            "files": files,
        }
        path = directory / "evidence.json"
        atomic_json(path, evidence)
        self.count += 1
        return self.registry.offer(
            case,
            {
                "path": str(path),
                "sha256": sha256(path),
                "run": str(self.capture.output),
                "tentative": True,
            },
        )
