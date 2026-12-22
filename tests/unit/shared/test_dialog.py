from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from taktik.core.shared.dialog import read_dialog
from taktik.core.shared.phone_interaction import InteractionError, TaskActivity


class Reader:
    def __init__(self, xml):
        self.xml = f"<hierarchy>{xml}</hierarchy>"

    def foreground_app(self):
        return SimpleNamespace(package="app")

    def read(self, what):
        return self.xml if what == "hierarchy" else (400, 800)


WINDOW = '<node package="app" class="android.widget.FrameLayout" bounds="[20,210][380,590]"><node clickable="true" bounds="[60,450][120,490]"><node text="Later"/></node></node>'


def test_floating_window_control_and_blank_backdrop():
    dialog = read_dialog(Reader(WINDOW), "app")
    assert dialog.controls[0].text == "Later"
    image = Image.new("RGB", (400, 800))
    assert dialog.blank_outside(image) == (188, 148, 212, 172)
    image.paste("white", (188, 148, 200, 172))
    assert dialog.blank_outside(image) is None


def test_embedded_dialog_has_no_safe_outside():
    xml = '<node package="app" bounds="[0,0][400,800]">' + WINDOW + "</node>"
    assert read_dialog(Reader(xml), "app").outside is None
    named = xml.replace("class=", 'resource-id="app:id/promo_dialog" class=')
    assert read_dialog(Reader(named), "app").outside is None


@pytest.mark.parametrize(
    "xml",
    [
        WINDOW.replace("Later", "Log in"),
        WINDOW.replace("Later", "Password"),
        WINDOW.replace("Later", "Security check"),
        WINDOW.replace("app", "store"),
        WINDOW + '<node package="com.android.systemui" bounds="[20,20][400,670]"/>',
        WINDOW + '<node package="other" bounds="[0,0][400,800]"/>',
    ],
)
def test_protected_or_foreign_window(xml):
    with pytest.raises(InteractionError):
        read_dialog(Reader(xml), "app")


SHEET = """<node package="app" class="android.widget.FrameLayout" bounds="[0,0][400,800]">
<node class="android.view.View" bounds="[0,0][400,800]">
<node class="android.view.View" bounds="[0,440][400,800]">
<node class="android.widget.ScrollView" bounds="[0,480][400,720]">
<node text="Turn on alerts?"/>
<node clickable="true" text="Not now" bounds="[70,610][330,680]"/>
</node></node></node></node>"""


def test_unnamed_bottom_sheet_requires_an_isolated_panel():
    sheet = read_dialog(Reader(SHEET), "app")
    assert sheet.box == (0, 440, 400, 800)
    assert sheet.controls[0].text == "Not now"
    assert sheet.outside is None
    feed = SHEET.replace(
        '<node class="android.view.View" bounds="[0,440]',
        '<node text="A feed post" bounds="[0,100][400,330]"/><node class="android.view.View" bounds="[0,440]',
    )
    assert read_dialog(Reader(feed.replace("Not now", "Open")), "app") is None


def test_adjacent_dismiss_layer_is_not_a_feed_or_a_random_background():
    xml = SHEET.replace(
        '<node class="android.view.View" bounds="[0,440]',
        '<node clickable="true" content-desc="Close sheet" bounds="[0,0][400,440]"/><node class="android.view.View" bounds="[0,440]',
    )
    sheet = read_dialog(Reader(xml), "app")
    assert sheet.outside == (188, 228, 212, 252)
    assert sheet.dismiss_layer
    page = xml.replace("Close sheet", "Open link").replace("Not now", "Open")
    assert read_dialog(Reader(page), "app") is None


class HostedDialog(Reader):
    def __init__(self, xml, owner="app"):
        super().__init__(xml)
        self.stack = (
            TaskActivity("provider", "provider.Prompt", 1, 0, "a"),
            TaskActivity(owner, "host.Main", 1, 0, "b"),
        )

    def foreground_app(self):
        return self.stack[0]

    def foreground_task(self):
        return self.stack


HOSTED = """<node package="provider" class="android.widget.FrameLayout" bounds="[0,0][400,800]">
<node class="android.view.View" clickable="true" bounds="[0,40][400,760]"/>
<node class="android.widget.FrameLayout" bounds="[0,380][400,760]">
<node text="Contains ads. In-app purchases"/>
<node clickable="true" content-desc="Dismiss service dialogue" bounds="[340,380][400,440]"/>
<node clickable="true" text="Continue" bounds="[200,680][380,740]"/>
</node></node>"""


def test_hosted_sheet_is_scoped_to_current_task():
    phone = HostedDialog(HOSTED)
    dialog = read_dialog(phone, "app")
    assert dialog.box == (0, 380, 400, 760)
    assert dialog.task == phone.stack
    assert dialog.outside is None
    assert dialog.controls[0].text == "Dismiss service dialogue"
    phone.stack = (phone.stack[0], TaskActivity("app", "host.Main", 1, 0, "c"))
    with pytest.raises(InteractionError):
        dialog.image(phone, "app")


@pytest.mark.parametrize(
    ("xml", "owner"),
    [
        (HOSTED, "other"),
        (HOSTED.replace("In-app purchases", "Password"), "app"),
        (HOSTED.replace("Dismiss service dialogue", "Download"), "app"),
        (
            HOSTED.replace(
                "Dismiss service dialogue", "Close and enable alerts dialog"
            ),
            "app",
        ),
        ('<node package="provider" bounds="[0,0][400,800]"/>', "app"),
        (
            '<node package="provider" bounds="[0,0][400,800]"><node clickable="true" text="Not now" bounds="[40,60][360,780]"/></node>',
            "app",
        ),
    ],
)
def test_unrelated_activity_or_unconfirmed_return_is_not_a_dialog(xml, owner):
    with pytest.raises(InteractionError):
        read_dialog(HostedDialog(xml, owner), "app")


PERMISSION = """<node package="provider" class="android.widget.FrameLayout" bounds="[0,0][400,800]">
<node class="android.widget.LinearLayout" clickable="true" resource-id="provider:id/grant_dialog" bounds="[10,260][390,562]">
<node text="Allow Sample to send you notifications?" bounds="[50,340][350,390]"/>
<node class="android.widget.Button" clickable="true" text="Allow" resource-id="provider:id/permission_allow_button" bounds="[50,415][350,468]"/>
<node class="android.widget.Button" clickable="true" text="{refusal}" resource-id="provider:id/permission_deny_button" bounds="[50,472][350,525]"/>
</node></node>"""


@pytest.mark.parametrize("refusal", ["Don’t allow", "Don't allow", "Deny"])
def test_android_permission_prompt_can_be_declined(refusal):
    dialog = read_dialog(HostedDialog(PERMISSION.format(refusal=refusal)), "app")
    assert [control.text for control in dialog.controls] == ["Allow", refusal]


@pytest.mark.parametrize(
    "label", ["Allow", "While using the app", "Don't allow and enable alerts"]
)
def test_permission_prompt_without_a_refusal_is_not_touched(label):
    with pytest.raises(InteractionError):
        read_dialog(HostedDialog(PERMISSION.format(refusal=label)), "app")


def test_explicit_dismissal_layer_handles_tall_choice_sheets():
    rows = "".join(
        f'<node clickable="true" bounds="[0,{120 + i * 50}][400,{170 + i * 50}]" text="Option {i}"/>'
        for i in range(10)
    )
    xml = f"""<node package="com.android.systemui" bounds="[0,0][400,48]"/>
    <node package="app" bounds="[0,0][400,800]">
    <node clickable="true" content-desc="Close sheet" bounds="[0,0][400,90]"/>
    <node class="android.view.View" bounds="[0,90][400,800]">
    <node clickable="true" bounds="[160,65][240,120]"/>{rows}
    </node></node>"""
    dialog = read_dialog(Reader(xml), "app")
    assert dialog.box == (0, 90, 400, 800)
    assert dialog.outside == (88, 57, 112, 81)
    assert read_dialog(Reader(xml.replace("Close sheet", "Open link")), "app") is None


@pytest.mark.parametrize("name", ["drawer.xml", "android-buttons-drawer.xml"])
def test_verified_drawers_belong_to_the_workflow(name):
    from taktik.core.social_media.x.services.browsing.browser import XBrowser

    xml = (
        Path(__file__).parents[1] / "social_media/x/fixtures/startup" / name
    ).read_text()
    package = "com.twitter.android"
    size = (1440, 3216) if name.startswith("android") else (1080, 2340)
    reader = SimpleNamespace(
        foreground_app=lambda: SimpleNamespace(package=package),
        read=lambda what: xml if what == "hierarchy" else size,
    )
    assert XBrowser.screen_reader(xml, size).kind == "drawer"
    assert read_dialog(reader, package, screen_reader=XBrowser.screen_reader) is None


def test_recognized_workflow_wins_over_dialog_geometry():
    assert (
        read_dialog(
            Reader(WINDOW),
            "app",
            screen_reader=lambda *_: SimpleNamespace(kind="post_menu"),
        )
        is None
    )
    assert (
        read_dialog(
            Reader(WINDOW),
            "app",
            screen_reader=lambda *_: SimpleNamespace(kind="unsupported"),
        )
        is not None
    )


@pytest.mark.parametrize(
    "name", ["Close drawer", "Close navigation menu", "Close menu"]
)
def test_navigation_is_never_a_generic_prompt(name):
    assert read_dialog(Reader(WINDOW.replace("Later", name)), "app") is None


SCREENS = Path(__file__).parents[1] / "social_media"


def captured(name, package, size, **options):
    xml = (SCREENS / name).read_text(encoding="utf-8")
    reader = SimpleNamespace(
        foreground_app=lambda: SimpleNamespace(package=package),
        read=lambda what: xml if what == "hierarchy" else size,
    )
    return read_dialog(reader, package, **options)


def test_centred_card_in_a_full_screen_window_is_a_dialog():
    dialog = captured(
        "tiktok/fixtures/tt4703_en_facebook_access_prompt.xml",
        "com.zhiliaoapp.musically",
        (1080, 2340),
    )
    assert dialog.box == (155, 844, 925, 1565)
    assert [control.text for control in dialog.controls] == ["OK", "Don’t allow"]
    assert dialog.outside is None


@pytest.mark.parametrize(
    ("name", "size", "dismissal"),
    [
        ("engage-alerts-sheet.xml", (720, 1600), "Not now"),
        ("engage-welcome-sheet.xml", (720, 1600), "Got it"),
        ("visit-birthday-prompt.xml", (720, 1600), "Close"),
        ("prompts/upvote-share.xml", (1080, 2340), "Close sheet"),
    ],
)
def test_reddit_prompts_reach_recovery_inside_its_permanent_drawer_layout(
    name, size, dismissal
):
    from taktik.core.social_media.reddit.services.browsing.browser import RedditBrowser

    dialog = captured(
        f"reddit/fixtures/{name}",
        "com.reddit.frontpage",
        size,
        screen_reader=RedditBrowser.screen_reader,
    )
    assert dismissal in [control.text for control in dialog.controls]


@pytest.mark.parametrize(
    "name", ["home.xml", "thread-1.xml", "community-menu.xml", "post-menu.xml"]
)
def test_reddit_pages_and_menus_stay_with_the_workflow(name):
    from taktik.core.social_media.reddit.services.browsing.browser import RedditBrowser

    assert (
        captured(
            f"reddit/fixtures/{name}",
            "com.reddit.frontpage",
            (720, 1600),
            screen_reader=RedditBrowser.screen_reader,
        )
        is None
    )


@pytest.mark.parametrize(
    "name",
    [
        "tt4703_en_home.xml",
        "tt4703_fr_for_you_video.xml",
        "tt4703_fr_own_profile_not_recommended.xml",
        "tt4703_en_search_results_grid.xml",
        "tt4703_en_search_no_results.xml",
    ],
)
def test_ordinary_tiktok_pages_are_not_dialogs(name):
    assert (
        captured(f"tiktok/fixtures/{name}", "com.zhiliaoapp.musically", (1080, 2340))
        is None
    )


@pytest.mark.parametrize(
    ("label", "found"), [("Not now", True), ("Skip", True), ("Close", False)]
)
def test_full_screen_offer_needs_something_to_decline(label, found):
    xml = f"""<node package="app" bounds="[0,0][400,800]">
    <node text="Find your friends" bounds="[40,60][360,120]"/>
    <node clickable="true" text="Continue" bounds="[40,640][360,700]"/>
    <node clickable="true" text="{label}" bounds="[40,720][360,780]"/>
    </node>"""
    dialog = read_dialog(Reader(xml), "app")
    assert (dialog is not None) == found
    if found:
        assert dialog.outside is None
