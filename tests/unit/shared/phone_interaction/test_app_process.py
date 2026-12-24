"""`Phone` names an app's process and records how Android says it ended.

The exit records are from a Pixel 4a on Android 13, of Instagram and its notification process.
"""

from types import SimpleNamespace

import pytest

from taktik.core.shared.phone_interaction import Phone
from taktik.core.shared.phone_interaction._device import TaktikDevice

PACKAGE = "com.instagram.android"
EXIT_RECORDS = """\
ACTIVITY MANAGER PROCESS EXIT INFO (dumpsys activity exit-info)
  package: com.instagram.android
    Historical Process Exit for uid=10256
        ApplicationExitInfo #0:
          timestamp=2026-12-24 15:02:25.894 pid=17134 realUid=10256 packageUid=10256 definingUid=10256 user=0
          process=com.instagram.android reason=4 (APP CRASH(EXCEPTION)) subreason=0 (UNKNOWN) status=0
          importance=100 pss=1.9GB rss=1.7GB description=crash state=empty trace=null
        ApplicationExitInfo #1:
          timestamp=2026-12-24 08:30:11.409 pid=17838 realUid=10256 packageUid=10256 definingUid=10256 user=0
          process=com.instagram.android:fbns reason=3 (LOW_MEMORY) subreason=0 (UNKNOWN) status=0
          importance=400 pss=37MB rss=81MB description=null state=empty trace=null
"""


def phone_with(answers, diagnostics=None):
    raw = SimpleNamespace(shell=lambda args, **_: answers[tuple(args)])
    phone = Phone(TaktikDevice(raw, "fixture"))
    phone.configure(diagnostic=(diagnostics if diagnostics is not None else []).append)
    return phone


def reply(output, exit_code=0):
    return SimpleNamespace(output=output, exit_code=exit_code)


@pytest.mark.parametrize(
    "answer,process", [(reply("17134\n"), "17134"), (reply("", 1), None)]
)
def test_the_app_s_process_is_named_while_it_runs(answer, process):
    assert phone_with({("pidof", PACKAGE): answer}).app_process(PACKAGE) == process


@pytest.mark.parametrize(
    "process,detail",
    [
        (
            "17134",
            (
                "reason=4 (APP CRASH(EXCEPTION)) subreason=0 (UNKNOWN) status=0 "
                "importance=100 pss=1.9GB rss=1.7GB description=crash"
            ),
        ),
        (
            "17838",
            (
                "reason=3 (LOW_MEMORY) subreason=0 (UNKNOWN) status=0 "
                "importance=400 pss=37MB rss=81MB description=null"
            ),
        ),
        ("999", ""),
    ],
)
def test_the_record_of_that_process_goes_to_the_diagnostics(process, detail):
    diagnostics = []
    records = {("dumpsys", "activity", "exit-info", PACKAGE): reply(EXIT_RECORDS)}
    phone_with(records, diagnostics).record_app_exit(PACKAGE, process)
    assert diagnostics[-1] == {
        "event": "phone_interaction",
        "action": "app_closed",
        "package": PACKAGE,
        "detail": detail,
    }


def test_a_phone_without_exit_records_still_records_that_the_app_closed():
    diagnostics = []
    records = {
        ("dumpsys", "activity", "exit-info", PACKAGE): reply("Unknown command", 255)
    }
    phone_with(records, diagnostics).record_app_exit(PACKAGE, "17134")
    assert (diagnostics[-1]["action"], diagnostics[-1]["detail"]) == ("app_closed", "")
