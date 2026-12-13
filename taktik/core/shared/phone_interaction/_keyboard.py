"""Field targeting and submission around Taktik's keyboard helpers."""

from typing import Any

from taktik.core.shared.input import taktik_keyboard as keyboard

from ._session import InteractionError


class Keyboard:
    # Bound cancellation latency while letting the phone pace each chunk.
    CHUNK_SIZE = 8

    def __init__(self, backend):
        self.backend = backend
        self.restore_needed = False

    @staticmethod
    def require_installed(serial):
        available = keyboard.run_adb_shell(serial, ["ime", "list", "-a", "-s"])
        if keyboard.TAKTIK_KEYBOARD_IME not in available.splitlines():
            raise InteractionError(
                "Taktik Keyboard is required on this phone. "
                "Install the com.alexal1.adbkeyboard APK before starting a session."
            )

    def prepare(self):
        self.backend.phone._check()
        self.require_installed(self.backend.serial)
        self.backend.phone._emit(
            "keyboard_backend",
            ime=keyboard.TAKTIK_KEYBOARD_IME,
        )
        self.restore_needed = True
        if not keyboard.select_taktik_keyboard(self.backend.serial):
            raise InteractionError("Taktik Keyboard could not be selected.")

    def _field(self, resource_id):
        info = self.backend.field(resource_id)
        if info.get("className") != "android.widget.EditText":
            raise InteractionError(
                "The requested control is not an editable text field."
            )
        return info

    def _require_focus(self, resource_id):
        if not self._field(resource_id).get("focused"):
            raise InteractionError("Text focus changed; nothing submitted.")

    def _wait_text(self, resource_id, expected):
        for _ in range(15):
            info = self._field(resource_id)
            if info.get("text", "") == expected:
                if not info.get("focused"):
                    raise InteractionError("Text focus changed; nothing submitted.")
                return
            self.backend.phone.wait(0.1, purpose="readiness")
        raise InteractionError(
            "Field does not contain the exact requested text; nothing submitted."
        )

    def _type(self, resource_id, text, *, expected_prefix=None, typos=True):
        phone = self.backend.phone
        if expected_prefix is None:
            if not keyboard.clear_text_with_taktik_keyboard(self.backend.serial):
                raise InteractionError("Taktik Keyboard could not clear the field.")
            phone.wait(keyboard._CLEAR_SETTLE_SECONDS, purpose="readiness")
        offset = len(expected_prefix) if expected_prefix is not None else 0
        for start in range(offset, len(text), self.CHUNK_SIZE):
            if expected_prefix is None:
                self._require_focus(resource_id)
            else:
                info = self._field(resource_id)
                self._require_prefix(info, text[:start])
                if not info.get("focused"):
                    raise InteractionError("Text focus changed; nothing submitted.")
            chunk = text[start : start + self.CHUNK_SIZE]
            try:
                ok = keyboard.type_text_human(
                    self.backend.serial, chunk, typos=typos, rng=phone._rng
                )
            except KeyboardInterrupt:
                # An OS interrupt can break the helper's drain wait. Let any queued
                # characters finish before cleanup changes the keyboard or screen.
                phone._sleep(keyboard.typing_seconds(chunk) + 0.3)
                raise
            phone._check()
            if not ok:
                raise InteractionError("Taktik Keyboard did not complete text entry.")

    @staticmethod
    def _require_prefix(info, expected):
        if expected is not None and info.get("text", "") != expected:
            raise InteractionError("Retained text changed; nothing submitted.")

    def _focus(self, resource_id, expected_prefix):
        phone = self.backend.phone
        self._require_prefix(self._field(resource_id), expected_prefix)
        self.prepare()
        info = self._field(resource_id)
        self._require_prefix(info, expected_prefix)
        rect = info["bounds"]
        self.backend.tap(
            tuple(rect[k] for k in ("left", "top", "right", "bottom")),
            info.get("exclude", ()),
            "tap",
        )
        attempts = 8 if expected_prefix is not None else 30
        for attempt in range(attempts):
            try:
                info = self._field(resource_id)
            except InteractionError as error:
                if expected_prefix is None or str(error) != (
                    "The text field window is missing or ambiguous."
                ):
                    raise
            else:
                self._require_prefix(info, expected_prefix)
                if info.get("focused"):
                    keyboard.wait_until_bound(self.backend.serial)
                    return
            if expected_prefix is None or attempt + 1 < attempts:
                phone.wait(
                    0.3 if expected_prefix is not None else 0.1, purpose="readiness"
                )
        raise InteractionError("The requested text field did not receive focus.")

    def enter(self, resource_id, text, submit, *, expected_prefix=None, typos=True):
        phone = self.backend.phone
        if not isinstance(text, str) or not text:
            raise InteractionError("Text entry requires a nonempty string.")
        if type(typos) is not bool:
            raise InteractionError("Text entry requires an explicit typo policy.")
        if expected_prefix is not None:
            from ._fields import TextField

            if (
                not isinstance(resource_id, TextField)
                or not isinstance(expected_prefix, str)
                or not expected_prefix
                or not text.startswith(expected_prefix)
            ):
                raise InteractionError("Continuation requires a scoped exact prefix.")
        if submit is not None and submit != "enter" and not callable(submit):
            raise NotImplementedError(
                "Text submission must be Enter or a control resolver."
            )
        self._focus(resource_id, expected_prefix)
        self._type(resource_id, text, expected_prefix=expected_prefix, typos=typos)
        if not typos:
            self._require_focus(resource_id)
        self._wait_text(resource_id, text)
        phone._emit("text_verified", length=len(text))
        phone._check()
        if callable(submit):
            result: Any = submit()
            if hasattr(result, "require"):
                result.require()
        elif submit == "enter":
            phone.command("enter").require()
        return text

    def restore(self):
        if self.restore_needed:
            if not keyboard.restore_original_keyboard(self.backend.serial):
                raise InteractionError("Taktik could not restore the user keyboard.")
            self.restore_needed = False
