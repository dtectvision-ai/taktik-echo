"""The phone's Autofill service, whose prompt opens over a text field and takes its focus."""

from loguru import logger

from taktik.core.shared.device.adb import run_adb_shell

_READ = "settings get secure autofill_service"
_TURN_OFF = "settings put secure autofill_service null"


def turn_off_autofill(device_id: str) -> None:
    """Turn Autofill off on the phone, which keeps it off after the session."""
    if run_adb_shell(device_id, _READ).strip() == "null":
        return
    run_adb_shell(device_id, _TURN_OFF)
    service = run_adb_shell(device_id, _READ).strip()
    if service != "null":
        logger.warning(
            f"Phone {device_id} keeps Autofill on ({service or 'unreadable'}): "
            "its prompt can cover a search field"
        )
