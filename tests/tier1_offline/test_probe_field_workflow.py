"""Probe field declarations retain the emitted sample identities."""

import pytest

from pyflightstream.cases import PprocSpec, ProbesSpec
from pyflightstream.cases.workflows import build_script
from pyflightstream.script import Script
from tests.tier1_offline.test_workflows import _wb_geometry, _with_pproc, steady_case, unsteady_case


@pytest.mark.parametrize("kind", ["default", "instantaneous"])
@pytest.mark.parametrize(
    "source", [{"lines": [{"start": [0, 0, 0], "end": [1, 0, 0]}]}, {"points_file": "survey.csv"}]
)
def test_p0420_p2_1a_probe_sources_require_parameters(kind, source):
    """A declared survey cannot disappear because its requested variables are absent."""
    from pydantic import ValidationError

    with pytest.raises(ValidationError, match="parameters"):
        ProbesSpec(kind=kind, **source)
    assert ProbesSpec(kind=kind, field_formats=["vtk"], **source).parameters == ["VX", "VY", "VZ"]
    assert ProbesSpec(kind=kind, reusable_inflow=True, **source).parameters == ["VX", "VY", "VZ"]


@pytest.mark.parametrize("steady", [False, True])
def test_field_request_samples_components_and_records_layout(tmp_path, steady):
    assert "field_formats" in ProbesSpec.model_fields, "field request schema is missing"
    spec = PprocSpec.model_validate(
        {
            "groups": {"1": "all"},
            "probes": [
                {
                    "kind": "instantaneous",
                    "frame": "REFERENCE",
                    "field_formats": ["vtk", "tecplot"],
                    "reusable_inflow": True,
                    "rectangles": [
                        {
                            "origin": [0, -1, -2],
                            "along_u": [0, 1, -2],
                            "along_v": [0, -1, 2],
                            "points_u": 2,
                            "points_v": 2,
                        }
                    ],
                }
            ],
        }
    )
    case = _with_pproc(
        steady_case() if steady else unsteady_case(), _wb_geometry(tmp_path), pproc=spec
    )
    script = Script("26.124")
    build_script(case, script)
    assert len(script.probe_points) == 4
    layout = script.probe_field_layout
    assert len(layout) == 1 and layout[0]["probe_ids"] == [1, 2, 3, 4]
    assert layout[0]["frame"] == "REFERENCE"
    assert layout[0]["native_to_m"] == 1
    assert layout[0]["formats"] == ["vtk", "tecplot"]
    if not steady:
        assert "UNSTEADY_SOLVER_DELETE_ALL_PLOTS" in script.render()
        for component in ("VX", "VY", "VZ"):
            assert f"NAME {component}4\n" in script.render()


def test_field_request_resolves_the_existing_default_frame():
    spec = ProbesSpec(kind="instantaneous", field_formats=["vtk"])
    assert {"VX", "VY", "VZ"} <= set(spec.parameters)


def test_volume_section_uses_sampled_field_without_native_index(tmp_path):
    # GOAL033:post:checks:probe_volume_sections
    # One case covers the unsteady and the steady recipe, so the obligation is
    # proved by a case that is not named after one recipe.
    # G39 is NOT claimed here: the owner's acceptance of 2026-09-27 opens a saved
    # simulation that already carries a native section and checks the sampled
    # product against the solver, and states that offline tests alone are not
    # sufficient. This case only shows the emitted script samples through probes.
    for steady in (False, True):
        root = tmp_path / ("steady" if steady else "unsteady")
        root.mkdir()
        spec = PprocSpec.model_validate(
            {
                "groups": {"1": "all"},
                "volume_section": {
                    "shape": "rectangle",
                    "frame": "REFERENCE",
                    "plane": "YZ",
                    "offset_m": 2,
                    "corners_m": [-1, -2, 1, 2],
                    "points": [2, 3],
                    "format": "vtk",
                },
            }
        )
        case = _with_pproc(
            steady_case() if steady else unsteady_case(), _wb_geometry(root), pproc=spec
        )
        script = Script("26.124")
        build_script(case, script)
        assert len(script.probe_points) == 6, "volume section must sample its declared grid"
        assert script.probe_field_layout[0]["kind"] == "volume-section"
        assert not any(
            word in script.render()
            for word in (
                "CREATE_NEW_RECTANGLE_VOLUME_SECTION",
                "EXPORT_VOLUME_SECTION",
                "DELETE_VOLUME_SECTION",
            )
        ), steady
        assert {point[1] for point in script.probe_points} == {2.0}, steady


def test_fields_with_general_plots_disabled(tmp_path, monkeypatch):
    import json

    from pyflightstream.post.products import write_campaign_products
    from pyflightstream.run._pending import _write_probe_points
    from pyflightstream.script import Script, helpers
    from pyflightstream.workspace import CampaignWorkspace
    from tests.tier1_offline.test_f01_probe_source import _post_workspace
    from tests.tier1_offline.test_post_products import PLOTS_HEADER

    w = _post_workspace(tmp_path, monkeypatch)
    (w.inputs_dir / "pproc/p001.toml").write_text(
        '[groups]\n"1"="all"\n[products]\nplots=false\n'
        '[[probes]]\nkind = "instantaneous"\nframe="REFERENCE"\nfield_formats=["vtk","tecplot"]\n'
        "reusable_inflow=true\nrectangles=[{origin=[0,-1,-2],"
        "along_u=[0,1,-2],along_v=[0,-1,2],points_u=2,points_v=2}]\n",
        encoding="utf-8",
    )
    positions = [
        (i, 0, y, z, "REFERENCE")
        for i, (y, z) in enumerate([(-1, -2), (-1, 2), (1, -2), (1, 2)], 1)
    ]
    relative = _write_probe_points(w.sim_dir("7001"), "7001", positions)
    history = (
        "Time-step," + ",".join(f"{v}{i}" for i in range(1, 5) for v in ("VX", "VY", "VZ")) + "\n"
    )
    for step in (1, 2):
        history += (
            ",".join(
                map(str, [step] + [v for i in range(1, 5) for v in (10 + step + i, 3 + i, 5 - i)])
            )
            + ",\n"
        )
    source = w.sim_dir("7001") / "outputs/AL-020_plots.txt"
    source.write_text(
        PLOTS_HEADER
        + history
        + "-" * 60
        + "\n     Force Units: Coefficients\n"
        + "Software : Flightstream version 26.1, build #7012026\n",
        encoding="utf-8",
    )
    original = source.read_bytes()
    record = w.read_manifest()[0].model_copy(
        update={
            "probe_points_file": relative,
            "solver_setup": helpers.solver_settings(Script("26.124"), velocity=30).model_dump(
                mode="json"
            ),
            "probe_field_layout": [
                {
                    "entry": 1,
                    "kind": "probe-field",
                    "probe_ids": [1, 2, 3, 4],
                    "frame": "REFERENCE",
                    "native_to_m": 1,
                    "formats": ["vtk", "tecplot"],
                    "reusable_inflow": True,
                }
            ],
        }
    )
    monkeypatch.setattr(CampaignWorkspace, "read_manifest", lambda self: [record])
    write_campaign_products(w)
    fields = w.root / "post/products/fields"
    assert len(list(fields.glob("*.vtk"))) == 2, "field outputs were suppressed"
    assert len([path for path in fields.glob("*.dat") if ".inflow." not in path.name]) == 2
    assert len(list(fields.glob("*.inflow.dat"))) == 2
    _check_field_blocks(fields)
    meta = json.loads(next(fields.glob("*.vtk.provenance.json")).read_text())
    assert meta["sampling"]["frame"] == "REFERENCE"
    assert source.read_bytes() == original


@pytest.mark.parametrize("kind", ["probe", "volume"])
def test_unsteady_named_frame_keeps_local_samples_and_resolved_index(tmp_path, kind):
    payload = {"groups": {"1": "all"}}
    if kind == "probe":
        payload["probes"] = [
            {
                "kind": "instantaneous",
                "frame": "MRP",
                "field_formats": ["vtk"],
                "rectangles": [
                    {
                        "origin": [0, -1, -2],
                        "along_u": [0, 1, -2],
                        "along_v": [0, -1, 2],
                        "points_u": 2,
                        "points_v": 2,
                    }
                ],
            }
        ]
    else:
        payload["volume_section"] = {
            "shape": "rectangle",
            "frame": "MRP",
            "plane": "YZ",
            "offset_m": 0,
            "corners_m": [-1, -2, 1, 2],
            "points": [2, 2],
            "format": "vtk",
        }
    case = _with_pproc(
        unsteady_case(), _wb_geometry(tmp_path), pproc=PprocSpec.model_validate(payload)
    )
    script = Script("26.124")
    build_script(case, script)
    layout = script.probe_field_layout[0]
    assert layout["frame"] == "MRP"
    assert layout["frame_index"] == 2
    assert layout["coordinate_source"] == "emitted-local"
    assert layout["export_kind"] == "unsteady-fluid-plot"
    assert layout["points_native"] == [list(point[1:4]) for point in script.probe_points]
    assert all(point[4] == "MRP" for point in script.probe_points)
    assert "FRAME 2" in script.render()


def test_steady_volume_layout_round_trips_through_field_writer(tmp_path):
    from types import SimpleNamespace

    from pyflightstream.post.probe_fields import write_recorded_probe_fields
    from pyflightstream.script import helpers

    spec = PprocSpec.model_validate(
        {
            "groups": {"1": "all"},
            "volume_section": {
                "shape": "rectangle",
                "frame": "REFERENCE",
                "plane": "YZ",
                "offset_m": 2,
                "corners_m": [-1, -2, 1, 2],
                "points": [2, 2],
                "format": "vtk",
            },
        }
    )
    case = _with_pproc(steady_case(), _wb_geometry(tmp_path), pproc=spec)
    script = Script("26.124")
    build_script(case, script)
    # This minimal mesh fixture omits GLOBAL units; state them explicitly.
    script.record_opened_length_unit("METER")
    table = tmp_path / "native.csv"
    table.write_text(
        "PROBE,X,Y,Z,VX,VY,VZ,FRAME\n"
        + "".join(
            f"{i},{x},{y},{z},11,3,5,REFERENCE\n" for i, x, y, z, _frame in script.probe_points
        )
    )
    record = SimpleNamespace(
        run_id="round-trip",
        campaign=None,
        solver_setup=helpers.solver_settings(Script("26.124"), velocity=30).model_dump(),
        probe_field_layout=script.probe_field_layout,
        frame_motions=script.frame_motions,
        fs_exe_sha256="9" * 64,
        fs_build="8172026",
    )
    written = write_recorded_probe_fields(table, record, tmp_path / "fields", "volume")
    assert any(path.suffix == ".vtk" for path in written)


def test_millimeter_volume_fluid_plot_vertex_is_si_but_record_is_native():
    from pyflightstream.cases.workflows._probes import _pproc_sampled_volume

    spec = PprocSpec.model_validate(
        {
            "groups": {"1": "all"},
            "volume_section": {
                "shape": "rectangle",
                "frame": "REFERENCE",
                "plane": "YZ",
                "offset_m": 2,
                "corners_m": [-1, -2, 1, 2],
                "points": [2, 2],
                "format": "vtk",
            },
        }
    )
    case = unsteady_case().model_copy(update={"pproc": spec})
    script = Script("26.124")
    script.emit("SET_SIMULATION_LENGTH_UNITS", "MILLIMETER")
    _pproc_sampled_volume(case, script, {"REFERENCE": 1}, 0, unsteady=True)
    vertices = [
        list(map(float, line.split()[1:]))
        for line in script.render().splitlines()
        if line.startswith("VERTEX ")
    ]
    assert vertices[0] == [2.0, -1.0, -2.0]
    assert list(script.probe_points[0][1:4]) == [2000.0, -1000.0, -2000.0]
    layout = script.probe_field_layout[0]
    assert layout["points_native"][0] == [2000.0, -1000.0, -2000.0]
    assert layout["native_to_m"] == 0.001
    assert layout["command_coordinate_units"] == "m"


def test_f1292_a_rotor_shaped_probe_frame_no_declared_rotor_owns_is_refused(tmp_path):
    from pyflightstream.cases import CampaignConfigError

    spec = PprocSpec.model_validate(
        {
            "groups": {"1": "all"},
            "probes": [
                {
                    "kind": "instantaneous",
                    "frame": "GHOST_SMRP",
                    "lines": [{"start": [0, 0, 0], "end": [1, 0, 0]}],
                    "points": 3,
                    "parameters": ["VX"],
                }
            ],
        }
    )
    case = _with_pproc(unsteady_case(), _wb_geometry(tmp_path), pproc=spec)
    with pytest.raises(CampaignConfigError, match="GHOST_SMRP"):
        build_script(case, Script("26.124"))


def test_p0430_a_stray_blank_line_in_a_survey_file_is_named_as_one(tmp_path):
    from pyflightstream.cases import CampaignConfigError
    from pyflightstream.cases.workflows._probes import _read_probe_profile

    path = tmp_path / "survey.txt"
    path.write_text(
        "2" + chr(10) + "0,0,0,1" + chr(10) + chr(10) + "1,0,0,1" + chr(10), encoding="utf-8"
    )
    with pytest.raises(CampaignConfigError, match="blank lines"):
        _read_probe_profile(str(path))


def _check_field_blocks(fields):
    import json
    import re

    from pyflightstream.post._run_block import run_block_columns

    doc = json.loads((fields.parent / "products.json").read_bytes())

    def check_variables(path, names):
        product = doc["products"][path.relative_to(fields.parent).as_posix()]
        kind = product.get("column_kind", product.get("kind"))
        columns = doc["kinds"][kind]["columns"]
        assert [column["name"] for column in columns] == names
        for column in columns:
            assert column["unit"] != "as exported", column
            assert column["sign"] and "frame" in column

    for path in fields.glob("*.dat"):
        if ".inflow" in path.name:
            continue
        records = [
            line for line in path.read_text().splitlines() if line.startswith("DATASETAUXDATA ")
        ]
        assert [line.split("=")[0].split()[1] for line in records] == list(run_block_columns())
        assert records[0] == 'DATASETAUXDATA POL="7001"'
        variables = next(
            line for line in path.read_text().splitlines() if line.startswith("VARIABLES")
        )
        check_variables(path, re.findall(r'"([^"]+)"', variables))
    for path in fields.glob("*.vtk"):
        lines = path.read_text().splitlines()
        assert f"FIELD FieldData {len(run_block_columns())}" in lines
        assert lines[lines.index("POL 1 1 string") + 1] == "7001"
        arrays = [line.split()[1] for line in lines if line.startswith(("SCALARS ", "VECTORS "))]
        check_variables(path, ["X", "Y", "Z", *arrays])
