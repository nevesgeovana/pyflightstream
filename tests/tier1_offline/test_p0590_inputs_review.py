"""Tier 1, 0.59.0: findings of the review of the inputs."""

import pytest

from pyflightstream.script import Script
from pyflightstream.workspace import plan_mark_boundaries
from pyflightstream.workspace.sidecars import write_inventory
from tests.tier1_offline.test_p0580_custom_motion_table import _flap, _script


@pytest.mark.parametrize("build", ["26.127", "27.060"])
def test_p0590_bases_precede_every_wake_edge_import(tmp_path, build):
    mesh = tmp_path / "w.obj"
    mesh.write_text(
        "v 0 0 0\nv 1 0 0\nv 0 1 0\nv 0 0 1\nv 1 1 0\ng Wing\nf 1 2 3\ng Base\nf 2 5 3\n"
    )
    sidecar = write_inventory(mesh)
    (tmp_path / "rim.txt").write_text("METER\n1,0.5,0\n")
    (tmp_path / "te.txt").write_text("METER\n0.5,0,0\n")
    with sidecar.open("a") as stream:
        stream.write(
            f'\nfs_build="{build}"\n[import]\nunits="METER"\n'
            '[trailing_edges.a]\nfile="te.txt"\ntype="STANDARD"\n'
            '[base_regions.Base]\nmodel="EMPIRICAL"\n'
            'trailing_edges={file="rim.txt",type="STANDARD"}\n'
        )
    words = [x.split()[0] for x in plan_mark_boundaries(mesh).script.splitlines() if x.strip()]
    assert words.index("CREATE_NEW_BASE_REGION") < words.index("IMPORT_WAKE_EDGES_FROM_FILE")


def test_p0590_table_motion_accepts_the_reference_frame(tmp_path):
    case, _ = _flap(tmp_path)
    case.custom_motions[0]["FRAME"] = "REFERENCE"
    _, text = _script(case)
    assert "SET_MOTION_COORDINATE_SYSTEM 1 1" in text.splitlines()


def test_p0590_ports_remesh_radius_follows_the_simulation_unit(tmp_path):
    from pyflightstream.cases.workflows._geometry import _setup_ports
    from tests.tier1_offline.test_boundary_artifact_separation import (
        PORTS,
        _bind_setup_ports,
        _duct,
        steady_case,
    )

    ports = PORTS.replace("radial_faces = 4", "radial_faces = 4\ninner_radius_m = 0.02").replace(
        'profile_variable = "SHAPE"\n', ""
    )
    mesh, sidecar = _duct(tmp_path, ports)
    case = steady_case(geometry=str(mesh), DISCHARGE="11", FEED_VELOCITY="-15").model_copy(
        update={"boundaries_file": str(sidecar), "inventory": ("Supply", "Wall", "Drain")}
    )
    script = Script("26.127")
    script.declare_existing(boundaries={"Supply": 1, "Wall": 2, "Drain": 3})
    script.emit("SET_SIMULATION_LENGTH_UNITS", "MILLIMETER")
    _setup_ports(_bind_setup_ports(case, tmp_path), script)
    radius = next(x for x in script.render().splitlines() if x.startswith("INNER_RADIUS"))
    assert float(radius.split()[1]) == 20.0
