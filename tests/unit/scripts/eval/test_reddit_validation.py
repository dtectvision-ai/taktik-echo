"""Every Reddit device run goes through one driver, and the foundation run passes only on Home."""

import json
import re
import time
from collections import Counter
from itertools import pairwise
from types import SimpleNamespace

import pytest
from unit.scripts.lab.test_controller_reservations import controller
from unit.social_media.reddit import engagement as engaged
from unit.social_media.reddit.home import ACCOUNT, home_replay
from unit.social_media.reddit.inspection import COMMUNITY as INSPECTED_COMMUNITY
from unit.social_media.reddit.inspection import (
    SEARCH_DETAIL_ORDER,
    TEXT_QUERY,
    chained,
    community_replay,
    media_label,
    title_label,
)
from unit.social_media.reddit.replay import (
    LAUNCHER,
    MANIFEST,
    Replay,
    route_keyboard,
    xml,
)
from unit.social_media.reddit.search import (
    COMMUNITY,
    EMPTY_QUERY,
    QUERY,
    search_replay,
)

from scripts.eval import reddit_validation
from scripts.eval.reddit_validation import (
    ROUND_TRIP_LIMIT,
    SOAK_OPERATIONS,
    Soak,
    Targets,
    locks_released,
    select_keyboard,
    soak_operation,
    validate,
)
from scripts.lab.controller_reservations import LocalConfig
from taktik.core.shared.browsing import ActionResult, FeedEmpty
from taktik.core.shared.phone_interaction import Result, Status
from taktik.core.shared.phone_interaction.locks import exclusive
from taktik.core.social_media.reddit.services.browsing.version import (
    RedditError,
    Refusal,
)

SERIAL = "fixture-run"
KEYBOARD = "user/.Keyboard"
FOUNDATION = ["stop", "launch", "home", "snapshot"]


class Host:
    """The read-only adb questions, answered by the test."""

    def __init__(self, keyboards=(KEYBOARD, KEYBOARD)):
        self.keyboards = list(keyboards)

    def device(self, serial):
        return {"ro.product.model": "fixture phone", "app_version": "fixture"}

    def keyboard(self, serial):
        return self.keyboards.pop(0)


class Connections(list):
    def __init__(self, replay):
        super().__init__()
        self.replay = replay

    def __call__(self, serial):
        self.append(serial)
        return self.replay.phone


def local(tmp_path, databases=()):
    return LocalConfig(SERIAL, (tmp_path / "account.lock",), tuple(databases))


def run(replay, tmp_path, *, workflow="foundation", config=None, host=None, **options):
    connect = Connections(replay)
    record = validate(
        config or local(tmp_path),
        workflow,
        tmp_path / "run",
        seconds=options.pop("seconds", 300),
        host=host or Host(),
        connect=connect,
        **options,
    )
    return record, connect


def outcomes(record):
    return {step["step"]: step["status"] for step in record["steps"]}


def test_the_foundation_run_passes_with_every_step_logged_and_pictured(tmp_path):
    replay = Replay()
    replay.loading_seconds = 3
    record, _ = run(replay, tmp_path)
    assert record["status"] == "passed", record
    assert outcomes(record) == dict.fromkeys(FOUNDATION, "passed")
    assert all(
        (tmp_path / "run" / step["screenshot"]).is_file() for step in record["steps"]
    )
    assert (
        record["cleanup"] and record["keyboard_restored"] and record["locks_released"]
    )
    assert record["cleanup_result"] == {"status": "success", "detail": ""}
    assert len(record["revision"]) == 40
    assert json.loads((tmp_path / "run" / "run.json").read_text()) == record


def test_the_foundation_run_stops_reddit_and_launches_its_catalog_entry(tmp_path):
    replay = Replay()
    record, _ = run(replay, tmp_path)
    package, activity = MANIFEST["package"], MANIFEST["activity"]
    assert replay.stops == [package]
    assert replay.launches == [(package, activity)]
    assert record["steps"][0]["foreground"] == LAUNCHER
    assert not (replay.taps or replay.gestures)
    assert replay.keys == ["home"]


def test_home_is_waited_for_through_the_loading_screen_and_snapshotted(tmp_path):
    replay = Replay()
    replay.loading_seconds = 3
    record, _ = run(replay, tmp_path)
    home = record["steps"][2]
    assert home["posts"] == 2 and home["polls"] == 3
    assert record["steps"][3]["stem"] == "000-home"
    assert (tmp_path / "run" / "000-home.xml").read_text(encoding="utf-8") == xml(
        "home"
    )


def test_a_home_that_never_loads_fails_the_run_without_a_snapshot(tmp_path):
    replay = Replay()
    replay.loading_seconds = float("inf")
    record, _ = run(replay, tmp_path)
    assert record["status"] == "failed"
    assert outcomes(record) == {
        "stop": "passed",
        "launch": "passed",
        "home": "failed",
    }
    home = record["steps"][2]
    assert home["posts"] == 0 and home["polls"] == reddit_validation.HOME_POLLS
    assert "Home showed no post" in record["failure"]
    capture = json.loads((tmp_path / "run" / "result.json").read_text())
    assert capture["error"] == record["failure"]
    assert not list((tmp_path / "run").glob("000-*"))
    assert record["cleanup"] and record["locks_released"]


def test_reddit_that_does_not_come_to_the_front_fails_the_home_wait(tmp_path):
    replay = Replay()
    replay.app_start = lambda package, activity=None: None
    record, _ = run(replay, tmp_path)
    assert outcomes(record)["home"] == "failed"
    assert record["steps"][2]["foreground"] == LAUNCHER
    assert "snapshot" not in outcomes(record)


def test_reddit_in_front_on_another_activity_is_not_home(tmp_path):
    replay = Replay()
    replay.activity = "com.reddit.frontpage.PostDetailActivity"
    record, _ = run(replay, tmp_path)
    home = record["steps"][2]
    assert home["status"] == "failed" and home["posts"] == 0
    assert "snapshot" not in outcomes(record)
    assert not list((tmp_path / "run").glob("000-*"))


def test_reddit_still_in_front_after_the_stop_fails_the_run_before_the_launch(tmp_path):
    replay = Replay()
    replay.app_stop = lambda package: None
    record, _ = run(replay, tmp_path)
    assert outcomes(record) == {"stop": "failed"}
    assert record["failure"] == "StepFailed: Reddit is still in front after the stop."
    assert not replay.launches


def test_a_session_that_ends_mid_run_still_leaves_its_log(tmp_path):
    replay = Replay()
    replay.loading_seconds = float("inf")
    replay.now = time.monotonic()
    record, _ = run(replay, tmp_path, seconds=10)
    assert outcomes(record)["home"] == "failed"
    assert record["failure"] == "SessionExpired: Phone session deadline reached."
    assert record["steps"][2]["screenshot"] == "unavailable: SessionExpired"
    assert record["cleanup"] and record["status"] == "failed"


def test_a_wrong_build_refuses_the_session_and_the_log_names_it(tmp_path):
    replay = Replay()
    replay.version_name = "2026.48.3"
    record, _ = run(replay, tmp_path)
    assert record["status"] == "failed" and record["steps"] == []
    assert "requires 2026.48.2" in record["failure"]
    assert record["cleanup"] and record["locks_released"]
    assert record["cleanup_result"] == {"status": "success", "detail": ""}
    assert len(record["revision"]) == 40
    assert not (replay.stops or replay.launches)


def test_a_reserved_phone_is_refused_before_connecting(tmp_path):
    database = controller(tmp_path, personas=[("persona", SERIAL, 1)])
    record, connect = run(Replay(), tmp_path, config=local(tmp_path, [database]))
    assert not connect
    assert record["status"] == "failed" and record["cleanup_result"] is None
    assert "reserved by a controller" in record["failure"]
    assert (tmp_path / "run" / "run.json").is_file()


def test_a_busy_account_lock_refuses_the_run_before_connecting(tmp_path):
    with exclusive(tmp_path / "account.lock", "another run"):
        record, connect = run(Replay(), tmp_path)
    assert not connect
    assert "already in use" in record["failure"]


def test_a_cleanup_that_did_not_succeed_fails_a_run_whose_steps_passed(tmp_path):
    replay = Replay()
    replay.phone.close = lambda: Result(Status.UNCERTAIN, detail="fixture home failed")
    record, _ = run(replay, tmp_path)
    assert set(outcomes(record).values()) == {"passed"}
    assert record["cleanup_result"]["status"] == "uncertain"
    assert "fixture home failed" in record["failure"]
    assert not record["cleanup"] and record["status"] == "failed"


def test_a_lock_still_held_after_the_session_is_reported(tmp_path):
    config = local(tmp_path)
    assert locks_released(config)
    with exclusive(config.account_locks[0], "a lock the session kept"):
        assert not locks_released(config)


def test_a_keyboard_not_given_back_fails_a_run_whose_steps_passed(tmp_path):
    host = Host(keyboards=(KEYBOARD, "com.example/.OtherKeyboard"))
    record, _ = run(Replay(), tmp_path, host=host)
    assert set(outcomes(record).values()) == {"passed"}
    assert not record["keyboard_restored"] and record["status"] == "failed"


def test_a_workflow_that_enters_text_selects_the_keyboard_first(tmp_path, monkeypatch):
    replay = Replay()
    selected = []
    replay.phone.select_keyboard = lambda: (
        selected.append(True) or Result(Status.SUCCESS)
    )

    def typing(run):
        select_keyboard(run)
        run.step("type", lambda: {"selected": bool(selected)})

    monkeypatch.setitem(reddit_validation.WORKFLOWS, "typing", typing)
    record, _ = run(replay, tmp_path, workflow="typing")
    assert [step["step"] for step in record["steps"]] == ["keyboard", "type"]
    assert record["steps"][1]["selected"] and record["status"] == "passed"


def test_an_earlier_run_folder_is_never_overwritten(tmp_path):
    (tmp_path / "run").mkdir()
    with pytest.raises(FileExistsError):
        run(Replay(), tmp_path, host=Host(keyboards=()))
    assert list((tmp_path / "run").iterdir()) == []


def test_the_log_names_no_account_and_no_post_text(tmp_path):
    record, _ = run(Replay(), tmp_path)
    log = json.dumps(record)
    assert "fixture_account" not in log and "fixture_sub" not in log


HOME = ["start", "observe", "advance-1", "advance-2", "advance-3", "leave", "recover"]


def driver_replay():
    """The home replay of a run whose third advance ends on `feed-body`, where the bars are hidden:
    after the Home key Reddit comes back there, and a flick shows them as on `feed-bars`."""
    replay = home_replay()
    replay.after_reveal["feed-body"] = "feed-bars"
    return replay


def home_run(tmp_path, replay=None, *, account=ACCOUNT):
    config = LocalConfig(SERIAL, (tmp_path / "account.lock",), (), account)
    return run(
        replay or driver_replay(),
        tmp_path,
        workflow="home",
        config=config,
        advances=3,
    )


def test_the_home_run_starts_observes_advances_leaves_and_recovers(tmp_path):
    replay = driver_replay()
    record, _ = home_run(tmp_path, replay)

    assert record["status"] == "passed", record
    assert outcomes(record) == dict.fromkeys(HOME, "passed")
    assert replay.taps == ["You", "Home", "You", "Home"]
    assert replay.launches == [(MANIFEST["package"], MANIFEST["activity"])]
    assert record["steps"][HOME.index("leave")]["foreground"] == LAUNCHER
    assert all(
        (tmp_path / "run" / step["screenshot"]).is_file() for step in record["steps"]
    )


def test_each_observed_post_is_logged_by_a_hash_of_its_key_with_its_skips(tmp_path):
    record, _ = home_run(tmp_path)
    steps = {step["step"]: step for step in record["steps"]}

    posts = [steps[name]["post"] for name in HOME if "post" in steps[name]]
    assert len(posts) == 5 and all(re.fullmatch(r"[0-9a-f]{12}", p) for p in posts)
    assert len(set(posts[:4])) == 4
    assert steps["observe"]["media_type"] == "image"
    assert steps["advance-1"]["skipped"] == ["app_post"]
    assert steps["advance-2"]["skipped"] == ["promoted"]
    assert steps["advance-3"]["skipped"] == []


def test_the_home_log_names_no_account_and_no_post_text(tmp_path):
    record, _ = home_run(tmp_path)
    log = json.dumps(record)

    assert "fixture_account" not in log and "fixture_sub" not in log
    assert "Fidag" not in log


def test_a_home_run_without_an_account_is_refused_before_connecting(tmp_path):
    record, connect = home_run(tmp_path, account=None)

    assert not connect and record["status"] == "failed"
    assert "account" in record["failure"]


def test_a_start_on_another_account_fails_the_run_and_nothing_more_runs(tmp_path):
    replay = home_replay()
    record, _ = home_run(tmp_path, replay, account="fixture_other")

    assert outcomes(record) == {"start": "failed"}
    assert replay.taps == ["You"]
    assert record["cleanup"] and record["locks_released"]


SUBREDDIT_SEARCH = [
    "keyboard",
    "start",
    "advance-1",
    "advance-2",
    "search",
    "search-advance-1",
    "search-advance-2",
    "leave",
    "recover",
    "empty-search",
    "home",
]


def subreddit_search_run(tmp_path, monkeypatch, replay=None, *, empty=EMPTY_QUERY):
    route_keyboard(monkeypatch)
    config = LocalConfig(SERIAL, (tmp_path / "account.lock",), (), ACCOUNT)
    return run(
        replay or search_replay(),
        tmp_path,
        workflow="subreddit-search",
        config=config,
        advances=2,
        targets=Targets(COMMUNITY, QUERY, empty),
    )


def test_the_subreddit_search_run_browses_a_community_then_searches(
    tmp_path, monkeypatch
):
    replay = search_replay()
    record, _ = subreddit_search_run(tmp_path, monkeypatch, replay)

    assert record["status"] == "passed", record
    assert outcomes(record) == dict.fromkeys(SUBREDDIT_SEARCH, "passed")
    assert replay.taps.count(f"r/{COMMUNITY}") == 1
    assert replay.taps.count("Send") == 3
    # The Home key of the leave step, then the one of the session's cleanup.
    assert replay.keys == ["home", "home"]


def test_the_subreddit_search_run_logs_each_post_and_the_empty_search(
    tmp_path, monkeypatch
):
    record, _ = subreddit_search_run(tmp_path, monkeypatch)
    steps = {step["step"]: step for step in record["steps"]}

    community = [steps[name]["post"] for name in ("start", "advance-1", "advance-2")]
    search = [
        steps[name]["post"]
        for name in ("search", "search-advance-1", "search-advance-2")
    ]
    assert len(set(community)) == 3 and len(set(search)) == 3
    assert steps["recover"]["post"] in search
    assert (
        steps["empty-search"]["observe"] == steps["empty-search"]["advance"] == "empty"
    )
    assert steps["leave"]["foreground"] == LAUNCHER


def test_the_subreddit_search_log_names_no_account_target_or_post_text(
    tmp_path, monkeypatch
):
    record, _ = subreddit_search_run(tmp_path, monkeypatch)
    log = json.dumps(record)

    assert "fixture_account" not in log and "fixture_sub" not in log
    assert "fixture_author" not in log
    assert QUERY not in log and "dofobegabifidu" not in log


def test_a_search_that_shows_posts_where_none_were_expected_fails_the_run(
    tmp_path, monkeypatch
):
    record, _ = subreddit_search_run(tmp_path, monkeypatch, empty=QUERY)

    assert outcomes(record)["empty-search"] == "failed"
    assert "should have found nothing" in record["failure"]
    assert "home" not in outcomes(record)


INSPECTION = [
    "keyboard",
    "start",
    "read-more",
    "thread",
    "profile",
    "copy-link",
    "search",
    "search-read-more",
    "home",
    "media",
    "video",
]


def inspection_replay():
    """The community of the inspection scenarios, the results of `TEXT_QUERY`, and Home on the
    album post, followed by the video post."""
    replay = community_replay()
    replay.transitions["search-typed", "Send"] |= {TEXT_QUERY: "search-text"}
    replay.transitions["search-text", title_label("search-text")] = "detail-from-search"
    replay.transitions["search-text", "Back"] = "feed-bars"
    chained(replay, SEARCH_DETAIL_ORDER, "search-text")
    replay.transitions["profile", "Home"] = "home-album"
    replay.transitions["home-album", "Search Reddit"] = "search-entry"
    replay.transitions["home-album", media_label("home-album")] = "viewer-album"
    replay.transitions["viewer-album", "Back"] = "home-album"
    replay.after_swipe["home-album"] = "home-video"
    replay.transitions["home-video", media_label("home-video")] = "viewer-video"
    replay.transitions["viewer-video", "Back"] = "home-video-back"
    return replay


def inspection_run(tmp_path, monkeypatch, replay=None, *, advances=2):
    route_keyboard(monkeypatch)
    config = LocalConfig(SERIAL, (tmp_path / "account.lock",), (), ACCOUNT)
    return run(
        replay or inspection_replay(),
        tmp_path,
        workflow="inspection",
        config=config,
        advances=advances,
        targets=Targets(INSPECTED_COMMUNITY, TEXT_QUERY, EMPTY_QUERY),
    )


def test_the_inspection_run_visits_and_comes_back_from_every_inspection(
    tmp_path, monkeypatch
):
    record, _ = inspection_run(tmp_path, monkeypatch)
    steps = {step["step"]: step for step in record["steps"]}

    assert record["status"] == "passed", record
    assert outcomes(record) == dict.fromkeys(INSPECTION, "passed")
    assert steps["read-more"]["complete"] and steps["read-more"]["retained"]
    # The run's thread budgets reach the collapsed comments further down the captured thread.
    assert steps["thread"]["entries"] == {"collapsed": 2, "comment": 17}
    assert steps["profile"]["author_matched"]
    assert steps["copy-link"] == {
        **steps["copy-link"],
        "link": "share",
        "retained": True,
    }
    result = steps["search-read-more"]
    assert (result["complete"], result["retained"], result["refused"]) == (
        True,
        True,
        None,
    )
    media = steps["media"]
    assert (media["viewer_media"], media["frames"], media["partial"]) == (
        "image",
        1,
        True,
    )
    video = steps["video"]
    assert (
        video["encountered"],
        video["advances"],
        video["viewer_media"],
        video["frames"],
    ) == (True, 1, "video", 3)
    assert video["post"] != media["post"]
    assert (tmp_path / "run" / "media-frame-1.jpg").is_file()
    assert (tmp_path / "run" / "video-frame-3.jpg").is_file()


def test_a_video_not_found_within_the_advances_is_not_encountered(
    tmp_path, monkeypatch
):
    record, _ = inspection_run(tmp_path, monkeypatch, advances=0)

    assert record["status"] == "passed", record
    assert record["steps"][-1] == {
        **record["steps"][-1],
        "step": "video",
        "encountered": False,
        "advances": 0,
    }


def test_each_visited_screen_is_snapshotted_before_the_visit_leaves(
    tmp_path, monkeypatch
):
    inspection_run(tmp_path, monkeypatch)

    names = {path.stem for path in (tmp_path / "run").glob("*.xml")}
    for step in (
        "read-more",
        "thread",
        "profile",
        "copy-link",
        "search-read-more",
        "media",
        "video",
    ):
        assert any(f"{step}-visit" in name for name in names), step


def test_a_visit_that_comes_back_to_another_post_fails_the_run(tmp_path, monkeypatch):
    replay = inspection_replay()
    replay.transitions["viewer-album", "Back"] = "home-video"

    record, _ = inspection_run(tmp_path, monkeypatch, replay)

    assert outcomes(record)["media"] == "failed"
    assert "came back to other_post" in record["failure"]


def test_the_inspection_log_names_no_account_author_or_post_text(tmp_path, monkeypatch):
    record, _ = inspection_run(tmp_path, monkeypatch)
    log = json.dumps(record)

    assert "fixture_account" not in log and "fixture_sub" not in log
    assert "fixture_author" not in log
    assert "Gadodag" not in log and "Bobid" not in log
    assert TEXT_QUERY not in log


ENGAGEMENT = [
    "keyboard",
    "start",
    "vote",
    "save",
    "join",
    "search",
    "search-save",
    "home",
    "not-interested",
]
# The menus each long press or Post menu shows over a save round trip, which reads the state,
# saves, reads it, saves again, unsaves and reads it again: Save, Save then Unsave, Unsave,
# Unsave, Unsave then Save, Save.
SAVE_MENUS = ["menu", "menu", "saved", "saved", "saved", "saved", "menu", "menu"]
# The same round trip from a saved post.
SAVED_FIRST_MENUS = ["saved", "saved", "menu", "menu", "menu", "menu", "saved", "saved"]
COMMUNITY_MENUS = {
    "menu": "engage-community-menu",
    "saved": "engage-community-saved-menu",
}


def engagement_replay(save_menus=SAVE_MENUS, *, joined=False):
    """The community of the engagement scenarios, the results of `TEXT_QUERY` with the menus of
    its first result's detail, and Home on the post that Show fewer hides. The menus of both saves
    follow `save_menus`, and with `joined` the account starts as a member of the community."""
    community_menus = [COMMUNITY_MENUS[name] for name in save_menus]
    replay = engaged.community_replay(menus=community_menus)
    if joined:
        member = "engage-community-joined"
        replay.transitions["search-typed", f"r/{engaged.COMMUNITY}"] = member
        engaged.with_menus(replay, member, community_menus)
    replay.variants["search-typed"] = xml("search-typed").replace(
        f"r/{COMMUNITY}", f"r/{engaged.COMMUNITY}"
    )
    search = engaged.search_save_replay()
    replay.transitions["search-typed", "Send"] = {TEXT_QUERY: "search-text"}
    replay.transitions |= {
        key: value
        for key, value in search.transitions.items()
        if key[0].startswith(("search-text", "detail-from-search", "post-menu"))
        or key[0] == "engage-detail-saved-menu"
    }
    replay.transitions["detail-from-search", "Post menu"] = [
        "post-menu" if name == "menu" else "engage-detail-saved-menu"
        for name in save_menus
    ]
    replay.returns |= search.returns
    replay.transitions["search-text", "Back"] = "feed-bars"
    home = engaged.home_replay()
    replay.transitions |= {
        key: value for key, value in home.transitions.items() if "engage-home" in key[0]
    }
    replay.long_presses |= home.long_presses
    # The community's sheet and dialog return to the community the run joins in.
    replay.returns |= {
        key: value for key, value in home.returns.items() if "engage-home" in key
    }
    replay.variants |= home.variants
    replay.transitions["profile", "Home"] = "engage-home"
    replay.transitions["engage-home", "Search Reddit"] = "search-entry"
    return replay


def engagement_run(tmp_path, monkeypatch, replay=None):
    route_keyboard(monkeypatch)
    config = LocalConfig(SERIAL, (tmp_path / "account.lock",), (), ACCOUNT)
    return run(
        replay or engagement_replay(),
        tmp_path,
        workflow="engagement",
        config=config,
        targets=Targets(engaged.COMMUNITY, TEXT_QUERY, EMPTY_QUERY),
    )


def test_the_engagement_run_restores_every_round_trip(tmp_path, monkeypatch):
    replay = engagement_replay()

    record, _ = engagement_run(tmp_path, monkeypatch, replay)
    steps = {step["step"]: step for step in record["steps"]}

    assert record["status"] == "passed", record
    assert outcomes(record) == dict.fromkeys(ENGAGEMENT, "passed")
    assert steps["vote"]["states"] == [
        "none",
        "up",
        "down",
        "none",
        "down",
        "up",
        "none",
    ]
    assert steps["vote"]["no_op"] == "none"
    assert steps["save"]["states"] == [False, True, False]
    assert steps["join"]["states"] == [False, True, False]
    assert steps["search-save"]["states"] == [False, True, False]
    hidden = steps["not-interested"]
    assert hidden["hidden"] == hidden["restored"] != hidden["successor"]
    assert set(replay.votes.values()) == {"none"}


def test_round_trips_that_start_from_what_the_account_had_end_on_it(
    tmp_path, monkeypatch
):
    replay = engagement_replay(SAVED_FIRST_MENUS, joined=True)
    replay.votes[engaged.description("engage-community")] = "down"

    record, _ = engagement_run(tmp_path, monkeypatch, replay)
    steps = {step["step"]: step for step in record["steps"]}

    assert record["status"] == "passed", record
    votes = steps["vote"]["states"]
    assert votes[0] == votes[-1] == "down"
    assert len(set(pairwise(votes))) == 6
    assert steps["save"]["states"] == [True, False, True]
    assert steps["join"]["states"] == [True, False, True]
    assert steps["search-save"]["states"] == [True, False, True]


def test_a_round_trip_that_does_not_restore_its_state_fails_the_run(
    tmp_path, monkeypatch
):
    replay = engagement_replay([*SAVE_MENUS[:-1], "saved"])

    record, _ = engagement_run(tmp_path, monkeypatch, replay)

    assert outcomes(record)["save"] == "failed"
    assert "The save state was not restored." in record["failure"]


def test_a_refusal_after_a_change_fails_the_run_instead_of_passing_the_post(
    tmp_path, monkeypatch
):
    replay = engagement_replay()
    replay.variants["engage-home-hidden"] = xml("engage-home-hidden").replace(
        'resource-id="hidden_post_undo_button"', 'resource-id=""'
    )

    record, _ = engagement_run(tmp_path, monkeypatch, replay)
    hidden = {step["step"]: step for step in record["steps"]}["not-interested"]

    assert hidden["status"] == "failed"
    assert "refused after it may have changed the account" in record["failure"]
    assert replay.taps.count(engaged.SHOW_FEWER) == 1


def test_an_uncertain_engagement_fails_the_run_and_nothing_more_runs(
    tmp_path, monkeypatch
):
    replay = engagement_replay()
    replay.votes_ignored = True

    record, _ = engagement_run(tmp_path, monkeypatch, replay)

    assert outcomes(record) == {
        "keyboard": "passed",
        "start": "passed",
        "vote": "failed",
    }
    assert "do not repeat" in record["failure"]


def test_the_engagement_log_names_no_account_community_author_or_post_text(
    tmp_path, monkeypatch
):
    record, _ = engagement_run(tmp_path, monkeypatch)
    log = json.dumps(record)

    assert "fixture_account" not in log and "fixture_sub" not in log
    assert "fixture_author" not in log
    assert TEXT_QUERY not in log


def soak_replay():
    """The engagement replay, where the recovery that ends a rotation finds Home as the hidden
    post's undo left it."""
    replay = engagement_replay()
    replay.transitions["engage-home-undone", "You"] = "profile"
    return replay


def soak_run(tmp_path, monkeypatch, replay=None, *, soak=None):
    route_keyboard(monkeypatch)
    config = LocalConfig(SERIAL, (tmp_path / "account.lock",), (), ACCOUNT)
    return run(
        replay or soak_replay(),
        tmp_path,
        workflow="soak",
        config=config,
        targets=Targets(engaged.COMMUNITY, TEXT_QUERY, EMPTY_QUERY),
        soak=soak or Soak(seconds=0, posts=1),
    )


ROTATION = [
    "r01-subreddit",
    "r01-subreddit-1",
    "r01-search",
    "r01-search-1",
    "r01-home",
    "r01-home-1",
    "r01-leave",
    "r01-recover",
]


def test_one_rotation_of_the_soak_browses_each_feed_and_restores_its_round_trips(
    tmp_path, monkeypatch
):
    replay = soak_replay()

    record, _ = soak_run(tmp_path, monkeypatch, replay)
    steps = {step["step"]: step for step in record["steps"]}

    assert record["status"] == "passed", record
    assert outcomes(record) == dict.fromkeys(["keyboard", *ROTATION, "soak"], "passed")
    posts = [steps[f"r01-{feed}-1"] for feed in ("subreddit", "search", "home")]
    assert [(p["feed"], p["operation"], p["outcome"]) for p in posts] == [
        ("subreddit", "vote", "verified"),
        ("search", "save", "verified"),
        ("home", "not_interested", "verified"),
    ]
    assert set(replay.votes.values()) == {"none"}
    assert steps["soak"]["rotations"] == 1
    assert record["soak"]["passed"] and record["soak"]["coverage"]["posts"] == {
        "subreddit": 1,
        "search": 1,
        "home": 1,
    }


def test_the_soak_log_names_no_account_community_author_or_post_text(
    tmp_path, monkeypatch
):
    record, _ = soak_run(tmp_path, monkeypatch)
    log = json.dumps(record)

    assert "fixture_account" not in log and "fixture_sub" not in log
    assert "fixture_author" not in log
    assert TEXT_QUERY not in log


class Scripted:
    """A Reddit browser whose calls answer from a script: each call of a method takes the next
    answer of its list, an exception to raise, a callable to call or a value to return, and the
    default otherwise."""

    def __init__(self, script, observations):
        self.script = {name: list(answers) for name, answers in script.items()}
        self.observations = observations
        self.calls = []
        self.browsing_valid = True

    def answer(self, name, default=None):
        self.calls.append(name)
        answers = self.script.get(name)
        answer = answers.pop(0) if answers else default
        if isinstance(answer, BaseException):
            raise answer
        return answer() if callable(answer) else answer

    def observe(self):
        """The next observation of the list, then its last one again."""
        self.answer("observe")
        number = self.calls.count("observe") - 1
        return self.observations[min(number, len(self.observations) - 1)]

    def __getattr__(self, name):
        return lambda *args, **kwargs: self.answer(name, VISITED.get(name))


VISITED = {
    "read_more": {"returned": "same_post"},
    "inspect_thread": {"returned": "same_post"},
    "visit_profile": {"returned": "same_post"},
    "inspect": {"returned": "same_post"},
    "copy_link": SimpleNamespace(returned="same_post"),
    "follow": ActionResult(),
    "unfollow": ActionResult(),
}


def observed(*actions, vote=None, joined=None, number=0):
    context = {"available_actions": list(actions)}
    if vote:
        context["vote"] = vote
    if joined is not None:
        context["joined"] = joined
    return SimpleNamespace(
        source_key=f"post {number}",
        media_type="text",
        caption_type="full",
        workflow="home",
        post_context=context,
    )


def scripted_soak(tmp_path, monkeypatch, script, observations, *, posts=2):
    browser = Scripted(script, observations)
    monkeypatch.setattr(
        reddit_validation, "RedditBrowser", lambda phone, workflows: browser
    )
    replay = Replay()
    replay.phone.select_keyboard = lambda: Result(Status.SUCCESS)
    config = LocalConfig(SERIAL, (tmp_path / "account.lock",), (), ACCOUNT)
    record, _ = run(
        replay,
        tmp_path,
        workflow="soak",
        config=config,
        soak=Soak(seconds=0, posts=posts, feeds=("home",)),
    )
    return record, browser


def soak_posts(record):
    return [step for step in record["steps"] if "operation" in step]


def test_a_refused_visit_is_logged_and_the_soak_goes_on(tmp_path, monkeypatch):
    record, browser = scripted_soak(
        tmp_path,
        monkeypatch,
        {"read_more": [Refusal("Reddit shows no title for this post.")]},
        [observed("read_more", number=n) for n in range(2)],
    )
    first, second = soak_posts(record)

    assert (first["operation"], first["outcome"]) == ("read_more", "refused")
    assert second["status"] == "passed" and browser.calls.count("advance") == 1
    assert record["soak"]["passed"]


def test_a_failure_that_ends_browsing_is_recovered_and_the_soak_goes_on(
    tmp_path, monkeypatch
):
    record, browser = scripted_soak(
        tmp_path,
        monkeypatch,
        {"read_more": [RedditError("Reddit left the post detail.")]},
        [observed("read_more", number=n) for n in range(2)],
    )
    first, second = soak_posts(record)

    assert first["outcome"] == "recovered"
    assert first["recovered_from"] == "RedditError: failed"
    assert browser.calls.count("recover") == 2  # the failure's and the rotation's
    assert second["status"] == "passed" and record["soak"]["passed"]
    assert record["soak"]["coverage"]["recoveries"] == {
        "after_failure": 1,
        "planned": 1,
    }


@pytest.mark.parametrize(
    "answer",
    [RedditError("Reddit left the post detail."), {"returned": "off_feed"}],
    ids=["failure", "off_feed"],
)
def test_the_screen_a_post_left_is_kept_before_its_recovery(
    tmp_path, monkeypatch, answer
):
    kept = tmp_path / "run" / "failure-03-r01-home-1"
    kept_at_recovery = []
    record, _ = scripted_soak(
        tmp_path,
        monkeypatch,
        {
            "read_more": [answer],
            "recover": [
                lambda: kept_at_recovery.append(kept.with_suffix(".png").is_file())
            ],
        },
        [observed("read_more", number=n) for n in range(2)],
    )
    first, _ = soak_posts(record)

    assert first["failure_evidence"] == [kept.with_suffix(".png").name]
    assert kept_at_recovery == [True]
    assert "<hierarchy" in kept.with_suffix(".xml").read_text(encoding="utf-8")


def test_a_recovery_that_fails_stops_the_soak(tmp_path, monkeypatch):
    record, _ = scripted_soak(
        tmp_path,
        monkeypatch,
        {
            "read_more": [RedditError("Reddit left the post detail.")],
            "recover": [RedditError("Reddit shows another account.")],
        },
        [observed("read_more")],
    )

    assert outcomes(record)["r01-home-1"] == "failed"
    assert not record["soak"]["gates"]["no_unhandled_stop"]
    assert record["status"] == "failed"


def test_an_uncertain_change_stops_the_soak_with_a_pending_mutation(
    tmp_path, monkeypatch
):
    uncertain = RedditError(
        "Reddit outcome is unverified; do not repeat it.",
        result=Result(Status.UNCERTAIN),
    )
    record, browser = scripted_soak(
        tmp_path,
        monkeypatch,
        {"set_vote": [None, uncertain]},
        [observed("like", vote="none")] * 2,
    )

    assert outcomes(record)["r01-home-1"] == "failed"
    assert soak_posts(record)[0]["operation"] == "vote"
    assert not record["soak"]["gates"]["no_pending_mutation"]
    assert browser.calls.count("set_vote") == 2


def test_a_round_trip_refused_before_its_change_changed_nothing(tmp_path, monkeypatch):
    record, browser = scripted_soak(
        tmp_path,
        monkeypatch,
        {"set_vote": [None, Refusal("Reddit shows no vote control here.")]},
        [observed("like", vote="none", number=n) for n in range(3)],
    )
    first, second = soak_posts(record)

    assert (first["operation"], first["outcome"]) == ("vote", "refused")
    assert second["status"] == "passed" and record["soak"]["passed"]
    assert browser.calls.count("set_vote") == 2


def test_a_round_trip_refused_after_its_change_stops_with_a_pending_mutation(
    tmp_path, monkeypatch
):
    record, _ = scripted_soak(
        tmp_path,
        monkeypatch,
        {"set_vote": [None, None, Refusal("Reddit shows no vote control here.")]},
        # Read for the no-op, after it, for the first change, then the vote it shows.
        [*[observed("like", vote="none")] * 3, observed("like", vote="up")],
    )

    assert "refused after it may have changed the account" in record["failure"]
    assert not record["soak"]["gates"]["no_pending_mutation"]


def test_a_membership_refused_on_its_restoration_stops_with_a_pending_mutation(
    tmp_path, monkeypatch
):
    record, browser = scripted_soak(
        tmp_path,
        monkeypatch,
        {"unfollow": [Refusal("Reddit shows no Leave control here.")]},
        # Read for the post, for the round trip, then after the change.
        [*[observed("follow", joined=False)] * 2, observed("follow", joined=True)],
    )

    assert soak_posts(record)[0]["operation"] == "join"
    assert "refused after it may have changed the account" in record["failure"]
    assert browser.calls.count("follow") == 2
    assert not record["soak"]["gates"]["no_pending_mutation"]


def test_a_visit_that_lands_on_another_post_is_not_advanced_past(tmp_path, monkeypatch):
    record, browser = scripted_soak(
        tmp_path,
        monkeypatch,
        {"read_more": [{"returned": "other_post"}]},
        [observed("read_more", number=n) for n in range(2)],
    )
    first, _ = soak_posts(record)

    assert first["returned"] == "other_post"
    assert "advance" not in browser.calls


def test_a_visit_that_lands_off_the_feed_is_recovered(tmp_path, monkeypatch):
    record, browser = scripted_soak(
        tmp_path,
        monkeypatch,
        {"read_more": [{"returned": "off_feed"}]},
        [observed("read_more", number=n) for n in range(2)],
    )
    first, _ = soak_posts(record)

    assert (first["outcome"], first["recovered"]) == ("verified", True)
    assert browser.calls.count("recover") == 2


def test_an_empty_feed_ends_the_visit(tmp_path, monkeypatch):
    record, browser = scripted_soak(
        tmp_path,
        monkeypatch,
        {"observe": [FeedEmpty("The Reddit search found no posts.")]},
        [observed()],
    )

    assert soak_posts(record) == []
    assert outcomes(record)["r01-home-1"] == "passed"
    assert "r01-home-2" not in outcomes(record)
    assert "advance" not in browser.calls


def test_each_post_takes_the_operation_it_offers_that_ran_least(tmp_path, monkeypatch):
    record, _ = scripted_soak(
        tmp_path,
        monkeypatch,
        {},
        [observed("read_more", "inspect_thread", number=n) for n in range(5)],
        posts=5,
    )

    assert [post["operation"] for post in soak_posts(record)] == [
        "read_more",
        "inspect_thread",
        "copy_link",
        "watch",
        "read_more",
    ]


def test_round_trips_stop_at_their_limit():
    voted = observed("like", vote="none")
    below = Counter(dict.fromkeys(SOAK_OPERATIONS, ROUND_TRIP_LIMIT - 1))
    reached = Counter(dict.fromkeys(SOAK_OPERATIONS, ROUND_TRIP_LIMIT))

    assert soak_operation(voted, below) == "vote"
    assert soak_operation(voted, reached) == "copy_link"


def test_rotations_repeat_until_the_soak_lasted_its_duration(tmp_path, monkeypatch):
    ticks = iter(range(0, 10_000, 100))
    browser = Scripted({}, [observed(number=n) for n in range(20)])
    monkeypatch.setattr(
        reddit_validation, "RedditBrowser", lambda phone, workflows: browser
    )
    replay = Replay()
    replay.phone.select_keyboard = lambda: Result(Status.SUCCESS)
    config = LocalConfig(SERIAL, (tmp_path / "account.lock",), (), ACCOUNT)
    record, _ = run(
        replay,
        tmp_path,
        workflow="soak",
        config=config,
        soak=Soak(seconds=250, posts=1, feeds=("home",), clock=lambda: next(ticks)),
    )
    soak = record["steps"][-1]

    assert soak["step"] == "soak" and soak["rotations"] == 3
    assert soak["seconds"] >= 250
    assert record["soak"]["minimum_seconds"] == 250 and record["soak"]["passed"]
