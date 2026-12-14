"""Evidence capture reads the clipboard, which some Android versions refuse to share."""

from types import SimpleNamespace

import pytest
from lxml import etree

from taktik.core.shared.browsing import PlatformError
from taktik.core.shared.browsing_evidence import (
    SHARE_SHEET_RESOURCE_IDS,
    clipboard,
    close_share,
    share_sheet_xpath,
)
from taktik.core.shared.phone_interaction import (
    InteractionError,
    Result,
    Status,
)


def app_whose_clipboard_read(outcome):
    def read(what):
        assert what == "clipboard"
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    return SimpleNamespace(phone=SimpleNamespace(read=read))


def refused(status):
    return InteractionError("clipboard", result=Result(status, detail="clipboard"))


def test_the_clipboard_text_is_read_stripped():
    assert (
        clipboard(app_whose_clipboard_read(" https://example.com/p/1 \n"))
        == "https://example.com/p/1"
    )


def test_a_device_that_denies_the_clipboard_reads_as_empty():
    assert clipboard(app_whose_clipboard_read(refused(Status.UNSUPPORTED))) == ""


@pytest.mark.parametrize("status", [Status.FAILED, Status.UNCERTAIN])
def test_any_other_failed_read_is_raised(status):
    with pytest.raises(InteractionError):
        clipboard(app_whose_clipboard_read(refused(status)))


def hierarchy_with(*resource_ids):
    root = etree.Element("hierarchy")
    for resource_id in resource_ids:
        etree.SubElement(root, "node", {"resource-id": resource_id})
    return root


def test_the_share_sheet_is_recognised_by_the_shared_and_the_platform_ids():
    ids = SHARE_SHEET_RESOURCE_IDS + (":id/fxs",)
    root = hierarchy_with("com.app:id/fxs")
    assert root.xpath(share_sheet_xpath(ids))
    assert not root.xpath(share_sheet_xpath(SHARE_SHEET_RESOURCE_IDS))


class SharingApp:
    """A phone that shows the share sheet until it is sent back `closing_backs` times."""

    def __init__(self, sheet_id, closing_backs=1):
        self.sheet_id = sheet_id
        self.backs_left = closing_backs
        self.backs = 0
        self.phone = SimpleNamespace(read=self._hierarchy, command=self._back)
        self.share_sheet_resource_ids = (":id/fxs",)
        self.sleep = lambda seconds: None

    def _hierarchy(self, what):
        assert what == "hierarchy"
        root = hierarchy_with(self.sheet_id) if self.backs_left else hierarchy_with()
        return etree.tostring(root, encoding="unicode")

    def _back(self, what):
        assert what == "back"
        self.backs += 1
        self.backs_left -= 1
        return SimpleNamespace(require=lambda: None)

    def observed_view(self, observation):
        return None


@pytest.mark.parametrize("sheet_id", ["android:id/resolver_list", "com.app:id/fxs"])
def test_the_share_sheet_is_closed_with_back_until_it_is_gone(sheet_id):
    app = SharingApp(sheet_id)
    close_share(app, observation=None)
    assert app.backs == 1


def test_a_share_sheet_that_stays_open_is_an_error():
    app = SharingApp("android:id/resolver_list", closing_backs=99)
    with pytest.raises(PlatformError):
        close_share(app, observation=None)
