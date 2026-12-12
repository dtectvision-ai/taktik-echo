"""YouTube account management workflow.

YouTube account login is mostly a Google-account/device concern: ensure the
Google account exists on Android, open YouTube, then switch to that identity if
the account picker is automatable.
"""

from __future__ import annotations

import time
import traceback
from collections.abc import Callable
from typing import Any, Protocol

from loguru import logger

from taktik.core.shared.device.app_inspection import (
    foreground_package,
    is_package_installed,
)
from taktik.core.shared.device.permissions import (
    close_play_update_prompt,
    decline_permission_prompt,
)
from taktik.core.shared.ui.selectors.system.permission_prompt import (
    PLAY_STORE_PACKAGE,
    PROMPT_PACKAGES,
)
from taktik.core.social_media.youtube.ui.selectors.account import (
    ACCOUNT_SELECTORS,
    YOUTUBE_HOME_ACTIVITY,
)
from taktik.core.social_media.youtube.ui.selectors.upload import YOUTUBE_PACKAGE

_HOME_ACTIVITY = YOUTUBE_HOME_ACTIVITY.partition("/")[2]


class AccountRepository(Protocol):
    def upsert(self, email: str, device_id: str) -> bool:
        """Persist a Google account identity for the current device."""


class GmailWorkflowFactory(Protocol):
    def __call__(self, device, device_id: str, notifier=None) -> Any:
        """Create the Gmail workflow used to ensure Android Google accounts."""


class YouTubeAccountWorkflow:
    """Core YouTube account flow, independent from bridge stdout plumbing."""

    def __init__(
        self,
        device,
        device_id: str,
        *,
        notifier=None,
        gmail_workflow_factory: GmailWorkflowFactory | None = None,
        account_repository: AccountRepository | None = None,
        sleeper: Callable[[float], None] = time.sleep,
    ):
        self.device = device
        self.device_id = device_id
        self._notifier = notifier
        self._gmail_workflow_factory = gmail_workflow_factory
        self._account_repository = account_repository
        self._sleep = sleeper
        self.logger = logger.bind(device=device_id)

    def login(self, *, email: str, password: str = "") -> dict[str, Any]:
        """Ensure a Google account exists, then open YouTube on that account."""
        email = email.strip()
        password = password.strip()
        if not email:
            return self._failure("email is required for YouTube login", "validation")

        try:
            self._status("running", "Ensuring Google account is registered on device...")
            self._log("info", f"YouTube login - {email}")

            if password:
                self._ensure_gmail_account(email, password)
            else:
                self._log(
                    "info",
                    "No password provided - assuming account already registered on device",
                )

            self._status("running", "Checking YouTube is installed...")
            if not self._is_youtube_installed():
                return self._failure(
                    f"YouTube ({YOUTUBE_PACKAGE}) is not installed on this device. "
                    "Install it from the Play Store first.",
                    "app_not_installed",
                )

            self._status("running", "Opening YouTube...")
            if not self._launch_youtube():
                return self._failure("Failed to launch YouTube", "launch_failed")

            self._status("running", "Verifying YouTube is open...")
            if not self._wait_until_youtube_open():
                return self._failure(
                    "YouTube did not open. Check the device screen - the app may "
                    "not be installed or may require a manual tap.",
                    "launch_failed",
                )

            self._dismiss_popups()

            self._status("running", f"Switching to account {email} in YouTube...")
            if self._switch_youtube_account(email):
                self._log("info", f"Switched to {email} in YouTube")
            else:
                self._log(
                    "info",
                    "Account switch not automated - YouTube is open, switch manually if needed",
                )

            self._persist_account(email)
            return {
                "success": True,
                "workflow": "login",
                "email": email,
                "message": f"YouTube opened with account {email}",
            }
        except Exception as exc:  # noqa: BLE001 - workflow returns structured failures
            self._log("error", traceback.format_exc())
            return self._failure(str(exc), type(exc).__name__)

    def logout(self, *, email: str = "") -> dict[str, Any]:
        """Open Android account settings; actual removal remains user-confirmed."""
        email = email.strip()
        self._status("running", "Opening YouTube account settings...")
        self._log("info", f"YouTube logout - opening settings for {email or 'current account'}")
        try:
            self.device.shell("am start -a android.settings.ACCOUNT_SYNC_SETTINGS")
        except Exception as exc:  # noqa: BLE001 - opening settings is best effort
            self._log("warning", f"Could not open account settings: {exc}")

        return {
            "success": True,
            "workflow": "logout",
            "email": email,
            "message": "Manage your account in Android Settings",
        }

    def _ensure_gmail_account(self, email: str, password: str) -> None:
        self._log("info", "Password provided - will add account to Gmail if missing")
        try:
            factory = self._gmail_workflow_factory or _default_gmail_workflow_factory
            result = factory(self.device, self.device_id, notifier=self._notifier).ensure_account_added(
                email,
                password,
            )
        except Exception as exc:  # noqa: BLE001 - Android account may already exist
            self._log("warning", f"Could not run Gmail workflow: {exc}")
            self._log("debug", traceback.format_exc())
            return

        if not result.get("success"):
            self._log(
                "warning",
                f"Gmail ensure_account_added: {result.get('message', 'unknown')}",
            )
        else:
            self._log("info", f"Gmail account ensured: {email}")

    def _is_youtube_installed(self) -> bool:
        return is_package_installed(self.device_id, YOUTUBE_PACKAGE)

    def _launch_youtube(self) -> bool:
        try:
            self.device.app_start(YOUTUBE_PACKAGE, _HOME_ACTIVITY)
        except Exception as exc:  # noqa: BLE001
            self._log("error", f"Failed to launch YouTube: {exc}")
            return False
        return True

    def _wait_until_youtube_open(self) -> bool:
        seen = None
        for _ in range(6):
            self._sleep(1)
            seen = foreground_package(self.device)
            # On first launch YouTube asks to send notifications, and the login declines.
            if seen in PROMPT_PACKAGES and decline_permission_prompt(self.device, log=self._log):
                seen = foreground_package(self.device)
            # Google Play's update sheet can cover it too: closed by its X, never updated.
            if seen == PLAY_STORE_PACKAGE and close_play_update_prompt(self.device, log=self._log):
                seen = foreground_package(self.device)
            if seen == YOUTUBE_PACKAGE:
                self._log("info", "YouTube is in foreground")
                return True
        self._log("warning", f"YouTube does not appear to be in foreground. Current: {seen}")
        return False

    def _dismiss_popups(self) -> None:
        for _round in range(3):
            if not self._dismiss_one_popup():
                break

    def _dismiss_one_popup(self) -> bool:
        for selector in ACCOUNT_SELECTORS.launch_popup_close:
            try:
                element = _query_selector(self.device, selector.kind, selector.value)
                if element.exists(timeout=1):
                    element.click()
                    self._log("info", f"Dismissed popup ({selector.kind}={selector.value!r})")
                    self._sleep(0.8)
                    return True
            except Exception as exc:  # noqa: BLE001 -- the next selector may still close it
                self.logger.debug(f"Popup selector {selector.value!r} unreadable: {exc}")
        return False

    def _switch_youtube_account(self, email: str) -> bool:
        try:
            self.device.dump_hierarchy(compressed=False)
            for query in ACCOUNT_SELECTORS.account_button_queries_for_email(email):
                try:
                    element = self.device(query)
                    if not element.exists(timeout=1.5):
                        continue
                    element.click()
                    self._sleep(1.5)
                    account_entry = ACCOUNT_SELECTORS.account_entry_for_email(email)
                    email_element = _query_selector(
                        self.device,
                        account_entry.kind,
                        account_entry.value,
                    )
                    if email_element.exists(timeout=2):
                        email_element.click()
                        self._sleep(1)
                        return True
                    break
                except Exception as exc:  # noqa: BLE001 -- the next query may still find the button
                    self.logger.debug(f"Account button query {query!r} unreadable: {exc}")
        except Exception as exc:  # noqa: BLE001
            self.logger.debug(f"YouTube account switch attempt failed: {exc}")
        return False

    def _persist_account(self, email: str) -> None:
        repository = self._account_repository
        if repository is None:
            repository = _default_account_repository()
        if not repository.upsert(email, self.device_id):
            self._log("warning", f"Could not persist account {email}")

    def _status(self, status: str, message: str) -> None:
        if self._notifier is None:
            return
        callback = getattr(self._notifier, "status", None)
        if callback is not None:
            try:
                callback(status, message)
            except Exception as exc:  # noqa: BLE001 -- a broken notifier must not end the workflow
                self.logger.debug(f"Notifier status failed: {exc}")

    def _log(self, level: str, message: str) -> None:
        getattr(self.logger, level, self.logger.info)(message)
        if self._notifier is None:
            return
        callback = getattr(self._notifier, "log", None)
        if callback is not None:
            try:
                callback(level, message)
            except Exception as exc:  # noqa: BLE001 -- a broken notifier must not end the workflow
                self.logger.debug(f"Notifier log failed: {exc}")

    def _failure(self, message: str, error_type: str) -> dict[str, Any]:
        return {
            "success": False,
            "message": message,
            "error_type": error_type,
        }


def _query_selector(device, kind: str, value: str):
    if kind == "resourceId":
        return device(resourceId=value)
    if kind == "description":
        return device(description=value)
    return device(text=value)


def _default_gmail_workflow_factory(device, device_id: str, notifier=None):
    from taktik.core.social_media.gmail.workflows.account import GmailWorkflow

    return GmailWorkflow(device, device_id, notifier=notifier)


def _default_account_repository() -> AccountRepository:
    from taktik.core.database.repositories.gmail import GmailAccountRepository

    return GmailAccountRepository()
