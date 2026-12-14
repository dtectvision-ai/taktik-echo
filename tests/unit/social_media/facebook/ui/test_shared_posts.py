"""Native inset shares retain outer ownership across exposure, never invent a successor."""

from copy import deepcopy

import pytest
from lxml import etree
from unit.social_media.facebook.replay import Replay, with_home_chrome, xml
from unit.social_media.facebook.test_browser import ACCOUNT

from taktik.core.shared.phone_interaction import (
    InteractionCancelled,
    InteractionError,
    SessionExpired,
)
from taktik.core.shared.ui.geometry import bounds
from taktik.core.social_media.facebook.services.browsing import FacebookBrowser
from taktik.core.social_media.facebook.services.browsing.navigation import (
    motion,
    scroll_region,
)
from taktik.core.social_media.facebook.ui.screen import read_screen

SIZE = (1080, 2340)
AUTHOR = "Fixture Outer Author"
INNER = "Fixture Embedded Author"


def frame(number):
    return xml(f"home-shared-{number}")


def read(number):
    return read_screen(frame(number), SIZE)


def owners(root):
    option = root.xpath(
        './/*[starts-with(@content-desc,"More options for Fixture Outer")]'
    )[0]
    header = option.getparent()
    card = header.getparent()
    return card, header, card[2][0], card[2][0][0]


def test_native_partial_and_exposed_share_keep_separate_attribution():
    before, after = read(317), read(321)
    first, second = before.posts[0], after.posts[0]
    assert first.observable and second.observable
    assert first.content_key == second.content_key
    assert first.navigation_key == second.navigation_key
    assert motion(before, after) == -337
    for post in (first, second):
        assert post.author_display_name == AUTHOR
        assert post.caption == "Outer" and post.caption_complete is True
        assert post.context["destination_display_name"] == "Fixture Outer Destination"
        assert post.context["metadata"] == "3h•Shared with: Public"
        shared = post.context["shared_post"]
        assert shared["author_display_name"] == INNER
        assert shared["destination_display_name"] == "Fixture Embedded Destination"
        assert shared["metadata"] == "AI content•5d•Shared with: Public"
        assert shared["disclosures"] == ["AI content"]
        assert shared["caption_complete"] is False
        assert all(
            shared[key] is None
            for key in (
                "author_profile_url",
                "destination_url",
                "native_post_id",
                "post_url",
            )
        )
        assert not any(INNER in control.label for control in post.controls)
        assert not any("AI content" in span.text for span in post.spans)
    assert first.context["shared_post"]["caption"] is None
    assert not first.context["shared_post"]["metadata_complete"]
    assert second.context["shared_post"]["metadata_complete"]
    assert second.context["shared_post"]["caption"].startswith("Embedded first line")
    _, excluded = scroll_region(after)
    assert second.embedded_exclusions
    assert all(rect in excluded for rect in second.embedded_exclusions)


class NativeBoundary(Replay):
    active = False
    position = 0

    def swipe_points(self, points, duration):
        if not self.active:
            return super().swipe_points(points, duration)
        numbers = [277, 281, 285, 289, 293, 297, 301, 321]
        if self.position == len(numbers):
            raise RuntimeError("captured shared boundary exhausted without a successor")
        self.gestures.append(points)
        self.screen = f"native-{numbers[self.position]}"
        self.position += 1


@pytest.mark.parametrize("seed", [1, 2, 6])
def test_public_native_boundary_continues_then_refuses_missing_successor(
    monkeypatch, seed
):
    monkeypatch.setattr("taktik.core.shared.device.facade.time.sleep", lambda _: None)
    replay = NativeBoundary(seed=seed)
    replay.screens["home"] = frame(249)
    for number in [277, 281, 285, 289, 293, 297, 301, 317, 321]:
        replay.screens[f"native-{number}"] = frame(number)
    browser = FacebookBrowser(replay.phone, {"home"})
    try:
        browser.start(ACCOUNT, "home")
        replay.active = True
        replay.gestures.clear()
        replay.taps.clear()
        browser.advance()
        source = browser.observe()
        assert source.author_display_name == AUTHOR
        assert len(replay.gestures) == 7
        replay.screen = "native-317"
        assert browser.observe(previous=source).identity == source.identity
        with pytest.raises(
            InteractionError, match="captured shared boundary exhausted"
        ):
            browser.advance()
        assert replay.position == 8 and len(replay.gestures) == 8
        assert replay.taps == [] and not browser.browsing_valid
    finally:
        replay.phone.close().require()


@pytest.fixture
def running(monkeypatch):
    monkeypatch.setattr("taktik.core.shared.device.facade.time.sleep", lambda _: None)
    replay = Replay()
    replay.screens["home"] = with_home_chrome(frame(321))
    browser = FacebookBrowser(replay.phone, {"home"})
    browser.start(ACCOUNT, "home")
    source = browser.observe()
    assert source.author_display_name == AUTHOR
    replay.taps.clear()
    replay.gestures.clear()
    try:
        yield replay, browser, source
    finally:
        replay.phone.close().require()


def test_outer_caption_inspection_is_retained_without_embedded_text(running):
    replay, browser, source = running
    report = browser.read_more(source, max_scrolls=0)
    assert report["text"] == "Outer" and report["text_complete"] is True
    current = browser.observe(previous=source)
    assert current.post_context["text_inspection"] == report
    assert current.post_context["shared_post"]["caption_complete"] is False
    assert replay.taps == [] and replay.gestures == []


@pytest.mark.parametrize("change", ["outer", "embedded", "destination", "metadata"])
def test_stationary_changed_shared_content_invalidates_retained_inspection(
    running, change
):
    replay, browser, source = running
    browser.read_more(source, max_scrolls=0)
    root = etree.fromstring(replay.screens["home"].encode())
    card, header, inset, inner_header = owners(root)
    node = {
        "outer": card[1][0][0],
        "embedded": inset[1][0][0],
        "destination": header[1][1],
        "metadata": inner_header[2],
    }[change]
    for attribute in ("text", "content-desc"):
        node.set(attribute, node.get(attribute, "") + " changed")
    replay.screens["home"] = etree.tostring(root, encoding="unicode")
    with pytest.raises(InteractionError, match="changed outside navigation"):
        browser.observe(previous=source)
    assert not browser.browsing_valid and not browser._retained
    assert not replay.taps and not replay.gestures


def test_changed_known_shared_body_stops_advance_after_one_gesture(monkeypatch):
    from taktik.core.shared.ui.geometry import bounds

    monkeypatch.setattr("taktik.core.shared.device.facade.time.sleep", lambda _: None)
    replay = Replay()
    replay.screens["home"] = with_home_chrome(frame(321))
    root = etree.fromstring(frame(321).encode())
    card, _, inset, _ = owners(root)
    body = inset[1][0][0]
    for attr in ["text", "content-desc"]:
        body.set(attr, "Contradictory already-known embedded text")
    row = card.getparent().getparent().getparent()
    for node in row.iter("node"):
        left, top, right, bottom = bounds(node)
        node.set("bounds", f"[{left},{top - 100}][{right},{bottom - 100}]")
    replay.screens["changed"] = with_home_chrome(
        etree.tostring(root, encoding="unicode")
    )
    replay.next_scroll = "changed"
    browser = FacebookBrowser(replay.phone, {"home"})
    try:
        browser.start(ACCOUNT, "home")
        source = browser.observe()
        assert source.post_context["shared_post"]["accessibility_caption"]
        replay.taps.clear()
        replay.gestures.clear()
        with pytest.raises(InteractionError):
            browser.advance()
        assert not browser.browsing_valid
        assert not replay.taps
        assert len(replay.gestures) == 1
    finally:
        replay.phone.close().require()


@pytest.mark.parametrize("operation", ["read_more", "advance"])
def test_shared_reflow_keeps_author_stationary(running, operation):
    replay, browser, source = running
    root = etree.fromstring(replay.screens["home"].encode())
    card, header, _, _ = owners(root)
    for child in list(card)[1:]:
        for node in child.iter("node"):
            left, top, right, bottom = bounds(node)
            node.set("bounds", f"[{left},{top - 25}][{right},{bottom - 25}]")
    for node in (card, header):
        left, top, right, bottom = bounds(node)
        node.set("bounds", f"[{left},{top}][{right},{bottom - 25}]")
    changed = etree.tostring(root, encoding="unicode")
    after = read_screen(changed, (1080, 2340))
    assert after.posts[0].observable
    assert motion(browser.browser._screen, after) is None
    replay.screens["reflow"] = changed
    replay.next_scroll = "reflow"
    with pytest.raises(InteractionError):
        if operation == "read_more":
            browser.read_more(source, max_scrolls=1)
        else:
            browser.advance()
    assert len(replay.gestures) == 1
    assert not browser.browsing_valid


@pytest.mark.parametrize(
    "defect",
    [
        "duplicate_author",
        "duplicate_nested",
        "foreign_header",
        "hidden_header",
        "disabled_header",
        "unknown_bounds",
        "outside_parent",
        "foreign_body",
        "wrong_picture",
        "wrong_header_role",
        "reversed_authors",
        "detached_inset",
    ],
)
def test_unverified_shared_ownership_provides_no_outer_post(defect):
    root = etree.fromstring(frame(321).encode())
    card, _, inset, header = owners(root)
    if defect == "duplicate_author":
        header[1].append(deepcopy(header[1][0]))
    elif defect == "duplicate_nested":
        card.append(deepcopy(card[2]))
    elif defect == "foreign_header":
        header.set("package", "com.example.foreign")
    elif defect == "hidden_header":
        header.set("visible-to-user", "false")
    elif defect == "disabled_header":
        header.set("enabled", "false")
    elif defect == "unknown_bounds":
        inset.set("bounds", "unknown")
    elif defect == "outside_parent":
        inset.set("bounds", "[0,100][1080,2340]")
    elif defect == "foreign_body":
        inset[1][0][0].set("package", "com.example.foreign")
    elif defect == "wrong_picture":
        header[0].set("content-desc", "Different profile picture")
    elif defect == "wrong_header_role":
        header.set("class", "android.widget.Button")
    elif defect == "reversed_authors":
        header[1].insert(0, header[1][1])
    elif defect == "detached_inset":
        card[1].append(inset)
    screen = read_screen(etree.tostring(root), SIZE)
    assert not any(post.observable for post in screen.posts)
    assert motion(read(317), screen) is None


def test_changed_known_embedded_body_cannot_prove_movement():
    root = etree.fromstring(frame(321).encode())
    _, _, inset, _ = owners(root)
    before = read_screen(etree.tostring(root), SIZE)
    node = inset[1][0][0]
    node.set("text", "Different embedded body")
    node.set("content-desc", "Different embedded body")
    # Synthetic independent translation preserves all original outer landmarks.
    from taktik.core.shared.ui.geometry import bounds

    card = owners(root)[0].getparent().getparent().getparent()
    for node in card.iter("node"):
        left, top, right, bottom = bounds(node)
        node.set("bounds", f"[{left},{top - 100}][{right},{bottom - 100}]")
    after = read_screen(etree.tostring(root), SIZE)
    assert before.posts[0].navigation_key == after.posts[0].navigation_key
    assert motion(before, after) is None


def test_removed_resource_ids_do_not_change_native_shared_ownership():
    root = etree.fromstring(frame(321).encode())
    card = owners(root)[0]
    for node in card.iter("node"):
        node.attrib.pop("resource-id", None)
    post = read_screen(etree.tostring(root), SIZE).posts[0]
    assert post.context == read(321).posts[0].context


def test_unrelated_native_interest_prompt_is_outside_shared_owner():
    screen = read(317)
    assert any(span.text == "Are you interested in this post?" for span in screen.spans)
    post = screen.posts[0]
    assert "Are you interested in this post?" not in post.navigation_key[2]
    assert not any(
        control.label in {"Interested", "Not interested"} for control in post.controls
    )


@pytest.mark.parametrize(
    "defect",
    [
        "missing_picture_label",
        "interactive_metadata",
        "nested_menu",
        "named_header",
        "inactive_header",
    ],
)
def test_malformed_nested_header_never_falls_back_to_flat_post(defect):
    root = etree.fromstring(frame(321).encode())
    _, outer_header, _, inner_header = owners(root)
    if defect == "missing_picture_label":
        inner_header[0].set("content-desc", "An unfamiliar profile control")
    elif defect == "named_header":
        inner_header.set("content-desc", "Unexpected header label")
    elif defect == "inactive_header":
        inner_header.set("clickable", "false")
    elif defect == "interactive_metadata":
        inner_header[2].set("class", "android.widget.Button")
        inner_header[2].set("clickable", "true")
    else:
        button = deepcopy(outer_header[3])
        button.set("content-desc", f"More options for {INNER}’s post")
        button.set("bounds", "[850,1910][950,1990]")
        inner_header.append(button)
    assert not any(
        post.observable for post in read_screen(etree.tostring(root), SIZE).posts
    )


@pytest.mark.parametrize("marker", ["… more", "... See more", "native_control"])
def test_embedded_truncation_stays_incomplete_when_whole_inset_is_visible(marker):
    from taktik.core.shared.ui.geometry import bounds

    root = etree.fromstring(frame(321).encode())
    card, _, inset, _ = owners(root)
    caption = inset[1][0][0]
    for attr in ["text", "content-desc"]:
        caption.set(
            attr, "An embedded caption" + (marker if marker != "native_control" else "")
        )
    if marker == "native_control":
        caption[0].set("text", "more")
        caption[0].set("content-desc", "more")
    row = card.getparent().getparent().getparent()
    for node in row.iter("node"):
        left, top, right, bottom = bounds(node)
        node.set("bounds", f"[{left},{top - 100}][{right},{bottom - 100}]")
    post = read_screen(etree.tostring(root), SIZE).posts[0]
    assert post.context["shared_post"]["caption"]
    assert post.context["shared_post"]["caption_complete"] is False


def test_same_display_name_does_not_merge_outer_and_embedded_owners():
    root = etree.fromstring(frame(321).encode())
    inner_header = owners(root)[3]
    for node in inner_header.iter("node"):
        for attr in ["text", "content-desc"]:
            if node.get(attr):
                node.set(attr, node.get(attr).replace(INNER, AUTHOR))
    post = read_screen(etree.tostring(root), SIZE).posts[0]
    assert post.observable and post.author_display_name == AUTHOR
    assert post.context["shared_post"]["author_display_name"] == AUTHOR
    assert (
        post.context["shared_post"]["destination_display_name"]
        == "Fixture Embedded Destination"
    )
    assert post.context["destination_display_name"] == "Fixture Outer Destination"


def test_native_preview_collapse_is_not_feed_movement():
    before, after = [
        read_screen(xml(f"home-shared-preview-{stage}"), SIZE)
        for stage in ["before", "after"]
    ]
    first, second = before.posts[0], after.posts[0]
    assert first.content_key == second.content_key
    assert first.caption == second.caption == "Outer"
    assert first.bounds[1] == second.bounds[1]
    assert first.bounds[3] != second.bounds[3]
    assert motion(before, after) is None
    assert motion(after, before) is None
    for post in [first, second]:
        assert post.context["shared_post"]["caption_complete"] is True
        assert post.context["shared_post"]["caption"].startswith("Embedded first line")
        assert post.context["shared_post"]["post_url"] is None
        assert post.context["shared_post"]["destination_url"] is None
    assert any(control.label.startswith("Shared Link: ") for control in after.controls)
    assert not any(
        control.label.startswith("Shared Link: ") for control in second.controls
    )


@pytest.mark.parametrize("seed", [1, 2])
def test_public_startup_retains_native_zero_motion_refusal(monkeypatch, seed):
    monkeypatch.setattr("taktik.core.shared.device.facade.time.sleep", lambda _: None)
    replay = Replay(seed=seed)
    replay.screens["home"] = xml("home-shared-preview-before")
    replay.screens["collapsed-preview"] = xml("home-shared-preview-after")
    replay.next_scroll = "collapsed-preview"
    browser = FacebookBrowser(replay.phone, {"home"})
    try:
        with pytest.raises(
            InteractionError, match="Cannot verify movement toward the Home toolbar"
        ):
            browser.start(ACCOUNT, "home")
        assert len(replay.gestures) == 1
        assert not replay.taps and not browser.browsing_valid
    finally:
        replay.phone.close().require()


@pytest.mark.parametrize("stage", ["before", "after"])
def test_public_visible_shared_text_inspection_then_outer_profile_return(
    monkeypatch, stage
):
    monkeypatch.setattr("taktik.core.shared.device.facade.time.sleep", lambda _: None)
    replay = Replay()
    replay.screens["home"] = with_home_chrome(xml(f"home-shared-preview-{stage}"))
    replay.screens["author-profile"] = xml("author-profile").replace(
        "מקור בדיקה", AUTHOR
    )
    replay.transitions["home", AUTHOR] = "author-profile"
    replay.returns["author-profile"] = "home"
    browser = FacebookBrowser(replay.phone, {"home"})
    try:
        browser.start(ACCOUNT, "home")
        source = browser.observe()
        replay.taps.clear()
        report = browser.read_more(source, max_scrolls=0)
        shared = report["shared_post"]
        assert report["text"] == "Outer"
        assert shared["text_complete"] is (stage == "after")
        assert shared["source_key"] == source.source_key
        assert shared["text"].startswith("Embedded first line")
        assert shared["author_display_name"] == INNER
        assert shared["view"] == "visible_source" and shared["scrolls"] == 0
        profile = browser.visit_profile(source)
        assert profile["author_display_name"] == AUTHOR
        assert browser.observe(previous=source).identity == source.identity
        assert replay.taps == [AUTHOR]
    finally:
        replay.phone.close().require()


def test_only_owned_anonymous_image_pair_is_a_shared_drag_surface():
    from dataclasses import replace

    from taktik.core.shared.ui.geometry import bounds, intersection
    from taktik.core.social_media.facebook.ui.shared_posts import image_tile_surfaces

    root = etree.fromstring(xml("home-shared-preview-before").encode())
    inset = owners(root)[2]
    images = image_tile_surfaces(inset)
    assert len(images) == 2
    screen = read_screen(etree.tostring(root), SIZE)
    post = screen.posts[0]
    for image in images:
        assert not any(
            intersection(bounds(image), rect) for rect in post.embedded_exclusions
        )
    buy = screen.control("Buy")
    assert buy.bounds in post.embedded_exclusions
    region, excluded = scroll_region(
        replace(screen, scroll_regions=(post.embedded_bounds,))
    )
    assert region[1] >= bounds(images[0])[1]
    assert region[3] <= buy.bounds[1]
    assert all(not intersection(region, rect) for rect in excluded)


@pytest.mark.parametrize(
    "defect",
    [
        "named",
        "nested_control",
        "foreign",
        "unknown_bounds",
        "overlapping",
        "hidden",
        "disabled",
    ],
)
def test_ambiguous_image_pair_never_supplies_a_shared_drag_surface(defect):
    from taktik.core.shared.ui.geometry import bounds, intersection
    from taktik.core.social_media.facebook.ui.shared_posts import image_tile_surfaces

    root = etree.fromstring(xml("home-shared-preview-before").encode())
    inset = owners(root)[2]
    image, other = image_tile_surfaces(inset)
    if defect == "named":
        image.set("content-desc", "Buy")
    elif defect == "nested_control":
        image.append(deepcopy(inset[0][1][0]))
    elif defect == "foreign":
        image.set("package", "com.example.foreign")
    elif defect == "unknown_bounds":
        image.set("bounds", "unknown")
    elif defect == "overlapping":
        image.set("bounds", other.get("bounds"))
    elif defect == "hidden":
        image.set("visible-to-user", "false")
    elif defect == "disabled":
        image.set("enabled", "false")
    assert not image_tile_surfaces(inset)
    screen = read_screen(etree.tostring(root), SIZE)
    if defect in {"foreign", "unknown_bounds"}:
        assert screen.viewport in screen.scroll_exclusions
        with pytest.raises(InteractionError):
            scroll_region(screen)
    elif defect != "hidden":
        assert any(
            intersection(bounds(image), rect)
            for rect in screen.posts[0].embedded_exclusions
        )


@pytest.mark.parametrize("seed", [1, 2])
def test_public_shared_text_reframes_the_captured_occurrence_with_verified_motion(
    monkeypatch, seed
):
    monkeypatch.setattr("taktik.core.shared.device.facade.time.sleep", lambda _: None)
    replay = NativeBoundary(seed=seed)
    replay.screens["home"] = frame(249)
    for number in [277, 281, 285, 289, 293, 297, 301, 321]:
        replay.screens[f"native-{number}"] = frame(number)
    browser = FacebookBrowser(replay.phone, {"home"})
    try:
        browser.start(ACCOUNT, "home")
        replay.active = True
        browser.advance()
        source = browser.observe()
        replay.taps.clear()
        before = len(replay.gestures)
        assert source.post_context["shared_post"]["caption"] is None
        report = browser.read_more(source, max_scrolls=1)
        shared = report["shared_post"]
        assert shared["source_key"] == source.source_key
        assert shared["text"].startswith("Embedded first line")
        assert shared["text_complete"] is False
        assert shared["original_text_complete"] is False
        assert shared["scrolls"] == 1 and shared["stop_reason"] == "scroll_limit"
        current = browser.observe(previous=source)
        assert current.identity == source.identity
        assert current.post_context["shared_post"]["caption"] == shared["text"]
        assert current.post_context["text_inspection"] == report
        assert len(replay.gestures) == before + 1
        assert not replay.taps and browser.browsing_valid
    finally:
        replay.phone.close().require()


def test_uncaptured_embedded_expansion_stops_without_input(monkeypatch):
    monkeypatch.setattr("taktik.core.shared.device.facade.time.sleep", lambda _: None)
    root = etree.fromstring(xml("home-shared-preview-after").encode())
    body = owners(root)[2][1][0][0]
    for attribute in ["text", "content-desc"]:
        body.set(attribute, "Embedded caption still collapsed… more")
    replay = Replay()
    replay.screens["home"] = with_home_chrome(etree.tostring(root, encoding="unicode"))
    browser = FacebookBrowser(replay.phone, {"home"})
    try:
        browser.start(ACCOUNT, "home")
        source = browser.observe()
        replay.taps.clear()
        replay.gestures.clear()
        report = browser.read_more(source, max_scrolls=4)["shared_post"]
        assert report["text_complete"] is False
        assert report["scrolls"] == 0
        assert report["stop_reason"] == "expansion_unavailable"
        assert browser.observe(previous=source).identity == source.identity
        assert not replay.taps and not replay.gestures
    finally:
        replay.phone.close().require()


def test_shared_reframing_preserves_outer_header_without_extra_input(monkeypatch):
    from taktik.core.shared.ui.geometry import bounds

    monkeypatch.setattr("taktik.core.shared.device.facade.time.sleep", lambda _: None)
    root = etree.fromstring(xml("home-shared-preview-before").encode())
    card, _, inset, _ = owners(root)
    row = card.getparent().getparent().getparent()
    for node in row.iter("node"):
        left, top, right, bottom = bounds(node)
        node.set("bounds", f"[{left},{top - 650}][{right},{bottom - 650}]")
    # Synthetic tall continuation keeps the inset incomplete at the author-retention limit.
    for node in [
        inset,
        inset.getparent(),
        card,
        card.getparent(),
        card.getparent().getparent(),
        row,
    ]:
        left, top, right, _ = bounds(node)
        node.set("bounds", f"[{left},{top}][{right},2340]")
    replay = Replay()
    replay.screens["home"] = with_home_chrome(etree.tostring(root, encoding="unicode"))
    browser = FacebookBrowser(replay.phone, {"home"})
    try:
        browser.start(ACCOUNT, "home")
        source = browser.observe()
        replay.taps.clear()
        replay.gestures.clear()
        report = browser.read_more(source, max_scrolls=4)["shared_post"]
        assert report["text_complete"] is False
        assert report["scrolls"] == 0
        assert report["stop_reason"] == "source_header_limit"
        assert browser.observe(previous=source).identity == source.identity
        assert not replay.taps and not replay.gestures
    finally:
        replay.phone.close().require()


@pytest.mark.parametrize(
    "failure", ["version", "foreground", "deadline", "cancellation"]
)
def test_shared_inspection_preserves_lifecycle_guards_and_clears_reports(
    running, failure
):
    replay, browser, source = running
    browser.read_more(source, max_scrolls=0)
    assert browser._retained
    if failure == "version":
        replay.version_code += 1
    elif failure == "foreground":
        replay.foreground = lambda: "com.example.foreign"
    elif failure == "deadline":
        replay.phone.configure(deadline=replay.now)
    elif failure == "cancellation":
        replay.phone.configure(cancelled=lambda: True)
    expected = {"deadline": SessionExpired, "cancellation": InteractionCancelled}.get(
        failure, InteractionError
    )
    with pytest.raises(expected):
        browser.read_more(source, max_scrolls=1)
    assert not browser.browsing_valid and not browser._retained
    assert not replay.taps and not replay.gestures


@pytest.mark.parametrize(
    "defect", ["named", "nested_control", "clickable_cell", "overlapping", "gap"]
)
def test_ambiguous_image_collage_never_supplies_a_shared_drag_surface(defect):
    from taktik.core.social_media.facebook.ui.shared_posts import image_tile_surfaces

    root = etree.fromstring(xml("home-restart-collage-0").encode())
    inset = owners(root)[2]
    images = image_tile_surfaces(inset)
    first, second, _ = images
    if defect == "named":
        first.set("content-desc", "Buy")
    elif defect == "nested_control":
        first.append(deepcopy(owners(root)[1][-1]))
    elif defect == "clickable_cell":
        first.getparent().set("clickable", "true")
    elif defect == "overlapping":
        second.set("bounds", first.get("bounds"))
    else:
        left, top, right, bottom = bounds(first)
        first.set("bounds", f"[{left},{top}][{right},{(top + bottom) // 2}]")
    assert not image_tile_surfaces(inset)
    from taktik.core.shared.ui.geometry import intersection

    try:
        region, _ = scroll_region(read_screen(etree.tostring(root), SIZE))
    except InteractionError:
        return
    assert not any(intersection(region, bounds(image)) for image in images)
