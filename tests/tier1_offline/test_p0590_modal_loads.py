"""Vertex and force invariants for a steady wing."""

import pytest

from pyflightstream.fsi.errors import FsiInputError
from pyflightstream.workspace.fsi_external_setup import resolve_external_fsi
from tests.tier1_offline.test_p0590_modal_inputs import modal_input

OBJ = "o Wing\nv 0 0 0\nv 1 0 0\nv 2 0 0\nf 1 2 3\n"
NODES = """Reference velocity (m/s): 10
Reference area (m^2): 2
Aeroelastic coordinate system: Reference
Current aeroelastic iteration number: 15
Total elastic aerodynamic nodes: 3
-----
X, Y, Z, nx, ny, nz, Fx, Fy, Fz
-----
0,0,0,0,0,1,0,0,0
1,0,0,0,0,1,0,0,0
2,0,0,0,0,1,0,0,0.05
-----
Force Units: Coefficients
Moment Units: Coefficients
"""

# The measured layout with synthetic values and the same dynamic pressure times area.
SOLVER_NODES = """     Solver mode:                                Steady
     Reference velocity (m/s)                    20.000
     Reference area (m^2)                        .500
     Aeroelastic coordinate system:              MRP
     Current aeroelastic iteration number:       7
     Total elastic aerodynamic nodes:            3
-----
     X, Y, Z, nx, ny, nz, Fx, Fy, Fz
-----
0,0,0,0,0,1,0,0,0
1,0,0,0,0,1,0,0,0
2,0,0,0,0,1,0,0,0.05
-----
     Force Units: Coefficients
     Moment Units: Coefficients
"""


def grid_point(tmp_path):
    structure = resolve_external_fsi(modal_input(tmp_path))
    from pyflightstream.fsi._nodal_exchange import vertex_table

    mesh = tmp_path / "wing.obj"
    mesh.write_text(OBJ)
    grid, count = vertex_table(mesh)
    (tmp_path / "modal_grid.csv").write_bytes(grid)
    assert structure.modal is not None
    return tmp_path, structure.model_copy(
        update={
            "node_count": count,
            "modal": structure.modal.model_copy(update={"density_kg_m3": 1.2}),
        }
    )


def test_p0590_vertices(tmp_path):
    work, structure = grid_point(tmp_path)
    assert structure.node_count == 3
    assert (work / "modal_grid.csv").read_text().splitlines() == [
        "node_id,x,y,z",
        "1,0,0,0",
        "2,1,0,0",
        "3,2,0,0",
    ]


@pytest.mark.parametrize(
    ("nodes", "iteration"), [(NODES, "15"), (SOLVER_NODES, "7")], ids=["colon", "solver"]
)
def test_p0590_total_force(tmp_path, nodes, iteration):
    work, structure = grid_point(tmp_path)
    from pyflightstream.fsi._nodal_exchange import write_loads

    (work / "FSInodes.txt").write_bytes(nodes.replace("\n", "\r\n").encode())
    write_loads(work, structure, 1)
    loads = (work / "fsi_nodal_loads.txt").read_text().splitlines()
    assert loads[1].split()[-1] == iteration
    assert "Current FSI Iteration" in loads[2] and loads[2].endswith("1")
    assert loads[-1].strip() == "Force Units: Newtons"
    total = sum(float(line.split(",")[-1]) for line in loads[6:9])
    assert total == pytest.approx(6)
    # A wrong reference density must break the same total force check.
    wrong = structure.model_copy(
        update={"modal": structure.modal.model_copy(update={"density_kg_m3": 2.4})}
    )
    write_loads(work, wrong, 2)
    bad = (work / "fsi_nodal_loads.txt").read_text().splitlines()
    assert sum(float(line.split(",")[-1]) for line in bad[6:9]) != pytest.approx(6)


@pytest.mark.parametrize(
    "replacement",
    [
        "",
        "Reference area (m^2) extra: 2",
        "Reference area (m^2)2",
        "Reference area (m^2): 2\nReference area (m^2) 2",
    ],
    ids=["missing", "longer", "joined", "duplicate"],
)
def test_p0590_requires_one_reference_area(tmp_path, replacement):
    work, structure = grid_point(tmp_path)
    from pyflightstream.fsi._nodal_exchange import write_loads

    (work / "FSInodes.txt").write_text(NODES.replace("Reference area (m^2): 2", replacement))
    with pytest.raises(FsiInputError, match="expected one Reference area"):
        write_loads(work, structure, 1)


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("1,0,0,0,0,1", "1.1,0,0,0,0,1"),
        ("1,0,0,0,0,1,0,0,0\n", ""),
        ("0.05", "nan"),
        ("Coefficients", "Newtons"),
        ("1,0,0,0,0,1,0,0,0\n2,0,0,0,0,1,0,0,0.05", "2,0,0,0,0,1,0,0,0.05\n1,0,0,0,0,1,0,0,0"),
    ],
)
def test_p0590_bad_nodes(tmp_path, old, new):
    work, structure = grid_point(tmp_path)
    from pyflightstream.fsi._nodal_exchange import write_loads

    (work / "FSInodes.txt").write_text(NODES.replace(old, new))
    with pytest.raises(ValueError):
        write_loads(work, structure, 1)


@pytest.mark.parametrize("call", [1, 2])
def test_p0590_mirror_extra(tmp_path, call):
    from pyflightstream.fsi._nodal_exchange import write_loads

    work, structure = grid_point(tmp_path)
    table = NODES.replace("nodes: 3", "nodes: 4").replace("0.05\n", "0.05\n0,-4,0,0,0,1,0,0,0\n")
    (work / "FSInodes.txt").write_text(table)
    with pytest.raises(FsiInputError, match="4.*3.*mirrored vertices"):
        write_loads(work, structure, call)
    assert not (work / "fsi_nodal_loads.txt").exists()
