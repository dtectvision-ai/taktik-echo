"""Read a bounded in-app dialog. Never treat the whole activity as a tap surface."""

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass

from PIL import ImageChops, ImageStat

from .phone_interaction import InteractionError, read_in_front

Box = tuple[int, int, int, int]
_PANEL = re.compile(
    r"(?:^|[_./:])(?:dialog|popup|modal|bottom_sheet|bottomsheet|alertdialog|parentpanel)(?:[_./:]|$)"
)
_BLOCK = re.compile(
    r"password|passcode|sign in|log in|login|verify your|verification code|two.factor|captcha|security check|confirm your identity|suspicious activity|delete account|log out|sign out|purchase|payment|subscription",
    re.IGNORECASE,
)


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

    def image(self, phone, package):
        image = read_in_front(phone, package, lambda: phone.read("screenshot"))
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


def _isolated_sheet(window, panel, size):
    """Compose can expose just the sheet under a stack of full-screen wrappers."""
    width, height = size
    l, t, r, b = bounds(panel)
    if (
        not len(panel)
        or r - l < width * 0.9
        or t < 0.2 * height
        or b < 0.85 * height
        or panel.get("class", "").split(".")[-1]
        not in {"View", "ViewGroup", "FrameLayout", "LinearLayout"}
    ):
        return False
    children = set(panel.iter())
    buttons = 0
    for n in window.iter():
        if n.get("visible-to-user") == "false":
            continue
        if n in children:
            buttons += n.get("clickable") == "true"
        elif (label(n) or n.get("clickable") == "true") and not _backdrop(n, size, t):
            return False
    return 1 <= buttons <= 8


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
            "close menu",
            "close popup",
            "dismiss popup",
            "close modal",
            "dismiss modal",
            "close drawer",
            "close panel",
            "dismiss panel",
            "tap to dismiss",
            "tap to close",
        }
    )


def read_dialog(phone, package):
    xml, size = read_in_front(phone, package)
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
    candidates = []
    for window in windows:
        for node in window.iter():
            box = bounds(node)
            x, y, r, b = box
            if (
                not inside(box, screen)
                or r - x < width * 0.45
                or not 0.08 * height <= b - y <= 0.87 * height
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
                (named or floating or _isolated_sheet(window, node, size))
                and node.get("visible-to-user") != "false"
                and not kind.endswith(("button", "textview"))
            ):
                candidates.append((node, floating))
                break
    if len(candidates) > 1:
        raise InteractionError("Ambiguous dialog windows.")
    if not candidates:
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
    scrim = any(_backdrop(n, size, box[1]) for n in windows[0].iter() if n not in nodes)
    outside = None
    if (floating or scrim) and len(windows) == 1:
        cx = width // 2
        for cy in (height // 5, height * 4 // 5):
            if cy + 24 < box[1] or (not scrim and cy - 24 > box[3]):
                outside = (cx - 12, cy - 12, cx + 12, cy + 12)
                break
    return Dialog(box, text, tuple(controls), outside, size, scrim)
