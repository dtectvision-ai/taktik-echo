"""Read a bounded in-app dialog. Never treat the whole activity as a tap surface."""

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass

from PIL import ImageChops, ImageStat

from .phone_interaction import InteractionError, TaskActivity, read_in_front

Box = tuple[int, int, int, int]
_PANEL = re.compile(
    r"(?:^|[_./:])(?:dialog|popup|modal|bottom_sheet|bottomsheet|alertdialog|parentpanel)(?:[_./:]|$)"
)
_BLOCK = re.compile(
    r"password|passcode|sign in|log in|login|verify your|verification code|two.factor|captcha|security check|confirm your identity|suspicious activity|delete account|log out|sign out|\bpurchase\b|payment|subscription",
    re.IGNORECASE,
)


def dismissal_label(text):
    """Accessibility labels often describe the target of a close button."""
    if text.strip().lower().replace("’", "'") in {"don't allow", "deny"}:
        return True
    if re.search(
        r"\b(?:and|then|also|allow|enable|agree|install|buy|subscribe|accept|grant)\b",
        text,
        re.IGNORECASE,
    ):
        return False
    return bool(
        re.fullmatch(
            r"(?:close|dismiss)(?: [\w-]+){0,4} (?:dialog(?:ue)?|pop[ -]?up|sheet|prompt|modal|overlay|window|banner|panel)",
            text.strip().lower().rstrip("."),
        )
    ) or text.strip().lower() in {
        "close",
        "dismiss",
        "cancel",
        "not now",
        "later",
        "no thanks",
        "close button",
        "×",
    }


def protected(text):
    return bool(_BLOCK.search(text))


def bounds(node):
    match = re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", node.get("bounds", ""))
    return tuple(map(int, match.groups())) if match else (0, 0, 0, 0)


def inside(box, area):
    x, y, r, b = box
    return area[0] <= x < r <= area[2] and area[1] <= y < b <= area[3]


def label(node):
    return " ".join((node.get("text") or node.get("content-desc") or "").split())


@dataclass(frozen=True)
class Control:
    box: Box
    text: str
    identifier: str


@dataclass(frozen=True)
class Dialog:
    box: Box
    text: str
    controls: tuple[Control, ...]
    outside: Box | None
    size: tuple[int, int]
    dismiss_layer: bool = False
    task: tuple[TaskActivity, ...] = ()

    def image(self, phone, package):
        owner = self.task[0].package if self.task else package
        if self.task and phone.foreground_task() != self.task:
            raise InteractionError("The dialog task changed.")
        image = read_in_front(phone, owner, lambda: phone.read("screenshot"))
        if self.task and phone.foreground_task() != self.task:
            raise InteractionError("The dialog task changed during capture.")
        if image.size != self.size:
            raise InteractionError("Dialog display changed size.")
        return image.convert("RGB")

    def blank_outside(self, image):
        if self.outside and self.dismiss_layer:
            return self.outside
        if self.outside and max(ImageStat.Stat(image.crop(self.outside)).stddev) < 6:
            return self.outside
        return None

    def unchanged(self, before, after, target):
        diff = ImageChops.difference(before.crop(self.box), after.crop(self.box))
        patch = ImageChops.difference(before.crop(target), after.crop(target))
        return (
            max(ImageStat.Stat(diff).mean) < 2 and max(ImageStat.Stat(patch).mean) < 2
        )


def _open_drawer(node):
    """An app can keep its page inside a DrawerLayout. Only an open drawer adds a child."""
    return (
        node.get("class", "").endswith("DrawerLayout")
        and sum(child.get("visible-to-user") != "false" for child in node) > 1
    )


def _isolated(window, panel, size):
    """The panel holds everything a person could read or tap in its window.

    Apps draw their own cards and sheets under full-screen wrappers that carry no dialog name.
    """
    x, y, r, b = bounds(panel)
    inner = set(panel.iter())
    buttons = 0
    for n in window.iter():
        if n.get("visible-to-user") == "false":
            continue
        tappable = n.get("clickable") == "true"
        if n in inner:
            buttons += tappable
        elif label(n) or tappable:
            left, top, right, bottom = bounds(n)
            behind = left <= x and top <= y and right >= r and bottom >= b
            # An unlabelled surface behind the panel is a scrim, not content.
            if _backdrop(n, size, y) or (behind and not label(n)):
                continue
            return False
    return 1 <= buttons <= 8


def _described(node):
    """TalkBack hears these roles on panels whose id and class say nothing."""
    return len(node) > 0 and label(node).casefold() in {
        "dialog",
        "alert",
        "alert dialog",
        "popup",
        "pop-up",
        "bottom sheet",
    }


def _full_screen_prompt(window):
    """A whole-window offer. Ordinary pages have Close or Cancel, but nothing to decline."""
    buttons = [
        " ".join(filter(None, map(label, n.iter()))).casefold().replace("’", "'")
        for n in window.iter()
        if n.get("clickable") == "true" and n.get("visible-to-user") != "false"
    ]
    return len(buttons) <= 6 and any(
        text.strip(" .!")
        in {
            "not now",
            "no thanks",
            "no, thanks",
            "maybe later",
            "remind me later",
            "skip",
            "skip for now",
            "don't allow",
        }
        for text in buttons
    )


def _backdrop(n, size, sheet_top):
    """A scrim may cover the whole window or stop where the sheet begins."""
    left, top, right, bottom = bounds(n)
    w, h = size
    return (
        left == 0
        and right == w
        and top <= h * 0.1
        and (bottom >= h * 0.9 or abs(bottom - sheet_top) <= 2)
        and n.get("clickable") == "true"
        and n.get("enabled") != "false"
        and n.get("visible-to-user") != "false"
        and not len(n)
        and label(n).lower().strip(".")
        in {
            "dismiss",
            "close",
            "close sheet",
            "dismiss sheet",
            "close bottom sheet",
            "dismiss bottom sheet",
            "close dialog",
            "dismiss dialog",
            "close popup",
            "dismiss popup",
            "close modal",
            "dismiss modal",
            "close panel",
            "dismiss panel",
            "tap to dismiss",
            "tap to close",
        }
    )


def read_dialog(phone, package, *, screen_reader=None):
    expected = package
    task = ()
    foreground = phone.foreground_app()
    if foreground.package != expected:
        # A system or provider dialog may be launched in the browsing app's
        # own task. Never inspect a separate task or the provider's full UI.
        task = phone.foreground_task()
        if (
            len(task) < 2
            or task[0].package != foreground.package
            or task[1].package != expected
        ):
            raise InteractionError("No dialog directly above the expected app.")
        package = task[0].package
    xml, size = read_in_front(phone, package)
    if task and phone.foreground_task() != task:
        raise InteractionError("The dialog task changed during inspection.")
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as exc:
        raise InteractionError("Unreadable window hierarchy.") from exc
    width, height = size
    screen = (0, 0, width, height)
    windows = [node for node in root if node.get("package") == package]
    if not windows:
        raise InteractionError("No window for the expected app.")
    # System bars may coexist with the app, but never tap through another window.
    for node in root:
        if node.get("package") != package:
            _, top, _, bottom = bounds(node)
            if node.get("package") != "com.android.systemui" or (
                bottom > height * 0.1 and top < height * 0.9
            ):
                raise InteractionError("Another window is covering the app.")
    if not task:
        # Normal navigation belongs to the browser even when verification
        # failed. Classify this same snapshot before considering a model.
        # Reddit names its prompts, but no workflow waits on one after a failure.
        if screen_reader is not None and screen_reader(xml, size).kind not in {
            "unknown",
            "unsupported",
            "missing_window",
            "sheet",
            "share_nudge",
            "age_gate",
        }:
            return None
        if any(
            label(n).casefold()
            in {"close drawer", "close navigation menu", "close menu", "dismiss menu"}
            or n.get("class", "").endswith("PopupMenu")
            or _open_drawer(n)
            for win in windows
            for n in win.iter()
        ):
            return None
    candidates = []
    for window in windows:
        # A labelled dismissal surface ending at the panel is stronger
        # evidence than typical sheet height or the number of choices.
        edges = {
            bounds(n)[3]
            for n in window.iter()
            if _backdrop(n, size, bounds(n)[3]) and 0 < bounds(n)[3] < height * 0.9
        }
        for node in window.iter():
            box = bounds(node)
            x, y, r, b = box
            paired = (
                y in edges
                and x == 0
                and r == width
                and b >= 0.85 * height
                and len(node) > 0
            )
            if (
                not inside(box, screen)
                or r - x < width * 0.45
                or (not paired and not 0.08 * height <= b - y <= 0.87 * height)
            ):
                continue
            kind = node.get("class", "").lower()
            named = _PANEL.search(node.get("resource-id", "").lower()) or kind.endswith(
                "dialog"
            )
            floating = (
                node is window
                and kind.endswith(("framelayout", "dialog"))
                and (x > 0 and r < width or y > height * 0.18 and b > height * 0.8)
            )
            if (
                (
                    paired
                    or named
                    or floating
                    or _described(node)
                    or _isolated(window, node, size)
                )
                and node.get("visible-to-user") != "false"
                and not kind.endswith(("button", "textview"))
            ):
                candidates.append((node, floating))
                break
        else:
            if not task and _full_screen_prompt(window):
                candidates.append((window, False))
    if len(candidates) > 1:
        raise InteractionError("Ambiguous dialog windows.")
    if not candidates:
        if task:
            raise InteractionError("External activity has no bounded dialog.")
        return None
    panel, floating = candidates[0]
    box = bounds(panel)
    nodes = list(panel.iter())
    text = " ".join(filter(None, map(label, nodes)))
    if protected(text) or any(
        n.get("package", package) != package
        or n.get("password") == "true"
        or n.get("class", "").endswith(
            ("EditText", "WebView", "RecyclerView", "ListView")
        )
        for n in nodes
    ):
        raise InteractionError("Protected or interactive dialog.")
    controls = []
    for n in nodes:
        if (
            n.get("clickable") != "true"
            or n.get("enabled") == "false"
            or n.get("visible-to-user") == "false"
        ):
            continue
        region = bounds(n)
        if not inside(region, box) or region[3] - region[1] > height * 0.15:
            continue
        caption = " ".join(dict.fromkeys(filter(None, map(label, n.iter()))))
        controls.append(
            Control(region, caption, n.get("resource-id", "").split("/")[-1])
        )
    # Never tap exposed feed content. An explicit dismissal layer shields
    # the app even when its dimmed backdrop has a moving image behind it.
    layers = [
        n for n in windows[0].iter() if n not in nodes and _backdrop(n, size, box[1])
    ]
    scrim = len(layers) == 1
    outside = None
    if task and not (scrim or any(dismissal_label(c.text) for c in controls)):
        raise InteractionError("External dialog has no explicit dismissal.")
    if scrim and len(windows) == 1:
        # Stay inside the actual dismissal layer, below system bars and
        # clear of any overlapping drag handle or other clickable target.
        above = max(
            [bounds(layers[0])[1], height // 20]
            + [
                bounds(n)[3]
                for n in root
                if n.get("package") != package and bounds(n)[3] <= height * 0.1
            ]
        )
        obstacles = [
            bounds(n)
            for n in windows[0].iter()
            if n is not layers[0] and n.get("clickable") == "true"
        ]
        for cx in (width // 2, width // 4, 3 * width // 4):
            cy = (above + box[1]) // 2
            area = (cx - 12, cy - 12, cx + 12, cy + 12)
            if (
                area[1] > above
                and area[3] < box[1]
                and inside(area, bounds(layers[0]))
                and not any(
                    l < area[2] and r > area[0] and t < area[3] and b > area[1]
                    for l, t, r, b in obstacles
                )
            ):
                outside = area
                break
    elif floating and not task and len(windows) == 1:
        cx = width // 2
        for cy in (height // 5, height * 4 // 5):
            if cy + 24 < box[1] or cy - 24 > box[3]:
                outside = (cx - 12, cy - 12, cx + 12, cy + 12)
                break
    return Dialog(box, text, tuple(controls), outside, size, scrim, task)
