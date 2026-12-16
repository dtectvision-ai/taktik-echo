"""Every fixture a manifest lists is the file the manifest describes."""
import hashlib
import json

from unit.paths import CORE


def changed_fixtures(manifest):
    """The listed files that are missing or whose content does not have the listed hash."""
    changed = []

    def visit(value, name=None):
        if isinstance(value, list):
            for item in value:
                visit(item)
        elif isinstance(value, dict):
            name = value.get("file", name)
            if name and "sha256" in value:
                path = manifest.parent / name
                if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != value["sha256"]:
                    changed.append(name)
                return
            for key, item in value.items():
                visit(item, key)

    visit(json.loads(manifest.read_text(encoding="utf-8")))
    return changed


def test_every_listed_fixture_has_its_hash():
    manifests = sorted((CORE / "tests/unit").rglob("fixtures/**/*manifest*.json"))
    assert len(manifests) > 20
    assert {m.relative_to(CORE).as_posix(): c for m in manifests if (c := changed_fixtures(m))} == {}


def test_an_edited_or_missing_fixture_is_found(tmp_path):
    (tmp_path / "kept.xml").write_text("kept")
    (tmp_path / "edited.xml").write_text("edited")
    listed = {"sha256": hashlib.sha256(b"kept").hexdigest(), "source_sha256": "0" * 64}
    manifest = tmp_path / "manifest.json"

    manifest.write_text(json.dumps({"files": {"kept.xml": listed, "edited.xml": listed, "gone.xml": listed}}))
    assert changed_fixtures(manifest) == ["edited.xml", "gone.xml"]

    manifest.write_text(json.dumps({"fixtures": [{"file": "kept.xml", **listed}, {"file": "edited.xml", **listed}]}))
    assert changed_fixtures(manifest) == ["edited.xml"]
