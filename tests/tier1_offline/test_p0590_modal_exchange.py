"""A cantilever driven by a tip force, without a solver installation."""

import json
from pathlib import Path

import yaml


def beam():
    import csv
    import sys

    phase, flag, config = sys.argv[1:]
    assert flag == "--config"
    settings = yaml.safe_load(Path(config).read_text())
    assert settings["structural"]["punch"] == "wing.pch"
    assert Path("wing.pch").read_text() == "EI = 100"
    assert settings["output"]["fsidisp_columns"] == "3"
    assert settings["runtime"]["iteration_source"] == "header"
    if phase == "prep":
        import os

        print("preparing cantilever")
        print("diagnostic", file=sys.stderr)
        mode = os.getenv("STAND_IN", "ok")
        if mode == "error":
            raise SystemExit(2)
        folder = Path(settings["output"]["basis"])
        folder.mkdir()
        manifest = {
            "provenance": {"tool_version": "1.2" if mode == "ok" else mode},
            "content_hash": "beam",
            "schema_version": 1,
            "counts": {"n_aero": 3},
        }
        (folder / "manifest.json").write_text(json.dumps(manifest))
        return
    assert phase == "run"
    rows = Path(settings["runtime"]["load_file"]).read_text().splitlines()
    data = list(csv.reader(rows[6:9]))
    # Euler-Bernoulli beam of length 2 m and rigidity 100 N m^2 under a tip load.
    force = sum(float(row[-1]) for row in data)
    with Path(settings["output"]["fsidisp"]).open("w") as stream:
        for row in data:
            x = float(row[2])
            print(f"0,0,{force * x * x * (6 - x) / 600}", file=stream)


if __name__ == "__main__":
    beam()
    raise SystemExit

import pytest  # noqa: E402

from pyflightstream.fsi import external  # noqa: E402
from pyflightstream.workspace.fsi_external_setup import resolve_external_fsi  # noqa: E402
from tests.tier1_offline.test_p0590_modal_inputs import modal_input  # noqa: E402
from tests.tier1_offline.test_p0590_modal_loads import NODES, OBJ  # noqa: E402


def point(tmp_path, monkeypatch):
    structure = resolve_external_fsi(modal_input(tmp_path))
    from pyflightstream.fsi import modal_interface as modal

    work = tmp_path / "point"
    work.mkdir()
    mesh = tmp_path / "wing.obj"
    mesh.write_text(OBJ)
    staged, files = modal.stage_modal(structure, mesh, 1.2)
    for name, data in files.items():
        (work / name).write_bytes(data)
    (work / external.EXTERNAL_MANIFEST).write_text(staged.model_dump_json())
    (work / "wing.pch").write_bytes(Path(staged.inputs["wing.pch"]).read_bytes())
    run = external._run_program

    def substitute(folder, job):
        return run(
            folder,
            job.model_copy(update={"arguments": [str(Path(__file__).resolve()), *job.arguments]}),
        )

    monkeypatch.setattr(external, "_run_program", substitute)
    return work, staged, modal


@pytest.mark.parametrize("failure", ["error", "2.0", ""])
def test_p0590_stop_before_solver(tmp_path, monkeypatch, failure):
    work, structure, modal = point(tmp_path, monkeypatch)
    monkeypatch.setenv("STAND_IN", failure)
    with pytest.raises(ValueError, match="diagnostic" if failure == "error" else "version"):
        modal.prepare_modal(work, structure)
    assert "diagnostic" in (work / "modal_prep.txt").read_text()


def test_p0590_beam(tmp_path, monkeypatch):
    work, structure, modal = point(tmp_path, monkeypatch)
    modal.prepare_modal(work, structure)
    (work / "FSInodes.txt").write_text(NODES)
    assert external.external_step(work) == 0
    result = (work / "FSIDisp.txt").read_text().splitlines()
    assert [float(row.split(",")[-1]) for row in result] == pytest.approx([0, 0.05, 0.16])
    assert (work / "fsi_archive/call_0001/fsi_nodal_loads.txt").is_file()
    (work / "FSInodes.txt").write_text(NODES.replace("1,0,0,0,0,1", "1,0,0.05,0,0,1"))
    assert external.external_step(work) == 0
    assert "Current FSI Iteration" in (work / "fsi_nodal_loads.txt").read_text()
    assert (work / "fsi_nodal_loads.txt").read_text().splitlines()[2].endswith("2")


@pytest.mark.parametrize("answer", ["", "1,2,3\n", "nan,0,0\n" * 3])
def test_p0590_bad_answer(tmp_path, monkeypatch, answer):
    work, structure, modal = point(tmp_path, monkeypatch)
    modal.prepare_modal(work, structure)
    (work / "FSInodes.txt").write_text(NODES)
    stale = work / "FSIDisp.txt"
    stale.write_text("0,0,0\n" * 3)

    def broken(folder, job):
        assert not stale.exists()
        if answer:
            stale.write_text(answer)
        return 0, 0, None

    monkeypatch.setattr(external, "_run_program", broken)
    assert external.external_step(work) == 1
    assert "call 1" in modal.call_failure(work)


def test_p0590_no_call(tmp_path, monkeypatch):
    work, structure, modal = point(tmp_path, monkeypatch)
    modal.prepare_modal(work, structure)
    assert "call 1" in modal.call_failure(work)
    facts = json.loads((work / "fsi-provenance.json").read_text())
    assert facts["tool_version"] == "1.2" and facts["content_hash"] == "beam"
    assert facts["counts"] == {"n_aero": 3}
    assert str(tmp_path) not in json.dumps(facts)


@pytest.mark.requirement("FR-3908")
def test_p0590_manifest_count(tmp_path, monkeypatch):
    work, structure, modal = point(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="n_aero"):
        modal.prepare_modal(work, structure.model_copy(update={"node_count": 4}))
