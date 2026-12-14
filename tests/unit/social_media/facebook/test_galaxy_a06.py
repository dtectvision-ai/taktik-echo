"""Facebook read on a second phone: a Galaxy A06 on Android 16, edge to edge, three-button navigation."""

import hashlib
import json

from unit.social_media.facebook.replay import FIXTURES, xml

from taktik.core.social_media.facebook.ui.screen import read_screen

A06 = FIXTURES / "galaxy-a06"
SIZE = (720, 1600)


def screen(name):
    return read_screen(xml("galaxy-a06/" + name), SIZE)


def test_capture_integrity_and_build_provenance():
    manifest = json.loads((A06 / "manifest.json").read_text())
    assert manifest["version_name"] == "587.0.0.39.55"
    assert manifest["version_code"] == 707414324
    assert manifest["size"] == list(SIZE)
    assert set(manifest["files"]) == {p.name for p in A06.glob("*.xml")}
    for name, evidence in manifest["files"].items():
        data = (A06 / name).read_bytes()
        assert hashlib.sha256(data).hexdigest() == evidence["sha256"]
        assert evidence["anonymized"] and not evidence["synthetic_variant"]
