"""Tier 1, 0.59.0: findings of the review of the products."""

import csv
import json
import warnings
from types import SimpleNamespace

import pytest

from pyflightstream.post._product_columns import product_column


def test_record_only_block_keeps_ids_and_fluid(tmp_path):
    from pyflightstream.post.acoustics import ACOUSTIC_SIGNALS_SUFFIX
    from pyflightstream.post.products import write_campaign_products
    from pyflightstream.workspace import RunRecord
    from tests.tier1_offline.test_p0580_i1_run_block import WINDOW
    from tests.tier1_offline.test_post_products import LOADS, _windowed_workspace

    ws = _windowed_workspace(tmp_path, window=WINDOW)
    (rec,) = ws.read_manifest()
    (ws.root / "runs.json").unlink()
    raw = ws.sim_dir("7001") / "outputs"
    signal = f"AL-020{ACOUSTIC_SIGNALS_SUFFIX}"
    rows = "".join(f"{i * 0.001} {i % 3}\n" for i in range(16))
    (raw / signal).write_text(
        "Observer: wing\nPosition: 0,2,1\nColumns: Observer time (sec), PO (Pa)\n" + rows,
        encoding="utf-8",
    )
    (raw / "AL+040.txt").write_text(LOADS, encoding="utf-8")
    base = rec.model_dump()
    first = {**base, "outputs": [f"outputs/{signal}"], "fluid": "WATER-LIQUID-PURE", "mach": None}
    second = {
        **base,
        "run_id": "camp/sim_7001/AL+040",
        "point_name": "AL+040",
        "sweep_name": "AL+040",
        "point": {"alpha": 4.0},
        "outputs": ["outputs/AL+040.txt"],
    }
    ws.append_record(RunRecord(**first))
    ws.append_record(RunRecord(**second))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        write_campaign_products(ws)
    ids, fluids = {}, set()
    for path in (ws.root / "post").rglob("*.csv"):
        with path.open(encoding="utf-8") as stream:
            for row in csv.DictReader(stream):
                if row.get("POINT_ID"):
                    ids.setdefault(row["POINT_ID"], set()).add(row["POINT"])
                    if row["POINT"] == "AL-020":
                        fluids.add(row["FLUID"])
    assert fluids == {"WATER-LIQUID-PURE"}
    assert all(len(points) == 1 for points in ids.values()), ids


def test_the_merged_and_slope_columns_state_their_units(tmp_path):
    from tests.tier1_offline.test_p0580_l2_polar_files import _posted

    folder, _, _ = _posted(
        tmp_path,
        rotors=(("PUSHER", 1, "B"), ("LIFT", 2, "W")),
        groups="[products]\nrotor_cn_slope = true\nmerged_polar = true\n",
    )
    document = json.loads((folder.parent / "products.json").read_text(encoding="utf-8"))
    units = {}
    for path in ("polars/P6002-PUSHER-RCOEF_cn_slope.csv", "polars/P6002-TOTAL-ACOEF_merge.csv"):
        entry = document["products"][path]
        kind = document["kinds"][entry.get("column_kind", entry["kind"])]
        units.update({column["name"]: column["unit"] for column in kind["columns"]})
    assert units["CN_SLOPE_PER_DEG"] == "1/deg"
    assert units["T_PUSHER"] == "N"
    assert "as exported" not in units.values()


@pytest.mark.parametrize(
    ("name", "frame"),
    [("FX_PUSHER_SMRP", "PUSHER_SMRP"), ("FX_MRP_TOTAL", "MRP"), ("FX_HUB_PUSHER", "as recorded")],
)
def test_a_plotted_load_states_a_frame_that_exists(name, frame):
    assert product_column(name, "time_history", {}).frame == frame


def test_a_plot_that_only_ends_in_the_rotor_name_is_not_its_plot():
    from pyflightstream.post._rotor_plan import plot_owners

    ctx = SimpleNamespace(points=[], pproc=None, aliases={})
    rotor = SimpleNamespace(alias="PUSHER", members=("B",))
    owners = plot_owners(ctx, [rotor], {"FX_NO_PUSHER", "FX_PUSHER"})
    assert owners == {"FX_PUSHER": {"PUSHER"}}


def test_the_run_block_states_the_unit_of_the_altitude_it_carries():
    from pyflightstream._tokens import CONTEXT_COLUMNS
    from pyflightstream.post._run_block import RUN_BLOCK_SPEC, run_block_row
    from pyflightstream.post._tables import context_row

    values = context_row({"ALTFT": 10000.0}, {})
    stated = dict(zip(CONTEXT_COLUMNS, values, strict=True))
    row = run_block_row(pol="1", point_id=1, point="AL+000", run_type="steady", condition=stated)
    assert row["ALT"] == 10000.0
    assert next(c.unit for c in RUN_BLOCK_SPEC if c.name == "ALT") == "ft"
