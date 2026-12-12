"""Android's runtime-permission prompt ("Allow <app> to take pictures and record video?"), and
Google Play's update sheet, the other system window that covers the app being browsed.

The prompt is drawn by Android's permission controller, not by the app that asks. Matched by ids
only: they come from the framework and do not change with the phone language.

Dumps: Pixel 3a, Android 12 in French, over Instagram 410.0.0.53.71 (the story camera asks for
the camera, then the microphone). The window's package is `com.google.android.permissioncontroller`
while its ids carry `com.android.permissioncontroller`: both prefixes are accepted. Android 9 hosts
the prompt in `com.android.packageinstaller`, with no "only this time" choice; it is recognised so
that such a phone fails clearly.

Each id is matched with `substring-after` and `starts-with`: one selector accepts each owner
package, and never an app's own `permission_message`. Written this way a selector means the same
through the clone proxy and without it (the proxy rewrites Instagram's ids only).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

CONTROLLER_PACKAGES: tuple[str, ...] = (
    "com.android.permissioncontroller",
    "com.google.android.permissioncontroller",
)
INSTALLER_PACKAGES: tuple[str, ...] = ("com.android.packageinstaller",)


def system_id_xpath(token: str, owners: Sequence[str]) -> str:
    """The node whose id is `<owner>:id/<token>` for one of `owners`."""
    owned = " or ".join(f'starts-with(@resource-id, "{owner}:id/")' for owner in owners)
    return f'//*[substring-after(@resource-id, ":id/")="{token}" and ({owned})]'


PROMPT_PACKAGES: tuple[str, ...] = CONTROLLER_PACKAGES + INSTALLER_PACKAGES


@dataclass(frozen=True)
class PermissionPromptSelectors:
    # The prompt: its window, or its question.
    prompt: tuple[str, ...] = tuple(
        system_id_xpath(token, PROMPT_PACKAGES)
        for token in ("grant_dialog", "grant_singleton", "permission_message")
    )
    # The question asked, read for the logs.
    message: tuple[str, ...] = (system_id_xpath("permission_message", PROMPT_PACKAGES),)
    # "Only this time": the only answer the bot gives. Android 11+ only.
    allow_one_time: tuple[str, ...] = (
        system_id_xpath("permission_allow_one_time_button", CONTROLLER_PACKAGES),
    )
    # The button the check of pages grants with (decision of 2026-11-16), the first one present
    # wins. Never "While using the app" (a lasting grant where "only this time" is offered), never
    # the limited photo access (a post must see its media), never a refusal.
    grant: tuple[str, ...] = (
        # « Tout autoriser », the whole gallery, Android 14+: Android's own id, not captured yet.
        system_id_xpath("permission_allow_all_button", CONTROLLER_PACKAGES),
        # « Uniquement cette fois-ci », camera and microphone (Android 12 captures).
        system_id_xpath("permission_allow_one_time_button", CONTROLLER_PACKAGES),
        # « Autoriser » when it is the only grant: the package installer (« AUTORISER », capture),
        # notifications and the gallery of Android 13 (not captured yet).
        system_id_xpath("permission_allow_button", PROMPT_PACKAGES),
    )

    # "Don't allow", the button `decline_permission_prompt` taps. Android 11+ shows the second id
    # when the app asks again after one refusal.
    deny: tuple[str, ...] = (
        system_id_xpath("permission_deny_button", PROMPT_PACKAGES),
        system_id_xpath("permission_deny_and_dont_ask_again_button", CONTROLLER_PACKAGES),
    )

    def all_xpaths(self) -> tuple[str, ...]:
        return self.prompt + self.message + self.allow_one_time + self.grant + self.deny


PERMISSION_PROMPT_SELECTORS = PermissionPromptSelectors()

PLAY_STORE_PACKAGE = "com.android.vending"


@dataclass(frozen=True)
class PlayUpdatePromptSelectors:
    """Google Play's "Update from Google Play available" sheet, drawn over the app it asks to update.

    Not a permission prompt: Play opens it (`PlayCoreAcquisitionActivity`) when the app being
    browsed asks Play for its update. Dump: Galaxy A06, Android 16 in English, Play 54.8.12, over X
    on its cold start. Play obfuscates every id of the sheet but `button_group`, its button row.
    """

    # The sheet, by its button row.
    prompt: tuple[str, ...] = (
        f'//*[@package="{PLAY_STORE_PACKAGE}"][@resource-id="{PLAY_STORE_PACKAGE}:id/button_group"]',
    )
    # The close (X) at the top right, the only answer the bot gives: never "Update from Play".
    # By its description, then, in any language, as the sheet's first clickable image: the X comes
    # before the "What's new" chevron in the dump.
    dismiss: tuple[str, ...] = (
        f'//*[@package="{PLAY_STORE_PACKAGE}"][@clickable="true"]'
        '[@content-desc="Dismiss update dialog"]',
        f'(//*[@resource-id="{PLAY_STORE_PACKAGE}:id/button_group"]'
        f'/preceding::*[@package="{PLAY_STORE_PACKAGE}"][@clickable="true"]'
        '[self::android.widget.ImageView or @class="android.widget.ImageView"])[1]',
    )

    def all_xpaths(self) -> tuple[str, ...]:
        return self.prompt + self.dismiss


PLAY_UPDATE_PROMPT_SELECTORS = PlayUpdatePromptSelectors()

__all__ = [
    "CONTROLLER_PACKAGES",
    "INSTALLER_PACKAGES",
    "PERMISSION_PROMPT_SELECTORS",
    "PLAY_STORE_PACKAGE",
    "PLAY_UPDATE_PROMPT_SELECTORS",
    "PROMPT_PACKAGES",
    "PermissionPromptSelectors",
    "PlayUpdatePromptSelectors",
    "system_id_xpath",
]
