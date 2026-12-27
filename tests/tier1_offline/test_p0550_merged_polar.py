"""The merged polar: the unsteady polar, its rotor tables and ROTATE angles on one row."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from pyflightstream.cases.pproc import ProductsSpec
from pyflightstream.post._merged_polar import (
    RotorRows,
    merged_polar_products,
    merged_polar_rows,
)

pytestmark = [pytest.mark.requirement("FR-3511"), pytest.mark.requirement("FR-3512")]

COLUMNS = ("POL", "ALPHA", "J", "run_id")


def _polar_row(alpha: str, run: str, j: str = "0.5") -> dict[str, str]:
    return {"POL": "7", "ALPHA": alpha, "J": j, "run_id": run}


def _rotor(alias: str, rows: list[tuple[str, str]]) -> RotorRows:
    columns = ("POL", "ROTOR", "ALPHA", f"J_{alias}", f"CT_{alias}")
    return RotorRows(
        alias,
        columns,
        [
            {"POL": "7", "ROTOR": alias, "ALPHA": "x", f"J_{alias}": "0.5", f"CT_{alias}": ct}
            for _, ct in rows
        ],
        [run for run, _ in rows],
    )


def _as_dicts(header: list[str], body: list[list[object]]) -> list[dict[str, object]]:
    return [dict(zip(header, row, strict=True)) for row in body]


def test_p0550_rows_of_one_advance_ratio_each_take_their_own_rotor_row():
    """A sweep of incidence at one J: matching on J would give every row the first thrust."""
    rows = [_polar_row("-2", "a"), _polar_row("0", "b"), _polar_row("2", "c")]
    table = _rotor("PROP", [("a", "0.11"), ("b", "0.22"), ("c", "0.33")])
    header, body, notes = merged_polar_rows(COLUMNS, rows, [table])
    out = _as_dicts(header, body)
    assert [row["CT_PROP"] for row in out] == ["0.11", "0.22", "0.33"]
    assert notes == []


def test_p0550_the_polar_columns_lead_and_keep_their_values():
    rows = [_polar_row("-2", "a")]
    header, body, _ = merged_polar_rows(COLUMNS, rows, [_rotor("PROP", [("a", "0.11")])])
    assert header == [*COLUMNS, "ROTOR", "J_PROP", "CT_PROP"]
    out = _as_dicts(header, body)[0]
    assert out["ALPHA"] == "-2", "the rotor table's own ALPHA does not replace the polar's"
    assert out["ROTOR"] == "PROP"


def test_p0550_a_point_a_rotor_left_out_reads_na_and_is_named():
    rows = [_polar_row("-2", "a"), _polar_row("0", "b")]
    header, body, notes = merged_polar_rows(COLUMNS, rows, [_rotor("PROP", [("b", "0.22")])])
    out = _as_dicts(header, body)
    assert out[0]["CT_PROP"] is None and out[0]["ROTOR"] is None
    assert out[1]["CT_PROP"] == "0.22"
    assert notes == ["run a has no row of rotor PROP"]


def test_p0550_two_rotors_each_add_their_columns_and_the_row_names_both():
    rows = [_polar_row("-2", "a")]
    tables = [_rotor("LEFT", [("a", "0.1")]), _rotor("RIGHT", [("a", "0.2")])]
    header, body, _ = merged_polar_rows(COLUMNS, rows, tables)
    out = _as_dicts(header, body)[0]
    assert (out["CT_LEFT"], out["CT_RIGHT"], out["ROTOR"]) == ("0.1", "0.2", "LEFT+RIGHT")


def test_p0550_a_table_whose_rows_do_not_each_name_a_run_is_not_joined():
    table = RotorRows("PROP", ("POL", "CT_PROP"), [{"CT_PROP": "1"}, {"CT_PROP": "2"}], ["a"])
    header, body, notes = merged_polar_rows(COLUMNS, [_polar_row("-2", "a")], [table])
    assert _as_dicts(header, body)[0]["CT_PROP"] is None
    assert "rotor PROP reads NA" in notes[0]


def test_p0550_a_declared_rotation_becomes_a_column_of_its_angle():
    rotations = [
        {"ANGLE": "3.5", "AXIS": "NAC-Y", "ALIAS": "STAR"},
        {"ANGLE": "1e-1", "AXIS": "NAC-Z", "ALIAS": "STAR"},
    ]
    rules = {"TILT": "STAR:NAC-Y", "TOE": "STAR:NAC-Z"}
    header, body, notes = merged_polar_rows(COLUMNS, [_polar_row("-2", "a")], [], rules, rotations)
    out = _as_dicts(header, body)[0]
    assert (out["TILT"], out["TOE"]) == (3.5, 0.1), "an exponent reads as a number"
    assert notes == []
    assert "ROTOR" not in header, "no rotor table, no rotor column"


def test_p0550_a_rotation_the_row_does_not_state_is_zero_and_named():
    rotations = [{"ANGLE": "3", "AXIS": "NAC-Y", "ALIAS": "OTHER"}]
    header, body, notes = merged_polar_rows(
        COLUMNS, [_polar_row("-2", "a")], [], {"TILT": "STAR:NAC-Y"}, rotations
    )
    assert _as_dicts(header, body)[0]["TILT"] == 0.0
    assert notes == ["TILT reads 0: the row states no ROTATE of STAR:NAC-Y"]


def test_p0550_a_simulation_with_no_matrix_row_states_no_angle():
    header, body, notes = merged_polar_rows(
        COLUMNS, [_polar_row("-2", "a")], [], {"TILT": "STAR:NAC-Y"}, None
    )
    assert _as_dicts(header, body)[0]["TILT"] is None
    assert notes == ["TILT read NA: this simulation has no matrix row"]


def test_p0550_a_column_the_table_holds_is_left_as_it_is_and_named():
    header, body, notes = merged_polar_rows(
        COLUMNS,
        [_polar_row("-2", "a")],
        [],
        {"ALPHA": "STAR:NAC-Y"},
        [{"ANGLE": "9", "AXIS": "NAC-Y", "ALIAS": "STAR"}],
    )
    assert _as_dicts(header, body)[0]["ALPHA"] == "-2"
    assert notes == ["ALPHA is not added: the table already holds that column"]


@pytest.mark.parametrize(
    "columns",
    [
        {"TILT": "STAR"},
        {"TILT": ":NAC-Y"},
        {"TILT": "STAR:"},
        {"A,B": "STAR:NAC-Y"},
        {'A"B': "STAR:NAC-Y"},
        {"": "STAR:NAC-Y"},
        {" ": "STAR:NAC-Y"},
    ],
)
def test_p0550_a_rotate_column_that_names_no_rotation_is_refused(columns):
    with pytest.raises(ValidationError, match="write a column name"):
        ProductsSpec(merged_polar=True, rotate_columns=columns)


@pytest.mark.parametrize("rotations", [[], None])
def test_p0550_a_column_the_table_holds_is_named_once_for_what_happened(rotations):
    _, _, notes = merged_polar_rows(
        COLUMNS, [_polar_row("-2", "a")], [], {"ALPHA": "STAR:NAC-Y"}, rotations
    )
    assert notes == ["ALPHA is not added: the table already holds that column"]


def test_p0550_two_rotations_of_one_alias_and_axis_add_up():
    rotations = [
        {"ANGLE": "2", "AXIS": "NAC-Y", "ALIAS": "STAR"},
        {"ANGLE": "3", "AXIS": "NAC-Y", "ALIAS": "STAR"},
    ]
    header, body, notes = merged_polar_rows(
        COLUMNS, [_polar_row("-2", "a")], [], {"TILT": "STAR:NAC-Y"}, rotations
    )
    assert _as_dicts(header, body)[0]["TILT"] == 5.0
    assert notes == []


def _read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_p0550_the_post_writes_the_merged_polar_when_asked(tmp_path):
    """The option is silent by default and applies to each group when selected."""
    from pyflightstream.post.products import write_campaign_products
    from tests.tier1_offline.test_b01_frozen_solve import _post_workspace

    workspace = _post_workspace(tmp_path, 2411, (60, 61), rotor=True)
    write_campaign_products(workspace, matrix_stem="products")
    folder = workspace.root / "post" / "products" / "polars"
    manifest = json.loads((folder.parent / "products.json").read_text(encoding="utf-8"))
    assert not [key for key in manifest["skipped"] if key.endswith("#merged_polar")], "off"
    pprocs = sorted((workspace.inputs_dir / "pproc").glob("*.toml"))
    assert pprocs
    for pproc in pprocs:
        pproc.write_text(
            pproc.read_text(encoding="utf-8")
            + "\n[products]\nmerged_polar = true\n"
            + '[products.rotate_columns]\nTILT = "STAR:NAC-Y"\n',
            encoding="utf-8",
        )
    write_campaign_products(workspace, matrix_stem="products", overwrite=True)
    manifest = json.loads((folder.parent / "products.json").read_text(encoding="utf-8"))
    paths = list(folder.glob("P*-*-ACOEF.csv"))
    assert paths
    for path in paths:
        name = f"polars/{path.stem}_merge.csv"
        assert name in manifest["products"]
        assert "TILT" in _read(folder.parent / name)[0]


def _context(tmp_path: Path, **products: object) -> SimpleNamespace:
    return SimpleNamespace(
        pproc=SimpleNamespace(products=ProductsSpec.model_validate(products)),
        written_names={},
        skipped={},
        sim_id="7",
        out=tmp_path,
    )


def test_p0550_a_simulation_with_no_unsteady_polar_says_so(tmp_path):
    ctx = _context(tmp_path, merged_polar=True)
    with pytest.warns(Warning, match="the merged polar is not written"):
        merged_polar_products(ctx)
    assert "the merged polar is not written" in ctx.skipped["polars/7#merged_polar"]
    assert not list(tmp_path.iterdir())


def test_p0550_rotate_columns_without_the_product_say_so(tmp_path):
    ctx = _context(tmp_path, rotate_columns={"TILT": "STAR:NAC-Y"})
    with pytest.warns(Warning, match="only with merged_polar"):
        merged_polar_products(ctx)


def test_p0550_the_product_is_off_and_silent_by_default(tmp_path):
    ctx = _context(tmp_path)
    merged_polar_products(ctx)
    assert ctx.skipped == {}


def _written_tables(tmp_path: Path, matrix_row: object, **products: object) -> SimpleNamespace:
    folder = tmp_path / "polars"
    folder.mkdir()
    (folder / "P7-TOTAL-ACOEF.csv").write_text(
        "POL,POINT_ID,ALPHA,GROUP\n7,1,-2,TOTAL\n7,2,0,TOTAL\n", encoding="utf-8"
    )
    (folder / "P7-PROP-RCOEF.csv").write_text(
        "POL,POINT_ID,GROUP,CT\n7,2,PROP,0.22\n7,1,PROP,0.11\n", encoding="utf-8"
    )
    ctx = SimpleNamespace(
        pproc=SimpleNamespace(
            products=ProductsSpec.model_validate(dict(products, merged_polar=True))
        ),
        written_names={
            "polars/P7-TOTAL-ACOEF.csv": {"runs": ["a", "b"]},
            "polars/P7-PROP-RCOEF.csv": {"rotor": "PROP", "runs": ["b", "a"]},
        },
        skipped={},
        sim_id="7",
        out=tmp_path,
        matrix_row=matrix_row,
        target=lambda path: path,
    )
    ctx.add = lambda path, entry: ctx.written_names.__setitem__(
        path.relative_to(tmp_path).as_posix(), entry
    )
    return ctx


def test_p0550_the_written_tables_join_by_the_runs_the_manifest_states(tmp_path):
    ctx = _written_tables(tmp_path, SimpleNamespace(rotations=[]))
    merged_polar_products(ctx)
    out = _read(tmp_path / "polars" / "P7-TOTAL-ACOEF_merge.csv")
    assert [(row["POINT_ID"], row["CT_PROP"]) for row in out] == [("1", "0.11"), ("2", "0.22")]


@pytest.mark.parametrize((), [pytest.param(id="P0590-PRODUCTS-3512")])
def test_p0590_matrix_rotation(tmp_path):
    row = SimpleNamespace(rotations=[{"ANGLE": "3.5", "AXIS": "NAC-Y", "ALIAS": "STAR"}])
    ctx = _written_tables(tmp_path, row, rotate_columns={"TILT": "STAR:NAC-Y"})
    merged_polar_products(ctx)
    out = _read(tmp_path / "polars" / "P7-TOTAL-ACOEF_merge.csv")
    assert [float(row["TILT"]) for row in out] == [3.5, 3.5]
    assert "polars/P7-TOTAL-ACOEF_merge.csv" not in ctx.skipped


def test_p0550_a_simulation_with_no_matrix_row_writes_na_not_zero(tmp_path):
    ctx = _written_tables(tmp_path, None, rotate_columns={"TILT": "STAR:NAC-Y"})
    with pytest.warns(Warning, match="no matrix row"):
        merged_polar_products(ctx)
    out = _read(tmp_path / "polars" / "P7-TOTAL-ACOEF_merge.csv")
    assert [row["TILT"] for row in out] == ["NA", "NA"]


def test_p0550_turning_the_product_off_retires_its_skip_on_a_rebuild(tmp_path):
    """Rebuilding with the option off retires the merged products."""
    import warnings

    from pyflightstream.post.products import write_campaign_products
    from tests.tier1_offline.test_b01_frozen_solve import _post_workspace

    workspace = _post_workspace(tmp_path, 2411, (60, 61), rotor=True)
    pprocs = sorted((workspace.inputs_dir / "pproc").glob("*.toml"))
    original = {path: path.read_text(encoding="utf-8") for path in pprocs}
    for path, text in original.items():
        path.write_text(text + "\n[products]\nmerged_polar = true\n", encoding="utf-8")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        write_campaign_products(workspace, matrix_stem="products")
    folder = workspace.root / "post" / "products" / "polars"
    manifest = json.loads((folder.parent / "products.json").read_text(encoding="utf-8"))
    assert list(folder.glob("*_merge.csv"))
    for path, text in original.items():
        path.write_text(text, encoding="utf-8")
    write_campaign_products(workspace, matrix_stem="products", overwrite=True)
    assert not list(folder.glob("*_merge.csv"))
    manifest = json.loads((folder.parent / "products.json").read_text(encoding="utf-8"))
    assert not [key for key in manifest["skipped"] if key.endswith("#merged_polar")]
    assert not [name for name in manifest["products"] if name.endswith("_merge.csv")]


@pytest.mark.parametrize((), [pytest.param(id="P0590-PRODUCTS-2240")])
@pytest.mark.parametrize("count", [1, 2])
def test_p0590_group_merge(tmp_path, count):
    from tests.tier1_offline.test_p0580_l2_polar_files import _posted

    rotors = (("PUSHER", 1, "B"), ("LIFT", 2, "W"))[:count]
    folder, _, _ = _posted(tmp_path, rotors=rotors, groups="[products]\nmerged_polar = true\n")
    assert (folder / "P6002-TOTAL-ACOEF.csv").is_file()
    for polar in folder.glob("P6002-*-ACOEF.csv"):
        merged = polar.with_name(polar.stem + "_merge.csv")
        assert merged.is_file()
        (row,) = _read(merged)
        assert row.items() >= _read(polar)[0].items()
        for alias, _, _ in rotors:
            (source,) = _read(folder / f"P6002-{alias}-RCOEF.csv")
            assert row[f"CT_{alias}"] == source["CT"]
            assert row[f"CFZ_{alias}"] == source["CFZ"]
