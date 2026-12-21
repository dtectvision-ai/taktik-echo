import re

from taktik.core.compat.selectors.platforms import register_platform
from taktik.core.shared.browsing import (
    PLATFORM_WORKFLOWS,
    ActionResult,
    FeedEmpty,
    PlatformError,
    PostObservation,
)
from taktik.core.shared.native_app_browser import NativeAppBrowser
from taktik.core.shared.phone_interaction import Result, Status
from taktik.core.shared.ui.geometry import bounds, nodes, required_bounds, text_of
from taktik.core.social_media.tiktok.services.browsing import short_links
from taktik.core.social_media.tiktok.ui.posts import (
    FOLLOW_LABELS,
    FOLLOWING_LABELS,
    PACKAGE,
    SURVEY_APPROVAL,
    SURVEY_HEADINGS,
    SURVEY_OTHER_ANSWERS,
    SURVEY_REASONS,
    SURVEY_SUBMIT,
    caption_prefix,
    catalogs,
    engaged,
    excluded_content,
    photo_layout,
    read_photo_caption,
    read_post,
    same_post,
    unlabeled_for_you_card_bounds,
)
from taktik.core.social_media.tiktok.ui.selectors.domains import CATALOGUES
from taktik.core.social_media.tiktok.ui.selectors.shell.popups import POPUP_SELECTORS


class TikTok(NativeAppBrowser):
    name = "tiktok"
    display_name = "TikTok"
    error_type = PlatformError
    package = PACKAGE
    unavailable_workflows = "Unavailable TikTok workflow."
    share_sheet_resource_ids = (":id/fxs",)
    selector_platforms = ("tiktok",)

    @classmethod
    def register_selector_catalogues(cls):
        register_platform(cls.name, lambda: CATALOGUES)

    def __init__(self, phone, enabled_workflows):
        super().__init__(phone, enabled_workflows)
        self.workflow = "for_you"

    @classmethod
    def _workflows_available(cls, enabled):
        # Consumers build the browser with no workflow to read the logged-in account.
        return enabled <= set(PLATFORM_WORKFLOWS[cls.name])

    def go_tab(self, name):
        from taktik.core.social_media.tiktok.ui.selectors.shell.navigation import (
            NAVIGATION_SELECTORS,
        )

        selectors = getattr(NAVIGATION_SELECTORS, name)
        for presses_left in range(5, -1, -1):
            choices = nodes(self.snapshot(), selectors, (0, 0, self.width, self.height))
            if len(choices) == 1:
                if choices[0].get("selected") != "true":
                    self.tap(choices[0])
                    self.sleep(0.5)
                return
            if presses_left:
                self.phone.command("back").require()
                self.sleep(0.4)
        raise PlatformError("Cannot reach the TikTok navigation tab.")

    def _one(self, root, selectors):
        choices = nodes(root, selectors, (0, 0, self.width, self.height))
        if len(choices) != 1:
            raise PlatformError("The TikTok control is missing or ambiguous.")
        return choices[0]

    def _await_one(self, selectors):
        """Find one control on the screen a navigation tap is still opening."""
        for _ in range(6):
            choices = nodes(self.snapshot(), selectors, (0, 0, self.width, self.height))
            if len(choices) == 1:
                return choices[0]
            self.sleep(0.4)
        raise PlatformError("The TikTok control is missing or ambiguous.")

    def _position(self, view):
        previous = getattr(self, "photo_position", None)
        if view.media_type == "photo":
            if (
                view.slide_index is None
                and previous
                and previous.identity == view.identity
            ):
                view.slide_index, view.slide_count = (
                    previous.slide_index,
                    previous.slide_count,
                )
            if view.slide_index is not None:
                self.photo_position = view
        else:
            self.photo_position = None
        return view

    def _read(self, root):
        reference = getattr(self, "caption_reference", None)
        _, _, media, *_ = catalogs()
        if (
            reference
            and reference.media_type == "photo"
            and nodes(root, media.photo_caption_sheet)
        ):
            return read_photo_caption(root, reference, self.width, self.height)
        return self._position(read_post(root, self.width, self.height))

    def _view(self):
        return self._read(self.snapshot())

    def viewing_screen(self):
        root = self.snapshot()
        if nodes(root, POPUP_SELECTORS.suggestion_page_indicator):
            return "suggestion", {}
        creator, engagement, media, _, state = catalogs()
        if nodes(root, state.live_preview):
            return "live", {}
        if nodes(root, state.ad_label):
            description = " ".join(
                text_of(n) for n in nodes(root, media.video_description)
            )
            author = " ".join(text_of(n) for n in nodes(root, creator.author_username))
            return "ad", {
                "identity": "ad:" + author + description,
                "description": description,
            }
        if excluded_content(root, self.width, self.height) or self._survey(root)[0]:
            return "manual", {}
        view = self._read(root)
        hearts = nodes(root, engagement.like_button + state.unlike_indicator)
        return "post", {
            "identity": view.identity,
            "description": view.caption,
            "is_liked": len(hearts) == 1 and engaged(hearts[0], "like"),
            "like_count": view.like_count,
        }

    def _prime_photo(self):
        # The numeric photo badge fades; read it immediately after navigation.
        try:
            self._view()
        except PlatformError:
            pass

    def _same_post(self, view, observation, *, expanded):
        return not observation.excluded and same_post(
            view, observation, expanded=expanded or observation.caption_expanded
        )

    def _post_changed_error(self):
        return PlatformError("The TikTok post changed before the action.")

    def _current(self, observation, *, expanded=False):
        view = super()._current(observation, expanded=expanded)
        if view.media_type == "photo" and view.slide_index is None:
            view.slide_index, view.slide_count = (
                observation.slide_index,
                observation.slide_count,
            )
        return view

    def _profile_handle(self):
        from taktik.core.social_media.tiktok.ui.selectors.surfaces.profile import (
            PROFILE_SELECTORS,
        )

        root = self.snapshot()
        for _ in range(2):
            if nodes(root, PROFILE_SELECTORS.username):
                break
            if not nodes(root, PROFILE_SELECTORS.videos_tab):
                raise PlatformError("The expected TikTok profile is not visible.")
            self.phone.gesture(
                "scroll",
                "down",
                (0, self.height * 0.15, self.width * 0.8, self.height * 0.85),
                distance=self.height * 0.4,
            ).require()
            self.sleep(0.5)
            root = self.snapshot()
        node = self._one(root, PROFILE_SELECTORS.username)
        handle = text_of(node).strip().removeprefix("@")
        if not re.fullmatch(r"[A-Za-z0-9_.]{1,30}", handle):
            raise PlatformError("Cannot verify the TikTok profile handle.")
        return handle

    def start(self, account, workflow, target=""):
        try:
            self.launch()
            self.go_tab("profile_tab")
            if self._profile_handle().casefold() != account.casefold():
                raise PlatformError(
                    "The active TikTok handle does not match the configured account mapping."
                )
            self.transition(workflow, target)
        except PlatformError:
            raise
        except Exception as error:
            raise PlatformError(
                f"TikTok startup failed ({type(error).__name__})."
            ) from error

    def transition(self, workflow, target=""):
        from taktik.core.social_media.tiktok.ui.selectors.shell.navigation import (
            NAVIGATION_SELECTORS,
        )

        if workflow not in self.enabled:
            raise PlatformError("The requested workflow is disabled.")
        self.close_caption()
        try:
            if workflow == "for_you":
                self.go_tab("home_tab")
                tab = self._one(self.snapshot(), NAVIGATION_SELECTORS.for_you_tab)
                if tab.get("selected") != "true":
                    self.tap(tab)
            elif workflow == "search":
                self._search_results(target)
                from taktik.core.social_media.tiktok.ui.selectors.surfaces.search import (
                    SEARCH_SELECTORS,
                )

                self.tap(self._await_one(SEARCH_SELECTORS.top_tab))
                selectors = (
                    SEARCH_SELECTORS.video_result_cell
                    + SEARCH_SELECTORS.video_result_container
                )
                if not self._open_result(selectors, empty=SEARCH_SELECTORS.no_results):
                    self.workflow = workflow
                    return
                # A video still loading shows its cover, as a result cell does, so only
                # the results page leaving tells that a post opened. It can stay under an
                # open ad, and a tap on its cells would then land on the ad's buttons.
                post_in_front = []
                for attempt in range(12):
                    root = self.snapshot()
                    post_in_front = nodes(root, catalogs()[0].described_creator_avatar)
                    if not nodes(root, SEARCH_SELECTORS.results_page):
                        break
                    if attempt == 5 and not post_in_front:
                        for result in self._results(root, selectors)[:1]:
                            self.tap(result)
                    self.sleep(0.4)
                else:
                    if not post_in_front:
                        raise PlatformError(
                            "TikTok did not open a post from search results."
                        )
                root = self.snapshot()
                if not excluded_content(root, self.width, self.height):
                    self._read(root)
            elif workflow == "profile":
                # Only startup can supply a handle. Model author visits use visit_author.
                if not re.fullmatch(r"[A-Za-z0-9_.]{1,30}", target):
                    raise PlatformError(
                        "Starting profile browsing requires an exact handle."
                    )
                from taktik.core.social_media.tiktok.ui.selectors.surfaces.search import (
                    SEARCH_SELECTORS,
                )

                self._search_results(target)
                self.tap(self._await_one(SEARCH_SELECTORS.users_tab))
                self._open_result(
                    SEARCH_SELECTORS.user_result_selectors_for_username(target)
                )
                if self._profile_handle().casefold() != target.casefold():
                    raise PlatformError("Cannot verify the requested TikTok profile.")
                self._open_profile_post()
            else:
                raise PlatformError("Unavailable TikTok workflow.")
            self.workflow = workflow
            self._prime_photo()
        except PlatformError:
            raise
        except Exception as error:
            raise PlatformError(
                f"TikTok navigation failed ({type(error).__name__})."
            ) from error

    def _search_results(self, query):
        from taktik.core.social_media.tiktok.ui.selectors.shell.navigation import (
            NAVIGATION_SELECTORS,
        )
        from taktik.core.social_media.tiktok.ui.selectors.surfaces.search import (
            SEARCH_SELECTORS,
        )

        if not query.strip():
            raise PlatformError("Search needs a nonempty query.")
        self.go_tab("home_tab")
        search = NAVIGATION_SELECTORS.search_button
        self.tap(self._one(self.snapshot(), search))
        field = self._await_one(SEARCH_SELECTORS.search_input)
        resource_id = field.get("resource-id")
        if not resource_id:
            raise PlatformError(
                "The TikTok search field has no stable control identifier."
            )
        self.phone.enter_text(
            resource_id,
            query,
            submit=lambda: self.tap(
                self._one(self.snapshot(), SEARCH_SELECTORS.search_submit_button)
            ),
        ).require()

    def _results(self, root, selectors):
        """The results on screen, ads last."""
        area = (0, 0, self.width, self.height)
        labels = [
            required_bounds(label)
            for label in nodes(root, catalogs()[4].ad_label, area)
        ]

        def is_ad(result):
            left, top, right, bottom = required_bounds(result)
            return any(
                left <= label[0] and top <= label[1] and label[2] <= right and label[3] <= bottom
                for label in labels
            )

        return sorted(nodes(root, selectors, area), key=is_ad)

    def _open_result(self, selectors, empty=()):
        """Open the first result, or answer False when the empty selectors match."""
        for _ in range(8):
            root = self.snapshot()
            results = self._results(root, selectors)
            if results:
                self.tap(results[0])
                self._prime_photo()
                return True
            if empty and nodes(root, empty):
                return False
            self.sleep(0.5)
        raise PlatformError("No TikTok search result could be opened.")

    def _open_profile_post(self):
        from taktik.core.social_media.tiktok.ui.selectors.surfaces.profile import (
            PROFILE_SELECTORS,
        )

        tiles = nodes(
            self.snapshot(),
            PROFILE_SELECTORS.video_item,
            (0, 0, self.width, self.height),
        )
        if not tiles:
            raise PlatformError("No TikTok profile posts could be opened.")
        self.tap(tiles[0])
        self._view()

    def _open_author(self, observation):
        self.close_caption()
        view = self.observed_view(observation)
        # Tap the name text, never the avatar with its overlapping Follow button.
        creator, *_ = catalogs()
        excluded = [
            bounds(button) for button in nodes(view.root, creator.follow_button)
        ]
        self.phone.tap(bounds(view.author), exclude=excluded).require()
        return self._profile_handle()

    def visit_author(self, observation):
        if "profile" not in self.enabled:
            raise PlatformError("The profile workflow is disabled.")
        try:
            self._open_author(observation)
            self._open_profile_post()
            self.workflow = "profile"
        except PlatformError:
            raise
        except Exception as error:
            raise PlatformError(
                f"Cannot visit the observed author ({type(error).__name__})."
            ) from error

    def _survey(self, root):
        panels = []
        area = (0, 0, self.width, self.height)
        for panel in nodes(root, POPUP_SELECTORS.survey_panels, area):
            for child in panel:
                if text_of(child) in SURVEY_HEADINGS:
                    panels.append((SURVEY_HEADINGS[text_of(child)], panel))
        if len(panels) > 1:
            raise PlatformError("The TikTok appropriateness survey is ambiguous.")
        return panels[0] if panels else (None, None)

    def _survey_buttons(self, panel, label):
        if panel is None:
            return []
        return nodes(panel, [POPUP_SELECTORS.survey_answer(label)], bounds(panel))

    def _survey_click(self, panel, label, ready):
        buttons = self._survey_buttons(panel, label)
        if len(buttons) != 1:
            raise PlatformError(f"TikTok survey requires one enabled {label} button.")
        self.tap(buttons[0])
        for _ in range(6):
            root = self.snapshot()
            stage, panel = self._survey(root)
            if ready(stage, panel):
                return root
            self.sleep(0.3)
        raise PlatformError(f"TikTok survey did not respond to {label}.")

    def _answer_survey(self, root):
        if self.workflow != "for_you":
            return root
        stage, panel = self._survey(root)
        if stage == "question":
            for label in SURVEY_OTHER_ANSWERS:
                if len(self._survey_buttons(panel, label)) != 1:
                    raise PlatformError("Unrecognized TikTok appropriateness survey.")
            root = self._survey_click(
                panel, SURVEY_APPROVAL, lambda stage, _: stage != "question"
            )
            stage, panel = self._survey(root)
        if stage == "reason":
            reasons = []
            for label in SURVEY_REASONS:
                buttons = self._survey_buttons(panel, label)
                if len(buttons) != 1:
                    raise PlatformError("Unrecognized TikTok survey reasons.")
                left, top, *_ = required_bounds(buttons[0])
                reasons.append((top, left, label))
            if not self._survey_buttons(panel, SURVEY_SUBMIT):
                root = self._survey_click(
                    panel,
                    min(reasons)[2],
                    lambda stage, panel: (
                        stage == "reason"
                        and len(self._survey_buttons(panel, SURVEY_SUBMIT)) == 1
                    ),
                )
                _, panel = self._survey(root)
            root = self._survey_click(
                panel, SURVEY_SUBMIT, lambda stage, _: stage is None
            )
        return root

    def observe(self, frame_count=1, interval=1.0, previous=None):
        try:
            root = self._answer_survey(self.snapshot())
            if self.workflow == "search" and self._search_is_empty(root):
                raise FeedEmpty("TikTok found no results for this search.")
            if excluded_content(root, self.width, self.height):
                if previous:
                    raise PlatformError("The TikTok post changed during inspection.")
                return PostObservation(
                    "", "", "excluded", self.workflow, platform=self.name, excluded=True
                )
            view = self._read(root)
            if previous and not same_post(
                view, previous, expanded=self.expanded or previous.caption_expanded
            ):
                raise PlatformError("The TikTok post changed during inspection.")
            caption = view.caption
            if (
                previous
                and previous.caption_expanded
                and len(previous.caption) > len(caption)
            ):
                caption = previous.caption
            if previous and view.media_type == "photo" and view.slide_index is None:
                view.slide_index, view.slide_count = (
                    previous.slide_index,
                    previous.slide_count,
                )
                self.photo_position = view
            frames = list(previous.frames) if previous else []
            count = 1 if view.media_type == "photo" else min(frame_count, 6)
            frames += self.capture_frames(view.crop, count, interval)
            after = self._view()
            if after.identity != view.identity or after.slide_index != view.slide_index:
                raise PlatformError("The TikTok post changed during frame capture.")
            self.expanded = False
            return PostObservation(
                view.username,
                caption,
                previous.identity if previous else view.identity,
                self.workflow,
                frames[-6:],
                view.visible_text,
                caption_expanded=bool(previous and previous.caption_expanded),
                like_count=previous.like_count if previous else view.like_count,
                post_time=(previous.post_time or view.post_time)
                if previous
                else view.post_time,
                platform=self.name,
                media_type=view.media_type,
                slide_index=view.slide_index,
                slide_count=view.slide_count,
                source_key=view.source_key,
                date_label=view.date_label,
                caption_type=previous.caption_type
                if previous and caption == previous.caption and caption != view.caption
                else view.caption_type,
            )
        except (PlatformError, FeedEmpty):
            raise
        except Exception as error:
            raise PlatformError(
                f"TikTok capture failed ({type(error).__name__})."
            ) from error

    @staticmethod
    def _search_is_empty(root):
        from taktik.core.social_media.tiktok.ui.selectors.surfaces.search import (
            SEARCH_SELECTORS,
        )

        return bool(nodes(root, SEARCH_SELECTORS.no_results))

    def read_more(self, observation):
        view = self._current(observation)
        if caption_prefix(view.caption) == view.caption:
            return
        _, _, media, *_ = catalogs()
        caption = self._one(view.root, media.video_description)
        # TikTok's ellipsis is at the end of the last line; the centre can be a hashtag.
        left, top, right, bottom = required_bounds(caption)
        try:
            self.caption_reference = observation
            self.phone.tap(
                (
                    right - min((right - left) * 0.2, self.width * 0.1),
                    bottom - min(40, (bottom - top) / 2),
                    right,
                    bottom,
                )
            ).require()
            self.caption_open = True
            self.sleep(0.5)
        except PlatformError:
            raise
        except Exception as error:
            raise PlatformError(
                f"Could not expand TikTok caption ({type(error).__name__})."
            ) from error
        after = self.observed_view(observation)
        if after.caption == view.caption:
            self.caption_open = False
            self.caption_reference = None
            raise PlatformError("TikTok did not expand the caption.")
        self.expanded = True
        self.caption_open = True

    def inspect(self, observation):
        self.close_caption()
        view = self.observed_view(observation)
        if view.media_type != "photo" or view.slide_index is None:
            raise PlatformError("Cannot verify a TikTok photo slide counter.")
        if view.slide_index >= view.slide_count:
            return
        layout = photo_layout(view.root, view.crop)
        region = view.crop
        if layout.images:
            # A horizontal page can show the next slide at the edge of the pager.
            # Use their shared image band, clipped above the pagination controls.
            left = min(rect[0] for rect in layout.images)
            right = max(rect[2] for rect in layout.images)
            top = max(rect[1] for rect in layout.images)
            bottom = min(
                [rect[3] for rect in layout.images]
                + [rect[1] for rect in layout.controls]
            )
            if top >= bottom:
                raise PlatformError("No shared image band for horizontal paging.")
            region = (left, top, right, bottom)
        self.phone.gesture("horizontal", "left", region).require()
        self.sleep(0.5)
        after = self.observed_view(observation)
        if (
            after.slide_count != view.slide_count
            or after.slide_index != view.slide_index + 1
        ):
            raise PlatformError("TikTok did not advance exactly one photo slide.")

    def resolve_copied_link(self, value):
        return short_links.resolve_copied_link(value)

    def reveal_share_buttons(self, view, observation):
        _, engagement, *_ = catalogs()
        return nodes(view.root, engagement.share_button, view.crop)

    def close_caption(self):
        if self.caption_open:
            _, _, media, *_ = catalogs()
            try:
                collapse = nodes(self.snapshot(), media.caption_collapse)
                if len(collapse) == 1:
                    self.tap(collapse[0])
                else:
                    self.phone.command("back").require()
                    self.sleep(0.4)
            except PlatformError:
                raise
            except Exception as error:
                raise PlatformError(
                    f"Cannot close the TikTok caption ({type(error).__name__})."
                ) from error
            self.caption_open = False
            self.caption_reference = None
        self.expanded = False

    def advance(self):
        try:
            self.close_caption()
            self.photo_position = None
            root = self.snapshot()
            _, _, media, *_ = catalogs()
            area = (0, 0, self.width, self.height)
            containers = nodes(root, media.video_container, area)
            fallback = (
                bounds(containers[0])
                if len(containers) == 1
                else unlabeled_for_you_card_bounds(root, self.width, self.height)
            )
            layout = photo_layout(root, fallback or area)
            swipe = fallback or area
            if layout.detected:
                feed = (
                    self.workflow == "for_you"
                    and len(containers) == 1
                    and swipe[:3] == (0, 0, self.width)
                    and swipe[3] > self.height // 2
                )
                swipe = layout.swipe_bounds(
                    fallback, feed_container=containers[0] if feed else None
                )
            left, top, right, bottom = swipe
            # Keep the stroke above photo controls and clear of the action rail.
            region = (left, top, min(right, self.width * 0.8), bottom)
            self.phone.gesture("page", "up", region).require()
            self.sleep(0.7)
            self._prime_photo()
        except PlatformError:
            raise
        except Exception as error:
            raise PlatformError(
                f"Could not advance TikTok ({type(error).__name__})."
            ) from error

    def _toggle(self, action, observation):
        _, engagement, _, _, state = catalogs()
        selectors = (
            (
                engagement.like_button
                + state.unlike_indicator
                + state.video_already_liked
            )
            if action == "like"
            else engagement.favorite_button
        )
        view = self.observed_view(observation)
        button = self._one(view.root, selectors)
        if engaged(button, action):
            return
        self.tap(button)
        for _ in range(3):
            current = self.observed_view(observation)
            if engaged(self._one(current.root, selectors), action):
                return
            self.sleep(0.4)
        message = "TikTok did not confirm the engagement action."
        raise PlatformError(message, result=Result(Status.UNCERTAIN, detail=message))

    def _follow(self, action, observation):
        from taktik.core.social_media.tiktok.ui.selectors.surfaces.profile import (
            PROFILE_SELECTORS,
        )

        follow_selectors = PROFILE_SELECTORS.follow_state_buttons(
            PROFILE_SELECTORS.follow_button, FOLLOW_LABELS
        )
        following_selectors = PROFILE_SELECTORS.follow_state_buttons(
            PROFILE_SELECTORS.following_button, FOLLOWING_LABELS
        )
        handle = self._open_author(observation)
        try:
            root = self.snapshot()
            following = nodes(root, following_selectors)
            follow = nodes(root, follow_selectors)
            if following:
                if action == "follow":
                    return
                self.tap(self._one(root, following_selectors))
                confirmation = PROFILE_SELECTORS.unfollow_confirmation
                if nodes(self.snapshot(), confirmation):
                    self.tap(self._one(self.snapshot(), confirmation))
            else:
                if len(follow) != 1 or text_of(follow[0]).strip() not in FOLLOW_LABELS:
                    raise PlatformError("Cannot verify the author's follow state.")
                if action == "unfollow":
                    return
                self.tap(follow[0])
            if self._profile_handle().casefold() != handle.casefold():
                raise PlatformError("The author profile changed during engagement.")
            expected = following_selectors if action == "follow" else follow_selectors
            button = self._one(self.snapshot(), expected)
            if action == "unfollow" and text_of(button).strip() not in FOLLOW_LABELS:
                raise PlatformError("TikTok did not confirm Unfollow.")
        finally:
            with self.phone.cleanup():
                for attempt in range(3):
                    self.phone.command("back").require()
                    self.sleep(0.5)
                    try:
                        self.observed_view(observation)
                        break
                    except PlatformError:
                        if attempt == 2:
                            raise

    def _not_interested(self, observation):
        _, engagement, _, share, _ = catalogs()
        view = self.observed_view(observation)
        self.tap(self._one(view.root, engagement.share_button))
        sheet_open = True
        try:
            root = self.snapshot()
            sheet = self._one(root, share.sheet_indicator)
            choices = nodes(root, share.not_interested_button, bounds(sheet))
            if not choices:
                self.phone.command("back").require()
                self.sleep(0.4)
                view = self.observed_view(observation)
                left, top, right, bottom = view.crop
                self.phone.tap(
                    (
                        left + (right - left) * 0.25,
                        top + (bottom - top) * 0.25,
                        left + (right - left) * 0.55,
                        top + (bottom - top) * 0.55,
                    ),
                    kind="long_press",
                ).require()
                self.sleep(0.5)
                root = self.snapshot()
                sheets = nodes(root, share.sheet_indicator)
                choices = (
                    nodes(root, share.not_interested_button, bounds(sheets[0]))
                    if len(sheets) == 1
                    else []
                )
            if len(choices) != 1:
                raise PlatformError(
                    "The feedback sheet offers no unambiguous Not interested control."
                )
            self.tap(choices[0])
            for _ in range(4):
                root = self.snapshot()
                if not nodes(root, share.sheet_indicator):
                    sheet_open = False
                    if excluded_content(root, self.width, self.height):
                        return ActionResult(advanced=True)
                    after = read_post(root, self.width, self.height)
                    if not same_post(after, observation, expanded=True):
                        return ActionResult(advanced=True)
                self.sleep(0.5)
            message = "TikTok did not confirm advancement after Not interested."
            raise PlatformError(
                message, result=Result(Status.UNCERTAIN, detail=message)
            )
        finally:
            with self.phone.cleanup():
                if sheet_open and nodes(self.snapshot(), share.sheet_indicator):
                    self.phone.command("back").require()
                    self.sleep(0.4)

    def act(self, action, observation):
        try:
            self._require_action(action)
            self._current(observation)
            if action in ("skip", "watch"):
                return ActionResult()
            self.close_caption()
            if action in ("like", "save"):
                self._toggle(action, observation)
            elif action in ("follow", "unfollow"):
                self._follow(action, observation)
            elif action == "not_interested":
                return self._not_interested(observation)
            else:
                raise self._unsupported_action_error(action)
            return ActionResult()
        except PlatformError:
            raise
        except Exception as error:
            raise PlatformError(
                f"TikTok action failed ({type(error).__name__})."
            ) from error
