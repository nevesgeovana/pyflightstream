"""Tier 1, 0.59.0: the coupling guards that no test held (review round one, F6).

Each test drives one refusal through a public route and matches its message.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

from pyflightstream.cases import Campaign, CampaignConfigError
from pyflightstream.cases import _fsi_external as wiring
from pyflightstream.cases.fsi_workspace import saved_callback_command
from pyflightstream.cases.workflows import RESTART_VARIABLE, workflow_registry
from pyflightstream.fsi import driver, external, modal_interface
from pyflightstream.fsi.errors import FsiInputError
from pyflightstream.run import Assessment, CampaignErrors, run_campaign
from pyflightstream.workspace import CampaignWorkspace, RunStatus
from tests.tier1_offline import test_p0590_modal_exchange as exchange
from tests.tier1_offline import test_restart_continuation as restart
from tests.tier1_offline.test_aeroelastic_typed_setup import (
    verified_marking_registry as verified_marking_registry,
)
from tests.tier1_offline.test_matrix_run import WRITES_EVERY_EXPORT, CountingStub, converged
from tests.tier1_offline.test_p0410_fx6_continuation import probe, saved, stopped_rotor
from tests.tier1_offline.test_p0590_modal_point import wing


def _the_record(*args, **kwargs):
    """Run a campaign of one point and return its record, failed or not."""
    try:
        (record,) = run_campaign(*args, **kwargs)
    except CampaignErrors as exc:
        (record,) = exc.records
    return record


def _converged_after_forty_steps(case, execution, sim_dir):
    """The verdict of a log that reports the forty continued steps."""
    return Assessment(status=RunStatus.CONVERGED, iterations=120, residual=3.2e-6, time_steps=40)


# ---------------------------------------------------------------- the campaign


@pytest.mark.requirement("FR-3909")
def test_p0590_campaign_fails_a_point_whose_modal_call_failed(tmp_path, monkeypatch):
    """The solver ends well and the archived call says failed: the record says failed."""
    case = wing(tmp_path)
    boundaries = Path(case.boundaries_file)
    boundaries.write_text(boundaries.read_text().replace("26.124", "26.127"))
    monkeypatch.setattr(wiring, "_MEASURED_MODAL", frozenset({"26.127"}))

    def prepared(folder, structure):
        manifest = folder / modal_interface.MANIFEST
        manifest.parent.mkdir(parents=True, exist_ok=True)
        manifest.write_text("{}")
        (folder / modal_interface.PROVENANCE).write_text("{}")

    monkeypatch.setattr(modal_interface, "prepare_modal", prepared)
    call = {"call": 1, "verdict": "failed", "reason": "tip missing"}
    stub = CountingStub(
        WRITES_EVERY_EXPORT
        + f"""
folder = pathlib.Path('fsi_archive/call_0001')
folder.mkdir(parents=True)
(folder / {external.ARCHIVE_RECORD!r}).write_text({json.dumps(call)!r})
for name in {case.outputs!r}:
    pathlib.Path(name).write_text('DATA')
"""
    )
    campaign = Campaign(name="modal", fs_version="26.127", fs_exe=sys.executable, sims=[case])

    record = _the_record(
        campaign,
        stub,
        CampaignWorkspace(tmp_path / "campaign"),
        assess=converged,
        recipes={case.recipe: workflow_registry()["steady"]},
    )

    assert len(stub.invocations) == 1, record.error
    assert record.status is RunStatus.FAILED_EXECUTION, (record.status, record.error)
    assert "external modal program call 1: tip missing" in record.error


# ------------------------------------------------------- the coupled continuation


def _stopped_coupled_run(tmp_path, monkeypatch):
    """A coupled rotor stopped by its clock at step 3, and the row that continues it."""
    case, _, stopped = stopped_rotor(tmp_path)
    case = case.model_copy(
        update={
            "variables": {**case.variables, "WALLTIME": "1h"},
            "outputs": [*case.outputs, "rotor.fsm", "rotor_log.txt"],
        }
    )
    workspace = CampaignWorkspace(tmp_path / "coupled")
    campaign = Campaign(name="coupled", fs_version="26.124", fs_exe=sys.executable, sims=[case])
    stub = restart._p0590_stop(3)
    stub.code += f"""
if clock.is_file():
    import shutil
    folder = pathlib.Path({str(stopped.parent)!r})
    shutil.copyfile(folder / 'state.json', 'state.json')
    shutil.copyfile(folder / {stopped.name!r}, 'rotor_iteration=3.fsm')
"""
    recipes = {"unsteady_rotor": workflow_registry()["unsteady_rotor"]}
    (first,) = run_campaign(campaign, stub, workspace, assess=converged, recipes=recipes)
    assert first.status is RunStatus.WALLTIME_REACHED, first.error
    probe(monkeypatch)
    variables = {**case.variables, RESTART_VARIABLE: "{ADDITIONAL_ITERS=40}"}
    del variables["WALLTIME"]
    continued = campaign.model_copy(
        update={"sims": [case.model_copy(update={"variables": variables})]}
    )

    def run(executor):
        return _the_record(
            continued,
            executor,
            workspace,
            assess=_converged_after_forty_steps,
            recipes=recipes,
        )

    (state,) = workspace.sim_dir(first.sim_id).glob(f"datapoints/*/{driver.STATE_FILE}")
    return first, run, state


@pytest.mark.requirement("FR-3870")
def test_p0590_continuation_fails_when_the_structure_stays_short(tmp_path, monkeypatch):
    """The solver marches 40 steps and the state stays at 3: the calls are missing."""
    first, run, _ = _stopped_coupled_run(tmp_path, monkeypatch)
    stub = CountingStub(WRITES_EVERY_EXPORT)

    record = run(stub)

    assert len(stub.invocations) == 1, record.error
    assert record.continues == first.run_id
    assert record.fsi_step == 3
    assert record.status is RunStatus.FAILED_EXECUTION, (record.status, record.error)
    assert "missing calls" in record.error


class _RefusesThePoint(CountingStub):
    """A submitting executor that refuses the point after the structure was staged."""

    def run_script(self, script_path, working_dir, timeout_s=None):
        if Path(script_path).name != "preflight.txt":
            self.staged = (Path(working_dir) / driver.STATE_FILE).is_file()
            raise CampaignConfigError("no descriptor for this row")
        return super().run_script(script_path, working_dir, timeout_s=timeout_s)


def test_p0590_refused_continuation_gives_back_the_stopped_structure(tmp_path, monkeypatch):
    """The state staged for a refused point is removed, so the archived one comes back."""
    _, run, state = _stopped_coupled_run(tmp_path, monkeypatch)
    before = state.read_bytes()
    executor = _RefusesThePoint(WRITES_EVERY_EXPORT)

    record = run(executor)

    assert record.status is RunStatus.FAILED_SCRIPT, (record.status, record.error)
    assert "no descriptor for this row" in record.error
    assert executor.staged, "the refusal came before the structure was staged"
    assert state.read_bytes() == before
    left = [path.name for path in state.parent.glob("archive/*/*")]
    assert driver.STATE_FILE not in left, "the stopped run's state stayed in the archive"


# -------------------------------------------------------- the external program


def _prepared_point(tmp_path, monkeypatch):
    work, structure, modal = exchange.point(tmp_path, monkeypatch)
    modal.prepare_modal(work, structure)
    (work / "FSInodes.txt").write_text(exchange.NODES)
    return work


def _refused_call(work):
    assert external.external_step(work) == 1
    return json.loads((work / "fsi_archive/call_0001/call.json").read_text())["reason"]


def test_p0590_a_changed_preparation_manifest_is_refused(tmp_path, monkeypatch):
    work = _prepared_point(tmp_path, monkeypatch)
    manifest = work / modal_interface.MANIFEST
    manifest.write_bytes(manifest.read_bytes() + b" ")

    assert "The preparation manifest changed" in _refused_call(work)


def test_p0590_changed_preparation_inputs_are_refused(tmp_path, monkeypatch):
    work = _prepared_point(tmp_path, monkeypatch)
    path = work / modal_interface.PROVENANCE
    proof = json.loads(path.read_text())
    proof["inputs_sha256"] = {**proof["inputs_sha256"], "wing.pch": "0" * 64}
    path.write_text(json.dumps(proof))

    assert "The preparation inputs changed" in _refused_call(work)


def test_p0590_prepare_refuses_a_used_point_folder(tmp_path, monkeypatch):
    work, structure, modal = exchange.point(tmp_path, monkeypatch)
    (work / "modal.state").write_text("of an earlier run")

    with pytest.raises(FsiInputError, match="modal.state already exists.*fresh point folder"):
        modal.prepare_modal(work, structure)


def test_p0590_prepare_refuses_another_vertex_count(tmp_path, monkeypatch):
    """The program reports three aerodynamic nodes and the OBJ has four vertices."""
    monkeypatch.setattr(exchange, "OBJ", exchange.OBJ.rstrip("\n") + "\nv 5 5 5\n")
    work, structure, modal = exchange.point(tmp_path, monkeypatch)
    assert structure.node_count == 4

    with pytest.raises(FsiInputError, match="counts.n_aero differs from the OBJ vertex count"):
        modal.prepare_modal(work, structure)


# ------------------------------------------------- the built-in structure


def test_p0590_resume_refuses_an_archive_that_changed_after_the_plan(tmp_path):
    case, _, stopped = stopped_rotor(tmp_path)
    archive = stopped.parent
    work = tmp_path / "next"
    work.mkdir()
    shutil.copyfile(archive / driver.CONFIG_FILE, work / driver.CONFIG_FILE)
    cfg = driver.load_config(work / driver.CONFIG_FILE)
    plan = driver.alignment_plan(archive, cfg, 3)
    state = archive / driver.STATE_FILE
    state.write_bytes(state.read_bytes() + b" ")

    with pytest.raises(FsiInputError, match="Archived structural inputs changed"):
        driver.resume_structure(archive, work, plan)
    assert not (work / driver.STATE_FILE).exists()


def test_p0590_a_saved_step_counter_needs_its_interpreter(tmp_path):
    case, _, _ = stopped_rotor(tmp_path)
    absent = tmp_path / "gone" / "python.exe"
    command = f'"{absent}" "pfs_unsteady_counter.py"'
    path = saved(tmp_path / "counter.fsm")
    action = [
        "pfs_unsteady_counter".ljust(70),
        command.ljust(70),
        f"{len(command.encode('utf-8'))},1, F",
    ]
    solver = ["$SOLVER_START$", " F", "0", "0", "1,1, F", "1", *action, "$SOLVER_END$"]
    path.write_text(path.read_text() + "\n".join(solver) + "\n")

    with pytest.raises(CampaignConfigError, match="The saved step counter needs.*python.exe"):
        saved_callback_command(case, str(path))
