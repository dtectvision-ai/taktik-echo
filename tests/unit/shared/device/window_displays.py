"""`dumpsys window displays` as the test phones print it, and a phone double that answers it."""

from types import SimpleNamespace

from taktik.core.shared.device.app_inspection import WINDOW_DISPLAYS_COMMAND

HEADER = "WINDOW MANAGER DISPLAY CONTENTS (dumpsys window displays)\n"
DISPLAY_0 = "  Display: mDisplayId=0 (organized)\n"
ANDROID_13 = (
    HEADER
    + DISPLAY_0
    + """  mLayoutSeq=1021
  mCurrentFocus=Window{bf4ccc u0 com.facebook.katana/com.facebook.katana.LoginActivity}
  mFocusedApp=ActivityRecord{ed8f81a u0 com.facebook.katana/.LoginActivity} t249}
    mFocusedWindow=Window{bf4ccc u0 com.facebook.katana/com.facebook.katana.LoginActivity}
"""
)
ANDROID_16 = (
    HEADER
    + DISPLAY_0
    + """  mLayoutSeq=388
  mCurrentFocus=Window{3a62399 u0 com.twitter.android/com.twitter.app.main.MainActivity}
  mFocusedApp=ActivityRecord{125749387 u0 com.twitter.android/com.twitter.app.main.MainActivity t117}
    mFocusedWindow=Window{3a62399 u0 com.twitter.android/com.twitter.app.main.MainActivity}
"""
)
UNINDENTED_WRAP = (
    "---- TIME 07/12/2026 12:48:28 ----\n"
    + HEADER
    + DISPLAY_0
    + """    init=1440x3216 480dpi base=1440x3216 640dpi
mIsDensityForced=true
  mFocusedApp=ActivityRecord{169631791 u0 com.android.launcher/.Launcher t5}
"""
)
SHADE_OVER_APP = (
    DISPLAY_0
    + """  mCurrentFocus=Window{71a2c0 u0 NotificationShade}
  mFocusedApp=ActivityRecord{ed8f81a u0 com.facebook.katana/.LoginActivity} t249}
"""
)
SECONDARY_DISPLAY_FIRST = (
    HEADER
    + """  Display: mDisplayId=2
  mCurrentFocus=Window{9c1d2e u0 com.android.launcher3/com.android.launcher3.SecondaryDisplayLauncher}
  mFocusedApp=ActivityRecord{4b7e0a1 u0 com.android.launcher3/.SecondaryDisplayLauncher t3}
"""
    + DISPLAY_0
    + """  mCurrentFocus=Window{bf4ccc u0 com.facebook.katana/com.facebook.katana.LoginActivity}
  mFocusedApp=ActivityRecord{ed8f81a u0 com.facebook.katana/.LoginActivity} t249}
"""
)
SECONDARY_DISPLAY_ONLY_FOCUSED = (
    DISPLAY_0
    + """  mCurrentFocus=null
  mFocusedApp=null
  Display: mDisplayId=2
  mFocusedApp=ActivityRecord{4b7e0a1 u0 com.android.launcher3/.SecondaryDisplayLauncher t3}
"""
)
EXTRA_SECTION_AFTER_DISPLAY_0 = (
    DISPLAY_0
    + """  mFocusedApp=null
WINDOW MANAGER DISPLAY CONTENTS (EXT)
  mFocusedApp=ActivityRecord{4b7e0a1 u0 com.android.launcher3/.SecondaryDisplayLauncher t3}
"""
)
NOTHING_FOCUSED = DISPLAY_0 + "  mCurrentFocus=null\n  mFocusedApp=null\n"
NO_DISPLAY_HEADER = "  mFocusedApp=ActivityRecord{ed8f81a u0 com.facebook.katana/.LoginActivity} t249}\n"

FACEBOOK_LOGIN = {
    "package": "com.facebook.katana",
    "activity": "com.facebook.katana.LoginActivity",
}
# What uiautomator2 reads on Android 13 and later: the last app in task order.
LAUNCHER = {"package": "example.home", "activity": ".HomeActivity"}


class WindowDisplaysPhone:
    """A uiautomator2 device that prints `dump` for `dumpsys window displays` and names the
    launcher from `app_current()`. A `dump` of None is an adb transport that fails."""

    def __init__(self, dump=None, exit_code=0):
        self.dump, self.exit_code = dump, exit_code
        self.app_current_calls = 0

    def shell(self, args, timeout=60):
        assert args == WINDOW_DISPLAYS_COMMAND
        if self.dump is None:
            raise OSError("adb transport closed")
        return SimpleNamespace(output=self.dump, exit_code=self.exit_code)

    def app_current(self):
        self.app_current_calls += 1
        return LAUNCHER
