from types import SimpleNamespace

import pytest
from PIL import Image

from taktik.core.shared.dialog import read_dialog
from taktik.core.shared.phone_interaction import InteractionError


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
    assert read_dialog(Reader(xml), "app") is None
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
    assert read_dialog(Reader(feed), "app") is None


def test_adjacent_dismiss_layer_is_not_a_feed_or_a_random_background():
    xml = SHEET.replace(
        '<node class="android.view.View" bounds="[0,440]',
        '<node clickable="true" content-desc="Close sheet" bounds="[0,0][400,440]"/><node class="android.view.View" bounds="[0,440]',
    )
    sheet = read_dialog(Reader(xml), "app")
    assert sheet.outside == (188, 148, 212, 172)
    assert sheet.dismiss_layer
    assert read_dialog(Reader(xml.replace("Close sheet", "Open link")), "app") is None
