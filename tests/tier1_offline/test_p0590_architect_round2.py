"""Tier 1, 0.59.0: findings of the second architect review."""

import warnings

import pytest


@pytest.mark.parametrize("printed", ["8112026", "8172026"])
def test_assembled_history_reads_the_version_a_named_build_declares(tmp_path, printed):
    from pyflightstream.results import VersionMismatchWarning
    from pyflightstream.run.records import assemble_records
    from tests.tier1_offline.test_p0320_b3_post_records import _from_sims_workspace

    workspace = _from_sims_workspace(tmp_path, variables="LAST_ITERS_AVG: 2")
    matrix = workspace.root / "matriz.fs"
    matrix.write_text(matrix.read_text(encoding="utf-8").replace("26.123", "lab"), "utf-8")
    (workspace.inputs_dir / "executables.toml").write_text(
        'lab = { path = "C:/fs/FlightStream.exe", version = "26.123" }', "utf-8"
    )
    for path in workspace.sim_dir("6002").rglob("*_plots.txt"):
        text = path.read_text(encoding="utf-8").replace("build #8112026", f"build #{printed}")
        path.write_text(text, encoding="utf-8")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        assembled, refusals = assemble_records(workspace.root, "matriz")
    assert any(record.sim_id == "6002" for record in assembled), refusals
    said = [str(w.message) for w in caught if issubclass(w.category, VersionMismatchWarning)]
    assert not any("lab" in line for line in said), said
    assert bool(said) is (printed == "8172026"), said


def test_a_newly_measured_build_admits_the_modal_program(tmp_path, monkeypatch):
    from pyflightstream.cases import _fsi_external as wiring
    from tests.tier1_offline.test_p0590_modal_point import validate, wing

    monkeypatch.setattr(wiring, "_MEASURED_MODAL", frozenset({"26.126", "27.060"}))
    validate(wing(tmp_path), "26.126")
