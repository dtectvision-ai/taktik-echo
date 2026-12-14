"""Opt-in ground truth capture using the same observations as persona exports."""

import io

from lxml import etree

from taktik.core.shared.browsing import PlatformError
from taktik.core.shared.native_app_browser import NativeAppBrowser
from taktik.core.shared.phone_interaction import InteractionError, Status
from taktik.core.shared.post_urls import post_link_in
from taktik.core.shared.ui.geometry import nodes

COPY_SELECTORS = [
    '//*[@content-desc="Copy link" and @clickable="true"]',
    '//*[@content-desc="Copy link"]',
    '//*[@text="Copy link" or @text="Copy Link"]',
]


SHARE_SHEET_RESOURCE_IDS = ("resolver_list", "chooser_scroll", "share_sheet")


def raw_screen(app):
    return etree.fromstring(app.phone.read("hierarchy").encode())


def clipboard(app):
    try:
        return (app.phone.read("clipboard") or "").strip()
    except InteractionError as error:
        # Some Android versions deny clipboard access.
        if error.result.status != Status.UNSUPPORTED:
            raise
        return ""


def share_sheet_xpath(resource_ids):
    matches = (f'contains(@resource-id, "{each}")' for each in resource_ids)
    return "//*[" + " or ".join(matches) + "]"


def close_share(app, observation):
    for _ in range(4):
        root = raw_screen(app)
        sheet = nodes(root, COPY_SELECTORS) or root.xpath(
            share_sheet_xpath(SHARE_SHEET_RESOURCE_IDS + app.share_sheet_resource_ids)
        )
        if not sheet:
            app.observed_view(observation)
            return
        app.phone.command("back").require()
        app.sleep(0.5)
    raise PlatformError("Could not close the benchmark share sheet.")


def capture_evidence(app: NativeAppBrowser, observation):
    app.observed_view(observation)
    image = app.phone.read("screenshot").convert("RGB")
    screen = etree.tostring(raw_screen(app), encoding="utf-8")
    app.observed_view(observation)
    app.close_caption()
    choices = app.reveal_share_buttons(app.observed_view(observation), observation)
    if len(choices) != 1:
        raise PlatformError("The observed post has no unambiguous Share button.")
    before = clipboard(app)
    app.tap(choices[0])
    app.sleep(0.8)
    value = None
    try:
        for _ in range(5):
            root = raw_screen(app)
            choices = nodes(root, COPY_SELECTORS, (0, 0, app.width, app.height))
            if choices:
                break
            app.sleep(0.5)
        if len(choices) != 1:
            raise PlatformError("Copy link is missing or ambiguous in the share sheet.")
        app.tap(choices[0])
        for _ in range(8):
            app.sleep(0.4)
            after = clipboard(app)
            if after and after != before:
                value = after
                break
            root = raw_screen(app)
            visible = [
                n.get("text", "") for n in root.iter() if n.get("package") == "android"
            ]
            value = next(
                (text for text in visible if post_link_in(app.name, text)), None
            )
            if value:
                break
        if not value:
            raise PlatformError("Copy link did not produce a fresh post URL.")
    finally:
        with app.phone.cleanup():
            close_share(app, observation)
    url = app.resolve_copied_link(value)
    if not url:
        raise PlatformError(
            "The copied link could not be resolved to a canonical post URL."
        )
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return url, buffer.getvalue(), screen, value
