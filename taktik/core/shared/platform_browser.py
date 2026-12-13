"""The contract every platform browser shares: its operations, capability checks and action guard."""

from abc import ABC, abstractmethod
from typing import Any

from taktik.core.shared.browsing import (
    PLATFORM_ACTIONS,
    PLATFORM_WORKFLOWS,
    ActionResult,
    PlatformError,
    PostObservation,
)
from taktik.core.shared.phone_interaction import Phone


class PlatformBrowser(ABC):
    """Browsing of one registered platform, with actions guarded by content comparison.

    An action runs while the post on screen has the content of the observation it was decided on,
    however the feed got there. Otherwise that one action is discarded and browsing continues.

    By default the post on screen is a fresh observation, and it is the observed post when both
    carry the same platform and content key. A browser whose screen reads are cheaper, or whose
    content keys change while the post stays selected, overrides the guard hooks.

    A platform that reads selector catalogues registers them in `register_selector_catalogues` and
    names them in `selector_platforms`. The browser browses only a phone whose connection matched
    them to the installed app, never the baseline selectors of an app version that moved on.
    """

    name: str
    unavailable_workflows: str
    display_name: str
    error_type: type[PlatformError]
    post_changed_error_type: type[PlatformError] | None = None
    selector_platforms: tuple[str, ...] = ()

    def __init_subclass__(cls, *, abstract=False, **kwargs):
        """Check a platform's browser names what it relies on; `abstract` marks a shared base."""
        super().__init_subclass__(**kwargs)
        if abstract:
            return
        if cls._builds_shared_errors():
            missing = [a for a in ("display_name", "error_type") if not hasattr(cls, a)]
            if missing:
                raise TypeError(
                    f"{cls.__name__} uses the shared guard errors, so it must set "
                    + " and ".join(missing)
                    + "."
                )
        if cls._registers_selector_catalogues() != bool(cls.selector_platforms):
            # Registered but unnamed, a connection would leave the catalogues on the baseline.
            raise TypeError(
                f"{cls.__name__} must both register its selector catalogues "
                "(register_selector_catalogues) and name them (selector_platforms), or neither."
            )

    @classmethod
    def _builds_shared_errors(cls):
        return (
            cls._unsupported_action_error is PlatformBrowser._unsupported_action_error
            or cls._post_changed_error is PlatformBrowser._post_changed_error
        )

    @classmethod
    def _registers_selector_catalogues(cls):
        return (
            cls.register_selector_catalogues.__func__
            is not PlatformBrowser.register_selector_catalogues.__func__
        )

    def __init__(self, phone, enabled_workflows):
        self.enabled = self.checked_workflows(enabled_workflows)
        self._require_matched_selectors(phone)
        self.phone = phone

    @classmethod
    def connect(cls, serial, enabled_workflows):
        enabled = cls.checked_workflows(enabled_workflows)
        cls.register_selector_catalogues()
        phone = Phone.connect(serial, selector_platforms=cls.selector_platforms)
        return cls(phone, enabled)

    @classmethod
    def register_selector_catalogues(cls):
        """Declare the platform's selector catalogues to compat (`register_platform`).

        A platform without catalogues has nothing to register.
        """

    def _require_matched_selectors(self, phone):
        if all(name in phone.selector_platforms for name in self.selector_platforms):
            return
        browser = type(self).__name__
        raise ValueError(
            f"{browser} needs a phone whose connection matched its selector catalogues to the "
            f"installed app: open it with {browser}.connect, or call "
            f"{browser}.register_selector_catalogues() and pass "
            f"{browser}.selector_platforms to Phone.connect."
        )

    @classmethod
    def checked_workflows(cls, requested):
        enabled = set(requested)
        if not cls._workflows_available(enabled):
            raise ValueError(cls.unavailable_workflows)
        return enabled

    @classmethod
    def _workflows_available(cls, enabled):
        return bool(enabled) and enabled <= set(PLATFORM_WORKFLOWS[cls.name])

    def _require_action(self, action):
        if action not in PLATFORM_ACTIONS[self.name]:
            raise self._unsupported_action_error(action)

    def _unsupported_action_error(self, action):
        return self.error_type.unsupported(
            f"Unsupported {self.display_name} action: {action}."
        )

    def _current(self, observation, *, expanded=False):
        """The post on screen, once it is known to be the observed one."""
        view = self._view()
        if not self._same_post(view, observation, expanded=expanded):
            raise self._post_changed_error()
        return view

    def _view(self) -> Any:
        """Read the post the screen currently selects, in whatever form `_same_post` compares."""
        return self.observe()

    def _same_post(self, view, observation, *, expanded):
        """Whether the view is the observed post; `expanded` accepts a caption opened since then."""
        return self._refers_to(observation, view.source_key)

    def _refers_to(self, observation, source_key):
        """Whether the observation names the post whose current content key is `source_key`."""
        return (
            observation.platform == self.name
            and observation.source_key in self._accepted_keys(source_key)
        )

    def _accepted_keys(self, source_key):
        """The observed content keys that still name the post shown under `source_key`."""
        return {source_key}

    def _require_same_post_while_gathering(self, previous, source_key):
        """Refuse another frame once the screen no longer shows the post of `previous`."""
        if previous is not None and not self._refers_to(previous, source_key):
            raise self._post_changed(
                f"{self.display_name} changed while gathering observations."
            )

    def _post_changed_error(self):
        """The platform's error for an action whose post is no longer on screen."""
        return self._post_changed(
            f"The {self.display_name} decision does not refer to the current post."
        )

    def _post_changed(self, message):
        return (self.post_changed_error_type or self.error_type)(message)

    @abstractmethod
    def start(self, account, workflow, target=""):
        """Verify the account, then open the workflow."""

    @abstractmethod
    def transition(self, workflow, target=""):
        """Move the verified session to another enabled workflow."""

    @abstractmethod
    def observe(self, frame_count=1, interval=1.0, previous=None) -> PostObservation:
        """Describe the selected post as a PostObservation."""

    @abstractmethod
    def act(self, action, observation) -> ActionResult:
        """Perform a registered action on the observed post."""

    @abstractmethod
    def advance(self):
        """Select the next post of the workflow."""
