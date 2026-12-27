"""Tier 1: how the post stage names and files what it writes.

FR-85, FR-86, FR-87 and FR-88, which are four readings of the same
workspace the author sent back after running 0.15.0 on a real geometry:
the per-polar tables loose at the top level beside the directories,
under a second naming convention, with no column telling their rows
apart, the flow-field samples under the name of the solver verb that
produced them, and the provenance documents under a third convention.

FR-90, THE FIFTH READING OF THAT WORKSPACE, IS NOT HERE. Its guard is
`test_the_post_stage_writes_no_file_twice` in `test_run_cli.py`, because
the duplicate it fixes was written by the CLI's own default and a case
calling `write_campaign_products` directly would never see it. This
module claimed FR-90 in this docstring while carrying no case for it,
which is the currency defect that reads as current: a maintainer looking
for FR-90's guard opened this file on its own word and found nothing.

The campaign here sweeps the ADVANCE RATIO at a fixed incidence, which
is the shape the author ran and the shape that exposes all of it: every
row of such a polar carries the same ALPHA, BETA, MACH and RE, so a
table whose rows are told apart by their order is not caught by any
sweep over angle.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from pyflightstream.post.products import (
    COEFFICIENT_COLUMNS,
    read_csv_table,
    read_custom_polar_format,
    write_campaign_products,
)
from pyflightstream.workspace import CampaignWorkspace, RunRecord, RunStatus

FIXTURES = Path(__file__).parent / "fixtures"

#: The three advance ratios of the swept polar, and the lift each point
#: came back with, so the rows are not identical for a reason unrelated
#: to the sweep.
SWEPT = ((1.0, "+0.4308000"), (1.5, "+0.5120000"), (2.0, "+0.6010000"))

MATRIX = "matriz"
SIM = "0001"
MACH = 0.15

#: An unsteady plots export carrying the forces AND the fluid
#: quantities, which is what UNSTEADY_SOLVER_EXPORT_PLOTS writes when the
#: row created fluid plots ("every unsteady solver plot, force and
#: fluid", the command database entry for it).
PLOTS_EXPORT = """\
                              FlightStream Unsteady Solver Plots


     Simulation file:                            c:/campaign/P.fsm
     Angle of attack (Deg)                       2.000
     Side-slip angle (Deg)                       .000
     Freestream velocity (m/s)                   30.000
     Solver mode:                                Unsteady
     Reference velocity (m/s)                    30.000
     Reference length (m)                        1.500
     Reference area (m^2)                        11.500
     Current solver iteration number:            2
----------------------------------------------------------------------------------------------------
Time-step,CL_MRP_TOTAL,FX_MRP_TOTAL,CP_FREE1,VELOCITY1
----------------------------------------------------------------------------------------------------
1.0000,.22538,1411.9,-.32000,30.100,
2.0000,.22600,1412.0,-.34000,30.400,
----------------------------------------------------------------------------------------------------
     Force Units: Coefficients
     Moment Units: Coefficients
     Software : Flightstream version 26.1, build #7012026
     Company  : Altair
     Date: 8/3/2026, Time: 2305 hours (local)
"""


def _loads(lift: str) -> str:
    """The committed steady export with one point's lift substituted in."""
    text = (FIXTURES / "loads_steady_26.120.txt").read_text(encoding="utf-8")
    return text.replace("+0.4308000", lift)


def _name(advance_ratio: float) -> str:
    """The 0.21.0 point name of one point of the sweep."""
    return f"M150AL+020BE+000J{round(advance_ratio * 100):+04d}"


def _point_name(advance_ratio: float) -> str:
    """The author's own point convention, which the scripts already carry."""
    return f"POLAR-{SIM}_M15AL+020BE+000J{round(advance_ratio * 100):+04d}"


def _workspace(tmp_path: Path, *, plots: bool = False) -> CampaignWorkspace:
    """A recorded advance-ratio sweep of one simulation, ready to post-process."""
    workspace = CampaignWorkspace.init(tmp_path / "camp")
    products = "custom_polar_format = true\n"
    if plots:
        products += "plots = true\n"
    (workspace.inputs_dir / "pproc" / "p001.toml").write_text(
        f'[groups]\n"1" = "Wing"\n\n[products]\n{products}', encoding="utf-8"
    )
    collected = workspace.sim_dir(SIM) / "outputs"
    collected.mkdir(parents=True)
    for advance_ratio, lift in SWEPT:
        stem = _point_name(advance_ratio)
        (collected / f"{stem}.txt").write_text(_loads(lift), encoding="utf-8")
        outputs = [f"outputs/{stem}.txt"]
        if plots:
            (collected / f"{stem}_plots.txt").write_text(PLOTS_EXPORT, encoding="utf-8")
            outputs.append(f"outputs/{stem}_plots.txt")
        workspace.append_record(
            RunRecord(
                run_id=f"camp/sim_{SIM}/{_name(advance_ratio)}",
                point_name=_name(advance_ratio),
                sweep_name="M150AL+020BE+000J+sweep",
                sim_id=SIM,
                point={"alpha": 2.0, "beta": 0.0, "advance_ratio": advance_ratio},
                matrix_stem=MATRIX,
                fs_version_requested="26.120",
                package_version="0.16.0.dev0",
                script_path=f"scripts/{stem}.txt",
                script_sha256="c" * 64,
                raw_flag=False,
                pproc="p001",
                description="ROTOR_SWEEP",
                mach=MACH,
                reference={"SREF": 11.5, "CREF": 1.5, "BREF": 8.0, "XMOM": 1.0},
                status=RunStatus.CONVERGED,
                outputs=outputs,
            )
        )
    return workspace


def _out(workspace: CampaignWorkspace) -> Path:
    return workspace.products_dir(MATRIX)


def _the_polar_table(out: Path) -> Path:
    """The one TOTAL group ACOEF table the stage wrote, found by shape and not by name.

    0.58.0 writes a file set per polar (the families in FAM-DIM and FAM-ACOEF,
    then a DIM and an ACOEF file per group); the TOTAL group's ACOEF file is
    the one table whose rows are the points of the polar, which is what the
    cases below read. The campaign table is not a polar's.
    """
    tables = sorted(
        path for path in out.rglob("*-TOTAL-ACOEF.csv") if path.name != "campaign_sweep.csv"
    )
    assert len(tables) == 1, f"expected one TOTAL ACOEF table, found {[p.name for p in tables]}"
    return tables[0]


def _files_under(out: Path) -> list[str]:
    """Every file the post stage left, relative to the products folder."""
    return sorted(path.relative_to(out).as_posix() for path in out.rglob("*") if path.is_file())


# --- FR-88: the per-polar tables live in a polars subfolder ------------------------


def test_the_polar_tables_and_their_dat_companions_land_under_polars(tmp_path):
    """FR-88, first half. Every other family of file has a directory; these had none."""
    workspace = _workspace(tmp_path)
    write_campaign_products(workspace, matrix_stem=MATRIX)
    out = _out(workspace)
    written = _files_under(out)
    tables = [name for name in written if name.endswith((".csv", ".dat"))]
    assert tables, f"the stage wrote no table at all: {written}"
    assert all(name.startswith("polars/") for name in tables), (
        f"a per-polar table is not under polars/: {tables}"
    )


def test_nothing_per_polar_is_left_loose_at_the_top_of_the_matrix_folder(tmp_path):
    """FR-88, first half, from the reader's side: the top level is a directory."""
    workspace = _workspace(tmp_path)
    write_campaign_products(workspace, matrix_stem=MATRIX)
    out = _out(workspace)
    loose = sorted(path.name for path in out.iterdir() if path.is_file())
    # Since 0.26.0 the post's own log sits beside its manifest, and since 0.27.0
    # its machine-readable twin beside both (R02): all three are the campaign's
    # files, none is a polar's.
    assert loose == ["post.log", "post.log.json", "products.json"], (
        f"the top of {out.name}/ holds {loose}; only the campaign's manifest and logs belong there"
    )


def test_the_campaign_level_files_stay_where_they_are(tmp_path):
    """FR-88, second half, and it is the half a check for an empty top level would miss.

    ``campaign_sweep.csv`` is about the CAMPAIGN and not about one
    polar's sweep, so a move that swept it into ``polars/`` would satisfy
    the assertion above and be wrong.
    """
    workspace = _workspace(tmp_path)
    sweep = workspace.sweep_dir(MATRIX)
    sweep.mkdir(parents=True, exist_ok=True)
    (sweep / "campaign_sweep.csv").write_text("run_id\ncamp/sim_0001\n", encoding="utf-8")
    write_campaign_products(workspace, matrix_stem=MATRIX)
    out = _out(workspace)
    assert (out / "campaign_sweep.csv").is_file(), (
        "the campaign sweep table was moved or removed by the post stage"
    )
    assert not (out / "polars" / "campaign_sweep.csv").exists()


def test_the_products_manifest_names_the_tables_where_they_are(tmp_path):
    """FR-88: a path in ``products.json`` that does not resolve is worse than no path."""
    workspace = _workspace(tmp_path)
    write_campaign_products(workspace, matrix_stem=MATRIX)
    out = _out(workspace)
    manifest = json.loads((out / "products.json").read_text(encoding="utf-8"))
    named = sorted(manifest["products"])
    assert named, f"products.json names nothing: {manifest}"
    for relative in named:
        assert (out / relative).is_file(), f"products.json names {relative}, which is not there"
    assert any(name.startswith("polars/") for name in named), (
        f"no polar table is named under polars/: {named}"
    )


# --- FR-86: a provenance file is named by the same convention as everything beside it


def _provenance(out: Path) -> dict[str, str]:
    manifest = json.loads((out / "products.json").read_text(encoding="utf-8"))
    return manifest["provenance"]


def test_a_provenance_file_carries_the_point_name_its_script_carries(tmp_path):
    """FR-86. Two conventions sat in one run for one point.

    ``sims/sim_0001/scripts/`` held ``POLAR-0001_M15AL+020BE+000J+100.txt``
    and ``post/matriz/provenance/`` held the run id with its separators
    replaced, so a reader sorting the two directories side by side could
    not line them up, which is the job a naming convention exists to do.
    """
    workspace = _workspace(tmp_path)
    write_campaign_products(workspace, matrix_stem=MATRIX)
    out = _out(workspace)
    written = sorted(path.name for path in (out / "provenance").iterdir())
    assert written == sorted(f"{_point_name(j)}.prov.json" for j, _ in SWEPT), (
        f"the provenance documents are named {written}"
    )
    for relative in _provenance(out).values():
        assert (out / relative).is_file(), f"products.json names {relative}, which is not there"


def test_nothing_renames_a_run(tmp_path):
    """FR-86. The file moves; the identity does not.

    The run id is a good identifier and stays exactly what it was, both
    as the key of the products manifest and as a field INSIDE the
    document. A test that only checked the file name would not see a
    rename that reached the identity.
    """
    workspace = _workspace(tmp_path)
    recorded = [record.run_id for record in workspace.read_manifest()]
    write_campaign_products(workspace, matrix_stem=MATRIX)
    out = _out(workspace)
    index = _provenance(out)
    assert sorted(index) == sorted(recorded), "the products manifest no longer keys on the run id"
    for run_id, relative in index.items():
        document = json.loads((out / relative).read_text(encoding="utf-8"))
        activity = document["activity"][f"pyfs:run/{run_id}"]
        assert activity["pyfs:run_id"] == run_id, (
            f"{relative} records the run as {activity['pyfs:run_id']!r}, not {run_id!r}"
        )


def test_two_records_rendering_one_point_name_do_not_overwrite_each_other(tmp_path):
    """FR-86, the trap under it: the run id was UNIQUE and a point name need not be.

    The default naming template is ``{point}``, which carries no sim id,
    so two simulations of one matrix swept over the same angles render
    the same stem. Naming the document after the point alone would have
    had the second run's provenance overwrite the first's, silently, and
    the manifest would have named one file for two runs.
    """
    workspace = _workspace(tmp_path)
    collected = workspace.sim_dir("0002") / "outputs"
    collected.mkdir(parents=True)
    stem = _point_name(1.0)
    (collected / f"{stem}.txt").write_text(_loads("+0.4308000"), encoding="utf-8")
    twin = workspace.read_manifest()[0].model_copy(
        update={
            "run_id": "camp/sim_0002/M150AL+020BE+000J+100",
            "sim_id": "0002",
            "script_path": f"scripts/{stem}.txt",
            "outputs": [f"outputs/{stem}.txt"],
        }
    )
    workspace.append_record(twin)
    write_campaign_products(workspace, matrix_stem=MATRIX)
    out = _out(workspace)
    index = _provenance(out)
    assert len(set(index.values())) == len(index), (
        f"two runs share one provenance document: {index}"
    )
    for run_id, relative in index.items():
        document = json.loads((out / relative).read_text(encoding="utf-8"))
        assert f"pyfs:run/{run_id}" in document["activity"], (
            f"{relative} is named for {run_id} and records another run"
        )
    # AND THE FALLBACK IS NARROW, which is the half a uniqueness check
    # alone cannot see: only the two records that CLAIM the contested
    # stem go back to the run id, and the points nothing collides with
    # keep the convention. Falling back for everything would pass the
    # assertion above and undo FR-86 entirely.
    assert index == {
        "camp/sim_0001/M150AL+020BE+000J+100": (
            "provenance/camp_sim_0001_M150AL+020BE+000J+100.prov.json"
        ),
        "camp/sim_0002/M150AL+020BE+000J+100": (
            "provenance/camp_sim_0002_M150AL+020BE+000J+100.prov.json"
        ),
        "camp/sim_0001/M150AL+020BE+000J+150": f"provenance/{_point_name(1.5)}.prov.json",
        "camp/sim_0001/M150AL+020BE+000J+200": f"provenance/{_point_name(2.0)}.prov.json",
    }, f"the fallback did not stop at the contested point: {index}"


# --- FR-85: the polar table's name, and the column that tells its rows apart -------


@pytest.mark.requirement("FR-85")
def test_p0580_fr85_requirement_names_the_current_polar_artifacts() -> None:
    """The requirement must name the same family/group files its product test accepts."""
    path = Path(__file__).resolve().parents[1] / "requirements_l3.csv"
    with path.open(encoding="utf-8", newline="") as source:
        row = next(item for item in csv.DictReader(source) if item["uid"] == "FR-85")
    statement = row["statement"]
    assert "FAM-<KIND>-P<POL>.csv" in statement
    assert "P<POL>-<GROUP>-<KIND>.csv" in statement
    assert "point conditions" in statement


def test_the_polar_table_takes_the_standard_name_with_sweep_in_the_swept_field(tmp_path):
    """FR-85, first half. One point was written under two conventions.

    Measured in the workspace the author sent back, for one point of one run:
    the script ``POLAR-0001_M15AL+000BE+000J+100.txt`` and the polar table
    ``0001_M15_g01.csv``. The second carries neither the angles the first
    carries nor the advance ratio the run actually swept.
    """
    workspace = _workspace(tmp_path)
    write_campaign_products(workspace, matrix_stem=MATRIX)
    out = _out(workspace)
    written = sorted(path.name for path in (out / "polars").iterdir())
    # 0.58.0 (D29): the sweep name and the Mach token leave the polar file
    # names; one file set per polar, the group named in the file name.
    assert written == [
        "FAM-ACOEF-P0001.csv",
        "FAM-DIM-P0001.csv",
        "P0001-AIRFRAME-ACOEF.csv",
        "P0001-AIRFRAME-ACOEF.dat",
        "P0001-AIRFRAME-DIM.csv",
        "P0001-TOTAL-ACOEF.csv",
        "P0001-TOTAL-ACOEF.dat",
        "P0001-TOTAL-DIM.csv",
        "P0001-g01-ACOEF.csv",
        "P0001-g01-ACOEF.dat",
        "P0001-g01-DIM.csv",
    ], f"the polar tables are named {written}"


def test_the_polar_table_carries_the_swept_value_and_two_rows_differ_in_it(tmp_path):
    """FR-85, second half, and it is the worse one.

    Measured on the author's ``0001_M15_g01.csv``: the three rows of a
    three-value sweep carried identical ALPHA, BETA, MACH and RE and no
    column naming the swept value, so the only thing distinguishing the
    first row from the third was its position in the file. A table whose
    rows are told apart by order is not a table.
    """
    workspace = _workspace(tmp_path)
    write_campaign_products(workspace, matrix_stem=MATRIX)
    # FOUND BY GLOB AND NOT BY NAME, so this half falsifies on its own
    # assertion rather than on the file name the half above is about.
    columns, rows = read_csv_table(_the_polar_table(_out(workspace)))
    assert "J" in columns, f"the polar table carries no column for the advance ratio: {columns}"
    assert len(rows) == len(SWEPT)
    swept = [row["J"] for row in rows]
    assert len(set(swept)) == len(swept), f"the rows cannot be told apart by J: {swept}"
    told_apart = {column for column in columns if len({row[column] for row in rows}) > 1}
    assert "J" in told_apart, (
        f"only {sorted(told_apart)} differ between rows, and the swept variable is not among them"
    )


def test_a_polar_table_written_under_the_old_name_and_shape_is_still_read(tmp_path):
    """FR-85: a workspace holding tables under the old name is still read.

    Both readers take a PATH and neither parses a name for meaning, which
    is the property that makes the rename safe; and neither requires the
    column that arrived with it. Scored against a CONTROL, the table this
    release writes, so the check cannot pass by refusing to read either.
    """
    old = tmp_path / "0001_M15_g01.csv"
    header = ("POLAR", "DESCRIPTION", "GROUP", "SREF", *COEFFICIENT_COLUMNS)
    old.write_text(
        ",".join(header) + "\n" + ",".join(["0001", "ROTOR", "1", "11.5"] + ["0.0"] * 24) + "\n",
        encoding="utf-8",
    )
    columns, rows = read_csv_table(old)
    assert columns == header and len(rows) == 1, "a table under the old name no longer reads"
    assert "J" not in columns, "the fixture is not the old shape, so it proves nothing"

    workspace = _workspace(tmp_path)
    write_campaign_products(workspace, matrix_stem=MATRIX)
    control = _the_polar_table(_out(workspace))
    assert read_csv_table(control)[1], "the control table did not read either"
    assert read_custom_polar_format(control.with_suffix(".dat")).rows, (
        "the custom format beside it did not read"
    )


# --- FR-87: flow-field samples go to probes, whatever the run type was -------------


def _with_flow_field_samples(tmp_path: Path) -> CampaignWorkspace:
    """The swept polar again, with an unsteady point and a steady point beside it.

    Both cite the same pproc artifact, which is the condition FR-87 names:
    a reader of a finished campaign should not have to know whether a row
    was steady or unsteady to know where the flow-field samples are.
    """
    workspace = _workspace(tmp_path, plots=True)
    collected = workspace.sim_dir("0002") / "outputs"
    collected.mkdir(parents=True)
    stem = "POLAR-0002_M15AL+020BE+000"
    (collected / f"{stem}.txt").write_text(_loads("+0.4308000"), encoding="utf-8")
    (collected / f"{stem}_probes.txt").write_text(
        (FIXTURES / "probe_points_26.120.txt").read_text(encoding="utf-8"), encoding="utf-8"
    )
    steady = workspace.read_manifest()[0].model_copy(
        update={
            "run_id": "camp/sim_0002/AL+020",
            "sim_id": "0002",
            "point": {"alpha": 2.0, "beta": 0.0},
            "script_path": f"scripts/{stem}.txt",
            "outputs": [f"outputs/{stem}.txt", f"outputs/{stem}_probes.txt"],
        }
    )
    workspace.append_record(steady)
    return workspace


def test_a_steady_row_and_an_unsteady_row_put_their_samples_in_one_place(tmp_path):
    """FR-87, second claim. ``plots`` named the solver verb, not what the file holds.

    THE GENERICITY IS THE REQUIREMENT and not a side effect: one folder,
    whatever produced it.
    """
    workspace = _with_flow_field_samples(tmp_path)
    write_campaign_products(workspace, matrix_stem=MATRIX)
    out = _out(workspace)
    written = _files_under(out)
    samples = [name for name in written if "plots" in name or "probes" in name]
    assert samples, f"no flow-field samples were written at all: {written}"
    folders = {name.split("/")[0] for name in samples if name.endswith(".csv")}
    # 0.58.0 (PFS-2232): a folder names the KIND of table. The unsteady row's history is
    # in time_history/ and the steady row's probe table is in probes/, which holds probe
    # tables only, so the two run types are read by kind and not by run type.
    assert folders == {"probes", "time_history"}, (
        f"the flow-field samples of the two run types landed in {sorted(folders)}"
    )
    assert all(name.startswith("time_history/") for name in samples if name.endswith("_plots.csv"))
    assert all(name.startswith("probes/") for name in samples if name.endswith("_probes.csv"))
    assert any("_plots.csv" in name for name in samples), "the unsteady row's table is missing"
    assert any("_probes.csv" in name for name in samples), "the steady row's table is missing"


def test_the_fluid_columns_reach_the_table_of_a_row_that_asked_for_them(tmp_path):
    """FR-87, first claim: the forces AND the fluid properties.

    The unsteady plots export carries one column per plot, force and
    fluid alike, and a row whose artifact declares probe parameters
    creates a fluid plot per vertex and parameter. Nothing between the
    export and the table may drop them: a lost quantity is gone until the
    point is run again, which is what makes this the expensive half.
    """
    workspace = _with_flow_field_samples(tmp_path)
    write_campaign_products(workspace, matrix_stem=MATRIX)
    out = _out(workspace)
    # FOUND BY GLOB, so the CONTENT half falsifies on its own assertion
    # and not on the folder name the half above is about.
    unsteady = next(out.rglob(f"{_point_name(1.0)}_plots.csv"))
    columns, rows = read_csv_table(unsteady)
    assert {"CP_FREE1", "VELOCITY1"} <= set(columns), (
        f"the fluid quantities are not in the table: {columns}"
    )
    assert {"CL_MRP_TOTAL", "FX_MRP_TOTAL"} <= set(columns), "the forces are not there either"
    assert rows, "the table has no time step"

    steady = next(out.rglob("POLAR-0002_M15AL+020BE+000_probes.csv"), None)
    assert steady is not None, "the steady row's flow-field samples were not tabled at all"
    columns, rows = read_csv_table(steady)
    assert {"MACH_LOCAL", "vtot", "Cp"} <= set(columns), (
        f"the steady row's flow-field sample carries no fluid quantity: {columns}"
    )
    assert rows, "the steady table has no sample"


def test_the_products_manifest_names_the_samples_under_probes(tmp_path):
    """FR-87: a reader finds them through ``products.json`` or not at all."""
    workspace = _with_flow_field_samples(tmp_path)
    write_campaign_products(workspace, matrix_stem=MATRIX)
    out = _out(workspace)
    manifest = json.loads((out / "products.json").read_text(encoding="utf-8"))
    samples = [
        name for name in manifest["products"] if name.startswith(("probes/", "time_history/"))
    ]
    assert len(samples) >= 2, f"products.json names {sorted(manifest['products'])}"
    for relative in samples:
        assert (out / relative).is_file()
    assert not any(name.startswith("plots/") for name in manifest["products"]), (
        "products.json still names the folder after the solver verb"
    )
    assert not any(key.startswith("plots/") for key in manifest["skipped"]), (
        "a skip is recorded under a folder that no longer exists"
    )


def _synthetic_polar(alphas, moment):
    """A polar of known trim: CL = 0.1 alpha, and the pitching moment the caller gives."""
    columns = ("POL", "GROUP", "ALPHA", "CLB", "CMB25")
    rows = [
        {"POL": "7001", "GROUP": "1", "ALPHA": repr(a), "CLB": repr(0.1 * a), "CMB25": repr(m)}
        for a, m in zip(alphas, (moment(a) for a in alphas), strict=True)
    ]
    return columns, rows


@pytest.mark.requirement("FR-3343", "FR-3347", "FR-3348")
def test_p0500_polar_at_is_reachable_and_names_its_provenance(tmp_path):
    """A finished sweep asks for ALPHA -1 and CLB re-parameterization in its pproc."""
    import warnings

    from tests.tier1_offline.test_post_superfile import _workspace as _two_polars

    workspace = _two_polars(tmp_path)
    path = workspace.inputs_dir / "pproc" / "p001.toml"
    path.write_text(
        path.read_text(encoding="utf-8")
        + '\n[[polar_at]]\naxis = "ALPHA"\nvalues = [-1, 9]\n'
        + '[[polar_at]]\naxis = "CLB"\nvalues = [0.1]\nname = "lift/a"\n'
        + '[[polar_at]]\naxis = "ALPHA"\nvalues = [-2]\nname = "LIFT_A"\n',
        encoding="utf-8",
    )
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        write_campaign_products(workspace, matrix_stem="matriz", overwrite=True)
    out = workspace.products_dir("matriz")
    manifest = json.loads((out / "products.json").read_text(encoding="utf-8"))
    stem = "polars/P6001-g02-ACOEF"
    assert stem + "_at_alpha.csv" in manifest["products"]
    entry = manifest["products"][stem + "_at_alpha.csv"]
    assert (entry["kind"], entry["axis"], entry["values"]) == ("interpolated", "ALPHA", [-1, 9])
    columns, rows = read_csv_table(out / (stem + "_at_alpha.csv"))
    assert columns[:3] == ("POL", "POINT_ID", "POINT")
    assert columns.index("ALPHA") == columns.index("RUN_TYPE") + 1
    assert [float(row["ALPHA"]) for row in rows] == [-1, 9]
    assert rows[1]["CLB"] == "NA"
    assert float(rows[0]["ALPHA"]) == -1
    lift = manifest["products"][stem + "_at_lift_a.csv"]
    assert lift["axis"] == "CLB"
    assert any("lift_a" in str(w.message).lower() and "skip" in str(w.message) for w in caught)
    assert any("ALPHA" in str(w.message) and "9" in str(w.message) for w in caught)


@pytest.mark.requirement("FR-3344", "FR-3345", "FR-3346")
@pytest.mark.parametrize(
    "coordinates,values,expected",
    [
        ([0, 2, 4], [1, 2, 3, -1, 5], [10, 20, 30, None, None]),
        ([4, 2, 0], [1, 3], [10, 30]),
        ([0, 2, 0], [1, 2], [None, 20]),
        ([0, 2, 2, 4], [2, 3], [None, 30]),
        ([0, None, 4], [2], [None]),
    ],
    ids=["P0500-brackets", "P0500-descending", "P0500-turn", "P0500-plateau", "P0500-gap"],
)
def test_p0500_polar_at_interpolates_only_one_bracket(tmp_path, coordinates, values, expected):
    """Manufactured CLB = 10 * CUSTOM; no extrapolation, branch choice or gap bridging."""
    import warnings

    from pyflightstream.post.polar import write_interpolated_polar

    source = tmp_path / "polar.csv"
    source.write_text(
        "POL,CUSTOM,CLB,TEXT,MISSING\n"
        + "".join(
            f"7,{x if x is not None else 'NA'},{10 * x if x is not None else 'NA'},"
            f"{'same' if i < 2 else 'different'},NA\n"
            for i, x in enumerate(coordinates)
        ),
        encoding="utf-8",
    )
    target = tmp_path / "at.csv"
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        write_interpolated_polar(source, target, axis="CUSTOM", values=values)
    columns, rows = read_csv_table(target)
    assert columns[:2] == ("POL", "CUSTOM")
    assert len(rows) == len(values)
    assert len(caught) == expected.count(None)
    for row, value, answer in zip(rows, values, expected, strict=True):
        assert row["POL"] == "7"
        assert float(row["CUSTOM"]) == value
        assert row["MISSING"] == "NA"
        assert (row["CLB"] == "NA") if answer is None else float(row["CLB"]) == answer
    if coordinates == [0, 2, 4]:
        assert [row["TEXT"] for row in rows] == ["same", "same", "NA", "NA", "NA"]


@pytest.mark.requirement("FR-3349")
def test_p0500_polar_at_keys_have_meanings_and_invalid_entries_warn():
    """The input guide describes the keys and malformed entries do not refuse the pproc."""
    import warnings

    from pyflightstream.cases import PprocSpec
    from pyflightstream.post.glossary import input_glossary_markdown
    from pyflightstream.post.input_template import input_template_markdown

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        spec = PprocSpec.model_validate({"polar_at": [{"axis": "CLB", "values": [float("inf")]}]})
    assert not spec.polar_at
    assert caught and "polar_at" in str(caught[0].message)
    for key in ("polar_at", "trim_axis", "trim_moment"):
        assert key in input_glossary_markdown()
        assert key in input_template_markdown()


@pytest.mark.requirement("FR-3343", "FR-3344")
def test_p0500_polar_at_reparameterizes_on_lift(tmp_path):
    """Lift 0.5 lies one quarter of the way from (ALPHA, CLB) = (0, 0) to (4, 2)."""
    from pyflightstream.post.polar import write_interpolated_polar

    source, target = tmp_path / "polar.csv", tmp_path / "at.csv"
    source.write_text("POL,ALPHA,CLB,NOTE\n7,0,0,first\n7,4,2,second\n", encoding="utf-8")
    write_interpolated_polar(source, target, axis="CLB", values=[0.5])
    columns, (row,) = read_csv_table(target)
    assert columns == ("POL", "CLB", "ALPHA", "NOTE")
    assert float(row["ALPHA"]) == 1
    assert float(row["CLB"]) == 0.5
    assert row["NOTE"] == "NA"


@pytest.mark.requirement("FR-3343")
def test_p0500_polar_at_cli_rebuilds_finished_sweep(tmp_path):
    """pyfs-matrix post reaches the declared interpolation without launching a solver."""
    from pyflightstream.run.cli import main
    from tests.tier1_offline.test_post_superfile import _workspace as _two_polars

    workspace = _two_polars(tmp_path)
    path = workspace.inputs_dir / "pproc" / "p001.toml"
    path.write_text(
        path.read_text(encoding="utf-8") + '\n[[polar_at]]\naxis = "ALPHA"\nvalues = [-1]\n',
        encoding="utf-8",
    )
    assert (
        main(["post", str(workspace.root / "matriz.fs"), "--workspace", str(workspace.root)]) == 0
    )
    target = workspace.products_dir("matriz") / "polars/P6001-g02-ACOEF_at_alpha.csv"
    assert target.is_file()
    _, (row,) = read_csv_table(target)
    assert float(row["ALPHA"]) == -1


@pytest.mark.requirement("FR-3343")
def test_p0500_polar_at_unknown_axis_skips_only_its_product(tmp_path):
    """An unavailable column leaves the original polar and names the skipped product."""
    import warnings

    from tests.tier1_offline.test_post_superfile import _workspace as _two_polars

    workspace = _two_polars(tmp_path)
    path = workspace.inputs_dir / "pproc" / "p001.toml"
    path.write_text(
        path.read_text(encoding="utf-8") + '\n[[polar_at]]\naxis = "NOT_A_COLUMN"\nvalues = [0]\n',
        encoding="utf-8",
    )
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        write_campaign_products(workspace, matrix_stem="matriz", overwrite=True)
    out = workspace.products_dir("matriz")
    manifest = json.loads((out / "products.json").read_text(encoding="utf-8"))
    stem = "polars/P6001-g02-ACOEF"
    assert stem + ".csv" in manifest["products"]
    assert "NOT_A_COLUMN" in manifest["skipped"][stem + "_at_not_a_column.csv"]
    assert not (out / (stem + "_at_not_a_column.csv")).exists()
    assert any("NOT_A_COLUMN" in str(w.message) for w in caught)


@pytest.mark.requirement("FR-3340", "FR-3341", "FR-3342")
@pytest.mark.parametrize(
    "axis,moment",
    [("CLB", "CYB"), ("missing", "CmB")],
    ids=["P0500-named-trim", "P0500-unknown-trim"],
)
def test_p0500_trim_uses_the_declared_columns(tmp_path, axis, moment):
    """The pproc selects a numeric axis and moment; an unknown column only skips trim."""
    import warnings

    from tests.tier1_offline.test_post_superfile import _workspace as _two_polars

    workspace = _two_polars(tmp_path)
    for name in ("p001", "p002"):
        path = workspace.inputs_dir / "pproc" / f"{name}.toml"
        path.write_text(
            path.read_text(encoding="utf-8")
            + f'\n[products]\ntrimmed_polar = true\ntrim_axis = "{axis}"\n'
            + f'trim_moment = "{moment}"\n',
            encoding="utf-8",
        )
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        write_campaign_products(workspace, matrix_stem="matriz", overwrite=True)
    out = workspace.products_dir("matriz")
    manifest = json.loads((out / "products.json").read_text(encoding="utf-8"))
    assert any(name.endswith("-g02-ACOEF.csv") for name in manifest["products"])
    if axis == "missing":
        assert any("missing" in str(w.message) for w in caught)
        assert any("missing" in reason for reason in manifest["skipped"].values())
    else:
        # CYB is identically zero in this fixture, hence more than one trim.
        assert any("CYB" in reason for reason in manifest["skipped"].values())


@pytest.mark.requirement("FR-3340", "FR-3342")
def test_p0500_named_trim_interpolates_and_defaults_keep_bytes(tmp_path):
    """Trim on ALPHA = 0 along CLB; explicit defaults preserve the earlier CSV."""
    import warnings

    from tests.tier1_offline.test_post_superfile import _workspace as _two_polars

    workspace = _two_polars(tmp_path)
    path = workspace.inputs_dir / "pproc" / "p001.toml"
    original = path.read_text(encoding="utf-8") + "\n[products]\ntrimmed_polar = true\n"
    export = workspace.sim_dir("6001") / "outputs" / "POLAR-6001_M20AL+000BE+000.txt"
    export.write_text(
        export.read_text(encoding="utf-8").replace("-0.0077298", "+0.0077298"),
        encoding="utf-8",
    )
    out = workspace.products_dir("matriz")
    target = out / "polars/P6001-g02-ACOEF_trim.csv"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        path.write_text(original, encoding="utf-8")
        write_campaign_products(workspace, matrix_stem="matriz", overwrite=True)
        expected = target.read_bytes()
        path.write_text(original + 'trim_axis = "ALPHA"\ntrim_moment = "CmB"\n', encoding="utf-8")
        write_campaign_products(workspace, matrix_stem="matriz", overwrite=True)
        assert target.read_bytes() == expected
        path.write_text(original + 'trim_axis = "CLB"\ntrim_moment = "ALPHA"\n', encoding="utf-8")
        write_campaign_products(workspace, matrix_stem="matriz", overwrite=True)
    _, (row,) = read_csv_table(target)
    assert float(row["ALPHA"]) == 0
    manifest = json.loads((out / "products.json").read_text(encoding="utf-8"))
    assert manifest["products"][target.relative_to(out).as_posix()]["trimmed"] == {
        "moment": "ALPHA",
        "angle": "CLB",
    }


@pytest.mark.requirement("FR-2302")
def test_p0430_the_trimmed_polar_is_the_row_at_zero_pitching_moment():
    """CM = 0.1 - 0.05 alpha is zero at alpha = 2 exactly, where CL = 0.2."""
    from pyflightstream.post.products import trimmed_polar_row

    columns, rows = _synthetic_polar([6.0, -2.0, 0.0, 3.0], lambda a: 0.1 - 0.05 * a)
    row = trimmed_polar_row(columns, rows)
    assert row["ALPHA"] == pytest.approx(2.0, abs=1e-12)
    assert row["CLB"] == pytest.approx(0.2, abs=1e-12)
    assert row["CMB25"] == 0.0
    assert (row["POL"], row["GROUP"]) == ("7001", "1")
    # A sampled zero is the trim itself.
    columns, rows = _synthetic_polar([0.0, 2.0, 4.0], lambda a: 0.1 - 0.05 * a)
    assert float(trimmed_polar_row(columns, rows)["ALPHA"]) == 2.0


@pytest.mark.requirement("FR-2303")
@pytest.mark.parametrize(
    ("alphas", "moment", "said"),
    [
        ([-2.0, 0.0, 1.0], lambda a: 0.1 - 0.05 * a, "never crosses zero"),
        ([3.0, 4.0, 6.0], lambda a: 0.1 - 0.05 * a, "never crosses zero"),
        ([-3.0, 0.0, 3.0], lambda a: a * a - 1.0, "more than one trim"),
        ([1.0], lambda a: 0.0, "at least two rows"),
    ],
)
def test_p0430_a_polar_that_does_not_bracket_the_trim_is_refused(alphas, moment, said):
    """Nothing is extrapolated: no bracket, two brackets or one row is a refusal."""
    from pyflightstream.post.products import ProductError, trimmed_polar_row

    columns, rows = _synthetic_polar(alphas, moment)
    with pytest.raises(ProductError, match=said):
        trimmed_polar_row(columns, rows)


@pytest.mark.requirement("FR-2302")
@pytest.mark.requirement("FR-2303")
def test_p0430_the_pproc_asks_for_the_trimmed_polar_beside_each_polar(tmp_path):
    """[products] trimmed_polar: written where the moments bracket zero, named where not."""
    import warnings

    from tests.tier1_offline.test_post_superfile import _workspace as _two_polars

    workspace = _two_polars(tmp_path)
    for pproc in ("p001", "p002"):
        path = workspace.inputs_dir / "pproc" / f"{pproc}.toml"
        text = path.read_text(encoding="utf-8")
        path.write_text(text + "[products]\ntrimmed_polar = true\n", encoding="utf-8")
    # Group 2 is the surface W alone: its pitching moment changes sign between the
    # two points of 6001, so its polar brackets the trim at ALPHA -1; group 1 sums
    # every surface and stays negative.
    export = workspace.sim_dir("6001") / "outputs" / "POLAR-6001_M20AL+000BE+000.txt"
    text = export.read_text(encoding="utf-8")
    export.write_text(text.replace("-0.0077298", "+0.0077298"), encoding="utf-8")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        write_campaign_products(workspace, matrix_stem="matriz", overwrite=True)
    out = workspace.products_dir("matriz")
    manifest = json.loads((out / "products.json").read_text(encoding="utf-8"))
    trimmed = "polars/P6001-g02-ACOEF_trim.csv"
    assert trimmed in manifest["products"]
    polar_columns, _ = read_csv_table(out / "polars/P6001-g02-ACOEF.csv")
    columns, (row,) = read_csv_table(out / trimmed)
    assert columns == polar_columns
    assert float(row["ALPHA"]) == pytest.approx(-1.0, abs=1e-5)
    assert float(row["CmB"]) == 0.0
    refused = manifest["skipped"]["polars/P6001-g01-ACOEF_trim.csv"]
    assert "never crosses zero" in refused
    assert not (out / "polars/P6001-g01-ACOEF_trim.csv").exists()


@pytest.mark.requirement("FR-3243")
@pytest.mark.parametrize("spacings", [(1.0, 2.0, 4.0), (1.0, 1.5, 3.0)])
def test_p0430_a_manufactured_refinement_study_yields_its_order_and_a_band_holding_the_error(
    spacings,
):
    """f(h) = 0.3 + 0.02 h^2: the observed order is 2 and the band contains the exact error."""
    from pyflightstream.post.polar import grid_convergence

    exact = 0.3
    values = [exact + 0.02 * h * h for h in spacings]
    study = grid_convergence(values, spacings)
    assert study.order == pytest.approx(2.0, abs=1e-9)
    assert study.extrapolated == pytest.approx(exact, abs=1e-12)
    assert abs(values[0] - exact) <= study.uncertainty
    assert study.gci_fine == pytest.approx(study.uncertainty / values[0])


@pytest.mark.requirement("FR-3244")
@pytest.mark.parametrize(
    ("values", "spacings", "said"),
    [
        ([1.0, 1.2, 1.1], [1.0, 2.0, 4.0], "not of one sign"),
        ([1.0, 1.0, 1.1], [1.0, 2.0, 4.0], "not of one sign"),
        ([1.0, 1.4, 1.5], [1.0, 2.0, 4.0], "move away"),
        ([1.0, 1.1, 1.3], [2.0, 1.0, 4.0], "increasing"),
        ([1.0, 1.1], [1.0, 2.0], "three finite values"),
    ],
)
def test_p0430_a_refinement_study_with_no_observed_order_is_refused(values, spacings, said):
    """Oscillatory, stalled or diverging levels, or a malformed study, estimate nothing."""
    from pyflightstream.post.polar import grid_convergence
    from pyflightstream.post.products import ProductError

    with pytest.raises(ProductError, match=said):
        grid_convergence(values, spacings)


def _three_levels(tmp_path):
    """The two-polar campaign with simulation 6001 solved on three levels (6001, 6003, 6004).

    Every coefficient of a level is the finest's scaled by ``1 + 0.01 h^2`` with
    h = 1, 2, 4, so each converges at order 2 to the unscaled value.
    """
    import re

    from tests.tier1_offline.test_post_superfile import _workspace as _two_polars

    workspace = _two_polars(tmp_path)
    pproc = workspace.inputs_dir / "pproc" / "p001.toml"
    pproc.write_text(
        pproc.read_text(encoding="utf-8")
        + '[refinement]\nlevels = ["6001", "6003", "6004"]\nspacings = [1.0, 2.0, 4.0]\n',
        encoding="utf-8",
    )
    number = re.compile(r"[+-]\d+\.\d{7}")
    records = [record for record in workspace.read_manifest() if record.sim_id == "6001"]
    originals = {
        record.run_id: (workspace.sim_dir("6001") / record.outputs[0]).read_text(encoding="utf-8")
        for record in records
    }
    for level, h in (("6001", 1.0), ("6003", 2.0), ("6004", 4.0)):
        factor = 1.0 + 0.01 * h * h
        folder = workspace.sim_dir(level) / "outputs"
        folder.mkdir(parents=True, exist_ok=True)
        for record in records:
            name = Path(record.outputs[0]).name.replace("6001", level)
            lines = [
                number.sub(lambda found, k=factor: f"{float(found.group()) * k:+.7f}", line)
                if line.strip().startswith(("W,", "B,", "Total,"))
                else line
                for line in originals[record.run_id].splitlines()
            ]
            (folder / name).write_text("\n".join(lines) + "\n", encoding="utf-8")
            if level != "6001":
                update = {"run_id": record.run_id.replace("6001", level), "sim_id": level}
                workspace.append_record(
                    RunRecord(**{**record.model_dump(), **update, "outputs": [f"outputs/{name}"]})
                )
    return workspace


@pytest.mark.requirement("FR-3245")
def test_p0430_a_declared_refinement_study_writes_the_uncertainty_beside_the_polars(tmp_path):
    """[refinement]: order 2, the extrapolated value, and a band holding the known error."""
    import warnings

    workspace = _three_levels(tmp_path)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        write_campaign_products(workspace, matrix_stem="matriz", overwrite=True)
    out = workspace.products_dir("matriz")
    manifest = json.loads((out / "products.json").read_text(encoding="utf-8"))
    name = "polars/GCI-P6001_g02.csv"
    assert manifest["products"][name]["levels"] == ["6001", "6003", "6004"]
    _, rows = read_csv_table(out / name)
    lift = [row for row in rows if row["COEFFICIENT"] == "CLB"]
    assert len(lift) == 2, "one row per point of the polar"
    for row in lift:
        finest, exact = float(row["F1"]), float(row["F1"]) / 1.01
        assert float(row["ORDER"]) == pytest.approx(2.0, abs=0.05)
        assert float(row["EXTRAPOLATED"]) == pytest.approx(exact, abs=2e-4)
        assert abs(finest - exact) <= float(row["U_NUM"])


@pytest.mark.requirement("FR-3245", "FR-3343")
def test_rel1_002_an_interpolated_polar_is_not_a_refinement_level(tmp_path):
    """REL1-002: [[polar_at]] tables beside each level's polar make no refinement study."""
    import warnings

    workspace = _three_levels(tmp_path)
    for path in sorted((workspace.inputs_dir / "pproc").glob("*.toml")):
        path.write_text(
            path.read_text(encoding="utf-8") + '\n[[polar_at]]\naxis = "ALPHA"\nvalues = [1]\n',
            encoding="utf-8",
        )
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        write_campaign_products(workspace, matrix_stem="matriz", overwrite=True)
    out = workspace.products_dir("matriz")
    manifest = json.loads((out / "products.json").read_text(encoding="utf-8"))
    studies = sorted(
        name
        for name, entry in manifest["products"].items()
        if entry.get("kind") == "refinement_study"
    )
    assert studies == [
        "polars/GCI-P6001_AIRFRAME.csv",
        "polars/GCI-P6001_TOTAL.csv",
        "polars/GCI-P6001_g01.csv",
        "polars/GCI-P6001_g02.csv",
    ]
    assert any(name.endswith("_at_alpha.csv") for name in manifest["products"])
