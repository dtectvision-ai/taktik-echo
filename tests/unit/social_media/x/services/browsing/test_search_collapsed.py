"""A hidden search header retains context only across verified adapter scrolling."""

from dataclasses import replace
from unittest.mock import Mock

import pytest
from lxml import etree
from unit.paths import CORE

from taktik.core.shared.phone_interaction import ForegroundApp, Phone, Result, Status
from taktik.core.shared.ui.geometry import bounds
from taktik.core.social_media.x.services.browsing.navigation import (
    ADVANCE_READ_ATTEMPTS,
    X,
    XError,
    _alignment,
    _intersection,
    scroll_region,
)
from taktik.core.social_media.x.ui.screen import PACKAGE, read_screen

FIXTURES = CORE / "tests/unit/social_media/x/fixtures/search"
SIZE = (1080, 2340)


def document(stage):
    return (FIXTURES / f"results-{stage}-scroll.xml").read_text()


def app_at_expanded_results():
    before = read_screen(document("expanded-before"), SIZE)
    phone = Mock(spec=Phone)
    phone.foreground_app.return_value = ForegroundApp(
        PACKAGE, "com.twitter.app.main.MainActivity"
    )
    app = X(phone)
    app.timeline, app.query, app.result_tab = "search", "astronomy", "top"
    app.verified_account, app._expected = "@fixture_owner", "@fixture_owner"
    app._select(before, 0)
    return app, before


def test_captured_search_collapse_keeps_visible_tab_but_does_not_invent_query():
    screen = read_screen(document("collapsed-after"), SIZE)
    assert screen.kind == "search_results", screen.reason
    assert screen.collapsed and screen.query is None
    assert screen.tab == "Top"
    # The captured tab indicator extends below the row to y=331.
    assert screen.content_viewport == (0, 331, 1080, 2230)
    assert screen.observable_posts


def test_captured_collapse_requires_measured_movement_before_context_is_retained():
    app, before = app_at_expanded_results()
    after = read_screen(document("collapsed-after"), SIZE)
    result = app._advance_alignment(before, after, False)
    assert result[2] is True
    app._select(after, next(i for i, p in enumerate(after.posts) if p.observable))
    app.phone.read.side_effect = lambda what: {
        "size": SIZE,
        "hierarchy": document("collapsed-after"),
    }[what]
    assert app.observe().observable
    assert app.query == "astronomy"


@pytest.mark.parametrize(
    "problem", ["uncommanded", "tab", "query", "account", "stationary"]
)
def test_search_context_is_not_carried_into_an_unverified_collapse(problem):
    app, before = app_at_expanded_results()
    after = read_screen(document("collapsed-after"), SIZE)
    if problem == "uncommanded":
        with pytest.raises(XError):
            app._check_timeline(after, before)
        return
    if problem == "tab":
        after = replace(after, tab="Latest")
    elif problem == "query":
        before = replace(before, query="other query")
    elif problem == "account":
        app.verified_account = None
    else:
        after = replace(before, collapsed=True, query=None)
    with pytest.raises(XError):
        app._advance_alignment(before, after, False)


def unsettled_document():
    """Synthetic read of a list still being laid out.

    The departing row is not reported and the body of the next row trails its header.
    """
    root = etree.fromstring(document("collapsed-after").encode())
    (departing,) = root.xpath('.//*[@text="NASA JPL and 2 others"]/..')
    departing.getparent().remove(departing)
    (body,) = root.xpath('.//*[@text="Saturn .."]')
    left, top, right, bottom = bounds(body)
    body.set("bounds", f"[{left},{top + 40}][{right},{bottom + 40}]")
    return etree.tostring(root, encoding="unicode")


def replay_reads(app, documents):
    remaining = iter(documents)
    app.phone.read.side_effect = lambda what: (
        next(remaining) if what == "hierarchy" else {"size": SIZE}[what]
    )


def hierarchy_reads(app):
    reads = app.phone.read.call_args_list
    return [read for read in reads if read.args == ("hierarchy",)]


def test_unsettled_read_is_refused_as_ambiguous_on_its_own():
    app, before = app_at_expanded_results()
    with pytest.raises(XError, match="Cannot uniquely verify X advancement"):
        app._advance_alignment(before, read_screen(unsettled_document(), SIZE), False)


def test_ambiguous_read_after_a_gesture_is_reread_until_the_list_settles():
    app, before = app_at_expanded_results()
    replay_reads(app, [unsettled_document(), document("collapsed-after")])
    after, offset, moved = app._advance_snapshot(before, False)
    assert (offset, moved) == (1, True)
    assert after == read_screen(document("collapsed-after"), SIZE)
    assert len(hierarchy_reads(app)) == 2
    app.phone.gesture.assert_not_called()


def test_ambiguous_rereads_stay_bounded_and_then_refuse():
    app, before = app_at_expanded_results()
    replay_reads(app, [unsettled_document()] * (ADVANCE_READ_ATTEMPTS + 1))
    with pytest.raises(XError, match="Cannot uniquely verify X advancement"):
        app._advance_snapshot(before, False)
    assert len(hierarchy_reads(app)) == ADVANCE_READ_ATTEMPTS
    app.phone.gesture.assert_not_called()


def test_leaving_the_verified_results_is_refused_without_a_reread():
    app, before = app_at_expanded_results()
    replay_reads(
        app, [(FIXTURES / "for-you.xml").read_text(), document("collapsed-after")]
    )
    with pytest.raises(XError, match="X left the verified search query"):
        app._advance_snapshot(before, False)
    assert len(hierarchy_reads(app)) == 1


def test_expanded_tab_geometry_without_header_does_not_claim_collapse():
    root = etree.fromstring(document("expanded-before").encode())
    for label in ("Back", "Search"):
        node = root.xpath(".//*[@content-desc=$label]", label=label)[0]
        node.getparent().remove(node)
    assert read_screen(etree.tostring(root), SIZE).kind == "unsupported"


def test_reaching_home_from_collapsed_search_reveals_and_uses_back():
    app, before = app_at_expanded_results()
    collapsed = read_screen(document("collapsed-after"), SIZE)
    home = read_screen((FIXTURES / "for-you.xml").read_text(), SIZE)
    app.phone.gesture.return_value = Result(Status.SUCCESS)
    app.phone.tap.return_value = Result(Status.SUCCESS)
    app._wait_for = Mock(side_effect=[before, home])
    assert app._reach_home(collapsed) == home
    app.phone.gesture.assert_called_once()
    assert app.phone.gesture.call_args.args[1] == "down"
    app.phone.tap.assert_called_once()


def test_exhausted_post_regions_fall_back_to_captured_safe_navigation_margin():
    screen = read_screen(
        (FIXTURES / "results-exhausted-scroll-area.xml").read_text(), (1440, 3216)
    )
    assert screen.kind == "search_results" and screen.collapsed
    assert screen.scroll_areas and screen.navigation_areas
    region, distance, exclusions = scroll_region(screen)
    assert region == (0, 444, 200, 2728)
    assert distance > 0
    assert not any(_intersection(region, area) for area in exclusions)


def test_recovery_can_reveal_collapsed_search_with_exhausted_post_regions():
    app, expanded = app_at_expanded_results()
    collapsed = read_screen(
        (FIXTURES / "results-exhausted-scroll-area.xml").read_text(), (1440, 3216)
    )
    home = read_screen((FIXTURES / "for-you.xml").read_text(), SIZE)
    app.phone.gesture.return_value = Result(Status.SUCCESS)
    app.phone.tap.return_value = Result(Status.SUCCESS)
    app._wait_for = Mock(side_effect=[expanded, home])
    assert app._reach_home(collapsed) == home
    app.phone.gesture.assert_called_once()
    assert app.phone.gesture.call_args.args[2] == (0, 444, 200, 2728)


def test_fallback_does_not_scroll_when_navigation_margin_is_also_covered():
    screen = read_screen(
        (FIXTURES / "results-exhausted-scroll-area.xml").read_text(), (1440, 3216)
    )
    screen = replace(screen, overlaps=(*screen.overlaps, screen.content_viewport))
    with pytest.raises(XError, match="No continuous X scroll region"):
        scroll_region(screen)


COVERAGE_FIXTURES = CORE / "tests/unit/social_media/x/fixtures/coverage"


def test_captured_clipped_video_reaches_a_verified_successor():
    documents = [
        (COVERAGE_FIXTURES / f"search-video-{name}.xml").read_text()
        for name in ("source", "move-1", "move-2", "successor")
    ]
    screens = [read_screen(xml, SIZE) for xml in documents]
    source = next(p for p in screens[0].posts if p.author == "@slash1sol")
    assert source.observable and source.body_visibility.unobscured
    assert source.media[0].visibility.bounds[3] > screens[0].content_viewport[3]
    for before, after, offset in zip(screens, screens[1:], (1, 0, 1)):
        assert _alignment(before, after, scrolling=True) == (offset, True)

    phone = Mock(spec=Phone)
    current = 0

    def read(what):
        return {
            "size": SIZE,
            "hierarchy": documents[current],
        }[what]

    def gesture(*args, **kwargs):
        nonlocal current
        current += 1
        assert current < len(documents)
        return Result(Status.SUCCESS)

    phone.read.side_effect = read
    phone.foreground_app.return_value = ForegroundApp(
        PACKAGE, "com.twitter.app.main.MainActivity"
    )
    phone.gesture.side_effect = gesture
    app = X(phone)
    app.timeline, app.result_tab = "search", "top"
    app.query, app.verified_account = "astronomy filter:videos", "@fixture_owner"
    app._select(screens[0], screens[0].posts.index(source))

    successor = app.advance()

    assert successor.author == "@NightSkyToday"
    assert app.observe() == successor
    assert not app.navigation_gaps
    assert phone.gesture.call_count == 3
