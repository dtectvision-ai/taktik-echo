"""The `dumpsys window displays` answer a fake phone gives for the app in front.

`Phone.foreground_app()` names the app that owns display 0's focused activity, so a fake phone
answers `WINDOW_DISPLAYS_COMMAND` with `focused_dump(package)`. A fake that answered nothing
would only test the `app_current` fallback, a path production takes only when Android names
no focused activity.
"""

from types import SimpleNamespace

import pytest
from unit.shared.device.window_displays import DISPLAY_0, HEADER

from taktik.core.shared.device.app_inspection import WINDOW_DISPLAYS_COMMAND


def focused_dump(package, activity=".MainActivity"):
    """Display 0 focused on `package`, in the Android 16 layout."""
    return (
        HEADER
        + DISPLAY_0
        + f"  mCurrentFocus=Window{{3a62399 u0 {package}/{activity}}}\n"
        + f"  mFocusedApp=ActivityRecord{{125749387 u0 {package}/{activity} t117}}\n"
    )


class FocusedShell:
    """A fake phone's shell that runs only the focus query, focused on `foreground()`."""

    def shell(self, args, **kwargs):
        if args != WINDOW_DISPLAYS_COMMAND:
            # TaktikDevice turns any Exception from the device into the InteractionError
            # many tests expect, so only a BaseException like pytest's failure stays loud.
            pytest.fail(f"Unexpected Android command: {args}")
        return SimpleNamespace(output=focused_dump(self.foreground()), exit_code=0)
