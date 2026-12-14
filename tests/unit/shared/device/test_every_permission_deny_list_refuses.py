"""Every platform's "Don't allow" list refuses Android's permission prompt under each of its ids.

The shared step, TikTok's system popup handler and Instagram's login popups each keep a refusal
list. They start from the shared `PERMISSION_PROMPT_SELECTORS.deny`, so an owner package or the
second-ask button is refused on every platform or on none.

The prompt is the captured Android 12 camera prompt (`permission_prompts.py`) and its variants.
"""

import pytest
from unit.shared.device.permission_prompts import (
    CAPTURED_DENY,
    CAPTURED_OWNER,
    CAPTURED_PROMPT,
    FIRST_ASK_DENY,
    prompt_variant,
)

from taktik.core.shared.device.permissions import DENY_SELECTORS, DIALOG_INDICATORS
from taktik.core.shared.device.snapshot import ScreenSnapshot
from taktik.core.social_media.instagram.ui.selectors.shell.auth import AUTH_SELECTORS
from taktik.core.social_media.tiktok.ui.selectors.shell.popups import POPUP_SELECTORS

REFUSAL_LISTS = {
    "permission_handler": DENY_SELECTORS,
    "tiktok_system_popup": POPUP_SELECTORS.system_deny_button,
    "instagram_login_popup": AUTH_SELECTORS.deny_button_selectors,
}

PROMPT_IDS = pytest.mark.parametrize(
    "owner, deny",
    [
        (CAPTURED_OWNER, CAPTURED_DENY),
        (CAPTURED_OWNER, FIRST_ASK_DENY),
        ("com.google.android.permissioncontroller", FIRST_ASK_DENY),
        ("com.google.android.permissioncontroller", CAPTURED_DENY),
        ("com.android.packageinstaller", FIRST_ASK_DENY),
    ],
    ids=[
        "second_ask",
        "first_ask",
        "google_first_ask",
        "google_second_ask",
        "android_9_installer",
    ],
)


def unlabelled_prompt(owner: str, deny: str) -> str:
    """The prompt variant with its refusal unlabelled, so only its id can find it."""
    return prompt_variant(owner=owner, deny=deny).replace(
        'text="Ne pas autoriser"', 'text=""'
    )


ENGLISH_PROMPT = (
    CAPTURED_PROMPT.replace("Lorsque vous utilisez l'appli", "While using the app")
    .replace("Uniquement cette fois-ci", "Only this time")
    .replace("Ne pas autoriser", "Don't allow")
)


@PROMPT_IDS
@pytest.mark.parametrize("refusals", REFUSAL_LISTS.values(), ids=REFUSAL_LISTS.keys())
def test_the_refusal_is_found_by_its_id_alone(refusals, owner, deny):
    button = ScreenSnapshot(unlabelled_prompt(owner, deny)).first(refusals)

    assert button is not None
    assert button.resource_id.endswith(f":id/{deny}")


@PROMPT_IDS
def test_the_permission_handler_sees_the_prompt_before_refusing_it(owner, deny):
    assert ScreenSnapshot(unlabelled_prompt(owner, deny)).exists(DIALOG_INDICATORS)


@PROMPT_IDS
def test_instagram_login_recognises_any_permission_prompt_by_its_refusal(owner, deny):
    photo = ScreenSnapshot(unlabelled_prompt(owner, deny))

    assert photo.exists(AUTH_SELECTORS.location_permission_dialog)


@pytest.mark.parametrize(
    "xml", [CAPTURED_PROMPT, ENGLISH_PROMPT], ids=["french", "english"]
)
@pytest.mark.parametrize("refusals", REFUSAL_LISTS.values(), ids=REFUSAL_LISTS.keys())
def test_no_refusal_selector_reaches_a_grant(refusals, xml):
    photo = ScreenSnapshot(xml)

    for selector in refusals:
        for node in photo.find(selector):
            assert "deny" in node.resource_id, f"{selector} reaches {node.resource_id}"
