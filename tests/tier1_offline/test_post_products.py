"""PFS-2029.15.01 and .15.02: the campaign's CSV products round-trip and carry the author's numbers.

The synthetic case here is one loads table with two surfaces at alpha -2,
the numbers of the author's recorded wing-body point at Mach 0.20 (the author's
loads table of 2026-08-03), so the polar row this module writes is measured
against a row the author wrote, column by column, at the author's five decimals.
"""

from __future__ import annotations

import math
import sys
import warnings
from pathlib import Path

import pytest

from pyflightstream._errors import PyflightstreamDeprecationWarning
from pyflightstream.post.products import (
    COEFFICIENT_COLUMNS,
    CONTEXT_COLUMNS,
    NOT_APPLICABLE,
    SECTION_COLUMNS,
    ProductError,
    ReferenceValues,
    read_csv_table,
    write_campaign_products,
    write_plots_table,
    write_sections_table,
)
from pyflightstream.results import parse_loads
from pyflightstream.workspace.record_document import read_rows as _read_record_rows
from tests.tier1_offline._workflow_docs import DEFINITION_DOCS, workflow_docs_text

FIXTURES = Path(__file__).parent / "fixtures"

LOADS = """\




                              Aerodynamic loads


     Simulation file:                            c:/campaign/POLAR-3207_M20AL-020BE+000.fsm
     Angle of attack (Deg)                       -2.000
     Side-slip angle (Deg)                       .000
     Freestream velocity (m/s)                   68.058
     Requested solver iterations                 500
     Solver convergence limit                     1.000E-05
     Force solver to run all iterations           F
     Time increment (sec)                        1.000
     Solver model:                               Subsonic (Prandtl-Glauert)
     Solver mode:                                Steady
     Reference velocity (m/s)                    68.058
     Reference length (m)                        2.526
     Reference area (m^2)                        50.000
     Altitude (ft)                               .000

     Wake refinement size (% average mesh size)  1000.000
     Reynolds Number                             11771675.
     Coordinate frame for analysis:              MRP
     Current solver iteration number:            198
     ----------------------------------------------------------------------------------------------------
     Surface, Cx, Cy, Cz, CL, CDi, CDo, CMx, CMy, CMz
     ----------------------------------------------------------------------------------------------------
     W,+0.0193288,+0.0000000,+0.1620516,+0.1631176,+0.0012085,+0.0124530,+0.0000000,-0.0077298,+0.0000000
     B,+0.0081038,+0.0000000,+0.0251063,+0.0251653,+0.0000333,+0.0071894,-0.0000000,-0.0892137,+0.0000000
     Total,+0.0274326,+0.0000000,+0.1871579,+0.1882829,+0.0012418,+0.0196424,-0.0000000,-0.0969435,+0.0000000
     ----------------------------------------------------------------------------------------------------
     Force Units: Coefficients
     Moment Units: Coefficients
     Software : Flightstream version 26.1, build #7012026
     Company  : Altair
     Date: 8/3/2026, Time: 2305 hours (local)
"""

#: The row of the whole configuration at alpha -2 (group 1 of polar 3207 at Mach
#: 0.20), the twenty-four coefficients at five decimals.
#:
#: FOUR VALUES MOVED IN 0.24.0, BECAUSE THE REQUIREMENT DID. The recorded table was
#: built from the export's `CL` and `CDi + CDo` taken as stability-axis forces and
#: turned back to body axes: `CDB 0.02744`, `CLB 0.18744`, `CLS` and `CLW 0.18828`.
#: The row is now built from the vector `(Cx, Cy, Cz)` of the same export (answer 8b,
#: 2026-09-18), so `CDB` is the `Cx` printed above, 0.0274326, and `CLB` the `Cz`,
#: 0.1871579; `CLS = Cz cos(a) - Cx sin(a)` at a = -2 deg is 0.18800, 0.15 per cent
#: under the solver's own `CL`. `CDS`, `CDW` and every moment are unchanged. The four
#: are computed through scipy in `test_goal028_polar_from_the_vector.py`, never by the
#: module under test.
HER_ROW = (
    "-2.00000 0.00000 0.20000 11.77168 0.02743 0.00000 0.18716 0.00000 -0.09694 0.00000 "
    "0.02088 0.00000 0.18800 0.00000 -0.09694 0.00000 0.02088 0.00000 0.18800 0.00000 "
    "-0.09694 0.00000 0.01964 0.00124"
).split()


def _loads():
    return parse_loads(LOADS)


def posted_polar(tmp_path, groups, *, points=None, aliases=None, sref_m2=50.0):
    """Post one recorded simulation, polar 3207, through the campaign route.

    The public route to a group's polar row since 0.58.0 (the recorded-folder writer is
    retired): a workspace holding each point's loads export and its record, the pproc
    ``[groups]`` mapping each group to ONE selector (an alias of ``aliases``, a surface or
    family, or ``"all"``), posted. ``points`` is ``(name, alpha, loads text)`` per point;
    by default the one point of :data:`LOADS` at alpha -2. ``sref_m2`` is the reference
    area the records state. Returns the workspace.
    """
    import json

    from pyflightstream.workspace import CampaignWorkspace, RunRecord, RunStatus

    workspace = CampaignWorkspace.init(tmp_path / "posted")
    lines = (f"{json.dumps(key)} = {json.dumps(value)}\n" for key, value in groups.items())
    pproc = "[groups]\n" + "".join(lines)
    (workspace.inputs_dir / "pproc" / "p001.toml").write_text(pproc, encoding="utf-8")
    raw = workspace.sim_dir("3207") / "outputs"
    raw.mkdir(parents=True)
    for name, alpha, text in points or [("AL-020", -2.0, LOADS)]:
        export = f"POLAR-3207_{name}.txt"
        (raw / export).write_text(text, encoding="utf-8")
        workspace.append_record(
            RunRecord(
                run_id=f"camp/sim_3207/{name}",
                point_name=name,
                sweep_name="AL+sweep",
                sim_id="3207",
                point={"alpha": alpha},
                fs_version_requested="26.120",
                package_version="0.13.0.dev0",
                script_sha256="",
                raw_flag=False,
                status=RunStatus.CONVERGED,
                outputs=[f"outputs/{export}"],
                pproc="p001",
                description="STEADY_WB",
                mach=0.2,
                density_kg_m3=1.225,
                reference={"SREF": sref_m2, "CREF": 2.526, "BREF": 20.0, "XMOM": 9.152},
                aliases=aliases or {},
            )
        )
    write_campaign_products(workspace)
    return workspace


def posted_polars_dir(workspace):
    """The ``polars/`` folder of a workspace :func:`posted_polar` posted."""
    return workspace.root / "post" / "products" / "polars"


def _group_rows(tmp_path, groups, *, loads_text=None, aliases=None):
    """The one row of each group's ACOEF file the post writes for the point.

    The groups are asked for by number, so a key of the result is a group's number and
    its file ``P3207-g<NN>-ACOEF.csv``.
    """
    points = None if loads_text is None else [("AL-020", -2.0, loads_text)]
    workspace = posted_polar(tmp_path, groups, points=points, aliases=aliases)
    rows = {}
    for number in groups:
        path = posted_polars_dir(workspace) / f"P3207-g{int(number):02d}-ACOEF.csv"
        _, found = read_csv_table(path)
        (rows[number],) = found
    return rows


#: 0.58.0 renamed the moment columns of the polar (CR<f>25 -> Cl<f>, CM<f>25 -> Cm<f>,
#: CN<f>25 -> Cn<f>); the twenty-four of :data:`HER_ROW` are read under the new names.
_ACOEF_NAMES = {
    column: (
        {"CR": "Cl", "CM": "Cm", "CN": "Cn"}[column[:2]] + column[2:-2]
        if column[:2] in ("CR", "CM", "CN") and column.endswith("25")
        else column
    )
    for column in COEFFICIENT_COLUMNS
}


def _her_cells(row):
    return [f"{float(row[_ACOEF_NAMES[c]]):.5f}" for c in COEFFICIENT_COLUMNS]


def _without_the_group(row):
    return {key: value for key, value in row.items() if key not in ("GROUP", "GROUP_ID")}


def test_a_polar_row_carries_her_numbers(tmp_path):
    """Body, stability and wind axes from the loads table, at five decimals, equal the author's
    row in the group file; the families the table lacks are left out of the group."""
    aliases = {"wing_body": ["Blade1", "S", "N", "W", "B"]}
    rows = _group_rows(tmp_path, {"1": "wing_body"}, aliases=aliases)
    assert _her_cells(rows["1"]) == HER_ROW


def test_p0450_ci3_polar_beta_removal_fulfils_the_ledger_promise(tmp_path):
    # Verifies NFR-11.
    """The 0.45.0 deadline removes the shim; explicit sideslip emits no warning."""
    import warnings

    from pyflightstream._deprecations import DEPRECATIONS

    entries = [e for e in DEPRECATIONS if "polar_row" in e.subject]
    assert entries == []
    assert _loads().sideslip_deg == 0.0, "fixture sideslip moved; the BETA check is the zero case"
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        rows = _group_rows(tmp_path, {"1": "wing_body"}, aliases={"wing_body": ["W", "B"]})
    assert [w for w in caught if "sideslip" in str(w.message).casefold()] == []
    assert float(rows["1"]["BETA"]) == 0.0


def test_all_sums_every_family_the_table_carries(tmp_path):
    """The author's decision of 2026-09-09 (PFS-2005.02): a group of every family is the sum
    over every surface row of the loads table, here W and B, and equals the group that names
    them; the Total row is not a surface and is not summed twice. Since 0.26.0 the artifact
    writes every family as ``"all"`` (a member list is refused)."""
    rows = _group_rows(tmp_path, {"1": "all", "2": "wing_body"}, aliases={"wing_body": ["W", "B"]})
    assert _without_the_group(rows["1"]) == _without_the_group(rows["2"]), (
        "every family is the group that names W and B"
    )
    assert _her_cells(rows["1"]) == HER_ROW


def test_a_group_member_may_be_a_family_or_an_alias_of_the_setup(tmp_path):
    """The author's decisions of 2026-09-09: a member is an exact surface name first, then
    an ALIAS the row's setup defines (its members resolved the same way, a
    member the table lacks ignored), then a family, the label without its
    trailing number. Nothing is hardcoded: ``airframe`` and ``blades`` are
    whatever the setup says they are, and without an alias those words are
    families the table does not carry. Until 0.14.0 a family name in a group
    summed nothing at products time."""
    wing_row = LOADS.split("     W,")[1].split("\n")[0]
    body_row = LOADS.split("     B,")[1].split("\n")[0]
    text = LOADS.replace(
        f"     W,{wing_row}\n     B,{body_row}\n",
        f"     Blade1,{body_row}\n     Blade2,{wing_row}\n     W,{wing_row}\n     B,{body_row}\n",
    )
    assert text.count("Blade") == 2, "the fixture's surface rows moved"
    wing_cz, body_cz = float(wing_row.split(",")[2]), float(body_row.split(",")[2])
    aliases = {
        "airframe": ["W", "B", "Nothing"],
        "rotor": ["Blade"],
        "one": ["Blade2"],
        "four": ["one", "airframe"],
    }
    rows = _group_rows(
        tmp_path,
        {"1": "Blade", "2": "rotor", "3": "airframe", "4": "four", "5": "all"},
        loads_text=text,
        aliases=aliases,
    )
    by_family = float(rows["1"]["CLB"])
    assert by_family == pytest.approx(wing_cz + body_cz, abs=1e-4)
    assert _without_the_group(rows["2"]) == _without_the_group(rows["1"]), (
        "the alias of the family is the family"
    )
    assert float(rows["3"]["CLB"]) == pytest.approx(wing_cz + body_cz, abs=1e-4), (
        "W and B, Nothing ignored"
    )
    assert float(rows["4"]["CLB"]) == pytest.approx(2 * wing_cz + body_cz, abs=1e-4), (
        "alias by alias, each name once: Blade2, W, B"
    )
    assert float(rows["5"]["CLB"]) == pytest.approx(2 * wing_cz + 2 * body_cz, abs=1e-4), (
        "every surface"
    )
    # Without the setup's alias the words are families the table does not carry: the group
    # selects nothing, and its files are not written but named (0.58.0).
    bare = posted_polar(
        tmp_path / "bare",
        {"1": "airframe", "2": "blades"},
        points=[("AL-020", -2.0, text)],
    )
    skipped = _products_manifest(bare)["skipped"]
    for token in ("g01", "g02"):
        assert "selects no family" in skipped[f"polars/P3207-{token}"], skipped
        assert not list(posted_polars_dir(bare).glob(f"P3207-{token}-*"))


def test_a_torn_csv_is_refused_naming_its_line(tmp_path):
    """A file whose rows do not fit its header is refused by the post's one CSV reader."""
    (tmp_path / "torn.csv").write_text("A,B\n1,2,3\n", encoding="utf-8")
    with pytest.raises(ProductError, match="line 2"):
        read_csv_table(tmp_path / "torn.csv")


def loads_stating(*, area_m2: float, chord_m: float) -> str:
    """Return the loads fixture as a solver whose project carries THIS reference prints it.

    The solver divides by the area and the length of the project it opened and
    prints both, and the post stage refuses a simulation whose export and
    stated reference disagree (0.24.0). A test pasting this export into a
    workspace that states another reference was describing a campaign whose
    every coefficient is wrong by a constant factor.
    """
    text = LOADS
    for label, value in (("Reference length (m)", chord_m), ("Reference area (m^2)", area_m2)):
        (line,) = [row for row in LOADS.splitlines() if label in row]
        text = text.replace(line, line.replace(line.split()[-1], f"{value:.3f}"))
    return text


SLOADS = """\




                              FlightStream Surface Sectional Loads


     Simulation file:                            c:/campaign/P.fsm
     Angle of attack (Deg)                       .000
     Side-slip angle (Deg)                       .000
     Freestream velocity (m/s)                   68.058
     Requested solver iterations                 500
     Solver convergence limit                     1.000E-05
     Force solver to run all iterations           F
     Time increment (sec)                        .004
     Solver model:                               Subsonic (Prandtl-Glauert)
     Solver mode:                                Unsteady
     Reference velocity (m/s)                    68.058
     Reference length (m)                        2.526
     Reference area (m^2)                        50.000
     Altitude (ft)                               .000

     Wake refinement size (% average mesh size)  1000.000
     Reynolds Number                             11771700.
     Coordinate frame for analysis:              MRP
     Current solver iteration number:            3134
     ----------------------------------------------------------------------------------------------------
     Number of Surface Sections:                 2
     ----------------------------------------------------------------------------------------------------
     Offset, Chord, X_QC, Z_QC, Fx, Fz, Moment
     ----------------------------------------------------------------------------------------------------
     -0.9909E+01, 0.2065E+01,-0.1073E+00, 0.5604E-01, 0.1157E+03, 0.6680E+03, 0.7589E+02,
     -0.9728E+01, 0.2082E+01,-0.1033E+00, 0.5585E-01, 0.1038E+03, 0.9663E+03, 0.1364E+03,
     ----------------------------------------------------------------------------------------------------
     Force Units: Newtons
     Moment Units: Newton-Meter
     Software : Flightstream
     Company  : Research In Flight (RIF)
     Date: 8/3/2026, Time: 2305 hours (local)
"""


def test_sections_table_round_trips(tmp_path):
    target = write_sections_table(
        tmp_path / "sections" / "P_sections.csv", SLOADS, mach=0.2, step=412, azimuth_deg=37.5
    )
    assert target is not None
    columns, rows = read_csv_table(target)
    assert columns == SECTION_COLUMNS
    assert len(rows) == 2
    # ITERATION AND AZIMUTH, NOT `POINT`, since 0.23.0 item 13: the polar's
    # name is the file's name, so the column restated it while the two things
    # that vary down the table were absent.
    # `STEP` since 0.24.0: one name for the solver step across every table.
    assert rows[0]["STEP"] == "412" and rows[0]["AZIMUTH"] == "37.50000"
    assert rows[0]["VINF"] == "68.05800" and rows[0]["RE"] == "11.77170"
    assert (
        rows[0]["Offset"] == "-9.90900"
        and rows[0]["Fx"] == "115.70000"
        and rows[1]["Moment"] == "136.40000"
    )
    # An export declaring no section, which a run without a distribution
    # leaves, is no product at all.
    none = SLOADS.replace(
        "Number of Surface Sections:                 2",
        "Number of Surface Sections:                 0",
    )
    none = (
        "\n".join(line for line in none.splitlines() if not line.strip().startswith("-0.9")) + "\n"
    )
    assert write_sections_table(tmp_path / "sections" / "Q_sections.csv", none, mach=0.2) is None


def test_a_sections_row_with_no_rotor_reads_not_applicable_for_the_azimuth(tmp_path):
    """A run with no rotor has no azimuth, and `NA` is not zero.

    Zero is a REAL azimuth that a rotor row can hold, so writing it for a run
    that has no blade at all would make a steady wing indistinguishable from a
    rotor caught at the datum. This is the case the owner named when she asked
    for the column: "se não tiver rotor, ela fica na".
    """
    target = write_sections_table(
        tmp_path / "sections" / "R_sections.csv", SLOADS, mach=0.2, step=7
    )
    assert target is not None
    _, rows = read_csv_table(target)
    assert rows[0]["AZIMUTH"] == NOT_APPLICABLE, rows[0]
    assert rows[0]["AZIMUTH"] != "0.00000", "a missing azimuth must not read as the datum"
    assert rows[0]["STEP"] == "7"


PLOTS = """\




                              FlightStream Unsteady Solver Plots


     Simulation file:                            c:/campaign/P.fsm
     Angle of attack (Deg)                       .000
     Side-slip angle (Deg)                       .000
     Freestream velocity (m/s)                   50.000
     Requested solver iterations                 500
     Solver convergence limit                     1.000E-05
     Force solver to run all iterations           F
     Time increment (sec)                        .004
     Solver model:                               Subsonic (Prandtl-Glauert)
     Solver mode:                                Unsteady
     Reference velocity (m/s)                    100.000
     Reference length (m)                        2.526
     Reference area (m^2)                        50.000
     Altitude (ft)                               .000

     Wake refinement size (% average mesh size)  1000.000
     Reynolds Number                             11771700.
     Coordinate frame for analysis:              MRP
     Current solver iteration number:            2
----------------------------------------------------------------------------------------------------
Time-step,CL_MRP_TOTAL,CDI_MRP_TOTAL,FX_MRP_TOTAL,MACH1
----------------------------------------------------------------------------------------------------
1.0000,.22538,.0000,1411.9,.20000,
2.0000,.22600,.0010,1412.0,.20100,
----------------------------------------------------------------------------------------------------
     Force Units: Coefficients
     Moment Units: Coefficients
     Software : Flightstream version 26.1, build #7012026
     Company  : Altair
     Date: 8/3/2026, Time: 2305 hours (local)
"""


def test_plots_table_round_trips(tmp_path):
    """Coefficient columns come to the free stream, (vref / vinf)^2 = 4 here; loads do not."""
    target = write_plots_table(tmp_path / "plots" / "P_plots.csv", PLOTS)
    assert target is not None
    columns, rows = read_csv_table(target)
    # `POL` FIRST since 0.27.0 (G16), `NA` where the caller states no polar;
    # the export's own header follows it unchanged.
    assert columns == (
        "POL",
        "Time-step",
        "CL_MRP_TOTAL",
        "CDI_MRP_TOTAL",
        "FX_MRP_TOTAL",
        "MACH1",
    )
    assert {row["POL"] for row in rows} == {"NA"}
    assert rows[0]["CL_MRP_TOTAL"] == "0.90152", "0.22538 times four"
    assert rows[1]["CDI_MRP_TOTAL"] == "0.00400"
    assert rows[0]["FX_MRP_TOTAL"] == "1411.90000" and rows[1]["MACH1"] == "0.20100"


def test_an_unreadable_plots_export_is_refused_naming_it(tmp_path):
    with pytest.raises(ProductError, match="P_plots.csv"):
        write_plots_table(tmp_path / "plots" / "P_plots.csv", "not an export at all\n")


@pytest.mark.parametrize(
    ("module", "name"),
    [
        ("pyflightstream.post.polar", "write_polar_table"),
        ("pyflightstream.post.polar", "write_recorded_polar"),
        ("pyflightstream.post.polar", "polar_file_name"),
        ("pyflightstream.post.products", "write_polar_table"),
        ("pyflightstream.post.products", "write_recorded_polar"),
        ("pyflightstream.post.products", "polar_file_name"),
        ("pyflightstream.post", "write_polar_table"),
        ("pyflightstream.post", "write_recorded_polar"),
    ],
)
def test_the_0_57_polar_writers_are_refused_by_name(module, name):
    """REL1-004: the writers of the 0.57.0 polar layout (``3207_M20_g01.csv`` with
    DESCRIPTION, GROUP and CMB25) are retired; the old name is refused naming the FAM and
    group files the post writes, on every module that exported it."""
    import importlib

    from pyflightstream._retired_names import RetiredAttributeError

    owner = importlib.import_module(module)
    with pytest.raises(RetiredAttributeError, match=name) as refused:
        getattr(owner, name)
    said = str(refused.value)
    assert "no longer accepted since v0.58.0" in said, said
    assert "FAM and group files" in said and "0580-post-tree" in said, said
    assert name not in getattr(owner, "__all__", ()), module
    # The from-import a script wrote is refused the same way.
    with pytest.raises(ImportError, match=name):
        exec(f"from {module} import {name}", {})


def test_a_point_under_sideslip_is_a_row_stating_its_sideslip(tmp_path):
    """THE REFUSAL THIS TEST HELD IS WITHDRAWN IN 0.24.0, and the test with it.

    It refused a point under sideslip because the wind-axis turn had been checked
    against nothing. It is checked now: against scipy under both angles, and against
    the recorded exports, whose own drag is the wind-axis drag of their own vector
    under sideslip too. So the point is a row like any other.
    """
    text = LOADS.replace(
        "Side-slip angle (Deg)                       .000",
        "Side-slip angle (Deg)                      2.000",
    )
    assert text != LOADS, "the fixture's sideslip line moved"
    row = _group_rows(tmp_path, {"1": "W"}, loads_text=text)["1"]
    assert float(row["BETA"]) == 2.0, "BETA is the sideslip the export states"


def test_a_point_in_a_rotated_analysis_frame_is_no_row_and_is_named(tmp_path):
    """A loads export in a frame of unknown rotation (a rotor's ``PROP_SMRP``) gives no polar
    row: its vectors are not in the geometry's axes. The post names the frame."""
    text = LOADS.replace(
        "Coordinate frame for analysis:              MRP",
        "Coordinate frame for analysis:              PROP_SMRP",
    )
    assert text != LOADS, "the fixture's frame line moved"
    with pytest.warns(Warning, match="PROP_SMRP"):
        workspace = posted_polar(tmp_path, {"1": "all"}, points=[("AL-020", -2.0, text)])
    skipped = _products_manifest(workspace)["skipped"]
    reasons = [why for key, why in skipped.items() if key.startswith("polars/P3207-TOTAL")]
    assert reasons and all("PROP_SMRP" in why for why in reasons), skipped
    assert not list(posted_polars_dir(workspace).glob("P3207-*-ACOEF.csv"))


def test_the_mach_code_rounds_rather_than_truncates():
    from pyflightstream.post._tables import _mach_code

    assert _mach_code(0.1465) == 15 and _mach_code(0.1441) == 14 and _mach_code(0.2) == 20


# --- PFS-2015.04: the reductions reach the products through the stage --------------
#
# The four reductions existed as library functions since 0.8.0 and nothing on
# the campaign path called them (measured 2026-09-08). The author's rule of the same
# day: every capability enters through the workflow. So the products stage
# writes them, one file per reduction beside the plots table, over the window
# the row states, which the run record carries as `reductions`.

#: The header of the plots export above, everything before its table, so a
#: synthetic history carries the free-stream and reference velocities the
#: plots table scales by: (100 / 50) squared, four.
PLOTS_HEADER = PLOTS.split("Time-step")[0]


def _plots_export(rows: int) -> str:
    """A synthetic plots export of ``rows`` time steps whose CL is 0.1 times the step.

    The step is the value, so the mean over any window is the mean step
    times 0.1 and, after the free-stream scaling, times 0.4.
    """
    # THE BLADES ARE IN THE HISTORY since 0.24.0, as a real run plots them: a plot cut
    # per blade is named for the blade's family, and the per-blade reduction is one
    # row per blade, which a history holding no blade cannot give.
    table = "Time-step,CL_MRP_TOTAL,CDI_MRP_TOTAL,CL_MRP_Blade1,CL_MRP_Blade2\n" + "".join(
        f"{i}.0000,{0.1 * i:.5f},{0.01 * i:.5f},{0.2 * i:.5f},{0.3 * i:.5f},\n"
        for i in range(1, rows + 1)
    )
    return (
        PLOTS_HEADER
        + table
        + "-" * 60
        + "\n     Force Units: Coefficients\nSoftware : Flightstream version 26.1, build #7012026\n"
    )


#: The windows a rotor row of eight steps states: four steps per revolution,
#: two blades, an export window of six steps. The per-blade split is the last
#: revolution (5 to 8) cut in two; the phase-locked passages cut the export
#: window (3 to 8) into three passages of one blade passage each.
ROTOR_PLAN = {
    "time_iterations": 8,
    "steps_per_revolution": 4.0,
    "blades": 2,
    "blade_families": ["Blade1", "Blade2"],
    "time_average": {"windows": [[3, 8]], "window_from": "the export window: 6 steps"},
    "phase_locked": {
        "windows": [[3, 4], [5, 6], [7, 8]],
        "period_steps": 2,
        "window_from": "the export window: 6 steps, cut into blade passages",
    },
    "per_blade": {
        "windows": [[5, 6], [7, 8]],
        "period_steps": 2,
        "window_from": "the last revolution, one window per blade",
    },
}


#: A TRANSITION row's plan (FR-68): two rotors, two blade counts, two
#: passages. The flat keys carry the skip that says where the reductions
#: went, exactly as `reduction_windows` writes them for such a row.
TWO_ROTOR_PLAN = {
    "time_iterations": 8,
    "steps_per_revolution": 4.0,
    "blades": None,
    "time_average": {"windows": [[3, 8]], "window_from": "the export window: 6 steps"},
    "rotors": {
        "LIFT_L1": {
            "blades": 2,
            "blade_families": ["Blade1"],
            "rpm": 2200.0,
            "steps_per_revolution": 4.0,
            "period_steps": 2,
            "phase_locked": {
                "windows": [[3, 4], [5, 6], [7, 8]],
                "period_steps": 2,
                "window_from": "blade passages of LIFT_L1, 2 steps each",
            },
            "per_blade": {
                "windows": [[5, 6], [7, 8]],
                "period_steps": 2,
                "window_from": "the last revolution of LIFT_L1",
            },
        },
        "PUSHER": {
            "blades": 2,
            "blade_families": ["Blade2"],
            "rpm": 900.0,
            "steps_per_revolution": 8.0,
            "period_steps": 4,
            "phase_locked": {
                "windows": [[3, 6]],
                "period_steps": 4,
                "window_from": "blade passages of PUSHER, 4 steps each",
            },
            "per_blade": {
                "windows": [[1, 4], [5, 8]],
                "period_steps": 4,
                "window_from": "the last revolution of PUSHER",
            },
        },
    },
    "phase_locked": {
        "skipped": "case '7001' turns 2 rotors, so one blade passage of the ROW has no "
        "length: each rotor reduces over its own, and the windows are under 'rotors' "
        "(LIFT_L1, PUSHER)."
    },
    "per_blade": {
        "skipped": "case '7001' turns 2 rotors, so one blade passage of the ROW has no "
        "length: each rotor reduces over its own, and the windows are under 'rotors' "
        "(LIFT_L1, PUSHER)."
    },
}


def _skipped_besides_the_axes(manifest) -> dict:
    """What the stage skipped, leaving out the unsteady polar's axes block.

    SINCE 0.24.0 the unsteady polar states its axis coefficients from the forces the
    run plotted in the global frame, and says under `polars/<file>#axes` when a run
    plotted none. The synthetic plots of this module carry no force, so that entry is
    always there; what these tests measure is that NOTHING ELSE is skipped.
    """
    # The settings table (FR-419) names a record that holds no solver-setup snapshot, which
    # these hand-written records never carry; it is measured in test_p0370_s7_codebook.py.
    return {
        key: why
        for key, why in manifest["skipped"].items()
        if not key.endswith("#axes") and not key.startswith("settings/")
    }


@pytest.mark.parametrize(
    "existing_tip",
    [
        pytest.param(None, id="P0410-tip"),
        pytest.param("tip_deflection_m_blade_1", id="P0590-deflection"),
        pytest.param("tip_twist_deg_blade_1", id="P0590-twist"),
    ],
)
def test_p0590_unsteady_polar_keeps_structural_tip(tmp_path, existing_tip):
    import shutil

    import numpy as np

    from pyflightstream._digest import file_sha256
    from pyflightstream.fsi import kinematics, nodes
    from pyflightstream.workspace import CampaignWorkspace
    from tests.tier1_offline.test_fsig_fixed_wing import wing_config

    seed = _unsteady_workspace(tmp_path / "seed", reductions=ROTOR_PLAN, recipe="unsteady")
    record = seed.read_manifest()[0]
    workspace = CampaignWorkspace.init(tmp_path / "target")
    pproc_text = '[groups]\n"1" = "all"\n'
    if existing_tip:
        pproc_text += f'\n[names]\nCL_MRP_TOTAL = "{existing_tip}"\n'
    (workspace.inputs_dir / "pproc" / "p001.toml").write_text(pproc_text)
    for relative in record.outputs:
        target = workspace.sim_dir(record.sim_id) / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(seed.sim_dir(record.sim_id) / relative, target)
    folder = workspace.sim_dir(record.sim_id) / "structural"
    folder.mkdir()
    config = wing_config(self_weight=False)
    (folder / "config.json").write_text(config.model_dump_json())
    layout = nodes.generate_node_layout(config)
    size = len(config.blade.station_radii_m)
    local = kinematics.encode_station_translations(
        np.linspace(0, 0.008, size),
        np.zeros(size),
        np.asarray(layout.le_offset_m),
        np.asarray(layout.te_offset_m),
    )
    nodes.write_fsidisp(folder / "FSIDisp.txt", nodes.flatten_blade_translations(layout, [local]))
    workspace.append_record(
        record.model_copy(
            update={
                "cwd": str(folder),
                "inputs_sha256": {
                    "config.json": file_sha256(folder / "config.json"),
                    "fsi-provenance.json": "0" * 64,
                },
            }
        )
    )
    write_campaign_products(workspace)
    assert list(workspace.root.glob("post/**/structure/*_deflection.csv"))
    path = next(workspace.root.glob("post/**/polars/P*-TOTAL-ACOEF.csv"))
    columns, rows = read_csv_table(path)
    assert len(columns) == len(set(columns))
    assert "tip_deflection_m_blade_1" in columns
    assert float(rows[0]["tip_deflection_m_blade_1"]) == pytest.approx(0.008)
    assert float(rows[0]["tip_twist_deg_blade_1"]) == pytest.approx(0.0)


def _unsteady_workspace(tmp_path, *, reductions, recipe="unsteady_rotor", rows=8):
    """One converged unsteady record with a loads table and a plots export under outputs/."""
    from pyflightstream.workspace import CampaignWorkspace, RunRecord, RunStatus

    workspace = CampaignWorkspace.init(tmp_path / "camp")
    (workspace.inputs_dir / "pproc" / "p001.toml").write_text(
        '[groups]\n"1" = "all"\n', encoding="utf-8"
    )
    raw = workspace.sim_dir("7001") / "outputs"
    raw.mkdir(parents=True)
    (raw / "AL-020.txt").write_text(LOADS, encoding="utf-8")
    (raw / "AL-020_plots.txt").write_text(_plots_export(rows), encoding="utf-8")
    fields: dict[str, object] = dict(
        run_id="camp/sim_7001/AL-020",
        point_name="AL-020",
        sweep_name="AL-020",
        sim_id="7001",
        point={"alpha": -2.0},
        fs_version_requested="26.120",
        package_version="0.13.0.dev0",
        script_sha256="",
        raw_flag=False,
        status=RunStatus.CONVERGED,
        outputs=["outputs/AL-020.txt", "outputs/AL-020_plots.txt"],
        pproc="p001",
        recipe=recipe,
        description="ROTOR_UNSTEADY",
        mach=0.2,
        reference={"SREF": 50.0, "CREF": 2.526, "BREF": 20.0},
    )
    # Guarded so the RED measurement lands on the assertion rather than on
    # the record refusing a field it does not have yet (extra="forbid").
    if reductions is not None and "reductions" in RunRecord.model_fields:
        fields["reductions"] = reductions
    workspace.append_record(RunRecord(**fields))
    return workspace


def _products_manifest(workspace):
    import json

    return json.loads(
        (workspace.root / "post" / "products" / "products.json").read_text(encoding="utf-8")
    )


def beyond_the_block(columns):
    """The columns a table states after the canonical run block (PFS-2231)."""
    from pyflightstream.post._block_scope import after_run_block

    return tuple(columns[after_run_block(columns) :])


def test_pyfs_matrix_post_writes_every_reduction_beside_the_plots_table(tmp_path):
    """PFS-2015.04. One file per applicable reduction, in the reductions folder, each
    named in products.json with the reduction and the window it used; raw is the
    plots table itself, in time_history, and is written once. The time_average and
    per_blade tables are retired (0.58.0): they are not written, and the post says so."""
    from pyflightstream.post.products import write_campaign_products

    workspace = _unsteady_workspace(tmp_path, reductions=ROTOR_PLAN)
    written = write_campaign_products(workspace)
    tree = workspace.root / "post" / "products"
    reductions = tree / "reductions"
    names = sorted(p.name for p in reductions.iterdir())
    assert names == [
        "AL-020_per_revolution.csv",  # 0.31.0 (G2)
        "AL-020_phase_locked.csv",
    ], f"the reductions folder holds {names}"
    assert sorted(p.name for p in (tree / "time_history").iterdir()) == ["AL-020_plots.csv"]
    assert {p.name for p in written} >= {*names, "AL-020_plots.csv"}, "every reduction is returned"
    for retired in ("AL-020_time_average.csv", "AL-020_per_blade.csv"):
        assert not list(tree.rglob(retired)), f"the retired table {retired} was written"
    # The plan records the averaging windows of the row; no pproc asks for a retired table.
    log = (workspace.products_dir(None) / "post.log").read_text(encoding="utf-8")
    assert "table is retired" not in log

    _, passages = read_csv_table(reductions / "AL-020_phase_locked.csv")
    assert [(r["FIRST_STEP"], r["LAST_STEP"]) for r in passages] == [
        ("3", "4"),
        ("5", "6"),
        ("7", "8"),
    ]
    assert passages[0]["CL_MRP_TOTAL"] == "1.40000"

    manifest = _products_manifest(workspace)
    entry = manifest["products"]["reductions/AL-020_phase_locked.csv"]
    assert entry["runs"] == ["camp/sim_7001/AL-020"] and entry["sim_id"] == "7001"
    assert entry["reduction"] == "phase_locked"
    assert entry["windows"] == [[3, 4], [5, 6], [7, 8]] and entry["period_steps"] == 2
    assert "reduction" not in manifest["products"]["time_history/AL-020_plots.csv"], (
        "raw is the plots table itself, not a reduction"
    )
    assert not [
        key for key in manifest["products"] if key.endswith(("_time_average.csv", "_per_blade.csv"))
    ]
    assert _skipped_besides_the_axes(manifest) == {}

    # The docs name the files a user meets beside the plots table, on the one
    # page that defines the reductions (FR-1149); the workflow pages link there.
    page = (DEFINITION_DOCS).read_text(encoding="utf-8")
    for name in ("<point>_phase_locked.csv",):
        assert name in page, f"docs/post-processing-definitions.md does not name {name}"


def test_a_rotorless_unsteady_point_gets_the_plots_alone(tmp_path):
    """Without a rotor the row states DELTA_TIME and TIME_ITERATIONS: only raw applies
    (the time average is retired); a blade passage has no length, so the passage
    reductions are neither written nor recorded as skipped."""
    from pyflightstream.post.products import write_campaign_products

    plan = {
        "time_iterations": 8,
        "steps_per_revolution": None,
        "blades": None,
        "time_average": {
            "windows": [[1, 8]],
            "window_from": "the whole run: DELTA_TIME and TIME_ITERATIONS",
        },
    }
    workspace = _unsteady_workspace(tmp_path, reductions=plan, recipe="unsteady")
    write_campaign_products(workspace)
    tree = workspace.root / "post" / "products"
    assert sorted(p.name for p in (tree / "time_history").iterdir()) == ["AL-020_plots.csv"]
    assert not (tree / "reductions").exists() or not list((tree / "reductions").iterdir())
    assert not list(tree.rglob("AL-020_time_average.csv")), "the retired table was written"
    manifest = _products_manifest(workspace)
    assert _skipped_besides_the_axes(manifest) == {}, "not applicable is not skipped"


def test_a_transition_row_writes_one_passage_reduction_per_rotor(tmp_path):
    """FR-68: the reduction files NAME the rotor, and each carries its own windows.

    A transition row turns the lifters and the pusher in ONE run, and one
    file per reduction cannot hold two blade passages.
    """
    from pyflightstream.post.products import write_campaign_products

    workspace = _unsteady_workspace(tmp_path, reductions=TWO_ROTOR_PLAN)
    write_campaign_products(workspace)
    reductions = workspace.root / "post" / "products" / "reductions"
    names = sorted(p.name for p in reductions.iterdir())
    assert names == [
        "AL-020_per_revolution_LIFT_L1.csv",  # 0.31.0 (G2)
        "AL-020_per_revolution_PUSHER.csv",
        "AL-020_phase_locked_LIFT_L1.csv",
        "AL-020_phase_locked_PUSHER.csv",
    ], f"the reductions folder holds {names}"

    manifest = _products_manifest(workspace)
    entry = manifest["products"]["reductions/AL-020_phase_locked_PUSHER.csv"]
    assert entry["reduction"] == "phase_locked" and entry["period_steps"] == 4
    # THE ROTOR AS A FIELD. Asserted on `window_from` alone, this was a
    # substring match against an English sentence, and the file name does
    # not decompose either: both the reduction and the alias carry
    # underscores (the interface lens, 2026-09-10).
    assert entry["rotor"] == "PUSHER", entry
    skipped = manifest["skipped"]
    said = skipped["reductions/AL-020_phase_locked.csv"]
    assert "reductions/AL-020_phase_locked_LIFT_L1.csv" in said, said
    assert "reductions/AL-020_phase_locked_PUSHER.csv" in said, (
        "the flat file's skip does not name the two files the reader is looking for"
    )


def test_a_row_turning_one_rotor_names_it_too(tmp_path):
    """The rotor's name is not gated on there being SEVERAL rotors.

    Gating it made the rotor COUNT a file-naming input, which the user
    does not experience as a naming decision: the day a second rotor is
    added, every script pointing at `<point>_phase_locked.csv` stops finding
    its input, and the stale file from the one-rotor run stays on disk
    beside a record that calls it skipped (the interface lens,
    2026-09-10). It is also FR-68's own sentence, unconditional.

    A row stating NO motion carries no `rotors` block and is untouched,
    which is the other sentence of FR-68:
    `test_pyfs_matrix_post_writes_every_reduction_beside_the_plots_table`
    is that case and its names are unchanged.
    """
    from pyflightstream.post.products import write_campaign_products

    plan = {
        **ROTOR_PLAN,
        "phase_locked": {"skipped": "case '7001' names its rotors: under 'rotors'"},
        "per_blade": {"skipped": "case '7001' names its rotors: under 'rotors'"},
        "rotors": {"LIFT_L1": TWO_ROTOR_PLAN["rotors"]["LIFT_L1"]},
    }
    workspace = _unsteady_workspace(tmp_path, reductions=plan)
    write_campaign_products(workspace)
    tree = workspace.root / "post" / "products"
    names = sorted(p.name for p in (tree / "reductions").iterdir())
    assert names == [
        "AL-020_per_revolution_LIFT_L1.csv",  # 0.31.0 (G2)
        "AL-020_phase_locked_LIFT_L1.csv",
    ], f"a one-rotor row's per-rotor files are not named: {names}"
    assert sorted(p.name for p in (tree / "time_history").iterdir()) == ["AL-020_plots.csv"]


def test_an_alias_that_is_not_a_file_name_is_made_into_one(tmp_path):
    """A rotor's alias is a word the author chose; a file name is parsed by the OS.

    `RotorBlock.alias` carries no pattern, so a slash reaches the path
    and writes outside the folder the manifest keys the file under (the
    architecture lens, 2026-09-10). The rotor's OWN spelling survives in
    the record's `rotor` field, so nothing is lost.
    """
    from pyflightstream.post.products import write_campaign_products

    block = TWO_ROTOR_PLAN["rotors"]["LIFT_L1"]
    plan = {
        **ROTOR_PLAN,
        "phase_locked": {"skipped": "names its rotors: under 'rotors'"},
        "per_blade": {"skipped": "names its rotors: under 'rotors'"},
        "rotors": {"LIFT/L1 ": block},
    }
    workspace = _unsteady_workspace(tmp_path, reductions=plan)
    write_campaign_products(workspace)
    reductions = workspace.root / "post" / "products" / "reductions"
    assert (reductions / "AL-020_phase_locked_LIFT_L1.csv").is_file(), sorted(
        p.name for p in reductions.iterdir()
    )
    entry = _products_manifest(workspace)["products"]["reductions/AL-020_phase_locked_LIFT_L1.csv"]
    assert entry["rotor"] == "LIFT/L1 ", "the record lost the alias the author wrote"


def test_a_reduction_the_row_cannot_window_is_recorded_as_skipped(tmp_path):
    """Two ways a window is missing, each a skip naming its reason under the
    file that was not written, the way a refused polar is recorded."""
    from pyflightstream.post.products import write_campaign_products

    # A rotor row with no BLADES: the run stage records the reason on the plan.
    plan = dict(ROTOR_PLAN)
    plan["per_blade"] = {"skipped": "the row states no BLADES, so one blade passage has no length"}
    plan["phase_locked"] = {
        "skipped": "the row states no BLADES, so one blade passage has no length"
    }
    workspace = _unsteady_workspace(tmp_path / "blades", reductions=plan)
    write_campaign_products(workspace)
    manifest = _products_manifest(workspace)
    assert "BLADES" in manifest["skipped"]["reductions/AL-020_phase_locked.csv"]
    assert not (
        workspace.root / "post" / "products" / "reductions" / "AL-020_phase_locked.csv"
    ).exists()

    # A plots table shorter than the window: a shorter history averaged as a
    # whole one is the shape every reader here refuses.
    workspace = _unsteady_workspace(tmp_path / "short", reductions=ROTOR_PLAN, rows=6)
    write_campaign_products(workspace)
    manifest = _products_manifest(workspace)
    reason = manifest["skipped"]["reductions/AL-020_phase_locked.csv"]
    assert "6" in reason and "8" in reason, reason
    assert (workspace.root / "post" / "products" / "time_history" / "AL-020_plots.csv").is_file()

    # A record carrying no windows at all, written before this release or by
    # hand: nothing guesses, and the plots table is still written.
    workspace = _unsteady_workspace(tmp_path / "none", reductions=None)
    write_campaign_products(workspace)
    manifest = _products_manifest(workspace)
    assert "reductions/AL-020_phase_locked.csv" not in manifest["products"]
    assert "time_history/AL-020_plots.csv" in manifest["products"]


def test_the_reductions_sit_beside_the_plots_table_and_never_replace_it(tmp_path):
    """PFS-2015.03, closed on 2026-09-08 with nothing behind it; this is its proof.
    After the reductions are written the plots table is present and byte-identical
    to what the stage wrote before them."""
    from pyflightstream.post.products import write_campaign_products

    before = _unsteady_workspace(tmp_path / "before", reductions=None)
    write_campaign_products(before)
    table_before = before.root / "post" / "products" / "time_history" / "AL-020_plots.csv"
    assert table_before.is_file()
    assert not (table_before.parent.parent / "reductions" / "AL-020_phase_locked.csv").exists(), (
        "the control wrote no reduction; it is the plots table alone"
    )

    after = _unsteady_workspace(tmp_path / "after", reductions=ROTOR_PLAN)
    write_campaign_products(after)
    table_after = after.root / "post" / "products" / "time_history" / "AL-020_plots.csv"
    assert table_after.is_file(), "the plots table is present after the reductions"
    assert (table_after.parent.parent / "reductions" / "AL-020_phase_locked.csv").is_file(), (
        "the reductions were written"
    )
    # THE RUN BLOCK of the table states the window the row's reductions used (FIRST_STEP,
    # LAST_STEP, STEPS), so the bytes of the block move with the plan; the history
    # itself, the columns after the block, is what must not move.
    columns_before, rows_before = read_csv_table(table_before)
    columns_after, rows_after = read_csv_table(table_after)
    assert beyond_the_block(columns_after) == beyond_the_block(columns_before)
    history = beyond_the_block(columns_before)
    assert [[row[name] for name in history] for row in rows_after] == [
        [row[name] for name in history] for row in rows_before
    ], (
        "the plots table changed under the reductions; a reduction ships beside the "
        "history and never in its place (the author's rule of 2026-08-16)"
    )


# --- OPS-2008.01: the seventh propagation test ---------------------------------------


def test_a_missing_sample_poisons_the_harmonic_in_plane_moment_product():
    """OPS-2008.01. Six of the seven far-field reductions hold ``skipna=False`` behind
    a test that turns red when it is reverted; the harmonic branch of the in-plane
    moment was the seventh and had none. One sample of the axial velocity missing
    on the outlet plane must arrive as NaN in the harmonic loading term rather than
    as a number one sample short.

    Written at the reduction's own seam, and that is said here rather than left
    to be found: on 2026-09-08 the campaign products stage carries no far-field
    product (nothing outside ``pyflightstream.farfield`` calls the ledger, and no
    reader turns a probe export into its lattice dataset), so the acceptance's
    phrase "runs the campaign products stage" has no stage to run through yet.
    When a far-field product enters the stage, this test moves onto it.
    """
    import numpy as np

    from pyflightstream.farfield import cylindrical_components, in_plane_moment, lattice_fields
    from pyflightstream.probes import build_lattice

    lattice = build_lattice(tip_radius=1.0, stations=(-2.0, 2.0), lateral_radius=None)
    shape = (len(lattice.stations), lattice.n_r, lattice.n_psi)
    # A pure 1P cosine loading on the axial velocity at the OUTLET alone, so
    # the harmonic loading term, outlet minus inlet, is finite and non-zero on
    # the complete field.
    fields = {
        "u": np.full(shape, 30.0),
        "v": np.zeros(shape),
        "w": np.zeros(shape),
        "p_prime": np.zeros(shape),
    }
    fields["u"][1] += 2.0 * np.cos(lattice.psi)[None, :]
    complete = cylindrical_components(lattice_fields(lattice, fields=fields))
    whole = in_plane_moment(complete, 1.2, 30.0, inlet=-2.0, outlet=2.0, method="harmonic")
    assert np.isfinite(float(whole.loading_term)) and float(whole.loading_term) != 0.0

    holed = {name: value.copy() for name, value in fields.items()}
    holed["u"][1, 0, 0] = np.nan
    poisoned = cylindrical_components(lattice_fields(lattice, fields=holed))
    product = in_plane_moment(poisoned, 1.2, 30.0, inlet=-2.0, outlet=2.0, method="harmonic")
    loading = float(product.loading_term)
    assert np.isnan(loading), (
        f"one missing sample produced the finite harmonic loading term {loading!r} "
        f"instead of NaN; the complete field gives {float(whole.loading_term)!r}"
    )
    assert np.isnan(float(product.total)), "the poison reaches the total"


# --- PFS-2012.08.01: a PROV-JSON document per recorded run --------------------------
#
# The run record carries every fact a provenance document needs; what it
# lacked was a shape another tool reads without reading this package's docs.
# W3C PROV, serialized as PROV-JSON, one document per recorded run, written by
# the products stage (the author's decision of 2026-09-08, design 68).


def _steady_workspace_with_provenance(tmp_path):
    """One converged steady record with the provenance fields filled, and one failed."""
    from pyflightstream.workspace import CampaignWorkspace, RunRecord, RunStatus

    workspace = CampaignWorkspace.init(tmp_path / "camp")
    (workspace.inputs_dir / "pproc" / "p001.toml").write_text(
        '[groups]\n"1" = "all"\n', encoding="utf-8"
    )
    raw = workspace.sim_dir("3207") / "outputs"
    raw.mkdir(parents=True)
    (raw / "POLAR-3207_M20AL-020BE+000.txt").write_text(LOADS, encoding="utf-8")
    common: dict[str, object] = dict(
        sim_id="3207",
        fs_version_requested="26.120",
        fs_version_reported="26.1",
        fs_build="7012026",
        fs_exe="C:/builds/26120/FlightStream.exe",
        fs_exe_sha256="e" * 64,
        package_version="0.13.0.dev0",
        package_commit="8f7740f",
        package_dirty=False,
        script_path="scripts/POLAR-3207_M20AL-020BE+000.fs",
        script_sha256="c" * 64,
        inputs_sha256={"10_WING.fsm": "a" * 64, "10_WING.boundaries.json": "b" * 64},
        raw_flag=False,
        pproc="p001",
        description="STEADY_WB",
        mach=0.2,
        reference={"SREF": 50.0, "CREF": 2.526, "BREF": 20.0, "XMOM": 9.152},
        executor={
            "class_name": "LocalExecutor",
            "argv": ["C:/builds/26120/FlightStream.exe", "-hidden", "-script", "run.fs"],
        },
        wall_time_s=12.5,
    )
    # Guarded so the RED measurement lands on the assertion rather than on
    # the record refusing a field it does not have yet (extra="forbid").
    if "started_at" in RunRecord.model_fields:
        common["started_at"] = "2026-09-08T21:41:07+00:00"
        common["finished_at"] = "2026-09-08T21:41:19+00:00"
    workspace.append_record(
        RunRecord(
            run_id="camp/sim_3207/AL-020",
            point_name="AL-020",
            sweep_name="AL-020",
            point={"alpha": -2.0},
            status=RunStatus.CONVERGED,
            outputs=["outputs/POLAR-3207_M20AL-020BE+000.txt"],
            **common,
        )
    )
    workspace.append_record(
        RunRecord(
            run_id="camp/sim_3207/AL+020",
            point_name="AL+020",
            sweep_name="AL+020",
            point={"alpha": 2.0},
            status=RunStatus.FAILED_EXECUTION,
            outputs=[],
            error="the solver returned 3",
            **common,
        )
    )
    return workspace


def _read_prov_json(path):
    """A small PROV-JSON reader: the structure, and that every relation resolves.

    Every ``used`` names an activity and an entity the document declares,
    every ``wasGeneratedBy`` an entity and the activity, every
    ``wasAssociatedWith`` an agent, every ``wasAttributedTo`` an entity and
    an agent. Returns the parsed document once it holds.
    """
    import json

    document = json.loads(Path(path).read_text(encoding="utf-8"))
    for key in ("prefix", "entity", "activity", "agent"):
        assert key in document, f"{path} carries no {key!r}"
    assert "prov" in document["prefix"] and "pyfs" in document["prefix"]
    entities, activities, agents = document["entity"], document["activity"], document["agent"]
    relations = {
        "used": ("prov:activity", activities, "prov:entity", entities),
        "wasGeneratedBy": ("prov:entity", entities, "prov:activity", activities),
        "wasAssociatedWith": ("prov:activity", activities, "prov:agent", agents),
        "wasAttributedTo": ("prov:entity", entities, "prov:agent", agents),
    }
    for relation, (left, left_in, right, right_in) in relations.items():
        for name, entry in document.get(relation, {}).items():
            assert entry[left] in left_in, f"{relation} {name} names {entry[left]!r}, not declared"
            assert entry[right] in right_in, (
                f"{relation} {name} names {entry[right]!r}, not declared"
            )
    return document


def test_pyfs_matrix_post_writes_a_prov_json_document_per_recorded_run(tmp_path):
    """PFS-2012.08.01. One PROV-JSON document per recorded run, failed runs
    included, under post/<stem>/provenance/, named in products.json under
    ``provenance`` keyed by run id: entities for every staged input, the script
    and every collected output with their sha256, one activity for the solver
    run with its start, end and argv, agents for the package and the solver."""
    import hashlib
    import json

    from pyflightstream.post.products import write_campaign_products

    workspace = _steady_workspace_with_provenance(tmp_path)
    write_campaign_products(workspace)
    out = workspace.root / "post" / "products"
    manifest = json.loads((out / "products.json").read_text(encoding="utf-8"))
    assert "provenance" in manifest, f"products.json carries {sorted(manifest)} and no provenance"
    assert manifest["provenance"] == {
        "camp/sim_3207/AL-020": "provenance/camp_sim_3207_AL-020.prov.json",
        "camp/sim_3207/AL+020": "provenance/camp_sim_3207_AL+020.prov.json",
    }
    for relative in manifest["provenance"].values():
        assert (out / relative).is_file(), f"{relative} was named and not written"

    document = _read_prov_json(out / "provenance" / "camp_sim_3207_AL-020.prov.json")
    entities = document["entity"]
    by_sha = {entry.get("pyfs:sha256"): name for name, entry in entities.items()}
    assert "a" * 64 in by_sha and "b" * 64 in by_sha, "every staged input is an entity"
    assert "c" * 64 in by_sha, "the script is an entity carrying its sha256"
    # Of the file's BYTES, which on Windows carry the line endings write_text
    # gave them, not of the text the test holds.
    loads_file = workspace.sim_dir("3207") / "outputs" / "POLAR-3207_M20AL-020BE+000.txt"
    loads_sha = hashlib.sha256(loads_file.read_bytes()).hexdigest()
    assert loads_sha in by_sha, "the collected output carries the sha256 of the file itself"
    assert entities[by_sha[loads_sha]]["pyfs:sha256_from"] == "file"
    assert by_sha[loads_sha].endswith("POLAR-3207_M20AL-020BE+000.txt")

    (activity_name, activity), *rest = document["activity"].items()
    assert not rest, "one activity, the solver run"
    assert activity["pyfs:argv"] == [
        "C:/builds/26120/FlightStream.exe",
        "-hidden",
        "-script",
        "run.fs",
    ]
    assert activity["prov:startTime"] == "2026-09-08T21:41:07+00:00"
    assert activity["prov:endTime"] == "2026-09-08T21:41:19+00:00"
    assert activity["pyfs:wall_time_s"] == 12.5

    agents = document["agent"]
    versions = {entry.get("pyfs:version") for entry in agents.values()}
    assert "0.13.0.dev0" in versions, "the package at its version is an agent"
    assert {entry.get("pyfs:commit") for entry in agents.values()} >= {"8f7740f"}
    builds = {entry.get("pyfs:build") for entry in agents.values()}
    assert "7012026" in builds, "the solver build is an agent"
    assert {entry.get("pyfs:executable_sha256") for entry in agents.values()} >= {"e" * 64}
    assert {entry.get("pyfs:version_reported") for entry in agents.values()} >= {"26.1"}

    used = {entry["prov:entity"] for entry in document["used"].values()}
    assert used == {by_sha["a" * 64], by_sha["b" * 64], by_sha["c" * 64]}, (
        "the activity used every staged input and the script, and nothing else"
    )
    generated = {entry["prov:entity"] for entry in document["wasGeneratedBy"].values()}
    assert generated == {by_sha[loads_sha]}
    assert {e["prov:activity"] for e in document["wasGeneratedBy"].values()} == {activity_name}
    associated = {entry["prov:agent"] for entry in document["wasAssociatedWith"].values()}
    assert associated == set(agents), "the run is associated with both agents"
    assert document["wasAttributedTo"], "the outputs are attributed"

    # The failed run has no output and no generation, and still its document.
    failed = _read_prov_json(out / "provenance" / "camp_sim_3207_AL+020.prov.json")
    assert "wasGeneratedBy" not in failed or failed["wasGeneratedBy"] == {}
    assert len(failed["used"]) == 3

    # The docs name the folder and the format.
    page = workflow_docs_text()
    assert "PROV-JSON" in page and ".prov.json" in page


# --- PFS-2014.01.02 and .01.01: the author's plot format ------------------------------------
#
# The author's existing tooling opens a fixed-width text polar file. The committed
# fixture has that file's SHAPE, read off a file of the author's; every value in it is
# synthetic, invented for the tier-3 wing of the tour's row 1001.

HER_FORMAT_SAMPLE = FIXTURES / "custom_polar_format_sample.dat"

#: ``Tue Sep 08 23:41:07  2026``: weekday, month, zero-padded day, clock, two
#: spaces, year. The author's sample carries the two spaces.
DATE_LINE = r"^[A-Z][a-z]{2} [A-Z][a-z]{2} \d{2} \d{2}:\d{2}:\d{2}  \d{4}$"


def _her_format_functions():
    from pyflightstream.post import products as module

    writer = getattr(module, "write_custom_polar_format", None)
    reader = getattr(module, "read_custom_polar_format", None)
    assert writer is not None and reader is not None, (
        "post.products has no writer and reader of the custom polar format (PFS-2014.01)"
    )
    return writer, reader


def test_her_plot_format_sample_against_the_stage_product(tmp_path):
    """PFS-2014.01.02. The fixture is the specification: its rows fed through the
    writer come back byte for byte, except line 3, the write time, which is
    masked and matched against the date pattern. The fixture's shape was read
    off a file of the author's; every value in it is synthetic."""
    import re

    write_custom_polar_format, read_custom_polar_format = _her_format_functions()
    expected = HER_FORMAT_SAMPLE.read_bytes()
    assert b"\r" not in expected, "the fixture is pinned LF (.gitattributes)"
    table = read_custom_polar_format(HER_FORMAT_SAMPLE)
    assert table.polar == "1001" and table.mach == 0.1 and table.group == 1
    assert table.description == "STEADY_polar_AL_sweep_MACH_REmi_pins_from_the_setup"
    assert table.reference.sref_m2 == 8.0 and table.reference.xmom_m == 0.25
    assert len(table.rows) == 13 and [row["ALPHA"] for row in table.rows][:3] == [-2.0, -1.0, 0.0]

    written = write_custom_polar_format(
        tmp_path / "1001_M10_g01.dat",
        polar=table.polar,
        description=table.description,
        group=table.group,
        mach=table.mach,
        reference=table.reference,
        rows=[tuple(row[name] for name in COEFFICIENT_COLUMNS) for row in table.rows],
    )
    actual = written.read_bytes()
    actual_lines = actual.split(b"\n")
    expected_lines = expected.split(b"\n")
    assert re.match(DATE_LINE, actual_lines[2].decode("ascii")), actual_lines[2]
    assert re.match(DATE_LINE, expected_lines[2].decode("ascii")), expected_lines[2]
    actual_lines[2] = expected_lines[2] = b"<date>"
    assert actual_lines == expected_lines, "the writer's bytes differ from the fixture's"

    # The writer's docstring is the specification: every line of the format named.
    specification = write_custom_polar_format.__doc__ or ""
    for line in range(1, 10):
        assert f"line {line}" in specification, f"the docstring names no line {line}"
    assert "len(columns)" in specification
    assert "up to five decimals" in specification
    assert "leading" in specification and "blank" in specification


def test_pyfs_matrix_post_writes_her_format_beside_the_polar_tables_when_asked(tmp_path):
    """PFS-2014.01.01. ``[products] custom_polar_format = true`` on the pproc artifact
    writes ``P<POL>-<GROUP>-ACOEF.dat`` beside every group ACOEF table the stage
    writes, products.json names it, the reader opens it, and write, read, write
    again is byte equal. Without the key nothing is written."""
    import json

    from pyflightstream.post.products import write_campaign_products
    from pyflightstream.workspace import CampaignWorkspace, RunRecord, RunStatus

    write_custom_polar_format, read_custom_polar_format = _her_format_functions()

    def _workspace(root, pproc_text):
        workspace = CampaignWorkspace.init(root)
        (workspace.inputs_dir / "pproc" / "p001.toml").write_text(pproc_text, encoding="utf-8")
        raw = workspace.sim_dir("3207") / "outputs"
        raw.mkdir(parents=True)
        (raw / "POLAR-3207_M20AL-020BE+000.txt").write_text(LOADS, encoding="utf-8")
        workspace.append_record(
            RunRecord(
                run_id="camp/sim_3207/M200AL-020",
                point_name="M200AL-020",
                sweep_name="M200AL+sweep",
                sim_id="3207",
                point={"alpha": -2.0},
                fs_version_requested="26.120",
                package_version="0.13.0.dev0",
                script_sha256="",
                raw_flag=False,
                status=RunStatus.CONVERGED,
                outputs=["outputs/POLAR-3207_M20AL-020BE+000.txt"],
                pproc="p001",
                description="STEADY_WB",
                mach=0.2,
                # q_ref = 0.5 RHO VREF^2 needs the point's density (design 4): a record
                # without one states no airframe coefficient.
                density_kg_m3=1.225,
                reference={"SREF": 50.0, "CREF": 2.526, "BREF": 20.0, "XMOM": 9.152},
            )
        )
        return workspace

    asked = _workspace(
        tmp_path / "asked",
        '[groups]\n"1" = "all"\n"3" = "W"\n[products]\ncustom_polar_format = true\n',
    )
    with warnings.catch_warnings():
        warnings.simplefilter("error", PyflightstreamDeprecationWarning)
        assert asked.resolve_pproc("p001").products.custom_polar_format is True
    written = write_campaign_products(asked)
    out = asked.root / "post" / "products"
    # FR-88: under polars/, one file set per polar named by its number and group
    # (0.58.0, D29): no sweep name, no Mach token.
    stem = "P3207-g01-ACOEF"
    # Since 0.26.0 every post writes its own log beside the manifest, and
    # since 0.27.0 its machine-readable twin (R02).
    assert sorted(p.name for p in out.iterdir()) == [
        "polars",
        "post.log",
        "post.log.json",
        "products.json",
        "provenance",
    ]
    names = sorted(p.name for p in (out / "polars").iterdir())
    assert names == [
        "FAM-ACOEF-P3207.csv",
        "FAM-DIM-P3207.csv",
        "P3207-AIRFRAME-ACOEF.csv",
        "P3207-AIRFRAME-ACOEF.dat",
        "P3207-AIRFRAME-DIM.csv",
        "P3207-TOTAL-ACOEF.csv",
        "P3207-TOTAL-ACOEF.dat",
        "P3207-TOTAL-DIM.csv",
        "P3207-g01-ACOEF.csv",
        "P3207-g01-ACOEF.dat",
        "P3207-g01-DIM.csv",
        "P3207-g03-ACOEF.csv",
        "P3207-g03-ACOEF.dat",
        "P3207-g03-DIM.csv",
    ], names
    assert {p.name for p in written} >= {f"{stem}.dat", "P3207-g03-ACOEF.dat"}
    manifest = json.loads((out / "products.json").read_text(encoding="utf-8"))
    assert manifest["products"][f"polars/{stem}.dat"]["runs"] == ["camp/sim_3207/M200AL-020"]

    # The custom format keeps its external %10.5f contract. The CSV now carries
    # more coefficient digits, so compare both at the custom format's precision.
    table = read_custom_polar_format(out / "polars" / f"{stem}.dat")
    assert table.polar == "3207" and table.mach == 0.2
    assert table.description == "STEADY_WB"
    _, csv_rows = read_csv_table(out / "polars" / f"{stem}.csv")
    # 0.58.0 renamed the moment columns (CR<f>25 -> Cl<f>, CM<f>25 -> Cm<f>, CN<f>25 -> Cn<f>);
    # the custom format keeps its external names.
    renamed = {"CR": "Cl", "CM": "Cm", "CN": "Cn"}

    def new_name(column):
        if column[:2] in renamed and column.endswith("25"):
            return renamed[column[:2]] + column[2:-2]
        return column

    assert [f"{table.rows[0][c]:.5f}" for c in COEFFICIENT_COLUMNS] == [
        f"{float(csv_rows[0][new_name(c)]):.5f}" for c in COEFFICIENT_COLUMNS
    ]
    assert [f"{table.rows[0][c]:.5f}" for c in COEFFICIENT_COLUMNS] == HER_ROW
    text = (out / "polars" / f"{stem}.dat").read_text(encoding="ascii")
    assert text.splitlines()[:2] == ["FlightStream - STEADY_WB", "320720"]
    # Line 4 states the reference-column count and the group by its GROUP_ID (100 + k for
    # the k-th [groups] key, group-files page); lines 7 and 8 are the row and column counts.
    assert text.splitlines()[3] == "007 101"
    assert text.splitlines()[6:8] == [f"{len(table.rows):03d}", "024"]

    # Write, read, write again: byte equal, the date carried through.
    first = (out / "polars" / f"{stem}.dat").read_bytes()
    again = write_custom_polar_format(
        tmp_path / "again.dat",
        polar=table.polar,
        description=table.description,
        group=table.group,
        mach=table.mach,
        reference=table.reference,
        rows=[tuple(row[name] for name in COEFFICIENT_COLUMNS) for row in table.rows],
        date=table.date,
    )
    assert again.read_bytes() == first
    # The group number on line 4 is the group's GROUP_ID (design 4.4: 100 + k for the k-th
    # declared group); the l2 lane report names the number 01 shared by AIRFRAME and group 1
    # as a defect for the integration step.
    assert table.group == 101

    silent = _workspace(tmp_path / "silent", '[groups]\n"1" = "all"\n')
    write_campaign_products(silent)
    assert sorted(p.name for p in (silent.root / "post" / "products" / "polars").iterdir()) == [
        "FAM-ACOEF-P3207.csv",
        "FAM-DIM-P3207.csv",
        "P3207-AIRFRAME-ACOEF.csv",
        "P3207-AIRFRAME-DIM.csv",
        "P3207-TOTAL-ACOEF.csv",
        "P3207-TOTAL-DIM.csv",
        "P3207-g01-ACOEF.csv",
        "P3207-g01-DIM.csv",
    ], "without the key the custom format is not written"

    # The docs name the key and what the format is for.
    page = workflow_docs_text()
    assert "custom_polar_format" in page and "existing tooling" in page


# --- PFS-2031.18.01: the per-step exports of a windowed point as a series ------------

PROBES = (Path(__file__).parent / "fixtures" / "probe_points_26.120.txt").read_text(
    encoding="utf-8"
)


def _windowed_workspace(tmp_path, *, window, reductions=None, kinds=("", "_sloads", "_probes")):
    """One converged unsteady record whose simulation folder holds stamped exports.

    The loads, sectional loads and probe fixtures of this module stand in
    for what the solver stamps on every step of the window, ``_cp`` and
    ``.dat`` files beside them; the whole-run exports sit under ``outputs/``.
    """
    from pyflightstream.workspace import CampaignWorkspace, RunRecord, RunStatus

    workspace = CampaignWorkspace.init(tmp_path / "camp")
    (workspace.inputs_dir / "pproc" / "p001.toml").write_text(
        '[groups]\n"1" = "all"\n', encoding="utf-8"
    )
    sim = workspace.sim_dir("7001")
    raw = sim / "outputs"
    raw.mkdir(parents=True)
    (raw / "AL-020.txt").write_text(LOADS, encoding="utf-8")
    texts = {"": LOADS, "_sloads": SLOADS, "_probes": PROBES}
    for step in range(int(window["first_step"]), int(window["time_iterations"]) + 1):
        for kind in kinds:
            (sim / f"AL-020{kind}_iteration={step}.txt").write_text(texts[kind], encoding="utf-8")
        (sim / f"AL-020_cp_iteration={step}.txt").write_text("cp", encoding="utf-8")
        (sim / f"AL-020_iteration={step}.dat").write_text("tecplot", encoding="utf-8")
    fields: dict[str, object] = dict(
        run_id="camp/sim_7001/AL-020",
        point_name="AL-020",
        sweep_name="AL-020",
        sim_id="7001",
        point={"alpha": -2.0},
        fs_version_requested="26.123",
        package_version="0.14.0.dev0",
        script_sha256="",
        raw_flag=False,
        status=RunStatus.CONVERGED,
        outputs=["outputs/AL-020.txt"],
        pproc="p001",
        recipe="unsteady_rotor",
        description="ROTOR_UNSTEADY",
        mach=0.2,
        reference={"SREF": 50.0, "CREF": 2.526, "BREF": 20.0},
        export_window=window,
        action_count=int(window["time_iterations"]),
    )
    if reductions is not None:
        fields["reductions"] = reductions
    workspace.append_record(RunRecord(**fields))
    return workspace


def _after_run_block(columns):
    """The table's own columns: those after the last column of the run block (FR-3778)."""
    from pyflightstream.post._block_scope import RUN_BLOCK_LAST

    return list(columns[columns.index(RUN_BLOCK_LAST) + 1 :])


def _series(workspace, name):
    import csv

    path = workspace.root / "post" / "products" / "series" / name
    assert path.is_file(), (
        sorted(p.name for p in path.parent.iterdir())
        if path.parent.is_dir()
        else "no series folder"
    )
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        return list(reader.fieldnames or ()), list(reader)


def test_a_windowed_point_gets_one_series_table_per_export_kind(tmp_path):
    """PFS-2031.18.01: the stamped exports of the window, one table per kind under
    series/, a row per step (and per section or probe), the step's time and azimuth
    from the record's clock, which is the counter program's own arithmetic. RED on
    d908092: no series folder."""
    window = {
        "stated_form": "iterations",
        "stated_value": 3.0,
        "first_step": 3,
        "time_iterations": 5,
        "delta_time_s": 0.01,
        "step_deg": 30.0,
    }
    workspace = _windowed_workspace(tmp_path, window=window)
    write_campaign_products(workspace)
    columns, rows = _series(workspace, "AL-020_loads_series.csv")
    # `STEP` SINCE 0.24.0: one name for the solver step across every table. Every
    # table opens with `POL` and the run block (FR-3778); the table's own columns
    # follow the block's last column.
    assert columns[0] == "POL", columns
    assert _after_run_block(columns)[:3] == ["STEP", "time_s", "azimuth_deg"], columns
    assert [int(r["STEP"]) for r in rows] == [3, 4, 5]
    assert [float(r["time_s"]) for r in rows] == pytest.approx([0.03, 0.04, 0.05])
    assert [float(r["azimuth_deg"]) for r in rows] == pytest.approx([90.0, 120.0, 150.0])
    assert "W_CL" in columns and "Total_CL" in columns and "B_CMy" in columns, columns
    assert float(rows[0]["Total_CL"]) == pytest.approx(0.1882829, abs=1e-5), "five decimals"
    columns, rows = _series(workspace, "AL-020_sections_series.csv")
    # The sections series leads with its block's identity since 0.24.0 (RI-04).
    assert columns[0] == "POL" and "Chord" in columns, columns
    assert _after_run_block(columns)[:2] == ["STEP", "time_s"], columns
    assert [int(r["STEP"]) for r in rows] == [3, 3, 4, 4, 5, 5], "two sections per step"
    columns, rows = _series(workspace, "AL-020_probes_series.csv")
    assert columns[0] == "POL" and "Cp" in columns, columns
    assert _after_run_block(columns)[:3] == ["STEP", "time_s", "azimuth_deg"], columns
    assert len(rows) == 3 * 12 and {int(r["STEP"]) for r in rows} == {3, 4, 5}
    index = _products_manifest(workspace)["products"]
    entry = index["series/AL-020_loads_series.csv"]
    assert entry["steps"] == [3, 5] and entry["steps_tabled"] == [3, 4, 5], entry
    assert len(entry["sections_files"]) == 3 and len(entry["tecplot_files"]) == 3, entry
    assert all(name.endswith(".dat") for name in entry["tecplot_files"]), entry["tecplot_files"]
    assert "series/AL-020_probes_series.csv" in index


def test_a_rebuild_archives_the_series_tables_it_rewrites_as_it_does_every_product(tmp_path):
    """The series were the one product a rebuild rewrote in place.

    `_point_series` accepted `archive` and never used it, so a second
    `pyfs-matrix post` archived polars, probes, sections and provenance and
    overwrote series/. Measured 2026-09-14 on a rotor campaign rebuilt twice,
    before any test named it. Each table of the first build must be under
    series/archive/<the rebuild's stamp>/ with its own bytes.
    """
    from datetime import datetime

    from pyflightstream.post.products import PRODUCT_ARCHIVE_DIR, PRODUCT_ARCHIVE_STAMP

    window = {
        "stated_form": "iterations",
        "stated_value": 3.0,
        "first_step": 3,
        "time_iterations": 5,
        "delta_time_s": 0.01,
        "step_deg": 30.0,
    }
    workspace = _windowed_workspace(tmp_path, window=window)
    series = workspace.root / "post" / "products" / "series"
    write_campaign_products(workspace)
    names = ("AL-020_loads_series.csv", "AL-020_sections_series.csv", "AL-020_probes_series.csv")
    for name in names:
        (series / name).write_text(f"the first build of {name}", encoding="utf-8")
    stamp = datetime(2026, 9, 14, 21, 14, 12)

    write_campaign_products(workspace, overwrite=True, archive=True, archive_stamp=stamp)

    folder = series / PRODUCT_ARCHIVE_DIR / stamp.strftime(PRODUCT_ARCHIVE_STAMP)
    for name in names:
        archived = folder / name
        assert archived.is_file(), (
            f"the rebuild rewrote series/{name} in place and kept no copy; "
            f"{PRODUCT_ARCHIVE_DIR}/ holds "
            f"{sorted(p.name for p in folder.parent.rglob('*')) if folder.parent.exists() else []}"
        )
        assert archived.read_text(encoding="utf-8") == f"the first build of {name}"
        assert (series / name).read_text(encoding="utf-8").startswith("POL,POINT_ID,"), (
            "the rebuild archived the table and did not write the new one"
        )


def test_force_overwrite_keeps_no_copy_of_the_series_either(tmp_path):
    """The escape is the only way to lose a series table, as for every product."""
    from pyflightstream.post.products import PRODUCT_ARCHIVE_DIR

    window = {
        "stated_form": "iterations",
        "stated_value": 3.0,
        "first_step": 3,
        "time_iterations": 4,
        "delta_time_s": 0.01,
    }
    workspace = _windowed_workspace(tmp_path, window=window)
    series = workspace.root / "post" / "products" / "series"
    write_campaign_products(workspace)

    write_campaign_products(workspace, overwrite=True, archive=False)

    assert (series / "AL-020_loads_series.csv").is_file()
    assert not (series / PRODUCT_ARCHIVE_DIR).exists(), (
        "archive=False kept a copy of the series, which is the one thing it exists not to do"
    )


def _series_call(tmp_path):
    """A workspace whose series tables exist, and the arguments that rewrite them."""
    from pyflightstream.workspace import CampaignWorkspace

    window = {
        "stated_form": "iterations",
        "stated_value": 3.0,
        "first_step": 3,
        "time_iterations": 4,
        "delta_time_s": 0.01,
    }
    workspace = _windowed_workspace(tmp_path, window=window)
    write_campaign_products(workspace)
    record = next(r for r in CampaignWorkspace(workspace.root).read_manifest() if r.export_window)
    arguments = {
        "sim_dir": workspace.sim_dir(record.sim_id),
        "record": record,
        "stem": "AL-020",
        "out": workspace.root / "post" / "products",
    }
    return workspace, arguments


def test_a_target_alone_decides_what_becomes_of_an_existing_series_table(tmp_path):
    """One rule, which the API, QA and architecture lenses asked for.

    With the archiver passed in, the series writer also kept its own overwrite
    gate, so a target that left the table in place was then refused unless
    overwrite was set: the stage's archive=False with overwrite=False rewrote
    the polars and refused the series. A given target decides alone now, as
    it does for every product the stage writes through its archiver.
    """
    from pyflightstream.post.series import write_point_series

    workspace, arguments = _series_call(tmp_path)
    table = workspace.root / "post" / "products" / "series" / "AL-020_loads_series.csv"
    table.write_text("the first build", encoding="utf-8")
    seen = []

    def leave_it(path):
        seen.append(path.name)
        return path

    write_point_series(workspace.root, target=leave_it, **arguments)

    assert "AL-020_loads_series.csv" in seen, seen
    assert table.read_text(encoding="utf-8").startswith("POL,STEP,"), "the table was not rewritten"


def test_a_series_table_is_written_where_its_target_says(tmp_path):
    """The seam the post stage takes: the table lands at the path the target returns."""
    from pyflightstream.post.series import write_point_series

    workspace, arguments = _series_call(tmp_path)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()

    written, names = write_point_series(
        workspace.root, target=lambda path: elsewhere / path.name, **arguments
    )

    assert (elsewhere / "AL-020_loads_series.csv").is_file(), sorted(elsewhere.iterdir())
    assert all(path.parent == elsewhere for path in written), written
    # The entries name the files that exist, as the stage's products.json entries do.
    assert sorted(names) == sorted(path.as_posix() for path in written), names


def test_the_series_writer_alone_still_refuses_an_existing_table_without_overwrite(tmp_path):
    """A library call with no target keeps the refusal, and says how to get past it."""
    from pyflightstream.post._tables import ProductExistsError
    from pyflightstream.post.series import write_point_series

    workspace, arguments = _series_call(tmp_path)

    with pytest.raises(ProductExistsError) as refused:
        write_point_series(workspace.root, **arguments)

    message = str(refused.value)
    assert (
        "pass overwrite=True" in message and "a target that decides what becomes of it" in message
    )
    assert "--overwrite" not in message, "the refusal names a command-line flag again"


def test_a_record_without_the_clock_writes_na_for_the_time_and_reads_the_azimuth_off_the_reductions(
    tmp_path,
):
    """A record written before 0.14.0 carries no clock: its time column stays blank
    rather than guessed, and its azimuth comes from the steps per revolution the
    reductions plan already carries."""
    window = {
        "stated_form": "iterations",
        "stated_value": 4.0,
        "first_step": 4,
        "time_iterations": 5,
    }
    workspace = _windowed_workspace(
        tmp_path, window=window, reductions={**ROTOR_PLAN, "steps_per_revolution": 12.0}
    )
    write_campaign_products(workspace)
    _, rows = _series(workspace, "AL-020_loads_series.csv")
    assert [r["time_s"] for r in rows] == ["NA", "NA"], rows
    assert [float(r["azimuth_deg"]) for r in rows] == pytest.approx([120.0, 150.0])


def test_a_stamped_file_the_parser_cannot_read_skips_that_series_and_not_the_stage(tmp_path):
    """The V&V lens of REL-0140: a truncated stamped file is the ordinary outcome of
    a run stopped mid-window, and it must cost that point its series and nothing
    else, as a refused polar costs its simulation and not the stage (PFS-2031.16).
    RED on 5a770de: the stage raised ProductError and wrote no products.json."""
    import warnings

    from pyflightstream._errors import PyflightstreamWarning

    window = {
        "stated_form": "iterations",
        "stated_value": 3.0,
        "first_step": 3,
        "time_iterations": 4,
        "delta_time_s": 0.01,
    }
    workspace = _windowed_workspace(tmp_path, window=window, kinds=("",))
    torn = workspace.sim_dir("7001") / "AL-020_iteration=4.txt"
    torn.write_text(LOADS[: LOADS.index("Surface, Cx")], encoding="utf-8")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", PyflightstreamWarning)
        write_campaign_products(workspace)
    manifest = _products_manifest(workspace)
    assert "series/camp/sim_7001/AL-020" in manifest["skipped"], manifest["skipped"]
    assert "iteration=4" in manifest["skipped"]["series/camp/sim_7001/AL-020"]
    assert any("series of camp/sim_7001/AL-020 not written" in str(w.message) for w in caught)
    assert not (workspace.root / "post" / "products" / "series").exists() or not list(
        (workspace.root / "post" / "products" / "series").glob("AL-020_loads_series.csv")
    ), "the torn point's loads series was written anyway"
    assert any(name.endswith("-g01-ACOEF.csv") for name in manifest["products"]), (
        "the polar still wrote"
    )


def test_p0430_a_torn_loads_file_costs_the_loads_series_and_not_the_other_kinds(tmp_path):
    """F-786: one kind's unreadable stamped file costs that kind's series only.

    A refusal in the loads kind stopped the loop, so the sections and probe series,
    read from other files, were lost with their manifest entries. They are now
    written and indexed, and the point's skip names the loads table and its file.
    """
    import warnings

    from pyflightstream._errors import PyflightstreamWarning

    window = {
        "stated_form": "iterations",
        "stated_value": 3.0,
        "first_step": 3,
        "time_iterations": 4,
        "delta_time_s": 0.01,
    }
    workspace = _windowed_workspace(tmp_path, window=window)
    torn = workspace.sim_dir("7001") / "AL-020_iteration=4.txt"
    torn.write_text(LOADS[: LOADS.index("Surface, Cx")], encoding="utf-8")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", PyflightstreamWarning)
        write_campaign_products(workspace)
    manifest = _products_manifest(workspace)
    reason = manifest["skipped"]["series/camp/sim_7001/AL-020"]
    assert "loads_series" in reason and "iteration=4" in reason, reason
    assert any("series of camp/sim_7001/AL-020 not written" in str(w.message) for w in caught)
    indexed = [name for name in manifest["products"] if name.startswith("series/")]
    assert any(name.endswith("AL-020_sections_series.csv") for name in indexed), indexed
    assert any(name.endswith("AL-020_probes_series.csv") for name in indexed), indexed
    assert not any(name.endswith("AL-020_loads_series.csv") for name in indexed), indexed


def test_a_step_the_solver_never_stamped_is_absent_from_the_series_and_named_in_the_index(tmp_path):
    """The record says which steps exist; a step without a file is not invented."""
    window = {
        "stated_form": "iterations",
        "stated_value": 2.0,
        "first_step": 2,
        "time_iterations": 4,
        "delta_time_s": 0.5,
    }
    workspace = _windowed_workspace(tmp_path, window=window, kinds=("",))
    (workspace.sim_dir("7001") / "AL-020_iteration=3.txt").unlink()
    write_campaign_products(workspace)
    _, rows = _series(workspace, "AL-020_loads_series.csv")
    assert [int(r["STEP"]) for r in rows] == [2, 4]
    assert [r["azimuth_deg"] for r in rows] == ["NA", "NA"], "no rotor, no azimuth"
    entry = _products_manifest(workspace)["products"]["series/AL-020_loads_series.csv"]
    assert entry["steps_tabled"] == [2, 4] and entry["steps"] == [2, 4]
    # NO PROBE EXPORT IS NO TABLE, AND A NAMED SKIP, since 0.24.0 (MT-06). This
    # asserted a header alone, which is what the manifest then recorded as a
    # product written.
    series = workspace.root / "post" / "products" / "series"
    assert not (series / "AL-020_probes_series.csv").exists()
    assert "series/AL-020_probes_series.csv" in _products_manifest(workspace)["skipped"]


def test_a_step_whose_surfaces_differ_from_the_first_refuses_the_loads_series_naming_both(tmp_path):
    """QA-7 of REL-0140: the wide loads table fixed its columns from the first
    stamped step and dropped, silently, a surface a later step added. One column
    set over every step, or the point's series is a recorded skip naming the step
    and the surfaces."""
    window = {
        "stated_form": "iterations",
        "stated_value": 3.0,
        "first_step": 3,
        "time_iterations": 4,
        "delta_time_s": 0.01,
    }
    workspace = _windowed_workspace(tmp_path, window=window, kinds=("",))
    later = workspace.sim_dir("7001") / "AL-020_iteration=4.txt"
    later.write_text(
        LOADS.replace(
            "     B,+0.0081038",
            "     Nacelle" + ",+0.0000000" * 9 + "\n     B,+0.0081038",
        ),
        encoding="utf-8",
    )
    write_campaign_products(workspace)
    skipped = _products_manifest(workspace)["skipped"]
    reason = skipped.get("series/camp/sim_7001/AL-020", "")
    assert "iteration=4" in reason and "'Nacelle'" in reason and "'W', 'B', 'Total'" in reason, (
        skipped
    )


def test_the_former_key_of_the_polar_format_is_refused_on_a_real_artifact(tmp_path):
    """The promise was KEPT at 0.16.0, so the old key no longer reads.

    This case replaces the one that asserted the shim forwarded. It is the
    same artifact, and the assertion runs the other way: a pproc file still
    stating `her_polar_format` is REFUSED when the workspace reads it, and
    the refusal names the key. The nine committed artifacts that stated it
    were migrated in the same change, so nothing in this estate meets this
    refusal; a user's own file might, which is why the message matters.
    """
    from pyflightstream.post.products import write_campaign_products
    from pyflightstream.workspace import CampaignWorkspace, RunRecord, RunStatus

    workspace = CampaignWorkspace.init(tmp_path / "old")
    (workspace.inputs_dir / "pproc" / "p001.toml").write_text(
        '[groups]\n"1" = "all"\n[products]\nher_polar_format = true\n', encoding="utf-8"
    )
    raw = workspace.sim_dir("3207") / "outputs"
    raw.mkdir(parents=True)
    (raw / "POLAR-3207_M20AL-020BE+000.txt").write_text(LOADS, encoding="utf-8")
    workspace.append_record(
        RunRecord(
            run_id="camp/sim_3207/AL-020",
            point_name="AL-020",
            sweep_name="AL-020",
            sim_id="3207",
            point={"alpha": -2.0},
            fs_version_requested="26.120",
            package_version="0.14.0",
            script_sha256="",
            raw_flag=False,
            status=RunStatus.CONVERGED,
            outputs=["outputs/POLAR-3207_M20AL-020BE+000.txt"],
            pproc="p001",
            description="STEADY_WB",
            mach=0.2,
            reference={"SREF": 50.0, "CREF": 2.526, "BREF": 20.0, "XMOM": 9.152},
        )
    )
    # SINCE 0.26.0 NOTHING BLOCKS BY DEFAULT: the artifact is still REFUSED, in
    # the words of the same InputArtifactError, but the refusal is a named skip
    # in products.json and a line in post.log, and the post completes for
    # whatever the recorded facts alone support (the closing round of 0.26.0,
    # fix O). The key is still named, which is what this case is about.
    import json

    write_campaign_products(workspace)
    manifest = json.loads(
        (workspace.products_dir(None) / "products.json").read_text(encoding="utf-8")
    )
    assert any("her_polar_format" in reason for reason in manifest["skipped"].values()), manifest
    assert "her_polar_format" in (workspace.products_dir(None) / "post.log").read_text(
        encoding="utf-8"
    )


def test_the_former_her_names_of_the_polar_format_are_gone(tmp_path):
    """The five names the 0.14.0 rename deprecated are removed at 0.16.0.

    The author's decision of 2026-09-09 was that `custom_` names the thing
    rather than a person. The forwarding shims carried the old spellings for
    two releases and this case is what the deadline guard asked for: each one
    now raises, and the NEW spelling still works, which is the half a
    deletion can silently take with it.
    """
    import warnings

    import pyflightstream.post as post
    from pyflightstream._errors import PyflightstreamDeprecationWarning
    from pyflightstream.cases import ProductsSpec
    from pyflightstream.post import products as products_module

    # THE KEY. `extra="forbid"` is what refuses it now, so the old spelling
    # is an unknown field rather than a deprecated one.
    with pytest.raises(ValueError, match="her_polar_format"):
        ProductsSpec.model_validate({"her_polar_format": True})
    with warnings.catch_warnings():
        warnings.simplefilter("error", PyflightstreamDeprecationWarning)
        assert ProductsSpec.model_validate({"custom_polar_format": True}).custom_polar_format

    # THE FOUR MODULE NAMES, each asserted gone AND its replacement asserted
    # present, because a module that lost both would pass the first half.
    for old, new in (
        ("HerPolarTable", "CustomPolarTable"),
        ("write_her_polar_format", "write_custom_polar_format"),
        ("read_her_polar_format", "read_custom_polar_format"),
    ):
        with pytest.raises(AttributeError, match=old):
            getattr(post, old)
        assert getattr(post, new) is not None
    # BOUND TO A NAME so the lookup is not a bare expression statement, which
    # ruff reads as useless and which would be deleted by the next sweep,
    # taking the assertion with it.
    with pytest.raises(AttributeError, match="her_polar_file_name"):
        _ = products_module.her_polar_file_name
    assert products_module.write_custom_polar_format is not None
    with pytest.raises(AttributeError):
        _ = post.no_such_name


def test_the_probe_positions_the_record_names_reach_the_delivered_table(tmp_path):
    """FR-91 end to end: the run writes them, the record names them, post joins.

    THE JOIN, and it is the only line that performs it. Blanked to an empty
    mapping, every post-stage module stayed green, because both ends were
    tested in isolation and nothing asserted that the field's VALUE flows (the
    QA lens scoring M33, 2026-09-11).

    The coordinates here are deliberately unlike anything else in the fixture,
    so a table that carried zeros, or blanks, or the vertex number again,
    fails. The frame likewise: `PUSHER_SMRP` appears nowhere else.
    """
    from pyflightstream.post.products import read_csv_table, write_campaign_products
    from pyflightstream.run._pending import _write_probe_points
    from pyflightstream.workspace import RunRecord

    workspace = _unsteady_workspace(tmp_path, reductions=None)
    # The artifact DECLARES a probe entry, which is where the column names of
    # the numbered groups come from: the writer composes them forward from
    # these parameters rather than matching a pattern against the header.
    (workspace.inputs_dir / "pproc" / "p001.toml").write_text(
        '[groups]\n"1" = "all"\n'
        '\n[[probes]]\nkind = "instantaneous"\n'
        'frame = "PUSHER_SMRP"\n'
        'parameters = ["MACH", "VELOCITY"]\n',
        encoding="utf-8",
    )
    # A plots export carrying the NUMBERED GROUPS a probe entry produces, one
    # column per declared parameter per point, which is the shape the writer
    # composes its names against.
    probe_export = "Time-step,CL_MRP_TOTAL,MACH1,VELOCITY1,MACH2,VELOCITY2\n" + "".join(
        f"{i}.0000,{0.1 * i:.5f},{0.2 + i:.5f},{70.0 + i:.5f},{0.3 + i:.5f},{80.0 + i:.5f},\n"
        for i in range(1, 5)
    )
    (workspace.sim_dir("7001") / "outputs" / "AL-020_plots.txt").write_text(
        PLOTS_HEADER
        + probe_export
        + "-" * 60
        + "\n     Force Units: Coefficients\n"
        + "Software : Flightstream version 26.1, build #7012026\n",
        encoding="utf-8",
    )

    # THE RUN'S OWN WRITER, so this case exercises the file the run stage
    # actually produces rather than one the test hand-shaped.
    sim_dir = workspace.sim_dir("7001")
    relative = _write_probe_points(
        sim_dir,
        "7001",
        [
            (1, -3.25, 7.5, 11.75, "PUSHER_SMRP"),
            (2, -3.25, 7.5, 12.75, "PUSHER_SMRP"),
        ],
    )
    assert relative is not None

    # The record NAMES that file, which is the half the post stage reads.
    records = workspace.read_manifest()
    assert len(records) == 1
    updated = records[0].model_copy(update={"probe_points_file": relative})
    (workspace.root / "runs.json").unlink()
    workspace.append_record(RunRecord(**updated.model_dump()))

    write_campaign_products(workspace)
    table = workspace.root / "post" / "products" / "probes" / "AL-020_probes.csv"
    assert table.is_file(), sorted(
        p.name for p in (workspace.root / "post" / "products" / "probes").iterdir()
    )
    columns, rows = read_csv_table(table)
    assert columns[0] == "POL"
    assert beyond_the_block(columns)[:6] == ("PROBE", "X", "Y", "Z", "FRAME", "STEP")
    placed = {
        int(float(row["PROBE"])): (float(row["X"]), float(row["Y"]), float(row["Z"]))
        for row in rows
    }
    assert placed[1] == (-3.25, 7.5, 11.75)
    assert placed[2] == (-3.25, 7.5, 12.75)
    assert {row["FRAME"] for row in rows} == {"PUSHER_SMRP"}


def test_an_unreadable_positions_file_costs_the_probe_table_and_nothing_else(tmp_path):
    """F1 of round two, and the worst finding of the two rounds.

    Round one asked that a positions file which is THERE and cannot be read
    stop reading like a run recorded before the feature. I made it raise, and
    the QA lens then measured what the raise costs: `write_campaign_products`
    catches `ProductError` per SIMULATION, so one truncated file took that
    simulation's polar table, its plots tables and every reduction with it.
    Strictly worse than the silence it replaced, and against this module's own
    stated rule that a file it cannot read costs the simulation none of its
    other products.

    So the refusal is caught at its call site and recorded. This asserts BOTH
    halves: the skip is recorded naming the file, and the polar table is still
    written.
    """
    from pyflightstream.post.products import write_campaign_products
    from pyflightstream.workspace import RunRecord

    workspace = _unsteady_workspace(tmp_path, reductions=None)
    sim_dir = workspace.sim_dir("7001")
    (sim_dir / "profiles").mkdir(parents=True, exist_ok=True)
    broken = sim_dir / "profiles" / "7001_probe_points.csv"
    # A file that is THERE and that `read_csv_table` refuses. Measured on
    # three shapes: binary bytes and a one-column table both PARSE, and an
    # EMPTY file raises. Empty is also the shape a crash between the open and
    # the first write actually leaves behind.
    broken.write_bytes(b"")
    records = workspace.read_manifest()
    updated = records[0].model_copy(update={"probe_points_file": "profiles/7001_probe_points.csv"})
    (workspace.root / "runs.json").unlink()
    workspace.append_record(RunRecord(**updated.model_dump()))

    write_campaign_products(workspace)
    manifest = _products_manifest(workspace)
    skipped = manifest.get("skipped", {})
    assert any("7001_probe_points.csv" in key for key in skipped), skipped
    # AND THE PRODUCTS THAT HAVE NOTHING TO DO WITH IT ARE STILL THERE.
    polars = sorted(p.name for p in (workspace.root / "post" / "products" / "polars").iterdir())
    assert polars, "the simulation lost its polar table to an unreadable probe positions file"


def test_an_unsteady_point_with_a_steady_probe_export_gets_the_history_table(tmp_path):
    """F2 of round two: the filesystem-to-data change was untested BOTH ways.

    Reverting it to `if not probe_target.exists()` was green, and so was
    `if True:`, which deletes the rule entirely. The rule is FR-90's: two
    writers racing for one name is the duplicate that requirement is about,
    and the steady export is the fuller of the two.

    THE FIXTURE GIVES THE POINT BOTH, which is the only shape that can tell
    the two apart: a steady probe export AND an unsteady plots export with
    numbered groups. Until 0.25.0 the steady one won, and the way to tell is the
    boundary-layer column, which only the steady export carries.

    SINCE 0.25.0 (F01) THE HISTORY WINS on an unsteady point: its probes table
    is always the plots history, and the steady export is never read for it.
    """
    from pyflightstream.post.products import read_csv_table, write_campaign_products
    from pyflightstream.run._pending import _write_probe_points
    from pyflightstream.workspace import RunRecord

    workspace = _unsteady_workspace(tmp_path, reductions=None)
    (workspace.inputs_dir / "pproc" / "p001.toml").write_text(
        '[groups]\n"1" = "all"\n'
        '\n[[probes]]\nkind = "instantaneous"\n'
        'frame = "PUSHER_SMRP"\n'
        'parameters = ["MACH", "VELOCITY"]\n',
        encoding="utf-8",
    )
    probe_export = "Time-step,CL_MRP_TOTAL,MACH1,VELOCITY1\n" + "".join(
        f"{i}.0000,{0.1 * i:.5f},{0.2 + i:.5f},{70.0 + i:.5f},\n" for i in range(1, 5)
    )
    outputs = workspace.sim_dir("7001") / "outputs"
    (outputs / "AL-020_plots.txt").write_text(
        PLOTS_HEADER
        + probe_export
        + "-" * 60
        + "\n     Force Units: Coefficients\n"
        + "Software : Flightstream version 26.1, build #7012026\n",
        encoding="utf-8",
    )
    # AND a steady probe-points export for the same point.
    steady = (Path(__file__).parent / "fixtures" / "probe_points_26.120.txt").read_text(
        encoding="utf-8"
    )
    (outputs / "AL-020_probes.txt").write_text(steady, encoding="utf-8")

    relative = _write_probe_points(
        workspace.sim_dir("7001"), "7001", [(1, 0.0, 1.0, 2.0, "PUSHER_SMRP")]
    )
    records = workspace.read_manifest()
    updated = records[0].model_copy(
        update={
            "probe_points_file": relative,
            "outputs": [
                "outputs/AL-020.txt",
                "outputs/AL-020_plots.txt",
                "outputs/AL-020_probes.txt",
            ],
        }
    )
    (workspace.root / "runs.json").unlink()
    workspace.append_record(RunRecord(**updated.model_dump()))

    write_campaign_products(workspace)
    table = workspace.root / "post" / "products" / "probes" / "AL-020_probes.csv"
    assert table.is_file()
    columns, _ = read_csv_table(table)
    # The boundary layer is the steady export's and the unsteady one has none,
    # so this tells which writer won without asserting on either's name.
    # F01 (0.25.0) REVERSED THE WINNER: an unsteady point's probes table is
    # ALWAYS the plots history, and the probe-points export is never read for it.
    assert "momentum_thickness" not in columns, columns
    assert "STEP" in columns, columns


# --- GOAL-019 item 5: post ARCHIVES rather than overwrites -------------------


def test_goal019_post_an_existing_product_is_archived_before_it_is_rewritten(tmp_path):
    """Her instruction of 2026-09-12, and the defect it answers.

    PFS-2038.02 makes a regenerated SUPER file report DIFFERENT numbers,
    to the correct ones. Without an archive the table that said something
    else is gone and nothing records that it ever did, which is the half
    of that fix a user would have felt.
    """
    from pyflightstream.post.products import (
        PRODUCT_ARCHIVE_DIR,
        _refuse_an_existing_product,
    )

    product = tmp_path / "post" / "matriz" / "polars" / "POLAR-1.csv"
    product.parent.mkdir(parents=True)
    product.write_text("the numbers as they were", encoding="utf-8")

    returned = _refuse_an_existing_product(product)

    assert returned == product, "the writer is still handed the path it asked for"
    assert not product.exists(), "the old product was left in place, so it will be lost"
    archived = sorted((product.parent / PRODUCT_ARCHIVE_DIR).rglob("POLAR-1.csv"))
    assert len(archived) == 1, (
        f"the old product is not under {PRODUCT_ARCHIVE_DIR}/: "
        f"{sorted((product.parent / PRODUCT_ARCHIVE_DIR).rglob('*'))}"
    )
    assert archived[0].read_text(encoding="utf-8") == "the numbers as they were"
    assert archived[0].parent.parent.name == PRODUCT_ARCHIVE_DIR, (
        "the archive is not one folder per rebuild, so two rebuilds would collide"
    )


def test_goal019_post_force_overwrite_keeps_no_copy(tmp_path):
    """The escape, and it is the only way to lose a product.

    Named so it cannot be reached by habit, and the command line asks for
    a confirmation before it fires.
    """
    from pyflightstream.post.products import PRODUCT_ARCHIVE_DIR, _refuse_an_existing_product

    product = tmp_path / "post" / "matriz" / "polars" / "POLAR-1.csv"
    product.parent.mkdir(parents=True)
    product.write_text("about to be lost", encoding="utf-8")

    _refuse_an_existing_product(product, archive=False)

    assert product.exists(), "the writer must still find the path it is about to write"
    assert not (product.parent / PRODUCT_ARCHIVE_DIR).exists(), (
        "--force-overwrite kept a copy, which is the thing it exists not to do"
    )


def test_goal019_post_two_rebuilds_in_one_second_do_not_collide(tmp_path):
    """The stamp is to the second, and two rebuilds inside one are two rebuilds."""
    import datetime as dt

    from pyflightstream.post.products import PRODUCT_ARCHIVE_DIR, _refuse_an_existing_product

    frozen = dt.datetime(2026, 9, 13, 4, 20, 30)
    product = tmp_path / "post" / "matriz" / "polars" / "POLAR-1.csv"
    product.parent.mkdir(parents=True)
    for body in ("first", "second"):
        product.write_text(body, encoding="utf-8")
        _refuse_an_existing_product(product, stamp=frozen)

    kept = sorted(
        path.read_text(encoding="utf-8")
        for path in (product.parent / PRODUCT_ARCHIVE_DIR).rglob("*.csv")
    )
    assert kept == ["first", "second"], (
        f"a second rebuild inside the same second lost one of them: {kept}"
    )


class _Stdin:
    """A stand-in for ``sys.stdin`` that says whether it is a terminal."""

    def __init__(self, tty: bool) -> None:
        self._tty = tty

    def isatty(self) -> bool:
        return self._tty


def test_goal019_post_the_command_line_asks_before_it_destroys(monkeypatch):
    """--force-overwrite is refused when nobody answered it.

    A NON-INTERACTIVE SESSION IS A NO. If there is nobody to ask, the
    answer is not "assume yes": that is how a flag in a saved command line
    quietly destroys a rebuild's evidence on a machine with no terminal.

    The stdin is stated, not inherited: run with ``-s`` from a terminal the real one is
    a tty and the question would block on the developer (PFS-2135.012).
    """
    import builtins

    from pyflightstream.run.cli import _confirmed_destruction

    def nobody(_prompt: str = "") -> str:
        raise AssertionError("a question was asked of a session with no terminal")

    monkeypatch.setattr(sys, "stdin", _Stdin(False))
    monkeypatch.setattr(builtins, "input", nobody)
    assert _confirmed_destruction(True) is True, "--yes answers it"
    assert _confirmed_destruction(False) is False, (
        "a session with no terminal answered yes to a question nobody was asked"
    )
    monkeypatch.setattr(sys, "stdin", None)
    assert _confirmed_destruction(False) is False, "a session with no stdin answered yes"


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        ("rebuild", True),
        ("  Rebuild \n", True),
        ("yes", False),
        ("", False),
        ("REBUILD it", False),
        ("destroy", False),
    ],
)
def test_goal019_post_the_command_line_rebuilds_only_on_the_word_rebuild(
    monkeypatch, answer, expected
):
    """At a terminal the question is asked, and only the word 'rebuild' goes on."""
    import builtins

    from pyflightstream.run.cli import _confirmed_destruction

    asked: list[str] = []
    monkeypatch.setattr(sys, "stdin", _Stdin(True))
    monkeypatch.setattr(builtins, "input", lambda prompt="": asked.append(prompt) or answer)
    assert _confirmed_destruction(False) is expected
    # API-001: confirmation controls have no dated removal promise.
    assert len(asked) == 1 and "Type 'rebuild'" in asked[0], asked
    assert "--force-overwrite" in asked[0] and "--archive" in asked[0]
    assert "deprecated" not in asked[0].lower()


def test_p0550_an_end_of_input_at_the_question_confirms_nothing(monkeypatch):
    """A terminal that gives no answer is no answer, not a traceback."""
    import builtins

    from pyflightstream.run.cli import _confirmed_destruction

    def closed(prompt: str = "") -> str:
        raise EOFError

    monkeypatch.setattr(sys, "stdin", _Stdin(True))
    monkeypatch.setattr(builtins, "input", closed)
    assert _confirmed_destruction(False) is False


# --- GOAL-019 item 9: the Band D fixes of the GEO-039 triage ------------------


def test_goal019_bandd_changed_bytes_stop_claiming_the_run_that_did_not_write_them(tmp_path):
    """PFS-2038.01, GEO-039-F01, and it is a false statement, not a wrong number.

    `_prov_document` preferred a fresh file digest whenever the file
    existed and then bound that entity to the original run through
    `wasGeneratedBy`. So bytes that changed after recording were
    attributed to a run that never produced them.

    WHAT IS TAKEN is the claim: the output entity keeps the RECORDED
    digest and the generation claim, which is true, and what the file
    holds now becomes a distinct derived entity that no activity claims.
    WHAT IS LEFT OUT is the review's refusal, which would stop the post
    stage on any workspace whose outputs were ever touched by hand.
    """
    import json

    from pyflightstream.post.products import write_campaign_products

    workspace = _steady_workspace_with_provenance(tmp_path)
    # The record has to SAY what it wrote, or there is nothing to compare
    # against; a record written before `outputs_sha256` existed carries no
    # digest and is the legacy case two tests below.
    loads = workspace.sim_dir("3207") / "outputs" / "POLAR-3207_M20AL-020BE+000.txt"
    recorded = workspace.output_digests("3207", ["outputs/POLAR-3207_M20AL-020BE+000.txt"])
    _restate_records(workspace, {"camp/sim_3207/AL-020": recorded})

    write_campaign_products(workspace)
    out = workspace.root / "post" / "products"
    before = _read_prov_json(out / "provenance" / "camp_sim_3207_AL-020.prov.json")
    output_id = "pyfs:output/outputs/POLAR-3207_M20AL-020BE+000.txt"
    assert "wasDerivedFrom" not in before, (
        "the bytes are the recorded ones and nothing was derived from them"
    )
    assert before["entity"][output_id]["pyfs:sha256_from"] == "file"

    # One coefficient changed by hand, which is the reviewer's own move.
    loads.write_text(
        loads.read_text(encoding="utf-8").replace("+0.1631176", "+0.9631176"), encoding="utf-8"
    )
    write_campaign_products(workspace, overwrite=True)
    after = json.loads(
        (out / "provenance" / "camp_sim_3207_AL-020.prov.json").read_text(encoding="utf-8")
    )
    entity = after["entity"][output_id]
    assert entity["pyfs:sha256"] == recorded["outputs/POLAR-3207_M20AL-020BE+000.txt"], (
        "the entity the run generated carries the digest of bytes it never wrote"
    )
    assert entity["pyfs:sha256_from"] == "record"
    changed = after["entity"]["pyfs:file/outputs/POLAR-3207_M20AL-020BE+000.txt"]
    assert changed["prov:type"] == "pyfs:ChangedOutput"
    assert changed["pyfs:sha256"] != recorded["outputs/POLAR-3207_M20AL-020BE+000.txt"]
    assert changed["pyfs:recorded_sha256"] == recorded["outputs/POLAR-3207_M20AL-020BE+000.txt"]
    derivation = list(after["wasDerivedFrom"].values())
    assert derivation == [
        {
            "prov:generatedEntity": "pyfs:file/outputs/POLAR-3207_M20AL-020BE+000.txt",
            "prov:usedEntity": output_id,
        }
    ]
    # And nothing claims to have produced the changed bytes.
    generated = {entry["prov:entity"] for entry in after["wasGeneratedBy"].values()}
    assert "pyfs:file/outputs/POLAR-3207_M20AL-020BE+000.txt" not in generated


def test_goal019_bandd_a_record_that_states_no_digest_reads_as_it_always_did(tmp_path):
    """The legacy half of PFS-2038.01. Unknown is not changed.

    A run recorded before `outputs_sha256` existed states nothing to
    compare against, and taking its file digest is still the only thing
    this document can do. What must not happen is a derived entity that
    says the bytes changed when nothing knows whether they did.
    """
    from pyflightstream.post.products import write_campaign_products

    workspace = _steady_workspace_with_provenance(tmp_path)
    write_campaign_products(workspace)
    out = workspace.root / "post" / "products"
    document = _read_prov_json(out / "provenance" / "camp_sim_3207_AL-020.prov.json")
    output_id = "pyfs:output/outputs/POLAR-3207_M20AL-020BE+000.txt"
    assert document["entity"][output_id]["pyfs:sha256_from"] == "file"
    assert "wasDerivedFrom" not in document


def _restate_records(workspace, digests_by_run):
    """Rewrite the manifest with `outputs_sha256` filled for the named runs.

    The manifest is append-only through the public interface and this
    needs a record that STATES its digests, which is what the run stage
    writes and what this fixture's shorthand left out.
    """

    entries = _read_record_rows(workspace.manifest_path)
    for entry in entries:
        if entry["run_id"] in digests_by_run:
            entry["outputs_sha256"] = digests_by_run[entry["run_id"]]
    workspace._replace_manifest(entries)


def test_goal019_bandd_two_rotor_names_one_file_name_refuses_before_any_write(tmp_path):
    """PFS-2038.03, GEO-039-F03. `A/B` and `A:B` both become `A_B`.

    The reviewer measured two writes reported and one file left, carrying
    the second rotor's identity. Silent replacement of a derived result
    is the worst failure class in this package.

    WHAT IS TAKEN is the preflight: the complete target set is resolved
    and an ambiguity refuses before any write. WHAT IS LEFT OUT is the
    collision-resistant filename encoding, because the readable name is a
    deliberate convention of this release.
    """
    from pyflightstream.post._stage import (
        _refuse_aliases_a_file_name_cannot_tell_apart as preflight,
    )
    from pyflightstream.post.products import ProductError

    plan = {
        "rotors": {
            "A/B": {"per_blade": {"windows": [[1, 2]]}},
            "A:B": {"per_blade": {"windows": [[1, 2]]}},
        }
    }
    with pytest.raises(ProductError, match="cannot tell apart") as raised:
        preflight({"AL+000": plan}, "6002")
    assert "'A/B'" in str(raised.value) and "'A:B'" in str(raised.value), str(raised.value)
    assert "A_B" in str(raised.value), "the refusal does not say what they both become"
    assert "Nothing has been written" in str(raised.value)


def test_goal019_bandd_rotor_names_that_differ_after_sanitizing_are_left_alone(tmp_path):
    """The control, and it is the measurement of 2026-09-11 as a test.

    All 14 rotor aliases declared in every reference in these workspaces
    are letters and underscores only. A preflight that refused those
    would have taken a product away from every rotor row here.
    """
    from pyflightstream.post._stage import (
        _refuse_aliases_a_file_name_cannot_tell_apart as preflight,
    )

    plan = {"rotors": {alias: {} for alias in ("PUSHER", "PROP_L", "PROP_R", "R1-2", "x.y")}}
    preflight({"AL+000": plan, "AL+020": None}, "6002")


def test_goal019_bandd_a_reduction_reads_the_clock_the_export_states(tmp_path):
    """PFS-2038.04, GEO-039-F05. Steps 101, 102, 103 are not 1, 2, 3.

    `plots_table_series` built steps 1..N even where the table carried an
    explicit `Time-step` column, so a window was labelled with row
    ordinals rather than with the solver's own clock and the actual
    exported window (101, 102) was rejected against a three-row bound.

    WHAT IS LEFT OUT is the review's step-coverage validation, which
    would refuse windows that are accepted today.
    """
    from pyflightstream.post.products import (
        plots_table_series,
        write_reduction_table,
    )

    table = tmp_path / "p_plots.csv"
    table.write_text(
        "Time-step,CL\n101.00000,10.00000\n102.00000,20.00000\n103.00000,30.00000\n",
        encoding="utf-8",
    )
    columns, series = plots_table_series(table)
    assert list(series.steps) == [101, 102, 103], list(series.steps)

    written = write_reduction_table(
        tmp_path / "p_time_average.csv",
        series,
        columns,
        reduction="time_average",
        windows=[(101, 102)],
    )
    _, rows = read_csv_table(written)
    assert len(rows) == 1
    assert int(float(rows[0]["FIRST_STEP"])) == 101
    assert int(float(rows[0]["LAST_STEP"])) == 102
    assert int(float(rows[0]["STEPS"])) == 2
    assert float(rows[0]["CL"]) == 15.0, "the window selected rows it did not name"


def test_goal019_bandd_a_clock_that_starts_at_one_reads_exactly_as_before(tmp_path):
    """The control, and the measurement of 2026-09-11 as a test.

    49 of 49 recorded plots exports in these workspaces begin at 1 and
    step by 1, so the column and the ordinal agree on every export this
    solver has produced and nothing already recorded changes.
    """
    from pyflightstream.post.products import plots_table_series

    table = tmp_path / "p_plots.csv"
    table.write_text(
        "Time-step,CL\n1.00000,10.00000\n2.00000,20.00000\n3.00000,30.00000\n",
        encoding="utf-8",
    )
    _, series = plots_table_series(table)
    assert list(series.steps) == [1, 2, 3]


@pytest.mark.parametrize(
    "body",
    [
        "CL\n10.00000\n20.00000\n30.00000\n",
        "Time-step,CL\n1.50000,10.00000\n2.50000,20.00000\n3.50000,30.00000\n",
        "Time-step,CL\n3.00000,10.00000\n1.00000,20.00000\n3.00000,30.00000\n",
    ],
    ids=["no clock at all", "a fractional clock", "a clock out of order"],
)
def test_goal019_bandd_the_ordinal_remains_the_fallback(tmp_path, body):
    """A table this reader cannot take a clock from still gets its product.

    A product is better than a refusal here: the review's own
    recommendation would refuse windows that work today, and that is the
    part the triage left out.
    """
    from pyflightstream.post.products import plots_table_series

    table = tmp_path / "p_plots.csv"
    table.write_text(body, encoding="utf-8")
    _, series = plots_table_series(table)
    assert list(series.steps) == [1, 2, 3]


def test_goal019_post_an_ordinary_rebuild_archives_even_when_it_overwrites(tmp_path):
    """overwrite=True with archive left alone, which is the ORDINARY rebuild.

    FOUND BY A MUTANT. The two cases above are `overwrite=False` and the
    explicit escape `overwrite=True, archive=False`, and between them they
    left the commonest combination uncovered: `pyfs-matrix post --overwrite`
    reaches this with archive still true. A mutant that returned early on
    any overwrite therefore survived, and it would have thrown away a
    product on every rebuild.
    """
    from pyflightstream.post.products import PRODUCT_ARCHIVE_DIR, _refuse_an_existing_product

    product = tmp_path / "post" / "matriz" / "polars" / "POLAR-1.csv"
    product.parent.mkdir(parents=True)
    product.write_text("the numbers as they were", encoding="utf-8")

    returned = _refuse_an_existing_product(product)

    assert returned == product
    archived = sorted((product.parent / PRODUCT_ARCHIVE_DIR).rglob("POLAR-1.csv"))
    assert len(archived) == 1, (
        "an ordinary rebuild lost the product it replaced; only --force-overwrite, which "
        "passes archive=False and asks for a confirmation, may do that"
    )
    assert archived[0].read_text(encoding="utf-8") == "the numbers as they were"


def test_goal019_the_configuration_reaches_the_polar_title_and_takes_no_line(tmp_path):
    """FR-94, and the header is exactly nine lines so it cannot take a tenth.

    The reader counts the header lines; a tenth would make every file this
    writes unreadable by the reference tooling. The label joins line 1
    after ` - `, which is the separator the title prefix already uses.
    """
    from pyflightstream.post.products import write_custom_polar_format

    reference = ReferenceValues.from_mapping(
        {"SREF": 50.0, "CREF": 2.526, "BREF": 20.0, "XMOM": 9.152}
    )
    rows = [[0.0] * 24]
    labelled = write_custom_polar_format(
        tmp_path / "with.dat",
        polar="3207",
        description="CRUISE_wing_body",
        group=1,
        mach=0.2,
        reference=reference,
        rows=rows,
        date="Tue Sep 08 23:41:07  2026",
        configuration="WB_CRUISE",
    )
    plain = write_custom_polar_format(
        tmp_path / "without.dat",
        polar="3207",
        description="CRUISE_wing_body",
        group=1,
        mach=0.2,
        reference=reference,
        rows=rows,
        date="Tue Sep 08 23:41:07  2026",
    )
    with_lines = labelled.read_text(encoding="ascii").splitlines()
    plain_lines = plain.read_text(encoding="ascii").splitlines()
    assert with_lines[0].endswith(" - WB_CRUISE"), with_lines[0]
    assert plain_lines[0] == "FlightStream - CRUISE_wing_body"
    assert len(with_lines) == len(plain_lines), (
        "the label took a line of its own; the header is exactly nine lines and the "
        "reader counts them"
    )
    assert with_lines[1:] == plain_lines[1:], "the label reached a line that is not the title"


def test_goal019_post_archive_false_keeps_no_copy_whatever_else_is_asked(tmp_path):
    """The cell of the truth table no test named, which is why the fix survived.

    FOUND BY A MUTANT, in QA round two: reverting the guard to
    `not archive and overwrite` left every test green, because the pair
    (archive=False, overwrite=False) was the documented do-not-archive
    request and nothing exercised it. It fell through and archived anyway.
    The flag is alone now, so the mutant has nothing to revert to, and
    this is the case that says what it does.
    """
    from pyflightstream.post.products import PRODUCT_ARCHIVE_DIR, _refuse_an_existing_product

    product = tmp_path / "post" / "matriz" / "polars" / "POLAR-1.csv"
    product.parent.mkdir(parents=True)
    product.write_text("about to be lost", encoding="utf-8")

    returned = _refuse_an_existing_product(product, archive=False)

    assert returned == product, "the writer must still find the path it is about to write"
    assert product.exists(), "the escape must not move the file it is about to overwrite"
    assert not (product.parent / PRODUCT_ARCHIVE_DIR).exists(), (
        "archive=False kept a copy, which is the one thing it exists not to do"
    )


def test_goal019_post_the_archiver_takes_one_flag_and_not_two(tmp_path):
    """A parameter that decides nothing is one the next caller will be surprised by.

    The two flags were not independent: only the exact pair
    (archive=False, overwrite=True) reached the escape. Making them
    independent made `overwrite` decide nothing at all, so it is gone
    rather than left dead.
    """
    import inspect

    from pyflightstream.post.products import _refuse_an_existing_product

    parameters = inspect.signature(_refuse_an_existing_product).parameters
    assert "overwrite" not in parameters, (
        "the archiver still takes an overwrite flag; either it decides something, and "
        "the docstring's behaviour table owes it a row, or it is dead"
    )
    assert set(parameters) == {"path", "archive", "stamp"}, sorted(parameters)


def test_goal019_record_a_job_writes_one_polar_row_per_point(tmp_path):
    """GEO-047-C02: the headline feature produced a ONE-POINT polar.

    The job record reached the product stage whole, so `_sim_products`
    classified every point's outputs together and selected one loads file.
    `as_points()` existed for exactly this and was called by the sweep
    table and the QA matrix and not here: a method built and not wired, in
    the one place nobody looked. Found by the independent review of main.
    """
    import csv

    from pyflightstream.post.products import write_campaign_products
    from pyflightstream.workspace import CampaignWorkspace, RunRecord, RunStatus

    workspace = CampaignWorkspace.init(tmp_path / "camp")
    (workspace.inputs_dir / "pproc" / "p001.toml").write_text(
        '[groups]\n"1" = "all"\n', encoding="utf-8"
    )
    raw = workspace.sim_dir("3207") / "outputs"
    raw.mkdir(parents=True)
    tags = ["AL-020", "AL+000", "AL+020"]
    for tag in tags:
        (raw / f"POLAR-{tag}.txt").write_text(LOADS, encoding="utf-8")

    workspace.append_record(
        RunRecord(
            run_id="camp/sim_3207/sweep",
            sim_id="3207",
            point={"alpha": -2.0},
            fs_version_requested="26.123",
            package_version="0.17.0.dev0",
            script_sha256="",
            raw_flag=False,
            status=RunStatus.CONVERGED,
            outputs=[f"outputs/POLAR-{tag}.txt" for tag in tags],
            pproc="p001",
            description="CRUISE",
            mach=0.2,
            reference={"SREF": 50.0, "CREF": 2.526, "BREF": 20.0, "XMOM": 9.152},
            job_id="camp/sim_3207/sweep",
            sweep_name="M200AL+sweep",
            points_ran=[
                {
                    "tag": tag,
                    "point": {"alpha": alpha},
                    "status": "CONVERGED",
                    "outputs": [f"outputs/POLAR-{tag}.txt"],
                }
                for tag, alpha in zip(tags, (-2.0, 0.0, 2.0), strict=True)
            ],
        )
    )
    write_campaign_products(workspace)
    polars = sorted((workspace.root / "post" / "products" / "polars").glob("P3207-*.csv"))
    assert polars, "no polar table was written"
    rows = list(csv.DictReader(polars[0].open(encoding="utf-8")))
    assert len(rows) == 3, (
        f"{polars[0].name} carries {len(rows)} row(s) for a job that ran 3 points, so the "
        "release's own one-job sweep produces a one-point polar"
    )


def test_goal023_a_product_never_writes_a_blank_cell(tmp_path):
    """THE OWNER'S RULE: a cell that does not apply says `NA`, never nothing.

    Measured on a production superfile before this existed: 50 of 628 columns
    per row were blank, every one a key declared for the union of all run types
    on a row whose run type does not have it. A blank is ambiguous three ways --
    zero, not-measured, or not-for-this-row -- and a reader cannot tell them
    apart, so neither can a CSV reader downstream.

    IT IS ASSERTED AT THE ONE FUNNEL every CSV product passes through, so the
    polars, the superfile, the sections, the probes and the reductions all
    inherit it and no writer can forget.
    """
    from pyflightstream.post._tables import write_csv_table

    path = write_csv_table(
        tmp_path / "t.csv",
        ["A", "B", "C", "D", "E"],
        [["", None, float("nan"), "   ", "kept"]],
    )
    cells = path.read_text(encoding="utf-8").splitlines()[1].split(",")

    assert cells == ["NA", "NA", "NA", "NA", "kept"], cells


def test_goal023_na_does_not_eat_a_value_that_means_something(tmp_path):
    """THE CONTROL, so the rule cannot be satisfied by writing `NA` everywhere.

    Zero is a real measurement and must survive: a rotor at rest has `RPM` of
    zero, and a symmetric point has a rolling moment of zero. Writing `NA` there
    would destroy the very distinction this rule exists to make.
    """
    from pyflightstream.post._tables import write_csv_table

    path = write_csv_table(
        tmp_path / "t.csv",
        ["ZERO", "NEGATIVE", "FALSE", "TEXT"],
        [[0.0, -1.25, False, "0"]],
    )
    cells = path.read_text(encoding="utf-8").splitlines()[1].split(",")

    assert cells == ["0.00000", "-1.25000", "False", "0"], cells
    assert "NA" not in cells, "a measured value was written as not-applicable"


def test_goal023_the_settings_table_writes_na_and_reads_it_back(tmp_path):
    """THE PRODUCT THAT BYPASSED THE FUNNEL, and the round trip that would have died.

    `write_settings_table` built its own `csv.DictWriter` with `restval=""` and
    an explicit `None -> ""`, doing the exact inverse of the product rule twice
    over, while the commit that introduced the rule claimed `_cell` was the one
    funnel every CSV product passes through. The claim was false and a lens
    measured it (the architect lens, v0.22.0 push round).

    AND THE READER WOULD HAVE CRASHED ON THE FIX. `read_settings_table` turned
    every cell that was not blank into a float, so a table written with `NA`
    would have died on `float("NA")` -- a traceback rather than a refusal, on
    the package's own round trip. Both halves are asserted here, because fixing
    the writer alone would have been worse than leaving it.
    """
    from pyflightstream.post.settings_table import read_settings_table, write_settings_table
    from tests.tier1_offline.test_settings_codebook import snapshot

    destination, _legend = write_settings_table(tmp_path / "settings.csv", [snapshot()])
    text = destination.read_text(encoding="utf-8")
    body = text.splitlines()[1:]
    assert body, text

    # No cell is blank: every one carries a token, and a missing column says NA.
    for line in body:
        assert ",," not in line, f"a blank cell survived: {line}"
        assert not line.endswith(","), f"a trailing blank cell survived: {line}"

    # And the round trip still yields None for those, not a crash.
    rows = read_settings_table(destination)
    assert rows, rows
    assert all(isinstance(row, dict) for row in rows)


def _write(workspace, arguments, **extra):
    from pyflightstream.post.series import write_point_series

    skipped: dict[str, str] = {}
    written, _names = write_point_series(
        workspace.root, skipped=skipped, overwrite=True, **arguments, **extra
    )
    return written, skipped


def test_p0420_a_probe_step_printing_other_columns_is_refused(tmp_path):
    """PFS-2130.046: the rows go under the first step's header, so a different header is refused."""
    workspace, arguments = _series_call(tmp_path)
    second = arguments["sim_dir"] / "AL-020_probes_iteration=4.txt"
    text = second.read_text(encoding="utf-8")
    assert " Cp_ref," in text
    second.write_text(text.replace(" Cp_ref,", " Cp_other,", 1), encoding="utf-8")
    with pytest.raises(ProductError, match=r"AL-020_probes_iteration=4\.txt prints the probe"):
        _write(workspace, arguments)


def test_p0420_probe_steps_with_one_header_are_one_series(tmp_path):
    """PFS-2130.046 control: equal headers still table, one row per probe and step."""
    workspace, arguments = _series_call(tmp_path)
    written, skipped = _write(workspace, arguments)
    table = next(path for path in written if path.name == "AL-020_probes_series.csv")
    columns, rows = read_csv_table(table)
    assert "Cp_ref" in columns and rows
    assert not [key for key in skipped if "probes_series" in key]


def test_p0420_a_translated_tecplot_states_its_source_hash_after_a_long_header(tmp_path):
    """F-793: the hash is read from the header records, however many records precede it."""
    from types import SimpleNamespace

    from pyflightstream.post.series import translated_surface

    dat = tmp_path / "p.dat"
    header = ['TITLE = "x"', 'VARIABLES = "X" "Y" "Z"']
    header += [f'DATASETAUXDATA NOTE_{n} = "{n}"' for n in range(20)]
    header.append('DATASETAUXDATA SOURCE_VTK_SHA256 = "abc123"')
    dat.write_text("\n".join([*header, "ZONE T=a", "0 0 0", ""]), encoding="utf-8")
    record = SimpleNamespace(
        surface_translations=[{"dat": str(dat), "vtk": str(tmp_path / "p.vtk")}]
    )
    assert translated_surface(record, dat)["source_sha256"] == "abc123"


# --------------------------------------------------------------------------- F4-0102 far field
def _ff_helpers():
    """The far-field regression helpers, imported late: that module imports this one."""
    import tests.tier1_offline.test_regression_farfield_products as module

    return module


def _ff_posted(tmp_path, *, steps, record=None, pproc=None):
    helpers = _ff_helpers()
    # D8/D8b: average only stamped conventional far-field probe exports.
    stem = helpers._FFPROOF_POST___STEM
    files = {
        f"{stem}_farfield_survey_iteration={step}.txt": helpers._ffproof_post___probe_export(
            helpers._FFPROOF_POST___POINTS_M, helpers._ffproof_post___speed(step)
        )
        for step in range(5, steps + 1)
    }
    files[f"{stem}_farfield_survey.txt"] = helpers._ffproof_post___probe_export(
        helpers._FFPROOF_POST___POINTS_M, helpers._ffproof_post___speed(steps)
    )
    workspace = helpers._ffproof_post___campaign(
        tmp_path,
        pproc=pproc
        or helpers._FFPROOF_POST___LEDGERS.replace(
            "[[farfields]]", '[[farfields]]\nexport_type = "avg_window"'
        ),
        files=files,
        recipe="unsteady",
        reductions=helpers._FFPROOF_POST___WINDOW,
        positions=True,
    )
    if record:
        helpers._ffproof_post___set_record(workspace, **record)
    helpers._ffproof_post___post(workspace)
    return helpers, Path(workspace.root)


def test_p0430_f124_an_average_never_reuses_the_final_near_field_force(tmp_path):
    """F-124: only the final step has the near-field force; the instants before it say NA."""
    helpers, root = _ff_posted(tmp_path, steps=8)
    _c, now = helpers._ffproof_post___table(
        helpers._ffproof_post___one(root, "farfield/*_ledgers_instant.csv")
    )
    _c, mean = helpers._ffproof_post___table(
        helpers._ffproof_post___one(root, "farfield/*_ledgers_average.csv")
    )
    assert all(row["SPURIOUS_COUNTS"] != "NA" for row in now)
    assert all(row["SPURIOUS_COUNTS"] == "NA" for row in mean)


def test_p0430_f126_a_window_the_recorded_steps_only_partly_cover_writes_no_average(tmp_path):
    """F-126: the window 5 to 8 over plots of steps 1 to 6 is not averaged over two steps."""
    helpers, root = _ff_posted(tmp_path, steps=6)
    assert list(root.rglob("farfield/*_ledgers_instant.csv"))
    assert not list(root.rglob("farfield/*_ledgers_average.csv"))


@pytest.mark.parametrize("truncated", [False, True])
def test_p0450_qa01_a_truncated_window_snapshot_writes_no_average(tmp_path, truncated):
    """QA-01: a window snapshot cut short never enters an average (the removed reader's guard)."""
    helpers = _ff_helpers()
    stem = helpers._FFPROOF_POST___STEM
    files = {
        f"{stem}_farfield_survey_iteration={step}.txt": helpers._ffproof_post___probe_export(
            helpers._FFPROOF_POST___POINTS_M, helpers._ffproof_post___speed(step)
        )
        for step in range(5, 9)
    }
    files[f"{stem}_farfield_survey.txt"] = files[f"{stem}_farfield_survey_iteration=8.txt"]
    if truncated:
        cut = f"{stem}_farfield_survey_iteration=6.txt"
        files[cut] = "".join(files[cut].splitlines(keepends=True)[:-3])
    workspace = helpers._ffproof_post___campaign(
        tmp_path,
        pproc=helpers._FFPROOF_POST___LEDGERS.replace(
            "[[farfields]]", '[[farfields]]\nexport_type = "avg_window"'
        ),
        files=files,
        recipe="unsteady",
        reductions=helpers._FFPROOF_POST___WINDOW,
        positions=True,
    )
    helpers._ffproof_post___post(workspace)
    root = Path(workspace.root)
    assert list(root.rglob("farfield/*_ledgers_instant.csv"))
    assert bool(list(root.rglob("farfield/*_average.csv"))) is not truncated


def test_p0430_f145_a_normal_probe_row_carries_the_recorded_stop(tmp_path):
    """F-145: a run stopped at step 6 of 8 labels its normal-probe instant 6."""
    helpers = _ff_helpers()
    stem = helpers._FFPROOF_POST___STEM
    probes = (
        '[[probes]]\nframe = "MRP"\nkind = "default"\nparameters = ["VX"]\n'
        '[[probes.lattices]]\nframe = "MRP"\ntip_radius_m = 1.0\nstations = [-1.0, 1.0]\n'
        "n_r = 2\nn_psi = 16\n"
    )
    workspace = helpers._ffproof_post___campaign(
        tmp_path,
        pproc=probes + helpers._FFPROOF_POST___LEDGERS,
        files={
            # D8b: the far field reads its dedicated conventional export.
            f"{stem}_farfield_survey.txt": helpers._ffproof_post___probe_export(
                helpers._FFPROOF_POST___POINTS_M, helpers._ffproof_post___speed(6)
            )
        },
        recipe="unsteady",
        reductions=helpers._FFPROOF_POST___WINDOW,
    )
    helpers._ffproof_post___set_record(workspace, stopped_at={"step": 6})
    helpers._ffproof_post___post(workspace)
    _c, now = helpers._ffproof_post___table(
        helpers._ffproof_post___one(Path(workspace.root), "farfield/*_ledgers_instant.csv")
    )
    assert {row["STEP"] for row in now} == {"6"}


def test_p0430_f144_a_steady_row_that_spins_is_a_rotor_for_the_probe_point(tmp_path):
    """D1: steady RPM rows retain their configuration Trefftz C plane."""
    helpers = _ff_helpers()

    def posted(root, point):
        workspace = helpers._farfield_products___workspace(root, farfield=True)
        helpers._ffproof_post___set_record(workspace, point=point)
        helpers._farfield_products___post(workspace)
        products = helpers._ffproof_post___manifest(Path(workspace.root))
        tables = sorted(Path(workspace.root).rglob("farfield/*_trefftz.csv"))
        return tables, products.get("skipped", {})

    tables, _skipped = posted(tmp_path / "wing", {"alpha": 4.0})
    assert tables
    tables, skipped = posted(tmp_path / "rotor", {"alpha": 4.0, "RPM": 1200.0})
    # D1 replaces the rotor-lattice interpretation of C with a configuration plane.
    assert tables
    (row,) = [r for r in helpers._farfield_products___table(tables[0]) if r["VARIANT"] == "C"]
    assert row["FAMILY"] == "net"
    assert not any(k.startswith("farfield/probes#point=") for k in skipped)


def test_p0430_f1811_the_spanwise_table_carries_the_condition_and_reference_block(tmp_path):
    """F-1811: the strips of a Trefftz section file begin with POL and the context block."""
    helpers = _ff_helpers()
    workspace = helpers._farfield_products___workspace(tmp_path, farfield=True)
    helpers._farfield_products___post(workspace)
    path = next(Path(workspace.root).rglob("sections/*_trefftz_*.csv"))
    columns = path.read_text(encoding="utf-8").splitlines()[0].split(",")
    assert columns[0] == "POL" and "WINDOW_PASSAGES" in columns, columns
    assert set(CONTEXT_COLUMNS) <= set(columns), columns
    assert columns[-1] == "STATUS"


def at_twice_the_free_stream(workspace):
    """Restate the loads fixture of a far-field workspace on a reference velocity of 2 VINF.

    The physical forces stay: the coefficients, taken on ``0.5 rho VREF^2``, fall to a
    quarter, so ``CL_native * 4`` is again the fixture's CL on the free-stream basis.
    """
    import re

    path = next(Path(workspace.root).rglob("POLAR-3207_M20AL-020BE+000.txt"))
    text = path.read_text(encoding="utf-8").replace(
        "Reference velocity (m/s)                    68.058",
        "Reference velocity (m/s)                    136.116",
    )

    def quarter(match):
        cells = match.group(0).split(",")
        return ",".join([cells[0], *(f"{float(cell) / 4.0:+.7f}" for cell in cells[1:])])

    path.write_text(re.sub(r"^     (?:W|B|Total),.*$", quarter, text, flags=re.M), encoding="utf-8")


def test_p0430_f125_e_t_puts_the_native_cl_on_the_free_stream_dynamic_pressure(tmp_path):
    """F-125: with VREF = 2 VINF, CL_native * 4 is the CL on the CDI_T basis."""
    import math

    helpers = _ff_helpers()
    workspace = helpers._ffproof_post___campaign(
        tmp_path,
        pproc=helpers._RFIXF_PLANE_LIFT___TABLE,
        files={
            # D8b: the far field reads its dedicated conventional export.
            f"{helpers._FFPROOF_POST___STEM}_farfield_survey.txt": helpers._rfixf_layout___export(
                helpers._RFIXF_PLANE_LIFT___PLANE.points, helpers._rfixf_plane_lift___crossflow(1.0)
            )
        },
    )
    helpers._ffproof_post___set_record(
        workspace, farfield_layout=helpers._RFIXF_PLANE_LIFT___LAYOUT
    )
    at_twice_the_free_stream(workspace)
    helpers._ffproof_post___post(workspace)
    root = Path(workspace.root)
    (row,) = [
        r
        for r in helpers._rfixf_layout___rows(root, "farfield/*_trefftz.csv")
        if r["VARIANT"] == "C"
    ]
    # the native CL is a quarter of the fixture's; on the CDI_T basis it is the fixture's again
    expected = helpers._RFIXF_PLANE_LIFT___CL**2 / (
        math.pi * float(row["AR"]) * float(row["CDI_T"])
    )
    assert float(row["E_T"]) == pytest.approx(expected, rel=1e-3)
    said = [
        w for w in helpers._ffproof_post___warnings_of(root) if "carries a lift of its own" in w
    ]
    assert not said, said


def test_p0430_f123_the_wake_calibration_targets_the_reference_velocity_lift(tmp_path):
    """F-123: the calibrated wake lift is CL * q_ref * SREF, so CL_T = CL * q_ref / q_inf."""
    helpers = _ff_helpers()
    row, _messages, skipped = helpers._litb_post__post_wake(tmp_path, "p0400_litB_wake_26125.vtk")
    assert row["E_T"] != "NA", skipped
    ratio = (68.058 / 34.03) ** 2
    assert float(row["CL_T"]) == pytest.approx(0.3400367 * ratio, rel=1e-4)


def test_f487_a_person_s_mark_follows_derives_from_for_an_additional_product():
    """F-487 (FR-2210): an additional product names its points under ``derives_from``."""
    from types import SimpleNamespace

    from pyflightstream.post._products_campaign import carry_marks

    mark = {"verdict": "CONVERGED", "reason": "judged"}
    point = SimpleNamespace(run_id="r1", marked=mark)
    index = {
        "additional/x.csv": {"additional": True, "derives_from": ["r1"], "extraction": ["e1"]},
        "polars/y.csv": {"runs": ["r1"]},
        "polars/z.csv": {"runs": ["r2"]},
    }
    carry_marks(index, [point])
    assert index["additional/x.csv"]["marked"] == {"r1": mark}
    assert index["polars/y.csv"]["marked"] == {"r1": mark}
    assert "marked" not in index["polars/z.csv"]


def test_f475_a_stale_loading_noise_history_is_retired_with_the_other_optional_products(tmp_path):
    """F-475: a pproc that stopped asking for noise leaves no history beside current products."""
    import json
    import warnings

    from tests.tier1_offline.test_goal036_qsteady_corrections import _post_recorded, _recorded_wheel
    from tests.tier1_offline.test_post_superfile import _post

    workspace = _recorded_wheel(
        tmp_path,
        pproc_extra="""
[noise]
exploratory = true
observers_m = [[10.0, 2.0, 2.0]]
hub_velocity_m_s = [0.0, 0.0, 0.0]
sound_speed_m_s = 340.0
samples_per_revolution = 64
orders = 0
axial_radius_m = 0.7
inplane_radius_m = 0.7
""",
    )
    manifest, folder, _log = _post_recorded(workspace)
    written = sorted(p.relative_to(folder).as_posix() for p in folder.glob("noise/*.csv"))
    assert written and all(
        manifest["products"][name]["kind"] in {"loading_noise", "loading_noise_harmonics"}
        for name in written
    )
    for pproc in ("p001", "p002"):
        path = workspace.inputs_dir / "pproc" / f"{pproc}.toml"
        text = path.read_text(encoding="utf-8")
        path.write_text(text[: text.index("[noise]")], encoding="utf-8")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        _post(workspace)
    (live,) = [p for p in workspace.root.rglob("products.json") if "archive" not in p.parts]
    again = json.loads(live.read_text(encoding="utf-8"))
    assert not [name for name in again["products"] if name.startswith("noise/")]
    assert all("this post no longer writes it" in again["skipped"][name] for name in written)


@pytest.mark.requirement("FR-2325")
def test_fr_2325_a_mutated_codebook_never_reaches_another_caller():
    """FR-2325 (PFS-2126.026): one caller changing its codebook leaves the next one's whole."""
    import copy

    from pyflightstream.post.settings_table import codebook

    pristine = copy.deepcopy(codebook())
    first = codebook()
    first["flag_ids"]["INVENTED"] = 999
    first["provenance_codes"].clear()
    first["enumerations"].clear()
    first["tidy_columns"].append("X")
    first["lossy_kinds"].clear()
    first["codebook_version"] = "changed"
    assert codebook() == pristine
    assert codebook() is not codebook()


@pytest.mark.requirement("FR-491")
@pytest.mark.requirement("FR-800")
def test_fr_491_fr_800_a_shorter_restatement_keeps_the_march_end_and_says_the_idle_run(tmp_path):
    """FR-491, FR-800: the window ends at the last step of the march, its length kept.

    The continuation restates steps 1 to 4 of an eight-step march and adds none: the
    history keeps steps 5 to 8, so the averaging window stays 5 to 8, and the warning
    names both runs.
    """
    from tests.tier1_offline.test_restart_continuation import (
        _fr96_converged_continuation___continued_workspace as continued,
    )
    from tests.tier1_offline.test_restart_continuation import (
        _fr96_converged_continuation___export as export,
    )
    from tests.tier1_offline.test_restart_continuation import (
        _fr96_converged_continuation___posted as posted,
    )

    workspace = continued(tmp_path, "numbered on")
    (workspace.sim_dir("7001") / "outputs" / "AL-020_plots.txt").write_text(
        export(range(1, 5)), encoding="utf-8"
    )
    manifest, _columns, series, said = posted(workspace)
    assert list(series.steps) == list(range(1, 9))
    assert manifest["products"]["polars/P7001-TOTAL-ACOEF.csv"]["windows"] == {"AL-020": [5, 8]}
    idle = [line for line in said if "adds no time step" in line]
    assert len(idle) == 1
    assert "camp/sim_7001/AL-020" in idle[0] and "camp/sim_7001/r20261001-120000/AL-020" in idle[0]


def test_f4_0506_runs_that_would_share_a_provenance_file_are_kept_apart_or_refused(tmp_path):
    """F-480: ids that collapse onto one file name, or differ by case, never share a document."""
    from pyflightstream.post.provenance import run_provenance
    from pyflightstream.workspace import CampaignWorkspace, RunRecord, RunStatus

    def record(run_id, sim_id, script=None):
        return RunRecord(
            run_id=run_id,
            sim_id=sim_id,
            fs_version_requested="26.124",
            package_version="0.42.0",
            script_sha256="0" * 64,
            raw_flag=False,
            status=RunStatus.CONVERGED,
            script_path=script,
        )

    workspace = CampaignWorkspace(tmp_path)
    out = tmp_path / "post"
    clash = [record("camp/sim_1/a", "1"), record("camp_sim_1_a", "2")]
    with pytest.raises(ProductError, match="share one provenance document"):
        run_provenance(workspace, clash, out, archive=False, overwrite=True)
    assert not (out / "provenance").exists()
    apart = [
        record("camp/sim_1/x", "1", "scripts/P.txt"),
        record("camp/sim_2/y", "2", "scripts/p.txt"),
    ]
    index = run_provenance(workspace, apart, out, archive=False, overwrite=True)
    assert sorted(index.values()) == [
        "provenance/camp_sim_1_x.prov.json",
        "provenance/camp_sim_2_y.prov.json",
    ]


# --- F4-07: small defects of the post writers ---


def test_the_corrected_name_reads_the_extension_of_the_file_not_of_the_folder_f4_07():
    """F-1413: a dot in a folder is not an extension."""
    from pyflightstream.post.corrections import corrected_name

    assert corrected_name("run.v2/polar") == "run.v2/polar_corrected"
    assert corrected_name("run.v2/polar.csv") == "run.v2/polar_corrected.csv"


def test_far_field_columns_keep_six_significant_digits_f4_07(tmp_path):
    """X-F-0342: small induced-drag quantities are not rounded to five decimals."""
    from pyflightstream.post._tables import write_csv_table

    names = ["BERNOULLI_RESIDUAL", "W_M_S", "GAMMA_M2_S", "DI_N_M", "ALPHA_I_DEG"]
    path = write_csv_table(tmp_path / "t.csv", names, [[1.234567e-6] * 5])
    cells = path.read_text(encoding="utf-8").splitlines()[1].split(",")
    assert cells == ["1.23457e-06"] * 5


def test_a_nan_in_a_rotor_row_is_refused_not_written_f4_07(tmp_path):
    """X-F-0353: NaN passes a test written as less than or equal to zero.

    0.58.0: the rotor's rows are the RCOEF file of its group, written by the post stage;
    a diameter or a speed that is NaN states no coefficient (the cell is NA, or the file
    is not written), writes no non-finite number, and the stage names the point it left
    out; a density that is NaN is no recorded density, in which the coefficients stand.
    """
    from tests.tier1_offline.test_goal026_item06_rotor_loads import _stage_rotor, _surfaces

    nan = float("nan")
    surfaces = _surfaces(Blade1=dict.fromkeys(("Cx", "Cy", "Cz", "CMx", "CMy", "CMz"), 0.1))

    left_out: dict[str, str] = {}
    _columns, rows, _said = _stage_rotor(
        tmp_path / "good", surfaces, velocity=10.0, rpm=600.0, skipped=left_out
    )
    assert rows, "the good case wrote no RCOEF file"
    for name in ("CT", "CQ", "CP"):
        assert math.isfinite(float(rows[0][name])), (name, rows[0][name])
    # A DENSITY THAT IS NaN IS NO RECORDED DENSITY, and the density cancels in every
    # coefficient (i2 #10): CT, CQ, CP are the export's own; T, Q, P do not exist.
    left_out = {}
    _columns, rows, said = _stage_rotor(
        tmp_path / "rho", surfaces, velocity=10.0, rpm=600.0, density=nan, skipped=left_out
    )
    assert rows, left_out
    for row in rows:
        for name in ("CT", "CQ", "CP"):
            assert math.isfinite(float(row[name])), (name, row[name])
        assert all(row[name] == "NA" for name in ("T", "Q", "P")), row
        assert not [cell for cell in row.values() if cell.lower() in ("nan", "inf", "-inf")]
    assert any("RHO" in str(text) for text in said), said
    for case, stated in (("d", {"diameter": nan}), ("n", {"rpm": nan})):
        left_out = {}
        _columns, rows, _said = _stage_rotor(
            tmp_path / case, surfaces, velocity=10.0, **{"rpm": 600.0, **stated}, skipped=left_out
        )
        for row in rows:
            for name in ("CT", "CQ", "CP"):
                assert row[name] == "NA", (case, name, row[name])
            assert not [cell for cell in row.values() if cell.lower() in ("nan", "inf", "-inf")]
        named = [key for key, text in left_out.items() if "AL+000" in key + text]
        assert named, (case, left_out)


def test_a_streamline_export_with_a_non_finite_value_writes_no_vtk_f4_07():
    """X-F-0357: nan or inf is refused, never written into the legacy VTK file."""
    from types import SimpleNamespace

    import numpy as np

    from pyflightstream.post.streamlines import render_streamlines_vtk
    from pyflightstream.results import OFF_BODY_STREAMLINE_COLUMNS

    values = np.ones((2, len(OFF_BODY_STREAMLINE_COLUMNS)))
    report = SimpleNamespace(
        columns=OFF_BODY_STREAMLINE_COLUMNS,
        streamlines=[SimpleNamespace(values=values, points=2)],
    )
    assert render_streamlines_vtk(report, title="t").startswith("# vtk")
    values[1, 3] = float("nan")
    with pytest.raises(ProductError, match="not finite"):
        render_streamlines_vtk(report, title="t")


def test_trefftz_b_states_a_missing_density_as_its_reason_f4_07(tmp_path):
    """X-F-0526: variant B has variant A's guard, so the skip names the density."""
    import json

    helpers = _ff_helpers()
    workspace = helpers._farfield_products___workspace(tmp_path, farfield=True)
    helpers._ffproof_post___set_record(workspace, density_kg_m3=None)
    said = helpers._farfield_products___post(workspace)
    assert any("no density or free-stream speed" in message for message in said)
    products = helpers._ffproof_post___one(Path(workspace.root), "products.json")
    skipped = json.loads(products.read_text(encoding="utf-8"))["skipped"]
    # D0: a skip identifies its analysis entry as well as its variant.
    (why,) = [v for k, v in skipped.items() if k.endswith("#variant=wake#entry=wake")]
    assert why == "the point states no density or free-stream speed"


def test_a_family_name_is_made_safe_in_the_spanwise_file_name_f4_07(tmp_path):
    """X-F-0525: a slash in a family name does not leave the sections folder."""
    helpers = _ff_helpers()
    workspace = helpers._farfield_products___workspace(tmp_path, farfield=True)
    layout = {
        "distribution": 1,
        "distribution_families": ["a/b"],
        "families": ["a/b"],
        "plane": "XZ",
        "frame": "MRP",
        "count": 160,
    }
    helpers._ffproof_post___set_record(workspace, sections_layout=[layout])
    helpers._farfield_products___post(workspace)
    root = Path(workspace.root)
    named = sorted(root.rglob("*_trefftz_a_b.csv"))
    assert [path.parent.name for path in named] == ["sections"]
    assert not list(root.rglob("a"))


# ------------------------------------------- P0530 the placement check (FR-3416) --

#: A flat blade as imported, spanning Z from 0.3 to 1.0 m, chord along Y, in the plane X = 0.
PLACEMENT_BLADE_OBJ = """o Hub
v 0 0 0
v 0 0.01 0
v 0.01 0 0
f 1 2 3
o Blade1
v 0 -0.05 0.3
v 0 0.05 0.3
v 0 0.05 1.0
v 0 -0.05 1.0
v 0 0 0.65
f 4 5 8
f 5 6 8
f 6 7 8
f 7 4 8
"""


def _cut_export(sections: list) -> str:
    """A surface-section export holding ``sections`` (each a list of X, Y, Z points).

    The frame is the committed 26.123 export's; only the section block is replaced.
    """
    lines = (
        (Path(__file__).parent / "fixtures" / "all_surface_sections_26.123.txt")
        .read_text(encoding="utf-8")
        .splitlines()
    )
    header = next(i for i, line in enumerate(lines) if line.startswith("Edges="))
    footer = next(i for i in range(len(lines) - 1, 0, -1) if set(lines[i].strip()) == {"-"})
    block = []
    for number, points in enumerate(sections, start=1):
        block += [f"Edges={len(points)}", f"Surface cross-section {number}"]
        for x, y, z in points:
            cells = [z, x, y, z, *([0.0] * 16)]
            block.append("      " + ",".join(f"{value: .7E}" for value in cells) + ",")
    head = [
        f"{line.rsplit(None, 1)[0]} {len(sections)}"
        if "Number of Surface Sections" in line
        else line
        for line in lines[:header]
    ]
    return "\n".join([*head, *block, *lines[footer:]]) + "\n"


def _blade_cuts(azimuth_deg: float) -> list:
    """Two chordwise cuts of the blade 1 mm off its surface, turned by ``azimuth_deg`` about +X."""
    import numpy as np

    turn = np.radians(azimuth_deg)
    c, s = np.cos(turn), np.sin(turn)
    cuts = []
    for z in (0.5, 0.8):
        points = [(0.001, y, z) for y in np.linspace(-0.04, 0.04, 9)]
        cuts.append([(x, c * y - s * z, s * y + c * z) for x, y, z in points])
    return cuts


@pytest.mark.requirement("FR-3416")
def test_p0530_the_placement_check_names_the_misplaced_step_and_not_the_placed_one(tmp_path):
    # P0530-PLACEMENT-CHECK: at 5 deg a step, step 18 exports its cuts on the blade at
    # 90 deg (placed) and step 36 on the blade as imported, at 0 deg (misplaced).
    import numpy as np

    from pyflightstream._mesh import obj_group_surface
    from pyflightstream.post._structure import (
        PLACEMENT_CHECK_PRODUCT,
        PLACEMENT_TOLERANCE_M,
        placement_check,
        section_cut_points,
    )

    geometry = tmp_path / "blade.obj"
    geometry.write_text(PLACEMENT_BLADE_OBJ, encoding="utf-8")
    vertices, faces = obj_group_surface(geometry, "Blade1")
    assert len(vertices) == 5 and len(faces) == 4
    exports = {18: _blade_cuts(90.0), 36: _blade_cuts(0.0)}
    cuts = {}
    for step, sections in exports.items():
        path = tmp_path / f"P1-a_cp_iteration={step}.txt"
        path.write_text(_cut_export(sections), encoding="utf-8")
        cuts[step] = section_cut_points(path, [1, 2])
        assert cuts[step].shape == (18, 3)
    rows = placement_check(cuts, vertices, faces, step_azimuth_rad=np.radians(5.0))
    placed, misplaced = rows
    assert (placed["step"], placed["misplaced"]) == (18, False)
    assert (misplaced["step"], misplaced["misplaced"]) == (36, True)
    assert placed["prescribed_azimuth_deg"] == pytest.approx(90.0)
    assert placed["prescribed_median_m"] == pytest.approx(0.001, abs=1e-9)
    assert placed["import_median_m"] > 0.3
    assert misplaced["import_median_m"] == pytest.approx(0.001, abs=1e-9)
    assert misplaced["prescribed_median_m"] > PLACEMENT_TOLERANCE_M
    assert PLACEMENT_CHECK_PRODUCT == "placement_check"


#: A hub off the origin, on which the blade's rotating frame sits.
PLACEMENT_HUB_M = (0.1, 0.2, 0.3)


def _placement_mesh_in_millimetres(tmp_path) -> Path:
    """The flat blade on ``PLACEMENT_HUB_M``, written in millimetres."""
    lines = []
    for line in PLACEMENT_BLADE_OBJ.splitlines():
        words = line.split()
        if words and words[0] == "v":
            point = [1e3 * (float(w) + h) for w, h in zip(words[1:4], PLACEMENT_HUB_M, strict=True)]
            line = "v " + " ".join(repr(value) for value in point)
        lines.append(line)
    geometry = tmp_path / "blade.obj"
    geometry.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return geometry


def _cuts_on_the_hub(azimuth_deg: float):
    import numpy as np

    return np.vstack(_blade_cuts(azimuth_deg)) + np.asarray(PLACEMENT_HUB_M)


@pytest.mark.requirement("FR-3416")
def test_p0530_the_placement_check_reads_the_mesh_in_its_unit_about_the_hub(tmp_path):
    # REL-003: the recorded OBJ in millimetres on a hub off the origin; the run's blade_mesh
    # record scales it and measures it about the hub, so the placed step is not flagged and
    # the misplaced one is.
    import numpy as np

    from pyflightstream.post._structure import placement_check_of_mesh

    geometry = _placement_mesh_in_millimetres(tmp_path)
    record = {
        "metres_per_unit": 0.001,
        "hub_m": list(PLACEMENT_HUB_M),
        "moves_mesh": False,
        "groups": {"Blade1": "Blade1"},
    }
    cuts = {18: _cuts_on_the_hub(90.0), 36: _cuts_on_the_hub(0.0)}
    rows, reason = placement_check_of_mesh(
        [("Blade1", cuts)], geometry, record, step_azimuth_rad=np.radians(5.0)
    )
    assert reason is None
    (placed, misplaced) = rows
    assert placed[:2] == (1, 18) and placed[-2:] == (False, "")
    assert placed[4] == pytest.approx(0.001, abs=1e-9)
    assert misplaced[:2] == (1, 36) and misplaced[-2:] == (True, "")
    assert misplaced[6] == pytest.approx(0.001, abs=1e-9)
    # Control: the same file read as metres about the origin, as the check read it before,
    # puts the placed step's cuts far from the blade.
    raw = {**record, "metres_per_unit": 1.0, "hub_m": [0.0, 0.0, 0.0]}
    rows, _ = placement_check_of_mesh(
        [("Blade1", cuts)], geometry, raw, step_azimuth_rad=np.radians(5.0)
    )
    assert rows[0][4] > 0.1


@pytest.mark.requirement("FR-3416")
@pytest.mark.parametrize(
    ("record", "reason"),
    [
        (None, "staged before the package recorded it"),
        (
            {"metres_per_unit": 1.0, "hub_m": [0, 0, 0], "moves_mesh": True, "groups": {}},
            "moves the mesh",
        ),
    ],
)
def test_p0530_a_record_without_the_mesh_frame_states_its_steps_not_judged(
    tmp_path, record, reason
):
    # REL-003: never a false "misplaced": every step is stated not judged, with the reason.
    import numpy as np

    from pyflightstream.post._structure import placement_check_of_mesh

    geometry = _placement_mesh_in_millimetres(tmp_path)
    cuts = {18: _cuts_on_the_hub(90.0), 36: _cuts_on_the_hub(0.0)}
    rows, said = placement_check_of_mesh(
        [("Blade1", cuts)], geometry, record, step_azimuth_rad=np.radians(5.0)
    )
    assert said is not None and reason in said
    assert [row[1] for row in rows] == [18, 36]
    for row in rows:
        assert row[4:9] == ("NA",) * 5 and row[-1] == said


def _placement_fsm(path: Path) -> Path:
    """The flat blade and the hub of ``PLACEMENT_BLADE_OBJ`` on ``PLACEMENT_HUB_M``, saved.

    A saved simulation in metres (the ``1`` / ``5`` head of the global block)
    with two boundaries, ``Hub`` and ``Blade1``; the boundary row (the seventh
    per-face row before the T/F rows) tells each face to its boundary.
    """
    vertices: list[list[float]] = []
    triangles: list[tuple[int, int, int]] = []
    owners: list[int] = []
    names: list[str] = []
    for line in PLACEMENT_BLADE_OBJ.splitlines():
        words = line.split()
        if words and words[0] == "o":
            names.append(words[1])
        elif words and words[0] == "v":
            point = zip(words[1:4], PLACEMENT_HUB_M, strict=True)
            vertices.append([float(w) + h for w, h in point])
        elif words and words[0] == "f":
            triangles.append((int(words[1]) - 1, int(words[2]) - 1, int(words[3]) - 1))
            owners.append(len(names))
    faces = len(triangles)

    def row(values) -> str:
        return ",".join(str(value) for value in values) + ","

    lines = ["26,1", "2122026", "$GLOBAL_START$", "1", "5", "$GLOBAL_END$", "$MESH_START$"]
    lines += ["header one", "header two", str(len(names))]
    for number, name in enumerate(names, start=1):
        lines += [f"{number}, T, F, F", name, ".494,.573,.576"]
    lines += [str(faces), row(range(1, faces + 1)), row([3] * faces)]
    lines += [row(t[slot] + 1 for t in triangles) for slot in range(3)]
    lines += [row(owners if index == 6 else [0] * faces) for index in range(15)]
    lines += [" " + ",".join([" F"] * faces) + ","] * 5
    lines += ["0", str(len(vertices))]
    lines += [row(f"{v[axis]:.9f}" for v in vertices) for axis in range(3)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


@pytest.mark.requirement("FR-3416")
def test_p0530_the_placement_check_reads_a_blade_imported_from_a_saved_simulation(tmp_path):
    # P0530-PLACEMENT-FSM: a coupled row imports its geometry from a saved simulation, so its
    # blade_mesh record states no import unit. The check finds the recorded .fsm among the
    # simulation's inputs, reads the blade's boundary in the unit the file stores, and flags
    # the misplaced step and not the placed one.
    from types import SimpleNamespace

    import numpy as np

    from pyflightstream._digest import file_sha256
    from pyflightstream.post._structure import placement_check_of_mesh, recorded_blade_geometry

    inputs = tmp_path / "sims" / "sim_7" / "inputs"
    inputs.mkdir(parents=True)
    fsm = _placement_fsm(inputs / "rotor.fsm")
    workspace = SimpleNamespace(sim_dir=lambda sim_id: tmp_path / "sims" / f"sim_{sim_id}")
    record = SimpleNamespace(
        sim_id=7, inputs_sha256={"config.json": "0" * 64, "rotor.fsm": file_sha256(fsm)}
    )
    geometry = recorded_blade_geometry(SimpleNamespace(workspace=workspace), record)
    assert geometry == fsm
    blade_mesh = {
        "metres_per_unit": None,
        "hub_m": list(PLACEMENT_HUB_M),
        "moves_mesh": False,
        "groups": {"Blade1": "Blade1"},
    }
    cuts = {18: _cuts_on_the_hub(90.0), 36: _cuts_on_the_hub(0.0)}
    rows, reason = placement_check_of_mesh(
        [("Blade1", cuts)], geometry, blade_mesh, step_azimuth_rad=np.radians(5.0)
    )
    assert reason is None
    (placed, misplaced) = rows
    assert placed[:2] == (1, 18) and placed[-2:] == (False, "")
    assert placed[4] == pytest.approx(0.001, abs=1e-9)
    assert placed[6] > 0.3
    assert misplaced[:2] == (1, 36) and misplaced[-2:] == (True, "")
    assert misplaced[6] == pytest.approx(0.001, abs=1e-9)


@pytest.mark.requirement("NFR-19")
def test_p0590_names_rename_only_the_reduction_tables(tmp_path):
    from pyflightstream.post.products import write_campaign_products

    workspace = _unsteady_workspace(tmp_path, reductions=ROTOR_PLAN)
    (workspace.inputs_dir / "pproc" / "p001.toml").write_text(
        '[groups]\n"1" = "all"\n[names]\nCL_MRP_TOTAL = "Lift"\n', encoding="utf-8"
    )
    write_campaign_products(workspace)
    products = workspace.root / "post" / "products"
    for kind in ("phase_locked", "per_revolution"):
        columns, _ = read_csv_table(products / "reductions" / f"AL-020_{kind}.csv")
        assert "Lift" in columns and "CL_MRP_TOTAL" not in columns
    history, _ = read_csv_table(products / "time_history" / "AL-020_plots.csv")
    assert "CL_MRP_TOTAL" in history and "Lift" not in history
    for name in ("FAM-ACOEF-P7001", "P7001-TOTAL-ACOEF", "P7001-g01-ACOEF"):
        columns, _ = read_csv_table(products / "polars" / f"{name}.csv")
        assert "Lift" not in columns
