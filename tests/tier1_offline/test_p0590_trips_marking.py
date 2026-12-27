"""P0590-TRIPS: a synthetic triangle and offline marking outcomes for PFS-2278."""

from pathlib import Path

import pytest

from pyflightstream._errors import InputArtifactError
from pyflightstream.workspace import plan_mark_boundaries
from tests.tier1_offline.test_raw_mesh_conditions import _p0460_marking_input

TRIP = '[transition_trips.upper]\nfile = "upper.txt"\n'


def _wing(tmp_path, text="METER\n0.5,0,0\n", *, build="27.060", table=TRIP):
    mesh = _p0460_marking_input(
        tmp_path, build=build, extra="[trailing_edges]\nnone = true\n" + table
    )
    (tmp_path / "upper.txt").write_text(text)
    return mesh


@pytest.mark.requirement("FR-3851")
def test_p0590_trips_named_files(tmp_path):
    mesh = _wing(
        tmp_path, table=TRIP + '[transition_trips.lower]\nfile="low.txt"\ntolerance=0.002\n'
    )
    (tmp_path / "low.txt").write_text("METER\n0,1,0,0,0,0\n")
    declared = plan_mark_boundaries(mesh).declarations
    assert "transition_trips" in declared.model_fields_set
    trips = declared.transition_trips
    assert [(t.label, t.tolerance) for t in trips] == [("upper", 0.0001), ("lower", 0.002)]
    assert trips[1].points_file == str(tmp_path / "low.txt")


@pytest.mark.requirement("FR-3851")
@pytest.mark.parametrize(
    "table",
    [
        '[transition_trips]\nfile="upper.txt"',
        TRIP + 'type="STANDARD"',
        TRIP + "tolerance=nan",
        TRIP + "tolerance=0",
        TRIP + "tolerance=true",
        TRIP.replace("upper.txt", "../upper.txt"),
        "[transition_trips.upper]\ntolerance=1",
    ],
)
def test_p0590_trips_table_refusals(tmp_path, table):
    with pytest.raises(InputArtifactError, match="transition_trips"):
        plan_mark_boundaries(_wing(tmp_path, table=table))


@pytest.mark.requirement("FR-3851")
def test_p0590_trips_require_build(tmp_path):
    with pytest.raises(InputArtifactError, match="transition_trips.*26.127.*27.060"):
        plan_mark_boundaries(_wing(tmp_path, build="26.127"))


@pytest.mark.requirement("FR-3851")
@pytest.mark.parametrize(
    ("body", "line"),
    [
        ("0.5,0,0", 1),
        ("METER", 1),
        ("", 1),
        ("METER\nnan,0,0", 2),
        ("METER\n0.5,0,0\n0,0,0,1,0,0", 3),
        ("METER\n1,0,0,0,0,0\n0,0.5,0", 3),
    ],
)
def test_p0590_trips_bad_points(tmp_path, body, line):
    with pytest.raises(InputArtifactError, match=rf"upper.txt.*line {line}\b"):
        plan_mark_boundaries(_wing(tmp_path, body))


@pytest.mark.requirement("FR-3853")
@pytest.mark.parametrize("point", ["0.5,0,0.125", "0,0,0.125,1,0,0"])
def test_p0590_trips_distance(tmp_path, point):
    with pytest.raises(InputArtifactError, match=r"upper.txt.*line 2.*0.125.*0.0001"):
        plan_mark_boundaries(_wing(tmp_path, "METER\n" + point))


@pytest.mark.requirement("FR-3851")
def test_p0590_trips_repeated_edge(tmp_path):
    with pytest.raises(InputArtifactError, match="upper.txt.*line 3.*edge"):
        plan_mark_boundaries(_wing(tmp_path, "METER\n0.5,0,0\n0.50001,0,0"))


def _staged(plan):
    rows = plan.script.splitlines()
    commands = [i for i, row in enumerate(rows) if row.startswith("IMPORT_TRIP_EDGES_FROM_FILE ")]
    assert commands
    return [(rows[i], plan.pending[rows[i + 1]]) for i in commands]


@pytest.mark.requirement("FR-3851")
@pytest.mark.parametrize("point", ["500,0,0", "1000,0,0,0,0,0"])
def test_p0590_trips_solver_file(tmp_path, point):
    mesh = _wing(tmp_path, "MILLIMETER\n" + point)
    plan = plan_mark_boundaries(mesh)
    assert _staged(plan) == [("IMPORT_TRIP_EDGES_FROM_FILE 0.0001 MIDPOINT", b"0.5,0.0,0.0\n")]
    assert plan.script.index("IMPORT_TRIP") < plan.script.index("SAVEAS")
    assert not plan.work.exists()
    assert (tmp_path / "upper.txt").read_text() == "MILLIMETER\n" + point


@pytest.mark.requirement("FR-3852")
@pytest.mark.parametrize(
    ("frame", "placed"),
    [
        ('["forward","left","up"]', b"-0.5,-0.0,0.0\n"),
        ('["right","up","aft"]', b"0.0,0.5,0.0\n"),
    ],
)
def test_p0590_trips_frame(tmp_path, frame, placed):
    mesh = _wing(tmp_path)
    side = mesh.with_suffix(".obj.boundaries.toml")
    side.write_text(f"mesh_frame = {frame}\n" + side.read_text())
    result = _staged(plan_mark_boundaries(mesh))[0][1]
    assert list(map(float, result.split(b","))) == list(map(float, placed.split(b",")))


@pytest.mark.requirement("FR-3851")
def test_p0590_trips_placed_after_import(tmp_path):
    mesh = _wing(
        tmp_path,
        table=TRIP + '[[import.operations]]\nop="translate"\nsurface="wing"\nvector=[1,2,3]\n',
    )
    assert _staged(plan_mark_boundaries(mesh))[0][1] == b"1.5,2.0,3.0\n"


def _apply(mesh, log, monkeypatch):
    from types import SimpleNamespace

    from pyflightstream.workspace import _mark_boundaries as marking

    # The offline outcome stands in for a build whose import is verified.
    monkeypatch.setattr(marking, "EVIDENCE_GATED", frozenset())
    plan = plan_mark_boundaries(mesh)
    monkeypatch.setattr(marking, "_read_back", lambda plan, saved: {})

    def offline(script, work):
        (work / "wing.fsm").write_text("synthetic saved state")
        return SimpleNamespace(
            failed=False,
            executable="offline",
            return_code=0,
            wall_s=0.0,
            log="Simcenter Flightstream version 2706, build #20261216-093b8967\n" + log,
        )

    return marking.apply_mark_boundaries(plan, runner=offline)


@pytest.mark.requirement("FR-3851")
@pytest.mark.parametrize(
    "log", ["", "2 turbulent trip edges imported", "1 trailing edges imported"]
)
def test_p0590_trips_readback(tmp_path, log, monkeypatch):
    from pyflightstream.workspace import BoundaryMarkingError

    mesh = _wing(tmp_path)
    with pytest.raises(BoundaryMarkingError, match="upper.*1.*trip"):
        _apply(mesh, log, monkeypatch)
    assert not mesh.with_suffix(".fsm").exists()


@pytest.mark.requirement("FR-3851")
def test_p0590_trips_record(tmp_path, monkeypatch):
    from hashlib import sha256

    from pyflightstream.workspace.sidecars import read_marking_record

    mesh = _wing(tmp_path)
    path = tmp_path / "upper.txt"
    record = _apply(mesh, "1 turbulent trip edges imported", monkeypatch)
    assert record.get("transition_trips") == [
        {
            "label": "upper",
            "sha256": sha256(path.read_bytes()).hexdigest(),
            "points": 1,
            "tolerance": 0.0001,
        }
    ]
    path.write_text("METER\n0,0.5,0\n")
    with pytest.raises(InputArtifactError, match="upper.txt"):
        read_marking_record(mesh.with_suffix(".fsm"))


@pytest.mark.requirement("FR-3851")
def test_p0590_trips_wheel(tmp_path):
    from pyflightstream.workspace._wheel import sector_to_wheel
    from pyflightstream.workspace.sidecars import read_boundary_declarations
    from tests.tier1_offline.test_p0540_wheel import build_sector

    sector = build_sector(tmp_path)
    side = sector.obj.with_suffix(".obj.boundaries.toml")
    side.write_text(side.read_text().replace("26.124", "27.060") + "\n" + TRIP)
    (tmp_path / "upper.txt").write_bytes((tmp_path / f"{sector.obj.stem}.TE_a.te.txt").read_bytes())
    out = tmp_path / "wheel.obj"
    sector_to_wheel(sector.obj, copies=6, blades=["Blade1"], out=out)
    result = read_boundary_declarations(out.with_suffix(".obj.boundaries.toml"))
    assert "transition_trips" in result.model_fields_set
    assert len(result.transition_trips) == 6
    for k, trip in enumerate(result.transition_trips, 1):
        assert trip.label == f"upper_{k}"
        assert (
            Path(trip.points_file).read_bytes()
            == (tmp_path / f"wheel.TE_a_{k}.te.txt").read_bytes()
        )


@pytest.mark.requirement("FR-3851")
def test_p0590_trips_drop_after_repitch(tmp_path):
    from tests.tier1_offline.test_p0551_repitch import control, invoke, source_mesh

    mesh = source_mesh(tmp_path)
    mesh.with_suffix(".obj.boundaries.toml").write_text('fs_build="27.060"\n' + TRIP)
    out = tmp_path / "pitch.obj"
    with pytest.warns(UserWarning, match="transition_trips"):
        assert invoke(mesh, control(tmp_path), out) == 0
    assert "transition_trips" not in out.with_suffix(".obj.boundaries.toml").read_text()


@pytest.mark.requirement("FR-3851")
def test_p0590_trips_drop_after_refinement(tmp_path):
    from pyflightstream.workspace import refine_mesh
    from tests.tier1_offline.test_regression_workspace_refinement import (
        _reviews2_refine_te__write_source,
        _workspace_2_refine_level__sheet_with_strips,
    )

    obj = _reviews2_refine_te__write_source(
        tmp_path / "input", "wing", _workspace_2_refine_level__sheet_with_strips()
    )
    from pyflightstream.workspace.sidecars import write_inventory

    side = write_inventory(obj)
    with side.open("a") as handle:
        handle.write("\n" + TRIP)
    with pytest.warns(UserWarning, match="transition_trips"):
        level = refine_mesh(obj, 2, out_dir=tmp_path / "out")
    assert "transition_trips" not in level.obj.with_suffix(".obj.boundaries.toml").read_text()
    assert "transition_trips" in side.read_text()


@pytest.mark.requirement("FR-3851")
def test_p0590_trips_fsi(tmp_path):
    from pyflightstream.script import Script
    from pyflightstream.workspace._mark_boundaries import _emit_fsi_marking

    mesh = _wing(tmp_path)
    moved = tmp_path / "moved.obj"
    moved.write_bytes(mesh.read_bytes())
    for imported in (mesh, moved):
        script = Script("27.060")
        _emit_fsi_marking(mesh, str(imported), script)
        assert script.render().count("IMPORT_TRIP_EDGES_FROM_FILE") == 1
        assert script.pending_input_files.get("trip-1.txt") == "0.5,0.0,0.0\n"


@pytest.mark.requirement("FR-3851")
def test_p0590_trips_two_files_and_port(tmp_path):
    mesh = _wing(
        tmp_path,
        table=TRIP
        + """
[transition_trips.lower]
file = "low.txt"
tolerance = 0.001
[ports.feed]
boundary = "wing"
kind = "inlet"
profile_variable = "VELOCITY"
""",
    )
    (tmp_path / "low.txt").write_text("METER\n0,0.5,0\n0.5,0.5,0\n")
    plan = plan_mark_boundaries(mesh)
    assert "CREATE_NEW_INLET 1 1.0" in plan.script
    assert len(_staged(plan)) == 2
    assert _staged(plan)[1][0].endswith("0.001 MIDPOINT")
    assert _staged(plan)[1][1].count(b"\n") == 2


@pytest.mark.requirement("FR-3851")
def test_p0590_trips_empty_defaults(tmp_path, monkeypatch):
    mesh = _wing(tmp_path, table="")
    plan = plan_mark_boundaries(mesh)
    assert "IMPORT_TRIP" not in plan.script
    assert not plan.pending
    record = _apply(mesh, "", monkeypatch)
    assert "transition_trips" not in record
    assert set(record["inputs"]) == {str(mesh), str(mesh.with_suffix(".obj.boundaries.toml"))}


@pytest.mark.requirement("FR-3851")
def test_p0590_trips_coupled_row_build(tmp_path):
    from pyflightstream.workspace._mark_boundaries import _bind_fsi_marking
    from tests.tier1_offline.test_workflows import steady_case

    case = steady_case(geometry=str(_wing(tmp_path)))
    case = case.model_copy(update={"fs_build": "26.127"})
    with pytest.raises(InputArtifactError, match="transition_trips.*27.060"):
        _bind_fsi_marking(case)


@pytest.mark.requirement("FR-3851")
def test_p0590_trips_reject_a_quad_diagonal(tmp_path):
    from pyflightstream.workspace.sidecars import write_inventory

    mesh = tmp_path / "plate.obj"
    mesh.write_text("v 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\ng plate\nf 1 2 3 4\n")
    with write_inventory(mesh).open("a") as stream:
        stream.write(
            '\nfs_build="27.060"\n[import]\nunits="METER"\n[trailing_edges]\nnone=true\n' + TRIP
        )
    (tmp_path / "upper.txt").write_text("METER\n0,0,0,1,1,0\n")
    with pytest.raises(InputArtifactError, match="upper.txt.*line 2.*edge"):
        plan_mark_boundaries(mesh)


@pytest.mark.requirement("FR-3851")
@pytest.mark.parametrize("layer", ["TURBULENT", "LAMINAR"])
def test_p0590_trips_plan_warning(tmp_path, layer):
    from types import SimpleNamespace

    from pyflightstream.run._matrix_warnings import _warn_matrix_inputs
    from tests.tier1_offline.test_workflows import steady_case

    mesh = tmp_path / "wing.fsm"
    mesh.write_text("synthetic mesh")
    mesh.with_suffix(".mark.json").write_text(
        '{"inputs":{}, "fs_build":"27.060","transition_trips":[{"label":"upper"}]}'
    )
    case = steady_case(geometry=str(mesh))
    case = case.model_copy(
        update={"solver": case.solver.model_copy(update={"boundary_layer": layer})}
    )
    resolved = SimpleNamespace(
        campaign=SimpleNamespace(sims=[case], fs_version="27.060"), row_builds=[], conditions={}
    )
    with pytest.warns(UserWarning, match=rf"{layer}.*trip"):
        _warn_matrix_inputs(resolved)


@pytest.mark.requirement("FR-3890")
def test_p0590_trips_refuse_a_raw_import_on_another_build(monkeypatch):
    from types import SimpleNamespace

    from pyflightstream.workspace import _mark_boundaries as marking

    declared = SimpleNamespace(transition_trips={"t": object()}, fs_build="27.060", ports={})
    inputs = ("w.obj", "w.toml", declared, None, (), None)
    monkeypatch.setattr(marking, "_marking_inputs", lambda geometry: inputs)
    monkeypatch.setattr(marking, "_node_routes", lambda *args: None)
    case = SimpleNamespace(geometry="w.obj", fs_build="26.127")
    with pytest.raises(Exception, match="transition_trips requires FlightStream 27.060"):
        marking._bind_fsi_marking(case)
