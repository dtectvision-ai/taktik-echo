#!/usr/bin/env python3
"""Put screenshots side by side in one labelled strip and print the strip's absolute path.

    montage.py 20261214T142554Z-<serial>-facebook-home --checkpoints 12-16
    montage.py PERSONA_RUN --checkpoints 79-81        # phone/ captures 079..081 of a persona run
    montage.py a.png b.png --labels before,after --out /tmp/strip.png

With a run, labels default to the checkpoint labels and the strip is written inside that run's
evidence directory. Screenshots show real accounts, so the output must be git-ignored or outside
any git work tree; the script refuses any other path.
"""

import argparse
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import evidence

BAR = 44


def tracked_location(path):
    """True when path sits in a git work tree and git would not ignore it."""
    inside = subprocess.run(
        ["git", "-C", str(path.parent), "rev-parse", "--is-inside-work-tree"],
        capture_output=True,
        text=True,
    )
    if inside.returncode or inside.stdout.strip() != "true":
        return False
    return (
        subprocess.run(["git", "-C", str(path.parent), "check-ignore", "-q", str(path)]).returncode
        != 0
    )


def strip(images, labels, height):
    font = ImageFont.load_default(size=28)
    tiles = []
    for path in images:
        image = Image.open(path).convert("RGB")
        tiles.append(image.resize((round(image.width * height / image.height), height)))
    sheet = Image.new(
        "RGB",
        (sum(t.width for t in tiles) + 8 * (len(tiles) - 1), height + BAR),
        "white",
    )
    draw = ImageDraw.Draw(sheet)
    x = 0
    for tile, label in zip(tiles, labels, strict=True):
        sheet.paste(tile, (x, BAR))
        draw.text((x + 6, 6), label, fill="black", font=font)
        x += tile.width + 8
    return sheet


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("inputs", nargs="+", help="PNG paths, or one run with --checkpoints")
    parser.add_argument(
        "--checkpoints",
        metavar="A-B",
        help="checkpoint (or phone/ capture) numbers, inclusive",
    )
    parser.add_argument(
        "--labels",
        help="comma-separated labels (default: checkpoint labels or file stems)",
    )
    parser.add_argument(
        "--height", type=int, default=780, help="height of each screenshot in pixels"
    )
    parser.add_argument(
        "--out", help="output PNG (default: inside the run's or first PNG's directory)"
    )
    args = parser.parse_args()
    if args.checkpoints:
        run = evidence.run_dir(args.inputs[0])
        first, _, last = args.checkpoints.partition("-")
        images = [
            png
            for number, _, png, _ in evidence.checkpoints(run)
            if int(first) <= number <= int(last or first) and png.exists()
        ]
        if not images:
            raise SystemExit(f"No checkpoint screenshots {args.checkpoints} in {run}")
        labels = [png.stem for png in images]
        default = run / f"montage-{args.checkpoints}.png"
    else:
        images = [Path(p).expanduser().resolve() for p in args.inputs]
        labels = [p.stem for p in images]
        default = images[0].parent / f"montage-{images[0].stem}-{images[-1].stem}.png"
    if args.labels:
        labels = args.labels.split(",")
    if len(labels) != len(images):
        parser.error(f"{len(labels)} labels for {len(images)} screenshots")
    out = Path(args.out).expanduser().resolve() if args.out else default
    if tracked_location(out):
        raise SystemExit(f"Refusing to write {out}: it is inside a git work tree and not ignored")
    strip(images, labels, args.height).save(out)
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
