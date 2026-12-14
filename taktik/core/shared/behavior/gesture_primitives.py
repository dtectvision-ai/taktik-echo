"""Humanized device-input gestures — the platform-agnostic toolkit shared by every surface that
scrolls a human feed (Instagram, TikTok, …).

`GestureMixin` provides the three execution profiles, sampled from recorded human trajectories
(`gesture.sample_swipe`) and executed via the raw uiautomator2 device:

  - **`_strong_flick`** — a fast straight `raw.swipe` (very short duration) → a REAL Android fling,
    so the content coasts ~2.5-4x past the finger (a small flick reveals a whole post).
  - **`_long_drag`** — a slow low-level `raw.touch` path (1:1 finger track, lifts at ~0
    velocity, no coast, and never waits through Android's long-press timeout).
  - **`_human_swipe`** — the older curved multi-point `swipe_points` profile (kept for callers that
    want a sampled curve rather than a decisive flick/drag).

It is a pure mixin (no platform base): the host class must provide `self.device` (a device facade
exposing `_device` = the raw u2 device, plus `swipe_coordinates`), `self.screen_width/height`, and
`self.logger`. The engineering rationale (why `swipe_points` could not fling, why `raw.swipe` does)
is documented in `internal docs`.
"""

import itertools
import math
import random
import time
from collections.abc import Callable, Sequence
from typing import Any

from loguru import logger as _gesture_logger

from taktik.core.shared.device.screen import screen_size_of
from taktik.core.shared.telemetry import emit_step

from .gesture import FULL_REACH_H, SWIPE_FLOOR_H, RandomSource, sample_swipe
from .sampling import sample_within

_Bounds = tuple[int, int, int, int]


def _translate_path(
    path: Sequence[Sequence[int]],
    start: tuple[int, int],
    screen_w: int,
    screen_h: int,
) -> list[list[int]]:
    """Translate a sampled path to ``start`` while keeping every point on-screen.

    A curve that would leave the screen envelope is shortened as a whole, drift and travel by the
    same factor, so it keeps its sampled angle and shape. Clamping each point instead pinned the
    end of a long drag moved up the screen to the top margin, where it slid sideways only.
    """
    if not path:
        return []
    x_min, x_max = int(0.04 * screen_w), int(0.96 * screen_w)
    y_min, y_max = int(0.04 * screen_h), int(0.96 * screen_h)
    sx = min(max(int(start[0]), x_min), x_max)
    sy = min(max(int(start[1]), y_min), y_max)
    x0, y0 = int(path[0][0]), int(path[0][1])
    offsets = [(int(x) - x0, int(y) - y0) for x, y in path]

    def room(origin: int, offset: int, low: int, high: int) -> float:
        if offset > 0:
            return (high - origin) / offset
        if offset < 0:
            return (low - origin) / offset
        return 1.0

    scale = min(
        [1.0]
        + [
            min(room(sx, ox, x_min, x_max), room(sy, oy, y_min, y_max))
            for ox, oy in offsets
        ]
    )
    return [[sx + round(scale * ox), sy + round(scale * oy)] for ox, oy in offsets]


def _normalise_bounds(bounds: Sequence[Sequence[int]]) -> list[_Bounds]:
    valid: list[_Bounds] = []
    for raw in bounds:
        try:
            left, top, right, bottom = (int(value) for value in raw)
        except (TypeError, ValueError):
            continue
        if right > left and bottom > top:
            valid.append((left, top, right, bottom))
    return valid


def _relocate_path_outside_bounds(
    path: Sequence[Sequence[int]],
    screen_w: int,
    screen_h: int,
    avoid_bounds: Sequence[Sequence[int]],
    *,
    rng=None,
) -> tuple[list[list[int]], str]:
    """Move a colliding touch-down into the widest free horizontal gap.

    The obstacle geometry comes from the owning platform's live UI dump. Only ratio-based screen
    margins live here; no platform coordinate or selector leaks into the shared gesture engine.
    Translating the complete path preserves its sampled drift and curvature.

    A gap must hold the whole curve, so a long drift can close the only gap of a crowded row
    (Instagram 447: four counts beside the icons leave one gap, before Save). The drift is then
    mirrored, as a drift the other way is as human as this one (real swipes drift both ways).

    Returns the path and what was done: ``"clear"`` (the touch-down touched nothing),
    ``"moved"``, or ``"blocked"`` (it touches a control and no gap holds the curve either way).
    """
    guarded = [list(point) for point in path]
    bounds = _normalise_bounds(avoid_bounds)
    if not guarded or not bounds:
        return guarded, "clear"

    rng = rng or random
    sx, sy = guarded[0]
    pad_x = max(2, round(0.012 * screen_w))
    pad_y = max(2, round(0.008 * screen_h))
    crossing = [
        (max(0, left - pad_x), min(screen_w, right + pad_x))
        for left, top, right, bottom in bounds
        if top - pad_y <= sy <= bottom + pad_y
    ]
    if not crossing or not any(left <= sx <= right for left, right in crossing):
        return guarded, "clear"

    mirrored = [[2 * sx - int(x), int(y)] for x, y in guarded]
    for candidate in (guarded, mirrored):
        gaps = _free_gaps(candidate, crossing, screen_w)
        if gaps:
            # The widest blank span is normally the media area between the left action cluster
            # and Save.
            left, right = max(gaps, key=lambda gap: gap[1] - gap[0])
            inset = 0.25 * (right - left)
            safe_x = round(rng.uniform(left + inset, right - inset))
            return _translate_path(candidate, (safe_x, sy), screen_w, screen_h), "moved"
    return guarded, "blocked"


def _free_gaps(
    path: Sequence[Sequence[int]],
    crossing: Sequence[tuple[int, int]],
    screen_w: int,
) -> list[tuple[int, int]]:
    """The free spans of the touch-down row where the whole ``path`` can start and stay inside
    the same ratio-based screen envelope as sample_swipe."""
    sx = int(path[0][0])
    x_offsets = [int(x) - sx for x, _ in path]
    safe_left = max(int(0.06 * screen_w), int(0.04 * screen_w) - min(x_offsets))
    safe_right = min(int(0.94 * screen_w), int(0.96 * screen_w) - max(x_offsets))
    if safe_right <= safe_left:
        return []

    intervals = sorted(
        (max(safe_left, left), min(safe_right, right))
        for left, right in crossing
        if right >= safe_left and left <= safe_right
    )
    merged: list[list[int]] = []
    for left, right in intervals:
        if not merged or left > merged[-1][1]:
            merged.append([left, right])
        else:
            merged[-1][1] = max(merged[-1][1], right)

    gaps: list[tuple[int, int]] = []
    cursor = safe_left
    for left, right in merged:
        if left > cursor:
            gaps.append((cursor, left))
        cursor = max(cursor, right)
    if cursor < safe_right:
        gaps.append((cursor, safe_right))
    return [gap for gap in gaps if gap[1] - gap[0] >= max(4, int(0.025 * screen_w))]


def _move_path_into_x_band(
    path: Sequence[Sequence[int]],
    screen_w: int,
    screen_h: int,
    band: tuple[float, float],
    *,
    rng=None,
) -> tuple[list[list[int]], bool]:
    """Fallback when a post is visible but its action bounds could not be read."""
    guarded = [list(point) for point in path]
    if not guarded:
        return guarded, False
    rng = rng or random
    lo, hi = sorted(float(value) for value in band)
    if hi <= 1.0:
        lo, hi = lo * screen_w, hi * screen_w
    sx, sy = guarded[0]
    if lo <= sx <= hi:
        return guarded, False
    safe_x = round(rng.uniform(lo, hi))
    return _translate_path(guarded, (safe_x, sy), screen_w, screen_h), True


_TOUCH_DEPARTURE_H = (0.032, 0.045)


def _minimum_controlled_travel(screen_h: int) -> int:
    """Conservative host clearance, shared with the existing drag departure.

    This is not a queried Android touch-slop value or proof of content movement.
    """
    return max(1, math.ceil(_TOUCH_DEPARTURE_H[0] * screen_h))


def _touch_move_path(
    path: Sequence[Sequence[int]], screen_h: int, *, rng=None
) -> list[list[int]]:
    """Return move points whose first event immediately clears Android's touch-slop.

    The first displacement varies, and is injected without a preceding sleep: this keeps the
    contact from being classified as a long-press without settling on a fixed departure.
    """
    points = [list(point) for point in path]
    if len(points) < 2:
        return points[1:]
    rng = rng or random
    sx, sy = points[0]
    ex, ey = points[-1]
    total = math.hypot(ex - sx, ey - sy)
    if total <= 0:
        return points[1:]
    exit_distance = min(total, rng.uniform(*_TOUCH_DEPARTURE_H) * screen_h)
    ratio = exit_distance / total
    first = [round(sx + (ex - sx) * ratio), round(sy + (ey - sy) * ratio)]
    moves = [first]
    for point in points[1:]:
        if math.hypot(point[0] - sx, point[1] - sy) > exit_distance * 1.05:
            moves.append(point)
    if moves[-1] != points[-1]:
        moves.append(points[-1])
    return moves


# Once the whole path is in the device's hands, the DEVICE owns the cadence. The per-event cost
# is a property of the phone and sits well above the library's nominal sleep, so the value below
# is only a SEED: `_step_cost` learns the real one from the first gesture and keeps it current.
#
# The two constants must not be conflated. `_U2_STEP_QUANTUM` is the library's own arithmetic for
# deriving a step count — a fixed property, never a measurement. `_DEVICE_STEP_SEED` is the
# starting guess at what a step actually COSTS, deliberately higher, so the error is bounded on
# the first gesture of a session before the measurement takes over.
_U2_STEP_QUANTUM = 0.005
_DEVICE_STEP_SEED = 0.012
_STEP_COST_ATTR = "_taktik_device_step_s"
# Floor just under the 5 ms sleep UiAutomator always performs; ceiling generous enough for a slow
# phone while still rejecting a reading polluted by an unrelated stall (an app freeze, a GC pause).
_STEP_COST_BOUNDS = (0.0045, 0.060)


def _step_cost(raw) -> float:
    """Seconds the device really spends per injected move, learned per device."""
    try:
        value = float(getattr(raw, _STEP_COST_ATTR))
    except (AttributeError, TypeError, ValueError):
        return _DEVICE_STEP_SEED
    return value


def _observe_step_cost(raw, seconds_per_move: float) -> None:
    """Fold a measurement into the per-device estimate.

    The first reading is taken as-is rather than blended: from the nominal seed, a moving average
    would need many gestures to reach the real cost and every gesture until then would run long.
    Later readings are smoothed, so one slow call cannot swing the pacing.
    """
    if not (seconds_per_move > 0):
        return
    low, high = _STEP_COST_BOUNDS
    previous = getattr(raw, _STEP_COST_ATTR, None)
    blended = (
        seconds_per_move
        if previous is None
        else previous * 0.7 + seconds_per_move * 0.3
    )
    try:
        setattr(raw, _STEP_COST_ATTR, min(max(blended, low), high))
    except Exception:  # noqa: BLE001, S110 - Refused calibration caching keeps the nominal seed.
        pass


# `UiDevice.swipe(Point[], segmentSteps)` injects `segmentSteps - 1` moves per segment: at 1 it
# injects NONE and the gesture degrades to a bare down/up pair — a TAP. 2 gives exactly one move
# per segment, so every injected position is one of ours and none is interpolated by the device.
_DEVICE_SEGMENT_STEPS = 2
_DEVICE_MAX_POINTS = 400
_RELEASE_HOLD_S = 0.15


# A hand keeping contact with the glass while it drags: roughly 0.8-3.2 k px/s. `_long_drag` already
# derives its duration from an explicit 1500-2200 px/s band; this is the wider envelope around it.
_CONTROLLED_VEL_RANGE = (800.0, 3200.0)
# The long continuous drag's own band (`_long_drag`, and a drag between two given points that is
# not handed a duration): inside the envelope above, away from both of its edges.
_LONG_DRAG_VEL_RANGE = (1500.0, 2200.0)


def _controlled_duration(
    duration: float, distance_px: float, speed: float = 1.0, redraw=None, rng=None
) -> float:
    """Keep a controlled gesture's implied velocity inside the human accompanied-drag band.

    `sample_swipe` takes its duration from a randomly chosen REAL swipe and only rescales it by
    ±40% for distance, so it is close to independent of how far we ask the finger to travel: the
    same 0.62h request came out anywhere between 169 ms (8000 px/s — a flick, not a drag) and
    850 ms (1600 px/s). Sampling stays the source of variability; the two tails a hand cannot
    produce while staying on the glass are drawn again with `redraw` (a fresh sampled duration),
    not trimmed onto the band's edge -- trimming put half the long drags at exactly 3200 px/s.
    Without `redraw`, or when no redraw fits, the duration comes from a strip beside the edge
    the draws were missing. The band scales with `velocity_scale` so a caller asking for a
    brisker gesture still gets one.
    """
    if distance_px <= 0:
        return duration
    lo, hi = _CONTROLLED_VEL_RANGE[0] * speed, _CONTROLLED_VEL_RANGE[1] * speed
    shortest, longest = distance_px / hi, distance_px / lo
    return sample_within(
        redraw or (lambda: duration),
        shortest,
        longest,
        rng=rng,
        first=duration,
        max_tries=32 if redraw else 0,
        edge_band=0.10 * (longest - shortest),
    )


def _fling_total_duration(dy: float, *, rng=None) -> float:
    """Total duration of the legacy curved fling: dy over a release velocity of 2800-3800 px/s,
    kept in 0.06-0.24 s by drawing the velocity again. A flick too short (or too long) for any
    velocity of the band lands in a narrow strip beside the limit instead of on it."""
    return sample_within(
        lambda: dy / (rng or random).uniform(2800, 3800),
        0.06,
        0.24,
        rng=rng,
        edge_band=0.02,
    )


def _flick_duration(dy: float, vel_range: tuple[float, float], *, rng=None) -> float:
    """Duration of a decisive flick: dy over a release velocity drawn from `vel_range`.

    The floor (45 ms, enough steps for uiautomator2 to inject a real move) and the ceiling
    (110 ms, still a fling) are not piled on: a velocity that misses is drawn again. Most feed
    flicks are too short for any velocity of the band to reach the floor; those take a duration
    in the 45-75 ms strip above it, as they already did."""
    return sample_within(
        lambda: dy / (rng or random).uniform(*vel_range),
        0.045,
        0.11,
        rng=rng,
        edge_band=(0.030, 0.015),
    )


def _drag_duration(dy: float, vel_range: tuple[float, float], *, rng=None) -> float:
    """Duration of a long continuous drag: dy over a velocity drawn from `vel_range`, in
    0.40-0.85 s. A long drag near the top of the band draws its velocity again rather than
    lasting exactly 0.85 s -- which nine drags in ten of 0.75h did."""
    return sample_within(
        lambda: dy / (rng or random).uniform(*vel_range),
        0.40,
        0.85,
        rng=rng,
        edge_band=0.06,
    )


def _min_jerk(u: float) -> float:
    """Fraction of the distance covered at normalised time `u`, on the minimum-jerk law.

    The standard model of human point-to-point movement: bell-shaped velocity, at rest at both
    ends. It buys a drag the two properties we need — it lifts at near-zero velocity, so the
    widget settles where the finger stopped, and it needs no start teleport, because closely
    spaced points clear touch slop well before the long-press timeout.
    """
    return u * u * u * (10.0 + u * (-15.0 + 6.0 * u))


def _resample_by_time(
    path: Sequence[Sequence[int]],
    n_out: int,
    screen_w: int,
    *,
    easing=_min_jerk,
    rng=None,
) -> list[list[int]]:
    """Resample a polyline into `n_out` positions equally spaced in TIME, not in distance.

    The device spends the same time on every segment handed to it, so the SPACING of these points
    *is* the velocity profile: bunched means slow, spread means fast. It is the only way a shaped
    gesture survives the trip to the phone — paced from the host, transport jitter erases the
    profile and the device sees a near-uniform staircase whatever was computed.
    """
    pts = [(float(p[0]), float(p[1])) for p in path]
    if len(pts) < 2 or n_out < 2:
        return [[round(x), round(y)] for x, y in pts]
    rng = rng or random

    cum = [0.0]
    for a, b in itertools.pairwise(pts):
        cum.append(cum[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    total = cum[-1]
    if total <= 0:
        return [[round(x), round(y)] for x, y in pts]

    # Physiological tremor: ONE slow bow across the gesture, never per-point noise. White noise at
    # Per-point noise would inject velocity error into the slow end phase, which is exactly what
    # a sheet reads to decide whether to fling. A low-frequency wobble leaves the profile intact.
    amp = 0.0015 * max(1, screen_w)
    freq = rng.uniform(1.2, 2.6)
    phase = rng.uniform(0.0, 2.0 * math.pi)

    out: list[list[int]] = []
    seg = 0
    for i in range(n_out):
        u = i / (n_out - 1)
        target = min(max(easing(u), 0.0), 1.0) * total
        while seg < len(cum) - 2 and cum[seg + 1] < target:
            seg += 1
        span = cum[seg + 1] - cum[seg]
        t = 0.0 if span <= 0 else (target - cum[seg]) / span
        (ax, ay), (bx, by) = pts[seg], pts[seg + 1]
        x, y = ax + (bx - ax) * t, ay + (by - ay) * t
        dx, dy = bx - ax, by - ay
        norm = math.hypot(dx, dy) or 1.0
        # Envelope vanishes at both ends so the requested endpoints stay exact — callers aim at a
        # grab bar or a guarded start zone and must land on it.
        wobble = (
            amp * math.sin(freq * 2.0 * math.pi * u + phase) * math.sin(math.pi * u)
        )
        out.append([round(x - dy / norm * wobble), round(y + dx / norm * wobble)])
    out[0] = [round(pts[0][0]), round(pts[0][1])]
    out[-1] = [round(pts[-1][0]), round(pts[-1][1])]
    return out


def _scaled_range(value_range, factor: float) -> tuple[float, float]:
    low, high = value_range
    return float(low) * factor, float(high) * factor


def _requested(distance_px: float | None) -> int | None:
    """The travel a gesture was asked for, next to the one it covered (`distance_px`)."""
    return None if distance_px is None else round(abs(distance_px))


class GestureMixin:
    """Mixin of humanized scroll/drag/flick primitives. Host must expose `self.device`,
    `self.screen_width`, `self.screen_height`, `self.logger`."""

    _interaction_rng: RandomSource = random

    def _interaction_sleep(self, seconds):
        time.sleep(seconds)

    def _interaction_clock(self):
        return time.perf_counter()

    # What the host gives this mixin, like the fields of a TypeScript interface.
    device: Any  # a device facade: the raw uiautomator2 device in `_device`, and `swipe_coordinates`
    screen_width: int
    screen_height: int
    logger: Any  # a loguru logger, or any object with `debug` and `error`

    @staticmethod
    def _fling_total(path) -> float:
        """Total fling duration giving a CONSISTENT release velocity (~2800-3800 px/s) so the coast
        is proportional to the flick distance — instead of the wildly variable coast a fixed random
        duration produced. Used by the legacy `_human_swipe` profile."""
        dy = abs(path[-1][1] - path[0][1]) or 1
        return _fling_total_duration(dy)

    def _report_gesture(
        self,
        action: str,
        direction: str,
        start: Sequence[float],
        end: Sequence[float],
        duration: float,
        **detail,
    ) -> None:
        """One journal line and one step metric per gesture: where the finger went down, where it
        lifted, how long it took. A tap writes its point (`human_tap_at`); a scroll wrote only the
        metric, which reaches stdout only when a bridge has wired a telemetry sink."""
        (sx, sy), (ex, ey) = start, end
        self.logger.debug(
            f"Gesture {action} {direction}: ({int(sx)}, {int(sy)}) -> ({int(ex)}, {int(ey)}) "
            f"in {round(duration * 1000)} ms"
        )
        emit_step("scroll", action=action, target=direction, **detail)

    def _human_swipe(
        self,
        direction: str = "up",
        distance_px: float | None = None,
        start_band: tuple | None = None,
        controlled: bool = False,
        guard_start: bool = False,
        velocity_scale: float = 1.0,
        bounds: tuple | None = None,
    ) -> bool:
        """Curved multi-point swipe via `swipe_points` (or the raw touch API when `controlled`).
        Kept for callers that want a sampled curve; the decisive feed advance uses `_strong_flick`.

        NB: `swipe_points` interpolates at constant average velocity and our ease-out makes the
        final segment the slowest, so it does NOT trigger a real fling (the content tracks the
        finger ~1:1). For a true coast use `_strong_flick`."""
        try:
            minimum = _minimum_controlled_travel(self.screen_height)
            if (
                controlled
                and distance_px is not None
                and (not math.isfinite(distance_px) or abs(distance_px) < minimum)
            ):
                raise ValueError(
                    "Requested travel is below the minimum controlled drag or nonfinite."
                )
            l, t, r, b = bounds or (
                0,
                0,
                int(self.screen_width),
                int(self.screen_height),
            )

            def sample():
                path, duration = sample_swipe(
                    r - l,
                    b - t,
                    direction=direction,
                    distance_px=distance_px,
                    start_band=start_band,
                    # Controlled 1:1 gestures often need half to two-thirds of a screen. The
                    # historical 0.34h cap was tuned for the coasting curve and silently shortened
                    # grid/retry drags.
                    dist_cap_h=FULL_REACH_H if controlled else 0.34,
                    rng=self._interaction_rng,
                    # An explicit controlled request can protect an anchor shorter than the
                    # calibrated swipe floor. Its caller verifies the actual requested reach.
                    dist_floor_h=0.0
                    if controlled and distance_px is not None
                    else SWIPE_FLOOR_H,
                )
                return [[x + l, y + t] for x, y in path], duration

            path, duration = sample()
            path = self._prepare_gesture_path(path, guard_start=guard_start)
            if (
                controlled
                and distance_px is not None
                and abs(path[-1][1] - path[0][1]) < minimum
            ):
                raise ValueError("Sampled path is below the minimum controlled drag.")
            speed = min(1.50, max(0.60, float(velocity_scale)))
            duration = duration / speed
            if controlled:
                # A controlled gesture tracks the finger, so its duration must be coherent with the
                # distance it is asked to cover. The fling branch below overrides the duration with
                # `_fling_total` and never needed this. A duration out of the band is replaced by
                # the duration of another sampled swipe for the same request.
                duration = _controlled_duration(
                    duration,
                    abs(path[-1][1] - path[0][1]),
                    speed,
                    redraw=lambda: sample()[1] / speed,
                    rng=self._interaction_rng,
                )
            n_seg = max(1, len(path) - 1)
            raw = getattr(self.device, "_device", None)

            # Controlled = the content must track the finger 1:1, so the path is paced ON the
            # device. Uncontrolled already goes down in one call as a fling profile.
            executed = bool(controlled) and self._execute_device_path(
                raw, path, duration
            )
            if controlled and not executed:
                touch = self._touch_api(raw)
                if touch is not None:
                    self._execute_touch_path(touch, path, duration)
                    executed = True
            if not executed:
                if raw is not None and hasattr(raw, "swipe_points"):
                    # swipe_points `duration` is injected PER SEGMENT (total = duration × segments).
                    total = duration if controlled else self._fling_total(path)
                    raw.swipe_points(path, total / n_seg)
                else:
                    self.device.swipe_coordinates(
                        path[0][0],
                        path[0][1],
                        path[-1][0],
                        path[-1][1],
                        duration if controlled else self._fling_total(path),
                    )
            self._report_gesture(
                "curve",
                direction,
                path[0],
                path[-1],
                duration if controlled else self._fling_total(path),
                requested_px=_requested(distance_px),
                distance_px=int(abs(path[-1][1] - path[0][1])),
                points=len(path),
                controlled=controlled,
                velocity_scale=round(speed, 3),
                paced=(getattr(self, "_last_gesture_injection", None) or {}).get(
                    "mode"
                ),
            )
            self._interaction_sleep(0.1)
            return True
        except Exception as e:  # noqa: BLE001 - Legacy gesture API returns failure for backend errors.
            self.logger.error(f"Error in human swipe ({direction}): {e}")
            return False

    def _strong_flick(
        self,
        direction: str = "up",
        distance_px: float | None = None,
        vel_range: tuple = (9000.0, 13000.0),
        guard_start: bool = False,
        velocity_scale: float = 1.0,
        bounds: tuple | None = None,
        dist_cap_h: float = 0.45,
    ) -> bool:
        """A decisive fast FLICK that triggers a REAL Android fling so the content COASTS well past
        the finger (~2.5-4x the finger distance) — one gesture reveals a whole post.

        Why it coasts where `_human_swipe` did not: a straight 2-endpoint `raw.swipe(sx,sy,ex,ey,
        short_duration)` keeps a high, constant velocity sustained INTO the lift (u2 maps
        duration→steps=int(dur*200) at 5ms each), so a very short duration over a long distance is a
        true fling. Geometry (start point, drift cap, edge clamps incl. the bottom-nav guard) is
        still sampled from real data; only the execution is the high-velocity straight line.
        `vel_range` is the release velocity in px/s (Lab-calibrated; far above the fling floor)."""
        try:
            l, t, r, b = bounds or (
                0,
                0,
                int(self.screen_width),
                int(self.screen_height),
            )
            path, _ = sample_swipe(
                r - l,
                b - t,
                direction=direction,
                distance_px=distance_px,
                dist_cap_h=dist_cap_h,
                rng=self._interaction_rng,
            )
            path = [[x + l, y + t] for x, y in path]
            path = self._prepare_gesture_path(path, guard_start=guard_start)
            (sx, sy), (ex, ey) = path[0], path[-1]
            dy = abs(ey - sy) or 1
            speed = min(1.50, max(0.50, float(velocity_scale)))
            scaled_vel_range = _scaled_range(vel_range, speed)
            # On a video feed most flicks are short, so a hard floor would turn the duration into
            # a constant: see `_flick_duration`. The sampled range still lifts with enough
            # velocity to fling.
            duration = _flick_duration(dy, scaled_vel_range, rng=self._interaction_rng)
            raw = getattr(self.device, "_device", None)
            if raw is not None and hasattr(raw, "swipe"):
                raw.swipe(sx, sy, ex, ey, duration=duration)
            else:
                self.device.swipe_coordinates(sx, sy, ex, ey, duration)
            self._report_gesture(
                "flick",
                direction,
                (sx, sy),
                (ex, ey),
                duration,
                requested_px=_requested(distance_px),
                distance_px=int(dy),
                duration_ms=round(duration * 1000),
                velocity_scale=round(speed, 3),
            )
            self._interaction_sleep(0.05)
            return True
        except Exception as e:  # noqa: BLE001 - Legacy gesture API returns failure for backend errors.
            self.logger.error(f"Error in strong flick ({direction}): {e}")
            return False

    def _long_drag(
        self,
        direction: str = "up",
        distance_px: float | None = None,
        vel_range: tuple = _LONG_DRAG_VEL_RANGE,
        start_point: tuple[int, int] | None = None,
        guard_start: bool = False,
        velocity_scale: float = 1.0,
    ) -> bool:
        """A long CONTINUOUS finger-down drag ("keep the finger on the screen and push"). It tracks
        the finger 1:1 and lifts at ~zero velocity (no fling, no coast), landing exactly where the
        finger stops. Starts LOW (but clear of the bottom nav bar) so it has room to travel ~0.8h
        upward. Executed as low-level touch events whose first move clears touch-slop immediately;
        falls back to `swipe_points`, then to a plain swipe."""
        try:
            h = int(self.screen_height)
            target = (
                distance_px
                if distance_px is not None
                else self._interaction_rng.uniform(0.78, 0.90) * h
            )
            # Start band kept above the bottom navigation bar: a touch-down on a tab opens it
            # instead of scrolling. The band still leaves the drag room to travel upward.
            path, _ = sample_swipe(
                int(self.screen_width),
                h,
                direction=direction,
                distance_px=target,
                start_band=(0.78 * h, 0.85 * h),
                dist_cap_h=FULL_REACH_H,
                rng=self._interaction_rng,
            )
            path = self._prepare_gesture_path(
                path, start_point=start_point, guard_start=guard_start
            )
            (sx, sy), (ex, ey) = path[0], path[-1]
            dy = abs(ey - sy) or 1
            speed = min(1.50, max(0.50, float(velocity_scale)))
            scaled_vel_range = _scaled_range(vel_range, speed)
            duration = _drag_duration(dy, scaled_vel_range, rng=self._interaction_rng)
            raw = getattr(self.device, "_device", None)
            if not self._execute_device_path(raw, path, duration):
                touch = self._touch_api(raw)
                if touch is not None:
                    self._execute_touch_path(touch, path, duration)
                elif raw is not None and hasattr(raw, "swipe_points"):
                    raw.swipe_points(path, duration / max(1, len(path) - 1))
                else:
                    self.device.swipe_coordinates(sx, sy, ex, ey, duration)
            self._report_gesture(
                "drag",
                direction,
                (sx, sy),
                (ex, ey),
                duration,
                requested_px=_requested(target),
                distance_px=int(dy),
                duration_ms=round(duration * 1000),
                velocity_scale=round(speed, 3),
                paced=(getattr(self, "_last_gesture_injection", None) or {}).get(
                    "mode"
                ),
            )
            self._interaction_sleep(0.08)
            return True
        except Exception as e:  # noqa: BLE001 - Legacy gesture API returns failure for backend errors.
            self.logger.error(f"Error in long drag ({direction}): {e}")
            return False

    @staticmethod
    def _touch_api(raw):
        """Return a complete u2 low-level touch API, or None so callers use their fallback."""
        if raw is None:
            return None
        try:
            touch = getattr(raw, "touch", None)
        except Exception:  # noqa: BLE001 - Optional backend properties can fail during discovery.
            return None
        if touch is None or not all(
            hasattr(touch, name) for name in ("down", "move", "up", "sleep")
        ):
            return None
        return touch

    def _execute_device_path(
        self, raw, path: Sequence[Sequence[int]], duration: float
    ) -> bool:
        """Hand the whole gesture to the DEVICE in ONE round trip and let it pace itself.

        Returns False when the device exposes no usable entry point, so callers keep their
        fallback. This is the default path for every gesture that must track the finger 1:1.

        Why not the per-event touch API: every event is a round trip over the automation bridge,
        and the cheapest call in the API costs the same, so the cost is the bridge and not the
        method. Six or seven of them *are* the whole gesture, which leaves the finger position
        updating an order of magnitude slower than a real finger reports, and the content advancing
        in visible teleports. Sent as one path, the transport leaves the loop.

        The event count comes from the device's MEASURED cost per move, not from the library's
        nominal sleep. The real cost is far higher — injecting the event
        dominates the nominal sleep, so a path sized for the nominal value runs long. The
        injection rate is capped by the phone whatever we do; what we control is the DURATION, and
        honouring it is what keeps the sampled velocity meaningful.
        """
        if raw is None:
            return False
        step_cost = _step_cost(raw)
        # A slow final point alone leaves fast movement in Android's velocity history.
        # Size the stationary tail by the mandatory device sleep, not a stale cadence estimate.
        release_moves = math.ceil(_RELEASE_HOLD_S / _U2_STEP_QUANTUM)
        n_events = max(
            2,
            min(
                _DEVICE_MAX_POINTS - 1 - release_moves,
                round(max(duration, 0.02) / step_cost),
            ),
        )
        points = _resample_by_time(
            path, n_events + 1, int(self.screen_width), rng=self._interaction_rng
        )
        points.extend([points[-1][:] for _ in range(release_moves)])
        n_seg = len(points) - 1
        moves = n_seg * (_DEVICE_SEGMENT_STEPS - 1)
        info = {
            "mode": "device",
            "events": moves,
            "rpc_calls": 1,
            "step_cost_ms": round(step_cost * 1000, 1),
            "planned_ms": round(moves * step_cost * 1000),
            "release_hold_min_ms": round(_RELEASE_HOLD_S * 1000),
            "planned_hz": round(1.0 / step_cost),
        }
        started = self._interaction_clock()
        try:
            jsonrpc = getattr(raw, "jsonrpc", None)
            if jsonrpc is not None and hasattr(jsonrpc, "swipePoints"):
                flat: list[int] = []
                for x, y in points:
                    flat.extend((int(x), int(y)))
                jsonrpc.swipePoints(flat, _DEVICE_SEGMENT_STEPS)
            elif hasattr(raw, "swipe_points"):
                # u2's OWN arithmetic, not the measured cost: it derives the step count as
                # int(per_segment_duration / 0.005). Aim at the middle of the bucket so float error
                # can never round it down to 1 — at 1 the device injects no move at all and the
                # drag becomes a tap.
                raw.swipe_points(
                    points, (_DEVICE_SEGMENT_STEPS + 0.5) * _U2_STEP_QUANTUM
                )
            else:
                return False
        except Exception as exc:  # noqa: BLE001 - Retain the legacy transport fallback.
            self.logger.debug(
                f"device-paced path unavailable ({exc}); falling back to RPC pacing"
            )
            return False
        elapsed = self._interaction_clock() - started
        # One round trip is in there too; charging it to the events would inflate the estimate on
        # short gestures, so subtract it before dividing.
        if moves:
            _observe_step_cost(raw, max(elapsed - 0.063, 0.0) / moves)
        info["measured_ms"] = round(elapsed * 1000)
        self._last_gesture_injection = info
        return True

    def _execute_touch_path(
        self, touch, path: Sequence[Sequence[int]], duration: float
    ) -> None:
        """Inject DOWN -> immediate MOVE -> paced path -> near-zero-velocity UP.

        FALLBACK ONLY — `_execute_device_path` is the normal route. Every event here costs a
        round trip, so this path is far slower than requested. Kept because it is the one that
        works when the device exposes no path-based entry point.
        """
        sx, sy = path[0]
        moves = _touch_move_path(path, int(self.screen_height))
        if not moves:
            return
        per_move = duration / max(1, len(moves))
        self._last_gesture_injection = {
            "mode": "rpc",
            "events": len(moves),
            "rpc_calls": len(moves) + 2,
            "planned_ms": round(duration * 1000),
            "planned_hz": round(len(moves) / max(duration, 1e-3)),
        }
        last_x, last_y = sx, sy
        down_sent = False
        try:
            touch.down(sx, sy)
            down_sent = True
            # Deliberately no sleep here: leave touch-slop before Android's longPressTimeout.
            for x, y in moves:
                touch.move(x, y)
                last_x, last_y = x, y
                touch.sleep(per_move)
            touch.sleep(_RELEASE_HOLD_S)
            touch.up(path[-1][0], path[-1][1])
            down_sent = False
        finally:
            if down_sent:
                try:
                    touch.up(last_x, last_y)
                except Exception:  # noqa: BLE001, S110 - Preserve the original failure if cleanup fails.
                    pass

    def _host_hook(self, name: str) -> Callable[[], Any] | None:
        """An optional hook of the host; what it answers is the host's to type."""
        hook = getattr(self, name, None)
        return hook if callable(hook) else None

    def _prepare_gesture_path(
        self,
        path: Sequence[Sequence[int]],
        start_point: tuple[int, int] | None = None,
        guard_start: bool = False,
    ) -> list[list[int]]:
        """Apply an optional requested start, then the platform-owned interactive-zone guard."""
        screen_w, screen_h = int(self.screen_width), int(self.screen_height)
        sampled_start = tuple(path[0])
        prepared = [list(point) for point in path]
        if start_point is not None:
            prepared = _translate_path(prepared, start_point, screen_w, screen_h)
        requested_start = tuple(prepared[0])
        source = "none"

        provider = self._host_hook("_gesture_start_exclusion_bounds")
        if guard_start and provider is not None:
            try:
                bounds = provider()
            except Exception as exc:  # noqa: BLE001 - An optional bounds provider can be unavailable.
                bounds = None
                try:
                    self.logger.debug(f"gesture start bounds unavailable: {exc}")
                except Exception:  # noqa: BLE001, S110 - A diagnostic logger must not disable the fallback.
                    pass
            if bounds is None:
                fallback_provider = self._host_hook("_gesture_fallback_safe_x_band")
                if fallback_provider is not None:
                    prepared, _ = _move_path_into_x_band(
                        prepared, screen_w, screen_h, fallback_provider()
                    )
                    source = "fallback_band"
            else:
                prepared, outcome = _relocate_path_outside_bounds(
                    prepared, screen_w, screen_h, bounds
                )
                if outcome == "blocked":
                    self.logger.warning(
                        f"gesture touch-down {requested_start} lies on a control and no free gap "
                        "of its row holds the curve: it stays there"
                    )
                if bounds:
                    source = {
                        "moved": "ui_bounds",
                        "clear": "ui_bounds_clear",
                        "blocked": "ui_bounds_blocked",
                    }[outcome]

        final_start = tuple(prepared[0])
        self._last_gesture_start = {
            "sampled": sampled_start,
            "requested": requested_start,
            "final": final_start,
            "adjusted": final_start != requested_start,
            "source": source,
        }
        return prepared

    def _human_horizontal_swipe(
        self,
        direction: str = "left",
        distance_ratio: float = 0.6,
        y_ratio: float | None = None,
        bounds: _Bounds | None = None,
        distance_scale: float = 1.0,
        velocity_scale: float = 1.0,
    ) -> bool:
        """Humanized HORIZONTAL swipe (carousels, story-advance, story/highlight trays).
        `sample_swipe` is vertical-only (it hard-caps horizontal drift so a feed scroll never reads
        as a story-camera swipe), so horizontal motion needs its own profile: a varied start point
        (never dead-centre), a small vertical wobble, and a varied duration — instead of a
        fixed-coordinate robotic swipe. `direction="left"` = finger moves left → next slide;
        `"right"` = previous. `y_ratio` pins the swipe row (e.g. a top story tray at ~0.17h) when the
        target is not mid-screen; default samples the mid band so a generic carousel still varies."""
        try:
            w, h = int(self.screen_width), int(self.screen_height)
            reach = min(1.25, max(0.75, float(distance_scale)))
            speed = min(1.50, max(0.60, float(velocity_scale)))
            if bounds is not None:
                left, top, right, bottom = (int(value) for value in bounds)
                left, right = max(0, left), min(w, right)
                top, bottom = max(0, top), min(h, bottom)
                if right <= left or bottom <= top:
                    raise ValueError(f"invalid horizontal swipe bounds: {bounds}")
                local_w, local_h = right - left, bottom - top
                sy = (top + bottom) / 2 + local_h * self._interaction_rng.uniform(
                    -0.025, 0.025
                )
                ey = sy + min(0.02 * h, 0.04 * local_h) * self._interaction_rng.uniform(
                    -1.0, 1.0
                )
                span, x0 = local_w, left
                if direction == "left":
                    start_band = (0.78, 0.86)
                else:
                    start_band = (0.14, 0.22)
            else:
                base_y = (
                    y_ratio
                    if y_ratio is not None
                    else self._interaction_rng.uniform(0.42, 0.58)
                )
                sy = h * base_y
                ey = sy + h * self._interaction_rng.uniform(
                    -0.02, 0.02
                )  # slight vertical wobble
                span, x0 = w, 0
                if direction == "left":
                    start_band = (0.78, 0.88)
                else:
                    start_band = (0.12, 0.22)
            sign = -1.0 if direction == "left" else 1.0
            nominal = span * distance_ratio * reach
            # The travel is drawn before the start, as it always was, so a seeded run replays.
            dist = nominal * self._interaction_rng.uniform(0.9, 1.05)
            sx = x0 + span * self._interaction_rng.uniform(*start_band)
            # The end stays 5% inside the zone. A travel that would cross it is drawn again, so
            # a long reach does not lift every swipe on the same column.
            ex = sample_within(
                lambda: sx + sign * nominal * self._interaction_rng.uniform(0.9, 1.05),
                x0 + 0.05 * span,
                x0 + 0.95 * span,
                rng=self._interaction_rng,
                first=sx + sign * dist,
                edge_band=0.04 * span,
            )
            duration = sample_within(
                lambda: self._interaction_rng.uniform(0.22, 0.38) / speed,
                0.16,
                0.50,
                rng=self._interaction_rng,
                edge_band=0.04,
            )
            raw = getattr(self.device, "_device", None)
            if raw is not None and hasattr(raw, "swipe"):
                raw.swipe(int(sx), int(sy), int(ex), int(ey), duration=duration)
            else:
                self.device.swipe_coordinates(
                    int(sx), int(sy), int(ex), int(ey), duration
                )
            self._report_gesture(
                "hswipe",
                direction,
                (sx, sy),
                (ex, ey),
                duration,
                distance_px=int(abs(ex - sx)),
                duration_ms=round(duration * 1000),
                distance_scale=round(reach, 3),
                velocity_scale=round(speed, 3),
            )
            self._interaction_sleep(0.05)
            return True
        except Exception as e:  # noqa: BLE001 - Legacy gesture API returns failure for backend errors.
            self.logger.error(f"Error in horizontal swipe ({direction}): {e}")
            return False


# =============================================================================
# Module-level humanized scroll for call-sites that hold a BARE uiautomator2
# device (no device facade). Same single engine as `GestureMixin` /
# `BaseDeviceFacade.human_scroll` — a thin adapter lets the bare device satisfy
# the mixin's host contract, so there is still ONE humanization source.
# =============================================================================

_PAGE_TO_GESTURE = {"down": "up", "up": "down"}


class _RawDeviceAdapter:
    """Wraps a bare uiautomator2 device so it looks like a device facade to `GestureMixin`
    (which reaches `self.device._device` for the raw API and `self.device.swipe_coordinates`)."""

    def __init__(self, raw):
        self._device = raw

    def swipe_coordinates(self, x1, y1, x2, y2, duration: float = 0.5):
        self._device.swipe(x1, y1, x2, y2, duration=duration)


class _RawGestureHost(GestureMixin):
    pass


def _raw_host(device, logger=None) -> _RawGestureHost:
    """Build a GestureMixin host from EITHER a device facade (already exposes `_device` +
    `swipe_coordinates`) OR a bare uiautomator2 device (wrapped in the adapter) — so the raw
    helpers are safe to call whatever device type a surface happens to hold."""
    host = _RawGestureHost()
    if hasattr(device, "swipe_coordinates") and hasattr(device, "_device"):
        host.device = device  # a device facade
    else:
        host.device = _RawDeviceAdapter(device)  # a bare u2 device
    host.logger = logger or _gesture_logger
    w, h = screen_size_of(device)
    host.screen_width, host.screen_height = int(w), int(h)
    return host


def human_scroll_raw(
    raw_device,
    direction: str = "down",
    distance_ratio: float | None = None,
    coast: bool = False,
    logger=None,
    precise: bool = False,
) -> bool:
    """Humanized VERTICAL scroll for a bare u2 device. `direction='down'` advances (reveals the
    NEXT content), `'up'` goes back. `coast=True` flings. Mirrors `device.human_scroll`.

    Without `precise`, the curve is the sampled flick envelope: its travel is CAPPED at 34% of the
    screen whatever `distance_ratio` asks (measured 2026-09-24: 0.4 and 0.8 both moved about 3 rows
    of a follow list). `precise=True` is the controlled 1:1 drag that covers the distance asked, up
    to 95% of the screen, for a reader that must advance a known amount (a list read page by page).
    """
    host = _raw_host(raw_device, logger)
    g_dir = _PAGE_TO_GESTURE.get(direction, "up")
    distance_px = (distance_ratio * host.screen_height) if distance_ratio else None
    if coast:
        return host._strong_flick(direction=g_dir, distance_px=distance_px)
    return host._human_swipe(
        direction=g_dir, distance_px=distance_px, controlled=precise
    )


def human_hswipe_raw(
    raw_device,
    direction: str = "left",
    distance_ratio: float = 0.6,
    y_ratio: float | None = None,
    logger=None,
    distance_scale: float = 1.0,
    velocity_scale: float = 1.0,
) -> bool:
    """Humanized HORIZONTAL swipe for a bare u2 device. `direction='left'` reveals the NEXT slide,
    `'right'` the previous. Mirrors `device.human_hswipe`."""
    return _raw_host(raw_device, logger)._human_horizontal_swipe(
        direction,
        distance_ratio,
        y_ratio=y_ratio,
        distance_scale=distance_scale,
        velocity_scale=velocity_scale,
    )


def human_drag_between_raw(
    raw_device,
    start: tuple[int, int],
    end: tuple[int, int],
    duration: float | None = None,
    logger=None,
) -> bool:
    """Continuous finger-down drag from `start` to `end` that TRACKS the finger 1:1 and lifts at
    near-zero velocity — press, hold, accompany, release.

    Distinct from a swipe on purpose. `swipe_coordinates` sends a coarse down/move/up: Android
    reads it as a FLING and lets the widget settle wherever its own velocity thresholds say, which
    on a bottom sheet means dropping exactly one state (expanded -> collapsed) however far the
    gesture travelled. A drag that stays down and reports many intermediate positions carries the
    sheet with it, so at release the sheet is already at the bottom and settles closed.

    Endpoints are given, not sampled: callers here are aiming at a grab bar or a sheet's content,
    not scrolling a page. `_long_drag` owns the sampled-endpoint case.

    Without a `duration`, it is drawn like `_long_drag`'s: the distance over a hand's dragging
    speed, 0.40-0.85 s. A fixed duration is a different speed on every screen height: the same
    0.6 s carried a sheet's grab bar to the bottom of a 2160 px screen at 3260 px/s, past what a
    hand does while it stays on the glass.
    """
    host = _raw_host(raw_device, logger)
    sx, sy = int(start[0]), int(start[1])
    ex, ey = int(end[0]), int(end[1])
    if duration is None:
        duration = _drag_duration(
            math.hypot(ex - sx, ey - sy) or 1, _LONG_DRAG_VEL_RANGE
        )

    raw = getattr(host.device, "_device", None) or raw_device
    try:
        # The endpoints ARE the intent; the device-paced executor resamples them into a minimum-jerk
        # profile at 5 ms/point, so the widget sees a tracked finger and not a jump.
        if not host._execute_device_path(raw, [[sx, sy], [ex, ey]], duration):
            # RPC-paced fallback injects one event per point, so hand it a pre-densified path.
            steps = max(12, min(32, abs(ey - sy) // 40))
            path = [
                [
                    round(sx + (ex - sx) * (i / steps)),
                    round(sy + (ey - sy) * (i / steps)),
                ]
                for i in range(steps + 1)
            ]
            touch = host._touch_api(raw)
            if touch is not None:
                host._execute_touch_path(touch, path, duration)
            elif hasattr(raw, "swipe_points"):
                raw.swipe_points(path, duration / max(1, len(path) - 1))
            else:
                host.device.swipe_coordinates(sx, sy, ex, ey, duration)
        injection = getattr(host, "_last_gesture_injection", None) or {}
        host._report_gesture(
            "drag",
            "down" if ey > sy else "up",
            (sx, sy),
            (ex, ey),
            duration,
            distance_px=int(abs(ey - sy)),
            duration_ms=round(duration * 1000),
            points=injection.get("events"),
            paced=injection.get("mode"),
        )
        return True
    except Exception as exc:  # noqa: BLE001 - Legacy gesture API returns failure for backend errors.
        host.logger.error(f"Error in drag between points: {exc}")
        return False
