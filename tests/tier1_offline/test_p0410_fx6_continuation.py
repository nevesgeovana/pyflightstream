"""P0590. A rotor continues with the structure at the aerodynamic step."""

import pytest

from pyflightstream import _fsm
from pyflightstream.cases import fsi_workspace
from pyflightstream.cases.fsi_workspace import validate_workspace_fsi
from pyflightstream.cases.workflows import (
    RESTART_FROM_VARIABLE,
    RESTART_ITERATIONS_VARIABLE,
    RESTART_VARIABLE,
    build_script,
)
from pyflightstream.script import Script
from tests.tier1_offline.test_aeroelastic_typed_setup import coupled_case
from tests.tier1_offline.test_fsig_fixed_wing import steady_wing_case


def saved(path, route="mapped", enabled="T", mapped=12, command='"old" "fsi_callback.py"'):
    # Lines copied from coupled saves of builds 26.127 and 27.060.
    nodes = {
        "mapped": "1,1,1,48,1",
        "sector": "1,0,1,48,1",
        "direct": "6,1,2,0,1",
        "direct_deflected": "6,2,2,0,1",
    }
    body = [
        f"1,{mapped},1,1,4",
        " F, F,1,66",
        ".",
        command,
        nodes[route],
        *(f"{node}, 1.0E-01, 5.3E-02, 3.8E-01" for node in range(1, mapped + 1)),
        "2,",
        "6,436,0",
        "0,0,0,0,0,",
        f" {enabled}",
        "fsi_post.txt" + " " * 128,
        "12",
        " 1.00000000000000002E-03, 0.00000000000000000E+00",
    ]
    path.write_text(
        "$GLOBAL_START$\n1\n5\n$GLOBAL_END$\n$AEROELASTIC_START$\n"
        + "\n".join(body)
        + "\n$AEROELASTIC_END$\n"
    )
    return path


@pytest.mark.requirement("FR-3863")
@pytest.mark.parametrize("route", ["mapped", "sector", "direct", "direct_deflected"])
def test_p0590_saved_coupling(tmp_path, route):
    path = saved(tmp_path / "blade.fsm", route)
    assert hasattr(_fsm, "saved_coupling")
    block = _fsm.saved_coupling(path)
    assert block.route == route.replace("sector", "mapped")
    assert block.mapped == 12 and block.enabled
    assert block.command == '"old" "fsi_callback.py"'
    assert not _fsm.saved_coupling(saved(path, enabled="F")).enabled
    assert _fsm.saved_coupling(saved(path, mapped=0)).mapped == 0
    # A save with no coupling holds the same block with a leading zero.
    bare = ["0,0,0,10,1", " F, F,0,0", "", "", "1,1,1,0,1", " F", "", "0", " 1.0E-03, 0.0"]
    path.write_text("\n".join(["$AEROELASTIC_START$", *bare, "$AEROELASTIC_END$"]))
    assert _fsm.saved_coupling(path) is None
    path.write_text("$AEROELASTIC_START$\n1,10\n$AEROELASTIC_END$")
    with pytest.raises(ValueError, match="AEROELASTIC"):
        _fsm.saved_coupling(path)


def test_p0410_coupled_continuation_refuses_before_emission(tmp_path):
    case = steady_wing_case(tmp_path)
    script = Script(version="26.125")
    before = script.render()
    with pytest.raises(ValueError, match="compatible structural state and section order"):
        validate_workspace_fsi(case, script, workflow="steady", continuation=True)
    assert script.render() == before


def resume(case, path):
    return case.model_copy(
        update={
            "variables": {
                **case.variables,
                RESTART_VARIABLE: "{ADDITIONAL_ITERS=3}",
                RESTART_FROM_VARIABLE: str(path),
                RESTART_ITERATIONS_VARIABLE: "3",
            }
        }
    )


def probe(monkeypatch):
    import functools

    check = getattr(fsi_workspace, "_check_continuation_route", None)
    if check:
        monkeypatch.setattr(
            fsi_workspace,
            "_check_continuation_route",
            functools.partial(check, licensed_probe=True),
        )


@pytest.mark.requirement("FR-3864")
def test_p0590_reopen(tmp_path, monkeypatch):
    case = coupled_case(tmp_path)
    path = saved(tmp_path / "prior.fsm")
    row = resume(case, path)
    with pytest.raises(ValueError, match="refused on 26.124 with mapped"):
        build_script(row, Script("26.124"))
    probe(monkeypatch)
    fresh = Script("26.124")
    build_script(case, fresh)
    key = "SET_AEROELASTIC_STRUCTURAL_EXECUTION_COMMAND"
    before = fresh.render().splitlines()
    command = before[before.index(key) + 1]
    for previous in [command, '"old" "fsi_callback.py"']:
        saved(path, command=previous)
        script = Script("26.124")
        build_script(row, script)
        text = script.render()
        assert text.startswith(f"OPEN\n{path}\n")
        assert "LOAD_SOLVER_INITIALIZATION ENABLE" in text.splitlines()[:5]
        assert "INITIALIZE_SOLVER" not in text
        lines = [line.strip() for line in text.splitlines() if "AEROELASTIC" in line]
        assert lines == ([] if command == previous else [key])
        if command != previous:
            assert f"{key}\n{command}" in text
        for name in (
            "fsi_nodes.csv",
            "fsi_node_map.json",
            "fsi_family_map.json",
            "fsi_callback.py",
        ):
            assert script.pending_input_files[name] == fresh.pending_input_files[name]


@pytest.mark.requirement("FR-3868")
@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ("state", "no structural state"),
        ("digest", "state.json changed"),
        ("geometry", "blade.obj"),
        ("family", "fsi_family_map.json"),
        ("nodes", "fsi_nodes.csv"),
        ("map", "fsi_node_map.json"),
        ("configuration", "configuration"),
        ("off", "no active coupling"),
        ("empty", "no active coupling"),
        ("route", "direct"),
    ],
)
def test_p0590_checks(tmp_path, monkeypatch, change, expected):
    case, previous, path = stopped_rotor(tmp_path)
    probe(monkeypatch)
    state = path.parent / "state.json"
    if change == "state":
        state.rename(path.parent / "other.json")
    elif change == "digest":
        state.write_bytes(state.read_bytes() + b" ")
    elif change == "configuration":
        case.fsi = case.fsi.model_copy(update={"omega_rad_per_s": 1.0})
    elif change == "off":
        saved(path, enabled="F")
    elif change == "empty":
        saved(path, mapped=0)
    elif change == "route":
        saved(path, "direct")
    else:
        previous.inputs_sha256[expected] = "0" * 64
    evidence = {f.name: f.read_bytes() for f in path.parent.iterdir()}
    with pytest.raises(ValueError, match=expected) as caught:
        resolve(case, previous, path)
    assert "restore" in str(caught.value).lower() or "start" in str(caught.value).lower()
    assert evidence == {f.name: f.read_bytes() for f in path.parent.iterdir()}


def resolve(case, prior, path, form="ADDITIONAL_ITERS=3", expand=False, **recorded):
    """Resolve the continuation as the plan does, or as the run does with ``expand``.

    The record states that the solver stopped at its first step after step 2, so
    the continuation starts from solver step 3.
    """
    from types import SimpleNamespace

    from pyflightstream.run._continuation import resolve_continuation

    root = path.parent.parent
    case = case.model_copy(
        update={"variables": {**case.variables, RESTART_VARIABLE: "{" + form + "}"}}
    )
    prior = prior.model_copy(
        update={
            "sim_id": case.sim_id,
            "outputs": [path.relative_to(root).as_posix()],
            "export_window": {"time_iterations": 7, "step_offset": 2, "step_deg": 5.0},
            "stopped_at": {"step": 1},
            **recorded,
        }
    )
    workspace = SimpleNamespace(root=root, sim_dir=lambda sim: root, read_manifest=lambda: [prior])
    return resolve_continuation(workspace, case, case.point, run_id="probe", expand=expand)


def log_header(folder):
    """Return the head of the convergence log, as the first call of a run writes it."""
    from pyflightstream.fsi import driver
    from tests.tier1_offline.test_p0520_norefusal_direct import _call, _stage_unsteady

    _stage_unsteady(folder, "mapped")
    _call(folder, 1)
    lines = (folder / driver.LOG_FILE).read_text().splitlines(keepends=True)
    return "".join(line for line in lines if not line[0].isdigit())


def stopped_rotor(tmp_path):
    from pathlib import Path

    from pyflightstream._digest import file_sha256
    from pyflightstream.cases.workflows._skeleton import effective_fsi_config
    from pyflightstream.fsi.config import config_sha256, dump_config
    from pyflightstream.fsi.state import FsiState, write_state_atomic
    from pyflightstream.run._pending import _write_pending_files
    from tests.tier1_offline.test_restart_continuation import _stopped_record

    case = coupled_case(tmp_path)
    folder = tmp_path / "prior"
    folder.mkdir()
    script = Script("26.124")
    build_script(case, script)
    mesh = Path(case.geometry)
    inputs = {mesh.name: file_sha256(mesh)}
    inputs.update(_write_pending_files(script, folder, case=case, recorded=inputs))
    cfg = effective_fsi_config(case, version=script.version)
    dump_config(cfg, folder / "config.json")
    state = FsiState(
        config_sha256=config_sha256(cfg), step_count=3, call_count=3, last_solver_iteration=3
    )
    write_state_atomic(state, folder / "state.json")
    path = saved(folder / "prior.fsm")
    record = _stopped_record().model_copy(
        update={
            "inputs_sha256": inputs,
            "fsi_step": 3,
            "fsi_state_sha256": file_sha256(folder / "state.json"),
            "fs_version_requested": "26.124",
        }
    )
    return case, record, path


@pytest.mark.requirement("FR-3869")
@pytest.mark.parametrize("failure", [False, True])
def test_p0590_stage(tmp_path, monkeypatch, failure):
    from types import SimpleNamespace

    from pyflightstream.fsi import driver
    from pyflightstream.run import _points
    from pyflightstream.workspace import RunStatus

    case, previous, path = stopped_rotor(tmp_path)
    probe(monkeypatch)
    archive = path.parent
    work = tmp_path / "point"
    work.mkdir()
    (archive / driver.LOG_FILE).write_text(log_header(tmp_path / "other"))
    (archive / driver.DISPLACEMENT_FILE).write_bytes(b"old")
    evidence = {f.name: f.read_bytes() for f in archive.iterdir()}
    with pytest.warns(Warning, match="structure stopped at step 3"):
        plan = resolve(case, previous, path)["structure"]
    assert "log lacks" in plan["warnings"][0]
    assert not list(work.iterdir())
    import shutil

    shutil.copyfile(archive / driver.CONFIG_FILE, work / driver.CONFIG_FILE)

    def launch(*args, **kwargs):
        assert (work / driver.STATE_FILE).is_file()
        assert (work / driver.LOG_FILE).read_bytes() == evidence[driver.LOG_FILE]
        assert not (work / driver.DISPLACEMENT_FILE).exists()
        raise RuntimeError("fake launch")

    if failure:
        (work / driver.CONFIG_FILE).write_text("invalid")
    job = SimpleNamespace(
        case=case,
        point_case=case,
        work_dir=work,
        sim_dir=tmp_path,
        executor=SimpleNamespace(run_script=launch),
        script=SimpleNamespace(unsteady_actions=()),
        script_path=tmp_path / "script.txt",
        recovered_continuation={"structure": plan, "saved": str(path)},
        base=_stopped_base(),
        progress=None,
    )
    if failure:
        assert _points._run_point_solver(job).status == RunStatus.FAILED_SCRIPT
        assert not (work / driver.STATE_FILE).exists()
        assert not (work / driver.LOG_FILE).exists()
    else:
        with pytest.raises(RuntimeError, match="fake launch"):
            _points._run_point_solver(job)
    assert evidence == {f.name: f.read_bytes() for f in archive.iterdir()}


def _stopped_base():
    from tests.tier1_offline.test_restart_continuation import _stopped_record

    return _stopped_record().model_dump(exclude={"status", "error"})


@pytest.mark.requirement("FR-3870")
@pytest.mark.parametrize(
    ("reached", "failure"),
    [(8, "2 missing calls"), (10, None), (11, None), (None, "unknown missing calls")],
)
def test_p0590_missing_calls(tmp_path, reached, failure):
    from pyflightstream.run._coupling import judge_collected_structure
    from pyflightstream.workspace import RunStatus

    if reached is not None:
        (tmp_path / "state.json").write_text(f'{{"step_count":{reached},"call_count":{reached}}}')
    update = {"action_count": 3}
    status = judge_collected_structure(
        tmp_path, {"structure": {"solver_step": 7}}, update, RunStatus.CONVERGED, None
    )
    if failure is None:
        assert status is RunStatus.CONVERGED
        assert "error" not in update and "status" not in update
    else:
        assert status is update["status"] is RunStatus.FAILED_EXECUTION
        assert failure in update["error"]


@pytest.mark.requirement("FR-3846")
@pytest.mark.parametrize("form", ["FINISH_PENDING", "ADDITIONAL_ITERS=2", "ADDITIONAL_REVS=1"])
def test_p0590_resolver(tmp_path, monkeypatch, form):
    case, prior, path = stopped_rotor(tmp_path)
    probe(monkeypatch)
    older = {"fsi_step": None, "fsi_state_sha256": None}
    evidence = {f.name: f.read_bytes() for f in path.parent.iterdir()}
    with pytest.warns(Warning, match="structure stopped at step 3.*solver at step 3.*no digest"):
        planned = resolve(case, prior, path, form, **older)
        resolved = resolve(case, prior, path, form, expand=True, **older)
    assert planned == resolved
    assert planned["restart"]["structure"] == resolved["structure"]
    assert planned["step_offset"] == 3
    assert planned["structure"]["action"] == "keep"
    assert planned["structure"]["source_sha256"] == _structural_digest(path.parent)
    assert evidence == {f.name: f.read_bytes() for f in path.parent.iterdir()}


def _structural_digest(folder):
    from pyflightstream._digest import file_sha256

    return file_sha256(folder / "state.json")
