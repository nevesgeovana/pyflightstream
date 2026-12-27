"""Offline banner readers for the first 27.06 build."""

from types import SimpleNamespace

import pytest

from pyflightstream._fsm_fresh import saved_build
from pyflightstream.qa.reports import public_executable_identity
from pyflightstream.results.core import SOFTWARE_LINE
from pyflightstream.run import (
    ExecutionResult,
    ExecutorConfigurationError,
    check_solver_identity,
)
from pyflightstream.versions import resolve
from pyflightstream.workspace import _mark_boundaries

BUILD = "20261216-093b8967"
BANNER = "Simcenter Flightstream version 2706, build #20261216-093b8967"


def test_p0590_registration():
    """FR-3837: the printed build identifies a new release after 26.127."""
    version = resolve("27.06")
    assert version.canonical == "27.060"
    assert version > resolve("26.127")
    assert (version.prints, version.build, version.inherits_base) == ("2706", BUILD, False)


def test_p0590_header():
    assert saved_build(f"27,06\n{BUILD}\n") == BUILD
    assert saved_build("26,12\n10282026\n") == "10282026"
    assert saved_build("27,06\n20261216-\n") is None


def test_p0590_export():
    match = SOFTWARE_LINE.search("Software : " + BANNER)
    assert match and match.groups() == ("2706", BUILD)


def test_p0590_report():
    for line in (BANNER, BANNER.replace("#", "")):
        assert public_executable_identity("digest", "26.127", [line]) == f"withheld; build {BUILD}"


def test_p0590_preflight(tmp_path):
    class Offline:
        def run_script(self, script_path, working_dir, timeout_s=None):
            (working_dir / "preflight_log.txt").write_text(BANNER)
            return ExecutionResult(0, 0.01, False, None, "", "")

    with pytest.raises(ExecutorConfigurationError, match=BUILD):
        check_solver_identity(Offline(), resolve("26.127"), tmp_path)


def test_p0590_marking_preflight(tmp_path, monkeypatch, capsys):
    import sys

    from pyflightstream.commands import CommandRegistry
    from pyflightstream.run import LocalExecutor
    from pyflightstream.run.mesh_cli import main
    from tests.tier1_offline.test_raw_mesh_conditions import (
        _p0460_saved_plan,
        _p0460_verified_registry,
    )

    plan, _ = _p0460_saved_plan(tmp_path)
    registry = _p0460_verified_registry()
    monkeypatch.setattr(CommandRegistry, "load", lambda: registry)
    calls = []

    def other_build(self, script_path, working_dir, timeout_s=None):
        calls.append(script_path.name)
        return ExecutionResult(0, 0.01, False, BANNER, "", "")

    monkeypatch.setattr(LocalExecutor, "run_script", other_build)
    assert main(["mark-boundaries", str(plan.mesh), "--apply", "--fs-exe", sys.executable]) == 2
    assert calls == ["identity.txt"]
    assert BUILD in capsys.readouterr().err


def test_p0590_saved_pass(tmp_path, monkeypatch):
    marking = _mark_boundaries
    plan = SimpleNamespace(
        work=tmp_path / "stage",
        mesh=tmp_path / "case.obj",
        pending={},
        script="",
        declarations=SimpleNamespace(fs_build="27.060"),
        outputs=[tmp_path / "case.fsm"],
    )
    monkeypatch.setattr(marking, "resolve", lambda version: SimpleNamespace(build=BUILD))
    monkeypatch.setattr(marking, "refuse_mark_boundaries", lambda plan, overwrite: None)
    monkeypatch.setattr(marking, "_read_back", lambda plan, saved: {})
    monkeypatch.setattr(marking, "_existing_beside", lambda plan, overwrite: [])
    monkeypatch.setattr(marking, "_publish_record", lambda *args: {"saved": True})
    outcome = SimpleNamespace(log=BANNER, failed=False, executable="offline")
    assert marking.apply_mark_boundaries(plan, runner=lambda script, work: outcome) == {
        "saved": True
    }
