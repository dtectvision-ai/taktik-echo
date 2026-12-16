"""The gates no other test plays on the repository: each is green today and red on one planted line."""

import sys

import pytest
from unit.paths import CORE

sys.path.insert(0, str(CORE / "scripts/audits"))

import audit_coordinate_hardcodes as coordinates  # noqa: E402
import audit_database_singleton as database_singleton  # noqa: E402
import audit_workflow_callbacks as workflow_callbacks  # noqa: E402

PLANTED = {
    coordinates: "def f(device):\n    device.click(540, 1180)\n",
    database_singleton: "def f():\n    return LocalDatabaseService()\n",
    workflow_callbacks: "def f(workflow):\n    workflow.set_on_profile_callback(print)\n",
}
GATES = pytest.mark.parametrize("audit", PLANTED, ids=lambda audit: audit.__name__)


@GATES
def test_the_tree_is_green(audit, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["audit"])
    assert audit.main() == 0, capsys.readouterr().out


@GATES
def test_a_planted_line_turns_it_red(audit, monkeypatch, tmp_path, capsys):
    planted = tmp_path / "bridges/tiktok/automation/planted.py"
    planted.parent.mkdir(parents=True)
    (tmp_path / "taktik/core").mkdir(parents=True)
    planted.write_text(PLANTED[audit])
    monkeypatch.setattr(audit, "ROOT", tmp_path)
    monkeypatch.setattr(sys, "argv", ["audit"])
    assert audit.main() == 1
    assert "bridges/tiktok/automation/planted.py" in capsys.readouterr().out
