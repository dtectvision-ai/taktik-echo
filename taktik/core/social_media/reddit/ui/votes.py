"""The vote a feed post's vote control shows, read from a screenshot.

No hierarchy tells the vote, and the score in the post's description lags behind it. The control
draws the up arrow in a square at its left end and the down arrow in one at its right end, each as
tall as the control: an upvote fills the up arrow orange, a downvote fills the down arrow violet,
and without a vote both are plain outlines.
"""

from PIL import Image

UP = "up"
DOWN = "down"
NONE = "none"
# Hue ranges, in PIL's 0 to 255 scale, around Reddit's upvote orange (about 15 degrees) and
# downvote violet (about 240 degrees).
ORANGE = ((0, 28), (241, 255))
VIOLET = ((142, 205),)
# A pixel takes part in a color when it is this saturated and this bright, both 0 to 255.
SATURATION = 128
BRIGHTNESS = 102
# The share of an arrow's square a filled arrow covers at the least; one arrow covers about a
# tenth of its square on the capture phone.
FILLED = 0.02
# The share of an arrow's square that must stand out from the square's background for an outline
# to be drawn there, and by how much, 0 to 255.
DRAWN = 0.02
CONTRAST = 100


def arrows(pill):
    """The squares of the up and the down arrow of the control `pill`."""
    left, top, right, bottom = pill
    side = bottom - top
    return (left, top, left + side, bottom), (right - side, top, right, bottom)


def read_vote(image, pill):
    """`up`, `down` or `none` as the screenshot `image` draws the control `pill`, or None where it
    draws no arrows there."""
    up, down = (
        image.crop(tuple(round(edge) for edge in square)).convert("HSV")
        for square in arrows(pill)
    )
    upvoted, downvoted = share(up, ORANGE) >= FILLED, share(down, VIOLET) >= FILLED
    if upvoted != downvoted:
        return UP if upvoted else DOWN
    if not upvoted and outlined(up) and outlined(down):
        return NONE
    return None


def share(square, hues):
    """The share of the square's pixels in one of the hue ranges `hues`."""
    pixels = pixels_of(square)
    colored = sum(
        1
        for hue, saturation, value in pixels
        if saturation >= SATURATION
        and value >= BRIGHTNESS
        and any(low <= hue <= high for low, high in hues)
    )
    return colored / len(pixels)


def outlined(square):
    """Whether an outline stands out from the square's background, its most common brightness."""
    values = [value for _, _, value in pixels_of(square)]
    background = max(set(values), key=values.count)
    standing_out = sum(1 for value in values if abs(value - background) >= CONTRAST)
    return standing_out / len(values) >= DRAWN


def pixels_of(square: Image.Image):
    """The (hue, saturation, value) of each pixel of an HSV image."""
    return list(zip(*(band.tobytes() for band in square.split())))
