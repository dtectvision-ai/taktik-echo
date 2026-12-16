"""Every Markdown file that code, CI, skills or other docs cite exists and is tracked.

A citation is a Markdown link, or a bare `name.md` in any tracked text file. It may name
the file by its full path or by the end of it, and its `#anchor` must be a heading there.
"""

import re
import subprocess
from functools import cache
from pathlib import Path, PurePosixPath

import pytest

REPOSITORY = Path(__file__).resolve().parents[2]
CITING = {
    *(".cfg", ".j2", ".md", ".py", ".service", ".sh", ".tf", ".tfvars"),
    *(".toml", ".yaml", ".yml"),
}
CITATION = re.compile(r"(?<![\w./<>*{}$-])([\w.-][\w./-]*\.md)\b(?:#([\w-]+))?")
LINK = re.compile(r"\]\(<?([^)>\s#]*)(?:#([^)>\s]+))?>?\)")
#: Files of other repositories and of the pinned checkouts, which this one cannot check.
ELSEWHERE = re.compile(r"^(\.\./|vendor/|~|/)|://")


def tracked(root):
    listed = subprocess.run(
        ["git", "-C", str(root), "ls-files", "-z"],
        check=True,
        capture_output=True,
        text=True,
    )
    return [name for name in listed.stdout.split("\0") if name]


def anchors(text):
    """The anchors GitHub gives a document's headings."""
    text = re.sub(r"^(```|~~~).*?^\1", "", text, flags=re.MULTILINE | re.DOTALL)
    found = set()
    for heading in re.findall(r"^#{1,6}\s+(.+?)\s*#*$", text, re.MULTILINE):
        heading = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading)
        slug = re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-")
        found.add(slug if slug not in found else f"{slug}-1")
    return found


def broken_citations(root, names, ignored=frozenset()):
    """`file: citation` for each cited document that is missing or lacks the anchor."""
    documents = {name for name in names if name.endswith(".md")}

    @cache
    def headings(name):
        return anchors((root / name).read_text(encoding="utf-8"))

    def named(target):
        return [d for d in documents if d == target or d.endswith("/" + target)]

    broken = []
    for name in names:
        path = root / name
        if PurePosixPath(name).suffix not in CITING or not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        citations = set()
        if name.endswith(".md"):
            for target, anchor in LINK.findall(text):
                if ELSEWHERE.search(target) and not target.startswith("../"):
                    continue
                file = (path.parent / target).resolve() if target else path
                if not file.is_relative_to(root):
                    continue
                relative = file.relative_to(root).as_posix()
                if not file.exists():
                    broken.append(f"{name}: {target}")
                elif anchor and relative in documents:
                    citations.add((relative, anchor))
            text = LINK.sub("", re.sub(r"https?://\S+", "", text))
        citations |= {
            (target.removeprefix("./"), anchor)
            for target, anchor in CITATION.findall(re.sub(r"https?://\S+", "", text))
            if not ELSEWHERE.search(target)
        }
        for target, anchor in citations:
            matches = named(target)
            if target in ignored:
                continue
            if not matches:
                broken.append(f"{name}: {target}")
            elif anchor and not any(anchor in headings(match) for match in matches):
                broken.append(f"{name}: {target}#{anchor}")
    return sorted(broken)


def hidden_instructions(root, names):
    """Agent instructions on disk that a committed ignore rule keeps out of the repository."""
    candidates = ["AGENTS.md", "CLAUDE.md", ".claude/ticket.json"] + [
        f"{Path(name).parent.as_posix()}/new-file"
        for name in names
        if name.startswith(".claude/skills/") and name.endswith("/SKILL.md")
    ]
    checked = subprocess.run(
        ["git", "-C", str(root), "check-ignore", "--no-index", "-v", *candidates],
        check=False,
        capture_output=True,
        text=True,
    )
    # Rules of one clone (.git/info/exclude) and of one person (an absolute path) are not
    # the repository's, and a rule that starts with ! brings a file back.
    return [
        line
        for line in checked.stdout.splitlines()
        if re.match(r"(?!/)[^:]*\.gitignore:\d+:(?!!)", line)
    ]


#: Names that code writes or reads somewhere else than in this repository.
NOT_OURS = frozenset()


def test_every_cited_document_exists():
    # This file cites documents that its own cases leave out.
    names = [
        name for name in tracked(REPOSITORY) if REPOSITORY / name != Path(__file__)
    ]
    assert broken_citations(REPOSITORY, names, NOT_OURS) == []


def test_no_ignore_rule_hides_agent_instructions():
    assert hidden_instructions(REPOSITORY, tracked(REPOSITORY)) == []


@pytest.mark.parametrize(
    ("file", "text", "broken"),
    [
        ("a.py", "# see docs/guide.md#set-it-up", []),
        ("a.py", "# see guide.md", []),
        ("a.py", "# see docs/gone.md", ["a.py: docs/gone.md"]),
        ("a.yml", "# docs/guide.md#gone", ["a.yml: docs/guide.md#gone"]),
        ("docs/b.md", "[it](guide.md#set-it-up) [x](../a.py)", []),
        ("docs/b.md", "[it](gone.md)", ["docs/b.md: gone.md"]),
        ("docs/b.md", "[it](https://x.test/gone.md) ../other/gone.md", []),
    ],
)
def test_finds_a_broken_citation(tmp_path, file, text, broken):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs/guide.md").write_text("# Guide\n\n## Set it up\n")
    (tmp_path / "a.py").write_text("")
    (tmp_path / file).write_text(text)
    names = sorted({"docs/guide.md", "a.py", file})

    assert broken_citations(tmp_path, names) == broken


def test_finds_a_rule_that_hides_a_skill(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    ignore = tmp_path / ".gitignore"

    ignore.write_text(".claude/\n")
    assert hidden_instructions(tmp_path, [".claude/skills/verify/SKILL.md"])

    ignore.write_text(".claude/*\n!.claude/ticket.json\n!.claude/skills/\n")
    assert hidden_instructions(tmp_path, [".claude/skills/verify/SKILL.md"]) == []


def test_leaves_out_a_rule_of_one_person(tmp_path):
    repository, personal = tmp_path / "repository", tmp_path / ".gitignore"
    subprocess.run(["git", "init", "-q", str(repository)], check=True)
    personal.write_text(".claude/\n")
    subprocess.run(
        ["git", "-C", str(repository), "config", "core.excludesFile", str(personal)],
        check=True,
    )

    assert hidden_instructions(repository, []) == []
