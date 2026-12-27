"""Tier 1: the rotor normal-force slope product (PFS-2186.12, FR-3839, FR-3502, FR-3503).

Written from the definition on docs/definitions/rotor-coefficients.md ("The normal-force
slope against incidence"): one row per distinct J, the secant between the two rows of
lowest distinct |ALPHA|, NA with a named skip line for one incidence only.
"""

from __future__ import annotations

import json

import pytest

from pyflightstream.post._cn_slope import cn_slope_rows

ALIAS = "PUSHER"
COLUMNS = ["POL", "ROTOR", "ALPHA", "BETA", "MACH", "J", f"J_{ALIAS}", f"CN_{ALIAS}"]


def _row(j: str, alpha: str, cn: str, mach: str = "0.2") -> dict[str, str]:
    return {
        "POL": "6001",
        "ROTOR": ALIAS,
        "ALPHA": alpha,
        "BETA": "0",
        "MACH": mach,
        "J": j,
        f"J_{ALIAS}": j,
        f"CN_{ALIAS}": cn,
    }


@pytest.mark.requirement("FR-3502")
def test_p0540_cn_slope_is_the_secant_of_the_two_lowest_distinct_abs_alpha_per_j():
    rows = [
        _row("0.5", "10", "0.50"),
        _row("0.5", "2", "0.10"),
        _row("0.5", "-2", "-0.06"),  # same |ALPHA| as 2: the positive one is kept
        _row("0.5", "5", "0.26"),
        _row("0.8", "0", "0.00", mach="0.3"),
        _row("0.8", "4", "0.20", mach="0.25"),
    ]
    header, body, skipped = cn_slope_rows(COLUMNS, rows, ALIAS)
    assert header[0] == "POL" and header[-6:] == [
        "J",
        "ALPHA_LOW",
        "ALPHA_HIGH",
        "CN_LOW",
        "CN_HIGH",
        "CN_SLOPE_PER_DEG",
    ]
    assert "ALPHA" not in header and header[header.index("J") - 1] == "ROTOR"
    assert len(set(header)) == len(header), "a column name is repeated"
    by_j = {row[-6]: dict(zip(header, row, strict=True)) for row in body}
    assert sorted(by_j) == [0.5, 0.8]
    half = by_j[0.5]
    assert (half["ALPHA_LOW"], half["ALPHA_HIGH"]) == (2.0, 5.0)
    assert half["CN_SLOPE_PER_DEG"] == pytest.approx((0.26 - 0.10) / (5.0 - 2.0))
    assert half["MACH"] == "0.2", "a context column that does not vary keeps its value"
    assert by_j[0.8]["MACH"] == "NA", "a context column that varies reads NA"
    assert by_j[0.8]["CN_SLOPE_PER_DEG"] == pytest.approx(0.20 / 4.0)
    assert skipped == []


@pytest.mark.requirement("FR-3503")
def test_p0540_cn_slope_with_one_incidence_reads_na_and_names_the_skip():
    rows = [_row("0.5", "3", "0.1"), _row("0.9", "0", "0.0"), _row("0.9", "NA", "0.2")]
    header, body, skipped = cn_slope_rows(COLUMNS, rows, ALIAS)
    assert len(body) == 2
    for row in body:
        assert row[header.index("CN_SLOPE_PER_DEG")] == "NA"
        assert row[header.index("ALPHA_LOW")] == "NA"
    assert len(skipped) == 2 and "J=0.5" in skipped[0] and "J=0.9" in skipped[1]


@pytest.mark.requirement("FR-3503")
def test_p0540_cn_slope_of_a_plus_and_minus_pair_says_why_it_is_na():
    """REL-K-011: +2 and -2 are two incidences and one |ALPHA|; the skip line says the second."""
    rows = [_row("0.5", "2", "0.10"), _row("0.5", "-2", "-0.06")]
    header, body, skipped = cn_slope_rows(COLUMNS, rows, ALIAS)
    assert body[0][header.index("CN_SLOPE_PER_DEG")] == "NA"
    assert len(skipped) == 1 and "two distinct |ALPHA|" in skipped[0]
    assert "two incidences" not in skipped[0]


_REFERENCE = "\n".join(
    [
        "area_m2 = 50.0",
        "chord_m = 2.526",
        "span_m = 20.0",
        "",
        f"[rotors.{ALIAS}]",
        f'alias = "{ALIAS}"',
        "x_m = 0.0",
        "y_m = 0.0",
        "z_m = 0.0",
        'axis = "X"',
        "rpm_sign = 1",
        "diameter_m = 1.2",
        'families_blades = ["B"]',
        'blade1 = { azimuth_deg = 0.0, zero = "Y" }',
        "",
    ]
)


def test_p0540_the_slope_is_optional(tmp_path):
    """The default leaves the slopes out of the products tree."""

    from tests.tier1_offline.test_post_superfile import _post, _workspace

    workspace = _workspace(tmp_path)
    (workspace.inputs_dir / "references" / "r002.toml").write_text(_REFERENCE, encoding="utf-8")
    plain = _post(workspace)
    assert not [p for p in plain if str(p).endswith("_cn_slope.csv")], "off by default"
    manifest_path = next(workspace.root.rglob("products.json"))
    assert not [
        key
        for key in json.loads(manifest_path.read_text(encoding="utf-8"))["skipped"]
        if key.endswith("#rotor_cn_slope")
    ], "off by default says nothing"


@pytest.mark.parametrize((), [pytest.param(id="P0590-PRODUCTS-2241")])
def test_p0590_group_slope(tmp_path):
    from tests.tier1_offline.test_p0580_l2_polar_files import _posted, _rows

    folder, _, _ = _posted(tmp_path, groups="[products]\nrotor_cn_slope = true\n")
    slope = folder / "P6002-PUSHER-RCOEF_cn_slope.csv"
    assert slope.is_file()
    from pyflightstream.post.products import read_csv_table

    source, _ = read_csv_table(folder / "P6002-PUSHER-RCOEF.csv")
    expected = source[: source.index("GROUP")]
    assert read_csv_table(slope)[0][: len(expected)] == expected
    (row,) = _rows(slope)
    assert row["CN_SLOPE_PER_DEG"] == "NA"
    assert row["ROTOR"] == "PUSHER"
    assert float(row["J"]) == float(_rows(folder / "P6002-PUSHER-RCOEF.csv")[0]["J0"])
    manifest = json.loads((folder.parent / "products.json").read_text(encoding="utf-8"))
    assert "fewer than two" in manifest["skipped"][f"polars/{slope.name}"]


@pytest.mark.parametrize((), [pytest.param(id="P0590-PRODUCTS-2241-SECANT")])
def test_p0590_shaft_advance_ratio(tmp_path):
    from pyflightstream.post._cn_slope import write_cn_slope
    from pyflightstream.post.products import read_csv_table

    source = tmp_path / "P7-STAR-RCOEF.csv"
    source.write_text(
        "POL,ALPHA,J,J2,GROUP,ROTOR_ID,CFZ\n"
        "7,8,0.2,0.6,STAR,2,0.9\n"
        "7,1,0.3,0.6,STAR,2,0.1\n"
        "7,-3,0.4,0.6,STAR,2,-0.1\n",
        encoding="utf-8",
    )
    target, skipped = write_cn_slope(source, tmp_path / "slope.csv", "STAR")
    assert not skipped
    (row,) = read_csv_table(target)[1]
    assert float(row["J"]) == 0.6
    assert float(row["CN_SLOPE_PER_DEG"]) == pytest.approx(0.05)
