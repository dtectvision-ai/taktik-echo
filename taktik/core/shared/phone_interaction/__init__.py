"""The workspace's phone interface. Platform code supplies targets, never devices.

Import from this package: its `_`-prefixed modules are private to it.
"""

from taktik.core.shared.device.app_inspection import ForegroundApp

from ._apps import AppInfo
from ._fields import TextField, resolve_field, text_handles_only
from ._in_front import NotInFront, read_in_front
from ._session import (
    ExecutionAborted,
    InteractionCancelled,
    InteractionError,
    Phone,
    Result,
    SessionExpired,
    Status,
)
from ._tasks import TaskActivity

__all__ = [
    "AppInfo",
    "ExecutionAborted",
    "ForegroundApp",
    "InteractionCancelled",
    "InteractionError",
    "NotInFront",
    "Phone",
    "Result",
    "SessionExpired",
    "Status",
    "TaskActivity",
    "TextField",
    "read_in_front",
    "resolve_field",
    "text_handles_only",
]
