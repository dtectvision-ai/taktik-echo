"""The phone and the Instagram app, as the environment of the real `Instagram.act`.

`World` holds what is true on the phone and on the account.
`FakeBackend` is the `Phone` backend seam (the one `TaktikDevice` fills on a real device):
every hierarchy read renders the true screen from a real captured fixture,
and every tap or command asks the explorer how the device and the app answer.
Nothing in `taktik` is replaced; `Phone`, `Instagram`, `read_post` and the selectors run as shipped.
"""

import copy
import functools
from dataclasses import dataclass, field
from pathlib import Path

from lxml import etree

from taktik.core.shared.phone_interaction import InteractionError
from taktik.core.shared.ui.geometry import bounds

PACKAGE = "com.instagram.android"
FIXTURES = Path("tests/unit/social_media/instagram/fixtures")
FEED_POST = "ig410_en_profile_posts_next_photo_framed.xml"
PROFILE = "ig410_en_profile_following.xml"
AWAY = "ig410_en_profile_grid.xml"
WIDTH, HEIGHT = 1080, 2220

OBSERVED_AUTHOR = "name_1"
NEXT_AUTHOR = "other_user"
FRAMED_HEADER_TOP = 372
SHEET_TOP = 1300
ROW_HEIGHT = 150
INLINE_FOLLOW_BOUNDS = "[700,395][900,490]"


_RENDERED = {}
_SERIALIZED = {}


class OutsideModel(BaseException):
    """The code reached a device call this model does not describe; a modeling gap, not a finding."""


@dataclass
class Post:
    name: str
    author: str
    liked: bool = False
    saved: bool = False
    hidden: bool = False


@dataclass(frozen=True)
class Effect:
    subject: str
    attribute: str
    before: bool
    after: bool


@dataclass(frozen=True)
class Tap:
    control: str
    label: str
    status: str
    landed: bool

    @property
    def possibly_landed(self):
        return self.status in ("success", "uncertain")


COMMIT_CONTROLS = {
    "like button",
    "save button",
    "inline follow button",
    "menu row",
    "profile follow button: Follow",
    "profile unfollow row",
    "unfollow confirmation",
}
CONFIRMATIONS = {"unfollow confirmation"}


@functools.cache
def _load(name, repo):
    return etree.fromstring((repo / FIXTURES / name).read_bytes())


def _resource(name):
    return f'//*[@resource-id="{PACKAGE}:id/{name}"]'


def _node(parent, resource="", text="", box="[0,0][0,0]", clickable="true"):
    return etree.SubElement(
        parent,
        "node",
        {
            "index": "0",
            "text": text,
            "resource-id": f"{PACKAGE}:id/{resource}" if resource else "",
            "class": "android.widget.Button",
            "package": PACKAGE,
            "content-desc": text,
            "clickable": clickable,
            "enabled": "true",
            "selected": "false",
            "visible-to-user": "true",
            "bounds": box,
        },
    )


def _contains(box, point):
    return (
        box is not None and box[0] <= point[0] < box[2] and box[1] <= point[1] < box[3]
    )


def _area(box):
    return (box[2] - box[0]) * (box[3] - box[1])


@dataclass
class World:
    """Ground truth: the account's state and what the phone shows right now."""

    choices: object
    following: bool
    inline_follow: bool
    disturbances_left: int
    repo: Path
    observed: Post = None
    next_post: Post = None
    below_post: Post = field(default_factory=lambda: Post("below", OBSERVED_AUTHOR))
    framed: str = "observed"
    screen: str = "post"
    sheet: str | None = None
    sheet_post: str | None = None
    quiet: bool = True
    effects: list = field(default_factory=list)
    taps: list = field(default_factory=list)
    fixtures: dict = field(default_factory=dict)

    def __post_init__(self):
        for name in (FEED_POST, PROFILE, AWAY):
            self.fixtures[name] = _load(name, self.repo)

    def pick(self, point, options):
        if self.quiet:
            return options[0]
        return self.choices.pick(point, options)

    # ---- account state -------------------------------------------------

    def post(self, name):
        return {
            "observed": self.observed,
            "next": self.next_post,
            "below": self.below_post,
        }[name]

    def _set(self, subject, attribute, owner, value):
        before = getattr(owner, attribute) if owner is not None else self.following
        if before == value:
            return
        self.effects.append(Effect(subject, attribute, before, value))
        if owner is None:
            self.following = value
        else:
            setattr(owner, attribute, value)

    def _set_post(self, name, attribute, value):
        self._set(f"{name} post", attribute, self.post(name), value)

    def _set_following(self, author, value):
        if author != OBSERVED_AUTHOR:
            if value:
                self.effects.append(
                    Effect(f"author {author}", "following", False, True)
                )
            return
        self._set(f"author {author}", "following", None, value)

    def author_following(self, author):
        return self.following if author == OBSERVED_AUTHOR else False

    # ---- rendering -----------------------------------------------------

    def screen_key(self):
        posts = tuple(
            (p.liked, p.saved, p.hidden)
            for p in (self.observed, self.next_post, self.below_post)
        )
        return (
            posts,
            self.following,
            self.inline_follow,
            self.framed,
            self.screen,
            self.sheet,
            self.sheet_post,
        )

    def render(self):
        """The true screen as a tree; cached by state, so callers must not mutate it."""
        key = self.screen_key()
        if key not in _RENDERED:
            _RENDERED[key] = self._render_uncached()
        return _RENDERED[key]

    def rendered_text(self):
        key = self.screen_key()
        if key not in _SERIALIZED:
            _SERIALIZED[key] = etree.tostring(self.render(), encoding="unicode")
        return _SERIALIZED[key]

    def _render_uncached(self):
        if self.screen == "profile":
            tree = self._render_profile()
        elif self.screen == "away":
            tree = copy.deepcopy(self.fixtures[AWAY])
        else:
            tree = self._render_post_screen()
        self._render_sheet(tree)
        return tree

    def _framed_post(self):
        return None if self.framed == "placeholder" else self.post(self.framed)

    def _render_post_screen(self):
        tree = copy.deepcopy(self.fixtures[FEED_POST])
        header = tree.xpath(_resource("row_feed_profile_header"))[0]
        post = self._framed_post()
        if post is None:
            header.getparent().remove(header)
            return tree
        if post.author != OBSERVED_AUTHOR:
            header.set("content-desc", f"{post.author} posted a photo May 2")
            name = header.xpath("." + _resource("row_feed_photo_profile_name"))[0]
            name.set("text", f"{post.author}  ")
            name.set("content-desc", f"{post.author}  ")
        if self.inline_follow:
            label = "Following" if self.author_following(post.author) else "Follow"
            _node(
                header,
                "row_feed_profile_header_follow_button",
                label,
                INLINE_FOLLOW_BOUNDS,
            )
        like = tree.xpath(_resource("row_feed_button_like"))[0]
        like.set("selected", str(post.liked).lower())
        like.set("content-desc", "Liked" if post.liked else "Like")
        save = tree.xpath(_resource("row_feed_button_save"))[0]
        save.set("selected", str(post.saved).lower())
        save.set("content-desc", "Remove from saved" if post.saved else "Add to Saved")
        return tree

    def _render_profile(self):
        tree = copy.deepcopy(self.fixtures[PROFILE])
        for title in tree.xpath(_resource("action_bar_title")):
            title.set("text", OBSERVED_AUTHOR)
            title.set("content-desc", OBSERVED_AUTHOR)
        button = tree.xpath(_resource("profile_header_follow_button"))[0]
        label = "Following" if self.following else "Follow"
        button.set("text", label)
        button.set("content-desc", label)
        return tree

    def sheet_rows(self):
        if self.sheet == "post menu":
            post = self.post(self.sheet_post)
            return [
                "Saved" if post.saved else "Save",
                "Unfollow" if self.author_following(post.author) else "Follow",
                "Not interested",
            ]
        if self.sheet == "unfollow confirmation":
            return ["Cancel", "Unfollow"]
        if self.sheet == "profile follow sheet":
            return ["Unfollow"]
        return []

    def _render_sheet(self, tree):
        if self.sheet is None:
            return
        sheet = _node(
            tree,
            "layout_container_bottom_sheet",
            box=f"[0,{SHEET_TOP}][{WIDTH},{HEIGHT}]",
            clickable="false",
        )
        resource = (
            "follow_sheet_unfollow_row" if self.sheet == "profile follow sheet" else ""
        )
        for index, label in enumerate(self.sheet_rows()):
            top = SHEET_TOP + 100 + index * ROW_HEIGHT
            box = f"[0,{top}][{WIDTH},{top + ROW_HEIGHT}]"
            if self.sheet == "unfollow confirmation":
                _node(sheet, resource, label, box)
            else:
                # No real post-menu capture exists; rows follow the usual Android shape of a
                # clickable container around a non-clickable label.
                row = _node(sheet, resource, "", box)
                _node(row, "", label, box, clickable="false")

    def overlay(self):
        root = etree.Element("hierarchy", {"rotation": "0"})
        node = _node(root, text="", box=f"[0,0][{WIDTH},{HEIGHT}]", clickable="false")
        node.set("package", "com.android.systemui")
        return root

    # ---- what a touch hits ---------------------------------------------

    def hit(self, target):
        """The control a tap inside `target` lands on, on the screen as it is now."""
        center = ((target[0] + target[2]) / 2, (target[1] + target[3]) / 2)
        if self.sheet is not None:
            return self._hit_sheet(center)
        tree = self.render()
        known = {
            "row_feed_button_like": "like button",
            "row_feed_button_save": "save button",
            "row_feed_profile_header_follow_button": "inline follow button",
            "media_option_button": "menu button",
            "profile_header_follow_button": "profile follow button",
        }
        hits = []
        for node in tree.iter():
            resource = node.get("resource-id", "").removeprefix(f"{PACKAGE}:id/")
            if resource in known and _contains(bounds(node), center):
                hits.append((_area(bounds(node)), known[resource], node))
        if not hits:
            return "nothing", ""
        _, control, node = min(hits, key=lambda hit: hit[0])
        if control == "profile follow button":
            return f"profile follow button: {node.get('text')}", node.get("text")
        if control == "menu button":
            own = bounds(node)[1] < FRAMED_HEADER_TOP + 200
            return control, "framed post" if own else "post below"
        return control, node.get("text", "")

    def _hit_sheet(self, center):
        if center[1] < SHEET_TOP:
            return "outside the sheet", ""
        for index, label in enumerate(self.sheet_rows()):
            top = SHEET_TOP + 100 + index * ROW_HEIGHT
            if top <= center[1] < top + ROW_HEIGHT:
                if self.sheet == "unfollow confirmation":
                    return (
                        ("unfollow confirmation", label)
                        if label == "Unfollow"
                        else ("sheet row", label)
                    )
                if self.sheet == "profile follow sheet":
                    return "profile unfollow row", label
                if self.sheet == "post menu":
                    return "menu row", label
                return "sheet row", label
        return "sheet background", ""

    # ---- what a landed touch does --------------------------------------

    def apply(self, control, label):
        framed = self.framed if self.framed != "placeholder" else None
        if control == "like button" and framed:
            self._set_post(framed, "liked", not self.post(framed).liked)
        elif control == "save button" and framed:
            self._save_toggle(framed)
        elif control == "inline follow button" and framed:
            self._set_following(self.post(framed).author, label != "Following")
        elif control == "menu button":
            self.sheet = "post menu"
            self.sheet_post = framed if label == "framed post" else "below"
        elif control == "outside the sheet":
            self.sheet = None
        elif control == "menu row":
            self._menu_row(label)
        elif control == "unfollow confirmation":
            self.sheet = None
            self._set_following(self.post(self.sheet_post).author, False)
        elif control == "profile follow button: Following":
            self.sheet = "profile follow sheet"
        elif control == "profile follow button: Follow":
            self._set_following(OBSERVED_AUTHOR, True)
        elif control == "profile unfollow row":
            self.sheet = None
            self._set_following(OBSERVED_AUTHOR, False)

    def _save_toggle(self, name):
        becoming_saved = not self.post(name).saved
        self._set_post(name, "saved", becoming_saved)
        if (
            becoming_saved
            and self.pick(
                "Instagram after a save",
                ("shows no collection sheet", "opens the save-to-collection sheet"),
            )
            != "shows no collection sheet"
        ):
            self.sheet = "save collection"

    def _menu_row(self, label):
        name = self.sheet_post
        post = self.post(name)
        self.sheet = None
        if label in ("Save", "Saved"):
            self._set_post(name, "saved", label == "Save")
        elif label == "Follow":
            self._set_following(post.author, True)
        elif label == "Unfollow":
            if (
                self.pick(
                    "Instagram after the Unfollow row",
                    ("asks for confirmation", "unfollows at once"),
                )
                == "asks for confirmation"
            ):
                self.sheet = "unfollow confirmation"
                self.sheet_post = name
            else:
                self._set_following(post.author, False)
        elif label == "Not interested":
            self._set_post(name, "hidden", True)
            if self.framed == name:
                answer = self.pick(
                    "Instagram after hiding the post",
                    ("frames the next post", "leaves no attributable post framed"),
                )
                self.framed = (
                    "next" if answer == "frames the next post" else "placeholder"
                )

    def back(self):
        if self.sheet is not None:
            self.sheet = None
        elif self.screen == "profile":
            self.screen = "post"
        elif self.screen == "post":
            self.screen = "away"


TAP_ANSWERS = (
    ("lands; Phone reports success", "success", True),
    ("lands but Instagram ignores it; Phone reports success", "success", False),
    (
        "reaches Instagram, then the transport fails; Phone reports uncertain",
        "uncertain",
        True,
    ),
    ("transport fails before the touch; Phone reports uncertain", "uncertain", False),
    ("refused before injection; Phone reports failed", "failed", False),
)
NO_EFFECT_ANSWERS = (TAP_ANSWERS[0], TAP_ANSWERS[3], TAP_ANSWERS[4])
# TaktikDevice: press_back swallows plain errors and transport errors escape as uncertain,
# so back is never refused; open_url fails cleanly when `am start` exits non-zero.
COMMAND_ANSWERS = {
    "back": (
        ("pressed; Phone reports success", "success", True),
        ("pressed but Instagram ignores it; Phone reports success", "success", False),
        (
            "reaches Android, then the transport fails; Phone reports uncertain",
            "uncertain",
            True,
        ),
        (
            "transport fails before the press; Phone reports uncertain",
            "uncertain",
            False,
        ),
    ),
    "open_url": (
        ("opens the profile; Phone reports success", "success", True),
        (
            "transport fails after the intent; Phone reports uncertain",
            "uncertain",
            True,
        ),
        (
            "transport fails before the intent; Phone reports uncertain",
            "uncertain",
            False,
        ),
        ("am start exits non-zero; Phone reports failed", "failed", False),
    ),
}


class TransportError(RuntimeError):
    """What a broken adb or uiautomator2 transport raises; Phone reports it as uncertain."""


class FakeBackend:
    """The `Phone` backend seam, answered by the explorer instead of a device."""

    # The fixtures are captures of the app the default selectors describe, so the
    # catalogue match `TaktikDevice.connect` performs would change nothing.
    selector_platforms = ("instagram",)

    def __init__(self, world):
        self.world = world

    def bind(self, phone):
        self.phone = phone

    def read(self, what):
        if what == "size":
            return WIDTH, HEIGHT
        if what != "hierarchy":
            raise OutsideModel(f"Phone.read({what!r})")
        return self._served_text()

    def _served_text(self):
        world = self.world
        if world.disturbances_left <= 0:
            return world.rendered_text()
        options = ["nothing else happens"]
        if (
            world.screen == "post"
            and world.sheet is None
            and world.framed == "observed"
        ):
            options.append("the feed scrolls on its own: the next post is framed")
        options.append("a system overlay covers Instagram for this one read")
        answer = world.pick("screen read", options)
        if answer.startswith("the feed scrolls"):
            world.disturbances_left -= 1
            world.framed = "next"
        elif answer.startswith("a system overlay"):
            world.disturbances_left -= 1
            return etree.tostring(world.overlay(), encoding="unicode")
        return world.rendered_text()

    def _answer(self, point, options):
        return self.world.pick(point, options)

    @staticmethod
    def _raise_for(status, what):
        if status == "failed":
            raise InteractionError(f"{what} was refused before injection.")
        if status == "uncertain":
            raise TransportError(f"{what}: transport failed")

    def tap(self, target, exclude, kind):
        world = self.world
        control, label = world.hit(target)
        options = (
            NO_EFFECT_ANSWERS
            if control in ("nothing", "sheet background", "sheet row")
            else TAP_ANSWERS
        )
        name = f"{control} {label!r}" if label else control
        _, status, landed = self._answer(f"{kind} on {name}", options)
        world.taps.append(Tap(control, label, status, landed))
        if landed:
            world.apply(control, label)
        self._raise_for(status, kind)
        return (target[0] + target[2]) // 2, (target[1] + target[3]) // 2

    def command(self, name, value):
        if name not in ("back", "open_url"):
            raise OutsideModel(f"Phone.command({name!r})")
        _, status, landed = self._answer(f"command {name}", COMMAND_ANSWERS[name])
        if landed:
            if name == "back":
                self.world.back()
            else:
                self.world.screen, self.world.sheet = "profile", None
        self._raise_for(status, name)
        return True

    def app_info(self, package):
        raise OutsideModel("Phone.app_info")

    def gesture(self, *args):
        raise OutsideModel("Phone.gesture")

    def drag(self, *args):
        raise OutsideModel("Phone.drag")

    def enter_text(self, *args, **kwargs):
        raise OutsideModel("Phone.enter_text")

    def close(self):
        return None
