#!/usr/bin/env python3
"""Print a hierarchy dump as an indented tree: class, bounds, flags, visibility, text and desc.

    outline.py RUN:0064 --recycler --max-depth 6
    outline.py fixture:home-shared-tall-3 --grep "profile picture"
    outline.py dump.xml --min-depth 10 --systemui

Flags are s(crollable) c(lickable) l(ong-clickable) f(ocusable). --grep prints each node whose
text or content-desc contains TEXT (case-insensitive) under its ancestor path. Dumps are paths,
RUN:NNNN, RUN:NAME or fixture:NAME (see evidence.py).
"""

import argparse
import sys

from lxml import etree

import evidence

FLAGS = ("scrollable", "clickable", "long-clickable", "focusable")
RECYCLER = "androidx.recyclerview.widget.RecyclerView"


def line(node, indent, width):
    flags = "".join(flag[0] for flag in FLAGS if node.get(flag) == "true") or "-"
    text = (node.get("text") or "")[:width]
    desc = (node.get("content-desc") or "")[:width]
    return (
        f"{'  ' * indent}{node.get('class', '').rsplit('.', 1)[-1]} {node.get('bounds')} {flags} "
        f"vis={node.get('visible-to-user')} t={text!r} d={desc!r}"
    )


def depth(node):
    return sum(1 for _ in node.iterancestors()) - 1


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("dump", help="path, RUN:NNNN, RUN:NAME or fixture:NAME")
    parser.add_argument("--min-depth", type=int, default=0)
    parser.add_argument("--max-depth", type=int, default=999)
    parser.add_argument(
        "--systemui",
        action="store_true",
        help="keep com.android.systemui nodes (skipped by default)",
    )
    parser.add_argument(
        "--recycler",
        action="store_true",
        help="only nodes under a RecyclerView; depth counts from it",
    )
    parser.add_argument("--grep", metavar="TEXT", help="matching nodes with their ancestor path")
    parser.add_argument("--width", type=int, default=50, help="characters of text and desc to show")
    args = parser.parse_args()
    root = etree.parse(str(evidence.dump(args.dump))).getroot()
    tops = (
        root.xpath(f'.//node[@class="{RECYCLER}" and not(ancestor::node[@class="{RECYCLER}"])]')
        if args.recycler
        else [root]
    )

    def shown(node):
        return node.tag == "node" and (
            args.systemui or node.get("package") != "com.android.systemui"
        )

    if args.grep:
        needle = args.grep.lower()
        for top in tops:
            for node in top.iter("node"):
                if (
                    shown(node)
                    and needle
                    in ((node.get("text") or "") + "\n" + (node.get("content-desc") or "")).lower()
                ):
                    chain = [a for a in reversed(list(node.iterancestors())) if a.tag == "node"] + [
                        node
                    ]
                    chain = chain[chain.index(top) if top in chain else 0 :][args.min_depth :]
                    for indent, step in enumerate(chain):
                        print(line(step, indent, args.width))
                    print()
        return 0
    for top in tops:
        base = depth(top) if args.recycler else 0
        for node in top.iter("node"):
            level = depth(node) - base
            if shown(node) and args.min_depth <= level <= args.max_depth:
                print(line(node, level - args.min_depth, args.width))
    return 0


if __name__ == "__main__":
    sys.exit(main())
