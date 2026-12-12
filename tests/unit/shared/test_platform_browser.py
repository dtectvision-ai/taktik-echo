"""The contract every platform browser inherits: its operations, its capability checks, its guard.

The guard is content comparison: an action runs when the post on screen has the content of the
observation it was decided on, however the feed got there, and is discarded otherwise without
ending the browsing session.
"""

from dataclasses import replace
from unittest.mock import Mock

import pytest

from taktik.core.compat.selectors import platforms
from taktik.core.shared.browsing import (
    PLATFORM_ACTIONS,
    PLATFORM_WORKFLOWS,
    ActionResult,
    PlatformError,
    PostObservation,
)
from taktik.core.shared.phone_interaction import InteractionError, Phone, Status
from taktik.core.shared.platform_browser import PlatformBrowser


class SampleError(InteractionError):
    """The sample platform's refusals."""


class AnotherSamplePost(SampleError):
    """A sample refusal about a post the screen does not select."""


@pytest.fixture
def sample(monkeypatch):
    """A registered platform whose feed shows one named post at a time."""
    monkeypatch.setitem(PLATFORM_WORKFLOWS, "sample", ["feed", "search"])
    monkeypatch.setitem(PLATFORM_ACTIONS, "sample", ["skip", "like"])

    class SampleBrowser(PlatformBrowser):
        name = "sample"
        display_name = "Sample"
        unavailable_workflows = "Sample supports feed and search."
        error_type = SampleError
        post_changed_error_type = AnotherSamplePost

        def __init__(self, phone, enabled_workflows):
            super().__init__(phone)
            self.enabled = self.checked_workflows(enabled_workflows)
            self.on_screen = "first post"
            self.performed = []

        def start(self, account, workflow, target=""):
            pass

        def transition(self, workflow, target=""):
            pass

        def observe(self, frame_count=1, interval=1.0, previous=None):
            self._require_same_post_while_gathering(previous, self.on_screen)
            return PostObservation(
                "", "", "", "feed", platform=self.name, source_key=self.on_screen
            )

        def act(self, action, observation):
            self._require_action(action)
            self._current(observation)
            self.performed.append(action)
            return ActionResult()

        def read_expanded(self, observation):
            return self._current(observation, expanded=True)

        def advance(self):
            pass

    return SampleBrowser


@pytest.fixture
def prefixed(sample):
    """A platform with its own guard, whose expanded caption extends the observed text."""

    class PrefixedBrowser(sample):
        def _view(self):
            return self.on_screen

        def _same_post(self, view, observation, *, expanded):
            if expanded:
                return view.startswith(observation.source_key)
            return view == observation.source_key

        def _post_changed_error(self):
            return PlatformError("The sample post changed.")

    return PrefixedBrowser


SAMPLE_CATALOGUES = platforms.PlatformSelectors(domains={"feed": object()})


@pytest.fixture
def catalogued(sample, monkeypatch):
    """The sample platform with selector catalogues, in a process that registered none."""
    monkeypatch.setattr(platforms, "_LOADERS", {})
    monkeypatch.setattr(platforms, "_LOADED", {})

    class CataloguedBrowser(sample):
        selector_platforms = ("sample",)

        @classmethod
        def register_selector_catalogues(cls):
            platforms.register_platform(cls.name, lambda: SAMPLE_CATALOGUES)

    return CataloguedBrowser


@pytest.mark.parametrize(
    "missing", ["start", "transition", "observe", "act", "advance"]
)
def test_a_browser_without_one_of_the_shared_operations_cannot_be_built(
    sample, missing
):
    undefined = getattr(PlatformBrowser, missing)
    incomplete = type("Incomplete", (sample,), {missing: undefined})
    with pytest.raises(TypeError, match=missing):
        incomplete(Mock(), {"feed"})


@pytest.mark.parametrize("missing", ["display_name", "error_type"])
def test_a_browser_on_the_shared_guard_errors_must_name_them(sample, missing):
    attributes = {"display_name": "Sample", "error_type": SampleError}
    del attributes[missing]
    with pytest.raises(TypeError, match=missing):
        type("Unnamed", (PlatformBrowser,), {"name": "sample", **attributes})


def test_a_browser_with_its_own_guard_errors_needs_no_display_name():
    class OwnErrors(PlatformBrowser):
        name = "sample"

        def _unsupported_action_error(self, action):
            return PlatformError(f"No {action}.")

        def _post_changed_error(self):
            return PlatformError("Another post.")

    assert not hasattr(OwnErrors, "display_name")


def test_a_shared_base_leaves_the_naming_to_the_browsers_built_on_it():
    class SharedBase(PlatformBrowser, abstract=True):
        pass

    with pytest.raises(TypeError, match="display_name and error_type"):
        type("Unnamed", (SharedBase,), {"name": "sample"})


def test_a_browser_that_registers_selector_catalogues_must_name_them(sample):
    registers = {"register_selector_catalogues": classmethod(lambda cls: None)}
    with pytest.raises(TypeError, match="selector_platforms"):
        type("Unnamed", (sample,), registers)


def test_a_browser_that_names_selector_platforms_must_register_them(sample):
    with pytest.raises(TypeError, match="register_selector_catalogues"):
        type("Unregistered", (sample,), {"selector_platforms": ("sample",)})


def test_enabled_workflows_are_kept_as_a_set(sample):
    assert sample(Mock(), ["feed", "search", "feed"]).enabled == {"feed", "search"}


@pytest.mark.parametrize("requested", [[], ["feed", "reels"], ["home"]])
def test_no_workflow_or_one_outside_the_registry_is_refused(sample, requested):
    with pytest.raises(ValueError, match="Sample supports feed and search."):
        sample(Mock(), requested)


def test_connect_opens_the_phone_and_enables_the_workflows(sample, monkeypatch):
    phone = Mock()
    monkeypatch.setattr(Phone, "connect", Mock(return_value=phone))
    browser = sample.connect("serial-1", ["search"])
    Phone.connect.assert_called_once_with("serial-1", selector_platforms=())
    assert browser.phone is phone
    assert browser.enabled == {"search"}


def test_connect_registers_the_selector_catalogues_before_opening_the_phone(
    sample, monkeypatch
):
    steps = []
    monkeypatch.setattr(
        sample,
        "register_selector_catalogues",
        classmethod(lambda cls: steps.append("register")),
    )
    monkeypatch.setattr(
        Phone,
        "connect",
        Mock(side_effect=lambda serial, **options: steps.append("connect")),
    )
    sample.connect("serial-1", ["feed"])
    assert steps == ["register", "connect"]


def test_a_platform_without_selector_catalogues_registers_and_names_none(
    monkeypatch,
):
    monkeypatch.setattr(platforms, "_LOADERS", {})
    PlatformBrowser.register_selector_catalogues()
    assert platforms._LOADERS == {}
    assert PlatformBrowser.selector_platforms == ()


def test_connect_registers_the_platform_s_catalogues_and_names_them_to_the_phone(
    catalogued, monkeypatch
):
    phone = Mock(selector_platforms=("sample",))
    monkeypatch.setattr(Phone, "connect", Mock(return_value=phone))

    assert catalogued.connect("serial-1", ["feed"]).phone is phone

    Phone.connect.assert_called_once_with("serial-1", selector_platforms=("sample",))
    assert platforms.registered_platforms() == ("sample",)
    assert platforms.platform_selectors("sample") is SAMPLE_CATALOGUES


def test_a_phone_whose_connection_did_not_match_the_catalogues_is_refused(
    catalogued,
):
    # Phone.connect(serial) alone names no platform: the browser would read the baseline selectors
    # of whatever app version is installed.
    with pytest.raises(
        ValueError,
        match=r"pass CataloguedBrowser\.selector_platforms to Phone\.connect",
    ):
        catalogued(Mock(selector_platforms=()), ["feed"])


def test_a_phone_whose_connection_matched_the_catalogues_is_browsed(catalogued):
    phone = Mock(selector_platforms=("sample",))
    assert catalogued(phone, ["feed"]).phone is phone


def test_a_platform_without_selector_catalogues_browses_any_phone(sample):
    phone = Mock(selector_platforms=())
    assert sample(phone, ["feed"]).phone is phone


def test_connect_refuses_unavailable_workflows_before_opening_the_phone(
    sample, monkeypatch
):
    monkeypatch.setattr(Phone, "connect", Mock())
    with pytest.raises(ValueError, match="Sample supports feed and search."):
        sample.connect("serial-1", ["reels"])
    Phone.connect.assert_not_called()


def test_an_action_on_the_observed_post_runs(sample):
    browser = sample(Mock(), {"feed"})
    observation = browser.observe()
    assert browser.act("like", observation) == ActionResult()
    assert browser.performed == ["like"]


def test_an_action_outside_the_registry_is_unsupported_and_not_performed(sample):
    browser = sample(Mock(), {"feed"})
    with pytest.raises(SampleError) as refused:
        browser.act("downvote", browser.observe())
    message = "Unsupported Sample action: downvote."
    assert str(refused.value) == message
    assert refused.value.result.status == Status.UNSUPPORTED
    assert refused.value.result.detail == message
    assert browser.performed == []


def test_an_action_on_another_post_is_discarded_with_the_platform_error(sample):
    browser = sample(Mock(), {"feed"})
    observation = browser.observe()
    browser.on_screen = "second post"
    with pytest.raises(AnotherSamplePost) as refused:
        browser.act("like", observation)
    assert str(refused.value) == (
        "The Sample decision does not refer to the current post."
    )
    assert browser.performed == []


def test_a_post_change_falls_back_to_the_platform_error(sample):
    class OneErrorType(sample):
        post_changed_error_type = None

    browser = OneErrorType(Mock(), {"feed"})
    observation = browser.observe()
    browser.on_screen = "second post"
    with pytest.raises(SampleError) as refused:
        browser.act("like", observation)
    assert type(refused.value) is SampleError


def test_an_observation_of_another_platform_is_another_post(sample):
    browser = sample(Mock(), {"feed"})
    foreign = replace(browser.observe(), platform="other")
    with pytest.raises(AnotherSamplePost):
        browser.act("like", foreign)
    assert browser.performed == []


def test_a_discarded_action_leaves_browsing_usable(sample):
    browser = sample(Mock(), {"feed"})
    stale = browser.observe()
    browser.on_screen = "second post"
    with pytest.raises(PlatformError):
        browser.act("like", stale)
    browser.act("like", browser.observe())
    assert browser.performed == ["like"]


def test_an_earlier_decision_applies_once_its_post_is_back_on_screen(sample):
    browser = sample(Mock(), {"feed"})
    observation = browser.observe()
    browser.on_screen = "second post"
    browser.observe()
    with pytest.raises(PlatformError):
        browser.act("like", observation)
    browser.on_screen = "first post"
    browser.act("like", observation)
    assert browser.performed == ["like"]


def test_gathering_more_frames_uses_the_same_comparison(sample):
    browser = sample(Mock(), {"feed"})
    observation = browser.observe()
    assert browser.observe(previous=observation) == observation
    browser.on_screen = "second post"
    with pytest.raises(AnotherSamplePost, match="Sample changed while gathering"):
        browser.observe(previous=observation)


def test_a_key_the_platform_still_accepts_names_the_post(sample):
    class Renaming(sample):
        def _accepted_keys(self, source_key):
            return {source_key, "first post"}

    browser = Renaming(Mock(), {"feed"})
    observation = browser.observe()
    browser.on_screen = "first post, read in full"
    assert browser.observe(previous=observation).source_key == browser.on_screen
    browser.act("like", observation)
    assert browser.performed == ["like"]


def test_a_platform_guard_replaces_the_shared_comparison(prefixed):
    browser = prefixed(Mock(), {"feed"})
    observation = browser.observe()
    browser.on_screen = "second post"
    with pytest.raises(PlatformError, match="The sample post changed."):
        browser.act("like", observation)
    assert browser.performed == []


def test_the_expanded_allowance_reaches_the_platform_comparison(prefixed):
    browser = prefixed(Mock(), {"feed"})
    observation = browser.observe()
    browser.on_screen = "first post, read in full"
    with pytest.raises(PlatformError):
        browser.act("like", observation)
    assert browser.read_expanded(observation) == "first post, read in full"
