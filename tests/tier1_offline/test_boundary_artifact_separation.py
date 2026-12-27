"""P0590-PORTS: the geometry owns the surfaces, the row owns their conditions."""

import json

import pytest

from pyflightstream._errors import InputArtifactError
from pyflightstream.cases.workflows._geometry import _setup_ports
from pyflightstream.script import Script
from pyflightstream.workspace import plan_mark_boundaries
from pyflightstream.workspace._matrix_binding import _bind_setup_ports, _solver_from_setup
from pyflightstream.workspace.inputs import SetupArtifact
from pyflightstream.workspace.sidecars import write_inventory
from tests.tier1_offline.test_workflows import steady_case

PORTS = """
[ports.exit]
boundary = "Drain"
kind = "outlet"
velocity_variable = "DISCHARGE"

[ports.feed]
boundary = "Supply"
kind = "inlet"
profile_variable = "SHAPE"
[ports.feed.remesh]
radial_faces = 4
"""


def _duct(tmp_path, ports=PORTS):
    mesh = tmp_path / "duct.obj"
    mesh.write_text(
        "v 0 0 0\nv 1 0 0\nv 0 1 0\nv 0 0 1\ng Supply\nf 1 2 3\ng Wall\nf 2 3 4\ng Drain\nf 1 3 4\n"
    )
    sidecar = write_inventory(mesh)
    with sidecar.open("a") as stream:
        stream.write(
            '\nfs_build="26.127"\n[import]\nunits="METER"\n[trailing_edges]\nnone=true\n' + ports
        )
    return mesh, sidecar


@pytest.mark.requirement("FR-3842")
def test_p0590_ports_mark_in_file_order(tmp_path):
    mesh, sidecar = _duct(tmp_path)
    with sidecar.open("a") as stream:
        stream.write('\n[[import.operations]]\nop = "rename"\nsurface = "Supply"\nto = "Plenum"\n')
    plan = plan_mark_boundaries(mesh)
    assert plan.declarations.ports[1].boundary == "Plenum"
    lines = plan.script.splitlines()
    assert "CREATE_NEW_OUTLET 3 1.0" in lines
    assert "CREATE_NEW_INLET 1 1.0" in lines
    assert lines.index("CREATE_NEW_OUTLET 3 1.0") < lines.index("CREATE_NEW_INLET 1 1.0")
    assert lines[lines.index("REMESH_INLET") + 1] == "INLET 2"
    assert lines.index("REMESH_INLET") < lines.index("SAVEAS")
    assert "SET_INLET_CUSTOM_PROFILE" not in lines


def _row(tmp_path, **values):
    mesh, sidecar = _duct(tmp_path)
    return steady_case(geometry=str(mesh), **values).model_copy(
        update={"boundaries_file": str(sidecar), "inventory": ("Supply", "Wall", "Drain")}
    )


@pytest.mark.requirement("FR-3843")
def test_p0590_ports_require_each_velocity(tmp_path):
    with pytest.raises(InputArtifactError, match="FEED_VELOCITY"):
        _bind_setup_ports(_row(tmp_path, DISCHARGE="12"), tmp_path)


@pytest.mark.requirement("FR-3843")
def test_p0590_ports_refuse_setup_with_migration():
    with pytest.raises(InputArtifactError, match=r"(?s)\[\[ports\]\].*boundaries.*\[ports.feed\]"):
        _solver_from_setup(
            SetupArtifact(settings={"ports": [{"port": "feed", "kind": "inlet"}]}), "s001"
        )


@pytest.mark.requirement("FR-3843")
def test_p0460_saved_geometry_refuses_fresh_port_creation(tmp_path):
    saved = tmp_path / "duct.fsm"
    saved.write_bytes(b"unverified")
    saved.with_name("duct.fsm.boundaries.toml").write_text(PORTS)
    with pytest.raises(InputArtifactError, match="saved simulation"):
        _bind_setup_ports(steady_case(geometry=str(saved)), tmp_path)


@pytest.mark.requirement("FR-3843")
def test_p0590_ports_missing_profile_names_the_matrix_key(tmp_path):
    case = _row(tmp_path, DISCHARGE="11", FEED_VELOCITY="-15")
    with pytest.raises(InputArtifactError, match="SHAPE"):
        _bind_setup_ports(case, tmp_path)


def _emit(case):
    script = Script("26.127")
    script.declare_existing(boundaries={"Supply": 1, "Wall": 2, "Drain": 3})
    script.emit("SET_SIMULATION_LENGTH_UNITS", "METER")
    _setup_ports(case, script)
    return script.render()


@pytest.mark.requirement("FR-3843")
def test_p0590_ports_replace_saved_ports(tmp_path):
    from pyflightstream.workspace._mark_boundaries import _publish_record
    from tests.tier1_offline.test_raw_mesh_conditions import _p0460_runner, _p0460_saved_plan

    initial, saved = _p0460_saved_plan(tmp_path)
    with initial.sidecar.open("a") as stream:
        stream.write('[ports.feed]\nboundary="Wing"\nkind="inlet"\n')
    plan = plan_mark_boundaries(initial.mesh)
    plan.work.mkdir()
    (plan.work / plan.outputs[2].name).write_text(plan.script)
    (plan.work / plan.outputs[3].name).write_text("offline")
    record = _publish_record(plan, _p0460_runner(saved)(None, plan.work), {}, "test")
    assert record["ports"][0]["velocity"] != 0
    assert "marked_port_count = 1" in plan.outputs[1].read_text()
    assert plan.script.index("IMPORT_WAKE_EDGES_FROM_FILE STANDARD") < plan.script.index(
        "CREATE_NEW_INLET 1 1.0"
    )
    case = steady_case(geometry=str(plan.outputs[0]), FEED_VELOCITY="-17")
    case = case.model_copy(update={"inventory": ("Wing",)})
    bound = _bind_setup_ports(case, tmp_path)
    script = Script("26.125")
    script.declare_existing(boundaries={"Wing": 1})
    _setup_ports(bound, script)
    assert "DELETE_INLET 1\nCREATE_NEW_INLET 1 -17.0" in script.render()
    record_path = plan.outputs[4]
    record_path.write_text('{"inputs": {}}')
    with pytest.raises(InputArtifactError, match="mark-boundaries"):
        _bind_setup_ports(case, tmp_path)
    record_path.write_text(json.dumps(record))
    plan.outputs[0].write_bytes(b"changed")
    with pytest.raises(InputArtifactError, match="mark-boundaries"):
        _bind_setup_ports(case, tmp_path)


@pytest.mark.requirement("FR-3843")
def test_p0590_ports_import_uses_row_directly(tmp_path):
    (tmp_path / "profiles").mkdir()
    (tmp_path / "profiles" / "feed.txt").write_bytes(b"0,2\n")
    case = _row(tmp_path, DISCHARGE="11", FEED_VELOCITY="-15", SHAPE="feed.txt")
    script = _emit(_bind_setup_ports(case, tmp_path))
    assert "DELETE_" not in script
    assert "CREATE_NEW_OUTLET 3 11.0" in script
    assert "CREATE_NEW_INLET 1 -15.0" in script
    assert script.index("REMESH_INLET\nINLET 2") < script.index("SET_INLET_CUSTOM_PROFILE 2")


@pytest.mark.requirement("FR-3843")
def test_p0590_ports_a_saved_row_replaces_the_mixed_sequence(tmp_path):

    from pyflightstream._digest import file_sha256

    (tmp_path / "profiles").mkdir()
    (tmp_path / "profiles" / "feed.txt").write_bytes(b"0,2\n")
    mesh, _ = _duct(tmp_path)
    ports = plan_mark_boundaries(mesh).declarations.ports
    saved = tmp_path / "duct.fsm"
    saved.write_bytes(b"marked")
    saved.with_name("duct.fsm.boundaries.toml").write_text("marked_port_count = 2")
    saved.with_suffix(".mark.json").write_text(
        json.dumps(
            {
                "fs_build": "26.120",
                "inputs": {},
                "fsm_sha256": file_sha256(saved),
                "ports": [p.model_dump(mode="json") for p in ports],
            }
        )
    )
    case = steady_case(geometry=str(saved), DISCHARGE="11", FEED_VELOCITY="-15", SHAPE="feed.txt")
    bound = _bind_setup_ports(case, tmp_path)
    script = _emit(bound)
    first = script.index("DELETE_INLET 2")
    assert first < script.index("DELETE_OUTLET 1") < script.index("CREATE_NEW_OUTLET 3 11.0")
    assert script.index("CREATE_NEW_INLET 1 -15.0") < script.index("SET_INLET_CUSTOM_PROFILE 2")
    assert "REMESH" not in script
    assert bound.solver.ports[1].profile_sha256
    assert not case.solver.ports


@pytest.mark.requirement("FR-3843")
def test_p0590_ports_matrix_refuses_missing_value_before_a_script(tmp_path):

    from pyflightstream._digest import file_sha256
    from pyflightstream.workspace.matrix import resolve_matrix
    from tests.tier1_offline.test_matrix_run import _p0460_matrix, _p0460_plan

    workspace, matrix, saved = _p0460_matrix(tmp_path)
    saved.with_suffix(".mark.json").write_text(
        json.dumps(
            {
                "fs_build": "26.120",
                "inputs": {},
                "fsm_sha256": file_sha256(saved),
                "ports": [
                    {
                        "port": "feed",
                        "boundary": "wing_left",
                        "kind": "inlet",
                        "velocity_variable": "FEED_VELOCITY",
                        "velocity": 1.0,
                    }
                ],
            }
        )
    )
    with pytest.raises(InputArtifactError, match="FEED_VELOCITY"):
        _p0460_plan(matrix, workspace)
    matrix.write_text(matrix.read_text().rstrip() + " FEED_VELOCITY: -9\n")
    resolved = resolve_matrix(
        matrix,
        workspace,
        name="marked",
        fs_version="26.120",
        recipes={},
        fs_exe="C:/fs/FlightStream.exe",
    )
    case = resolved.campaign.sims[0]
    assert case.solver.ports[0].velocity == -9
    plan = _p0460_plan(matrix, workspace)
    assert all(point.status.value.lower() == "ready" for point in plan.points), plan.summary()


@pytest.mark.requirement("FR-3842")
@pytest.mark.parametrize(
    "bad",
    [
        '[ports]\nfeed = "Supply"',
        '[ports.feed]\nkind="inlet"\nboundary="Absent"',
        '[ports.feed]\nkind="outlet"\nboundary="Supply"\nprofile_variable="SHAPE"',
        '[ports.feed]\nkind="inlet"\nboundary="Supply"\nvelocity=4',
        '[ports.feed]\nkind="inlet"\nboundary="Supply"\n[ports.exit]\nkind="outlet"\nboundary="Supply"',
    ],
)
def test_p0590_ports_refuse_ambiguous_declarations(tmp_path, bad):
    mesh, _ = _duct(tmp_path, bad)
    with pytest.raises(InputArtifactError, match="port|outlet|boundary"):
        plan_mark_boundaries(mesh)
