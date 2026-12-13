"""Owned Reddit capture sessions; device-specific orchestration stays local."""

from functools import partial

from scripts.lab import pinned_capture
from taktik.core.social_media.reddit.services.browsing.version import VersionGuard

REDDIT = pinned_capture.PinnedApp(
    guard=VersionGuard,
    sources=(
        "taktik/core/social_media/reddit",
        "scripts/lab/reddit_capture.py",
        "scripts/eval/reddit_validation.py",
        "scripts/eval/device_run.py",
        "scripts/eval/reddit_soak.py",
        "scripts/eval/reddit_steps.py",
        "scripts/eval/reddit_coverage.py",
    ),
)

capture_session = partial(pinned_capture.capture_session, app=REDDIT)
