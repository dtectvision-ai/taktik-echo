"""Evidence runs and the hierarchy dumps in them, named the way the offline helpers accept them.

A dump is a file path, `RUN:NNNN` (read NNNN in a drive run's reads/, or capture NNN of a persona
run's phone/), `RUN:NAME` (a checkpoint or phone/ capture stem, its unique prefix, or a checkpoint label) or
`fixture:NAME` (tests/unit/social_media/<platform>/fixtures/NAME.xml in this checkout).
RUN is a run directory path or its name under either evidence root.
"""

import json
from pathlib import Path

import paths


def roots():
    """taktik-echo's drive runs, then persona-engine's persona runs."""
    return [
        paths.evidence_root(),
        paths.persona_engine_dir() / ".claude" / "proofs" / "device",
    ]


def run_dir(name):
    path = Path(name).expanduser()
    if (path / "result.json").exists():
        return path.resolve()
    for root in roots():
        if (root / name / "result.json").exists():
            return root / name
    raise SystemExit(f"No evidence run {name!r} (no result.json there or under {roots()})")


def is_persona(run):
    return (run / "phone").is_dir()


def result(run):
    return json.loads((run / "result.json").read_text(encoding="utf-8"))


def runs(platform=None):
    """Every run under both roots, oldest first by its UTC stamp."""
    found = [
        d
        for root in roots()
        if root.is_dir()
        for d in root.iterdir()
        if (d / "result.json").exists()
    ]
    if platform:
        found = [d for d in found if result(d).get("platform") == platform]
    return sorted(found, key=lambda d: d.name)


def checkpoints(run):
    """(number, label, png, xml) for each checkpoint, or each phone/ capture of a persona run."""
    if is_persona(run):
        stems = sorted(
            {p.stem for p in (run / "phone").glob("*.xml")}
            | {p.stem for p in (run / "phone").glob("*.png")}
        )
        return [
            (int(s[:3]), s, run / "phone" / f"{s}.png", run / "phone" / f"{s}.xml") for s in stems
        ]
    return [
        (int(c["png"][:2]), c["label"], run / c["png"], run / c["xml"])
        for c in result(run).get("checkpoints", [])
    ]


def _unique(matches, ref):
    if len(matches) != 1:
        raise SystemExit(
            f"{ref}: {'no' if not matches else len(matches)} matching dumps {[m.name for m in matches]}"
        )
    return matches[0]


def dump(ref):
    """The XML file a dump reference names."""
    path = Path(ref).expanduser()
    if path.is_file():
        return path.resolve()
    if ref.startswith("fixture:"):
        name = ref.removeprefix("fixture:")
        found = sorted((paths.CHECKOUT / "tests/unit/social_media").glob(f"*/fixtures/{name}.xml"))
        return _unique(found, ref)
    if ":" not in ref:
        raise SystemExit(f"{ref}: not a file, RUN:NNNN, RUN:NAME or fixture:NAME")
    run_name, stem = ref.rsplit(":", 1)
    run = run_dir(run_name)
    if stem.isdigit() and not is_persona(run):
        return _unique(sorted((run / "reads").glob(f"{int(stem):04}-*.xml")), ref)
    if stem.isdigit():
        stem = f"{int(stem):03}-"
    folder = run / "phone" if is_persona(run) else run
    exact = folder / f"{stem}.xml"
    if exact.exists():
        return exact
    return _unique(
        sorted(folder.glob(f"{stem}*.xml")) or sorted(folder.glob(f"[0-9]*-{stem}.xml")),
        ref,
    )
