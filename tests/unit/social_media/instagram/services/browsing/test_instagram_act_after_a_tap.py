"""What Instagram's act() reports once a tap that changes the account may have landed.

persona-engine keeps browsing after a FAILED act() and stops after an UNCERTAIN one, so once a
like, save or unfollow tap may have landed, act() must confirm it or report it UNCERTAIN.
Each test replays a counterexample the formal-verify-taktik-echo check found.

The screens are Instagram 410 in English (1080x2220): name_1's framed post, a profile, and a feed
post by another author. No capture holds the save-to-collection sheet or the profile's follow
sheet, so they are drawn onto the captures the way Instagram lays out a bottom sheet.
"""

from unittest.mock import Mock

import pytest
from lxml import etree
from unit.paths import CORE
from unit.shared.captured_screen_phone import CapturedScreenPhone

from taktik.core.shared.browsing import PlatformError
from taktik.core.shared.phone_interaction import Status
from taktik.core.social_media.instagram.services.browsing.browser import Instagram
from taktik.core.social_media.instagram.ui.posts import PACKAGE

FIXTURES = CORE / "tests/unit/social_media/instagram/fixtures"
WIDTH, HEIGHT = 1080, 2220
AUTHOR = "name_1"


def capture(name):
    return etree.fromstring((FIXTURES / f"ig410_en_{name}.xml").read_bytes())


def resource(tree, name):
    return tree.xpath(f'//*[@resource-id="{PACKAGE}:id/{name}"]')


def node(parent, resource_name="", text="", box=f"[0,0][{WIDTH},{HEIGHT}]"):
    return etree.SubElement(
        parent,
        "node",
        {
            "text": text,
            "resource-id": f"{PACKAGE}:id/{resource_name}" if resource_name else "",
            "class": "android.widget.Button",
            "package": PACKAGE,
            "content-desc": text,
            "clickable": "true" if resource_name else "false",
            "enabled": "true",
            "selected": "false",
            "bounds": box,
        },
    )


def with_bottom_sheet(tree, row=""):
    sheet = node(
        tree, "layout_container_bottom_sheet", box=f"[0,1300][{WIDTH},{HEIGHT}]"
    )
    if row:
        node(sheet, row, box=f"[0,1400][{WIDTH},1550]")
    return tree


def post(saved=False):
    tree = capture("profile_posts_next_photo_framed")
    if saved:
        for button in resource(tree, "row_feed_button_save"):
            button.set("content-desc", "Remove from saved")
    return tree


def profile(label):
    tree = capture("profile_following")
    for title in resource(tree, "action_bar_title"):
        title.set("text", AUTHOR)
        title.set("content-desc", AUTHOR)
    for button in resource(tree, "profile_header_follow_button"):
        button.set("text", label)
        button.set("content-desc", label)
    return tree


def system_overlay():
    root = etree.Element("hierarchy", {"rotation": "0"})
    node(root).set("package", "com.android.systemui")
    return root


SCREENS = {
    "post": lambda: post(),
    "saved post": lambda: post(saved=True),
    "save sheet over saved post": lambda: with_bottom_sheet(post(saved=True)),
    "next post": lambda: capture("feed_post_day_ago"),
    "system overlay": system_overlay,
    "following": lambda: profile("Following"),
    "follow sheet": lambda: with_bottom_sheet(
        profile("Following"), "follow_sheet_unfollow_row"
    ),
    "unfollowed": lambda: profile("Follow"),
}


@pytest.fixture
def phone(monkeypatch):
    monkeypatch.setattr("taktik.core.shared.device.facade.time.sleep", lambda _: None)
    return CapturedScreenPhone(
        {
            name: etree.tostring(draw(), encoding="unicode")
            for name, draw in SCREENS.items()
        },
        "post",
        size=(WIDTH, HEIGHT),
        package=PACKAGE,
        selector_platforms=("instagram",),
    )


def browser(phone, workflows=("home",)):
    return Instagram(phone.phone, workflows, scroll=Mock())


def taps(phone):
    return [sent for sent in phone.inputs if sent[0] == "tap"]


def act_outcome(app, action):
    observation = app.observe(0, 1.0)
    with pytest.raises(PlatformError) as raised:
        app.act(action, observation)
    return raised.value


@pytest.mark.parametrize("action", ["like", "save"])
@pytest.mark.parametrize("next_screen", ["next post", "system overlay"])
def test_a_toggle_tap_whose_post_leaves_the_screen_is_reported_uncertain(
    phone, action, next_screen
):
    phone.after_tap["post"] = next_screen

    outcome = act_outcome(browser(phone), action)

    assert outcome.result.status == Status.UNCERTAIN
    assert str(outcome) == (
        f"Instagram did not confirm {action}; the action will not be repeated."
    )
    assert len(taps(phone)) == 1


def test_a_save_whose_collection_sheet_will_not_close_is_reported_uncertain(phone):
    phone.after_tap["post"] = "save sheet over saved post"

    outcome = act_outcome(browser(phone), "save")

    assert outcome.result.status == Status.UNCERTAIN
    assert len(taps(phone)) == 1


@pytest.fixture
def unfollowing(phone):
    phone.after_url["post"] = "following"
    phone.after_tap["following"] = "follow sheet"
    phone.after_tap["follow sheet"] = "unfollowed"
    phone.after_back["unfollowed"] = "post"
    return phone


def test_a_confirmed_unfollow_whose_post_is_gone_on_return_is_reported_uncertain(
    unfollowing,
):
    unfollowing.after_back["unfollowed"] = "next post"

    outcome = act_outcome(browser(unfollowing, ("home", "profile")), "unfollow")

    assert outcome.result.status == Status.UNCERTAIN
    assert len(taps(unfollowing)) == 2


def test_an_unfollow_whose_confirmation_read_is_covered_is_reported_uncertain(
    unfollowing,
):
    unfollowing.after_tap["follow sheet"] = "system overlay"
    unfollowing.after_back["system overlay"] = "post"

    outcome = act_outcome(browser(unfollowing, ("home", "profile")), "unfollow")

    assert outcome.result.status == Status.UNCERTAIN
    assert len(taps(unfollowing)) == 2


def test_a_confirmed_unfollow_that_returns_to_its_post_succeeds(unfollowing):
    app = browser(unfollowing, ("home", "profile"))

    app.act("unfollow", app.observe(0, 1.0))

    assert unfollowing.screen == "post"
    assert len(taps(unfollowing)) == 2


def test_an_unfollow_refused_before_any_tap_stays_failed(unfollowing):
    unfollowing.after_url["post"] = "next post"

    outcome = act_outcome(browser(unfollowing, ("home", "profile")), "unfollow")

    assert outcome.result.status == Status.FAILED
    assert taps(unfollowing) == []
