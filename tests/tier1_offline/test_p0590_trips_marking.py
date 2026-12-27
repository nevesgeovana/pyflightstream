"""P0590-TRIPS: a synthetic triangle and offline marking outcomes for PFS-2278."""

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
