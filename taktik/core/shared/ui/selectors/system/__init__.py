"""Android system windows (permission prompt, Google Play's update sheet), the same over every app."""

from .permission_prompt import (
    PERMISSION_PROMPT_SELECTORS,
    PLAY_UPDATE_PROMPT_SELECTORS,
    PermissionPromptSelectors,
    PlayUpdatePromptSelectors,
)

__all__ = [
    "PERMISSION_PROMPT_SELECTORS",
    "PLAY_UPDATE_PROMPT_SELECTORS",
    "PermissionPromptSelectors",
    "PlayUpdatePromptSelectors",
]
