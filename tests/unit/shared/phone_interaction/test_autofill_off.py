"""A session turns the phone's Autofill service off as it connects.

Google Autofill opened its prompt over TikTok's search field on a Pixel 4a (Android 13). The prompt
took the focus, every search failed with "The text field is missing or ambiguous", and the persona
stopped.
"""

import adbutils
import pytest
from loguru import logger

from taktik.core.shared.device import manager
from taktik.core.shared.input.taktik_keyboard import TAKTIK_KEYBOARD_IME
from taktik.core.shared.phone_interaction import Phone

GOOGLE = "com.google.android.gms/.autofill.service.AutofillService"


class Shell:
    """The phone's shell, over its Autofill setting. `locked`: the phone ignores the write."""

    def __init__(self, autofill, locked=False):
        self.autofill = autofill
        self.locked = locked
        self.writes = 0

    def shell(self, line):
        if line == "ime list -a -s":
            return TAKTIK_KEYBOARD_IME
        if line == "settings get secure autofill_service":
            return self.autofill + "\n"
        if line.startswith("settings put secure autofill_service "):
            self.writes += 1
            if not self.locked:
                self.autofill = line.rsplit(" ", 1)[1]
        return ""


@pytest.fixture
def connect(monkeypatch):
    monkeypatch.setattr(manager.u2, "connect", lambda serial: object())
    monkeypatch.setattr(
        manager.DeviceManager, "_verify_and_repair_atx", lambda self: True
    )

    def connect(phone):
        monkeypatch.setattr(adbutils.adb, "device", lambda serial: phone)
        Phone.connect("pixel")

    return connect


@pytest.fixture
def warnings():
    seen = []
    handler = logger.add(seen.append, level="WARNING", format="{message}")
    yield seen
    logger.remove(handler)


def test_a_phone_with_autofill_on_has_it_off_once_connected(connect, warnings):
    phone = Shell(GOOGLE)
    connect(phone)
    assert phone.autofill == "null"
    assert warnings == []


def test_a_phone_with_autofill_off_is_not_written_to(connect, warnings):
    phone = Shell("null")
    connect(phone)
    assert phone.writes == 0
    assert warnings == []


def test_a_phone_that_keeps_autofill_on_connects_with_a_warning(connect, warnings):
    connect(Shell(GOOGLE, locked=True))
    (warning,) = warnings
    assert "pixel" in warning and GOOGLE in warning
