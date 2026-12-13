"""The pinned Reddit build, refused in any other build by capture and navigation alike."""

from taktik.core.shared.phone_interaction import AppInfo, InteractionError, Result
from taktik.core.shared.phone_interaction.pinned_build import PinnedBuildGuard
from taktik.core.social_media.reddit.ui.constants import (
    PACKAGE,
    VERSION_CODE,
    VERSION_NAME,
)


class RedditError(InteractionError):
    """Reddit could not verify the requested operation."""


class Refusal(RedditError):
    """An operation Reddit does not offer for the selected post, refused as unsupported before
    any change was sent. `returned` tells where browsing landed, as a visit's report does: the same
    post when nothing was opened. A refusal keeps browsing valid wherever it landed on a feed."""

    def __init__(self, message):
        super().__init__(message, result=Result.unsupported(message))
        self.returned = "same_post"


class VersionGuard(PinnedBuildGuard):
    display_name = "Reddit"
    build = AppInfo(
        package=PACKAGE,
        installed=True,
        version_name=VERSION_NAME,
        version_code=VERSION_CODE,
    )
    error_type = RedditError
