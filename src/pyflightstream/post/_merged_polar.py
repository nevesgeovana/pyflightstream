"""Join each group's ACOEF rows to the rotor groups by point (FR-3511, FR-3512)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from pyflightstream._errors import NotApplicableWarning, warn
from pyflightstream._identifier_columns import stated_identifiers
from pyflightstream._tokens import POLAR_ID_COLUMN, ROTOR_ID_COLUMN
from pyflightstream.post._stage import POLARS_DIR
from pyflightstream.post._tables import _read_group_table, write_csv_table

if TYPE_CHECKING:
    from pyflightstream.post._sim import SimContext

__all__ = ["MERGED_POLAR_SUFFIX", "RotorRows", "merged_polar_products", "merged_polar_rows"]

#: The file suffix of the merged polar, replacing the unsteady polar's.
MERGED_POLAR_SUFFIX = "_merge.csv"
_GROUP_SUFFIX = "-ACOEF.csv"
_RUN_COLUMN = "run_id"


@dataclass(frozen=True)
class RotorRows:
    """One rotor table as written: its alias, columns, rows and the run of each row."""

    alias: str
    columns: tuple[str, ...]
    rows: Sequence[Mapping[str, str]]
    runs: Sequence[str]


def _angle_columns(
    rules: Mapping[str, str], rotations: Sequence[Mapping[str, str]] | None
) -> tuple[dict[str, float | None], list[str]]:
    """Return each declared column's angle and what the row did not state.

    A rotation the matrix row does not state is not turned, so its angle is 0. A run with
    no matrix row states nothing either way, so its angle is left unknown.
    """
    angles: dict[str, float | None] = {}
    notes: list[str] = []
    for column, rotation in rules.items():
        if rotations is None:
            angles[column] = None
            continue
        alias, _, axis = rotation.rpartition(":")
        stated = [
            float(record["ANGLE"])
            for record in rotations
            if record.get("AXIS") == axis.strip() and record.get("ALIAS") == alias.strip()
        ]
        # The builder applies every record in order, so two records of one axis add up.
        angles[column] = sum(stated, 0.0)
        if not stated:
            notes.append(f"{column} reads 0: the row states no ROTATE of {rotation}")
    if rotations is None and angles:
        notes.append(f"{', '.join(angles)} read NA: this simulation has no matrix row")
    return angles, notes


def merged_polar_rows(
    columns: Sequence[str],
    rows: Sequence[Mapping[str, str]],
    rotor_tables: Sequence[RotorRows],
    rules: Mapping[str, str] | None = None,
    rotations: Sequence[Mapping[str, str]] | None = (),
) -> tuple[list[str], list[list[object]], list[str]]:
    """Return the merged header, its rows and what could not be filled.

    The polar's columns come first and keep their values. Each rotor table adds the columns
    the polar does not hold, ``ROTOR`` naming the rotors that have a row, then the declared
    ROTATE columns. A polar row with no rotor row reads ``NA`` in that rotor's columns.
    """
    header = list(columns)
    notes: list[str] = []
    added = _added_columns(header, rotor_tables)
    states_rotor = bool(rotor_tables) and ROTOR_ID_COLUMN not in header and "POINT_ID" not in header
    header.extend([ROTOR_ID_COLUMN] if states_rotor else [])
    header.extend(added)
    declared = rules or {}
    angles, angle_notes = _angle_columns(
        {name: rule for name, rule in declared.items() if name not in header}, rotations
    )
    notes.extend(angle_notes)
    notes.extend(
        f"{column} is not added: the table already holds that column"
        for column in declared
        if column in header
    )
    header.extend(angles)
    by_run = [
        (table, dict(zip(table.runs, table.rows, strict=True)))
        for table in rotor_tables
        if _runs_match(table, notes)
    ]
    body: list[list[object]] = []
    for row in rows:
        cells: dict[str, object] = {**row, **angles}
        present = _take_rotor_rows(
            cells, row.get("POINT_ID", row.get(_RUN_COLUMN, "")), by_run, set(added), notes
        )
        if states_rotor:
            cells[ROTOR_ID_COLUMN] = "+".join(present) or None
        body.append([cells.get(column) for column in header])
    return header, body, notes


def _added_columns(header: Sequence[str], rotor_tables: Sequence[RotorRows]) -> list[str]:
    """Return the rotor tables' columns the polar does not hold, first seen first."""
    names = [column for table in rotor_tables for column in table.columns]
    return [
        column
        for column in dict.fromkeys(names)
        if column not in (POLAR_ID_COLUMN, ROTOR_ID_COLUMN) and column not in header
    ]


def _take_rotor_rows(
    cells: dict[str, object],
    run: str,
    by_run: Sequence[tuple[RotorRows, Mapping[str, Mapping[str, str]]]],
    added: set[str],
    notes: list[str],
) -> list[str]:
    """Fill ``cells`` from each rotor's row of ``run``; return the rotors that have one."""
    present: list[str] = []
    for table, table_rows in by_run:
        rotor_row = table_rows.get(run)
        if rotor_row is None:
            notes.append(f"run {run or 'NA'} has no row of rotor {table.alias}")
            continue
        present.append(table.alias)
        for column in added.intersection(table.columns):
            cells.setdefault(column, rotor_row.get(column))
    return present


def _runs_match(table: RotorRows, notes: list[str]) -> bool:
    """Say whether each row of ``table`` has its run; name the table when it does not."""
    if len(table.runs) == len(table.rows) and len(set(table.runs)) == len(table.runs):
        return True
    notes.append(
        f"rotor {table.alias} reads NA: its {len(table.rows)} rows do not each name one run "
        f"of the {len(table.runs)} recorded"
    )
    return False


def merged_polar_products(ctx: SimContext) -> None:
    """Write one merged table per group, using only this polar's recorded files."""
    products = ctx.pproc.products
    if not products.merged_polar:
        if products.rotate_columns:
            _say(
                ctx,
                f"{POLARS_DIR}/{ctx.sim_id}#merged_polar",
                "rotate_columns is read only with merged_polar = true",
            )
        return
    polars = [
        name
        for name in ctx.written_names
        if name.startswith(f"{POLARS_DIR}/P{ctx.sim_id}-") and name.endswith(_GROUP_SUFFIX)
    ]
    if not polars:
        _say(
            ctx,
            f"{POLARS_DIR}/{ctx.sim_id}#merged_polar",
            "the merged polar is not written: no group ACOEF file",
        )
        return
    # These tables already carry their identifiers in the point block.
    with stated_identifiers({}):
        tables = [
            (str(entry["rotor"]), *_read_group_table(ctx.out / name))
            for name, entry in ctx.written_names.items()
            if name.startswith(f"{POLARS_DIR}/P{ctx.sim_id}-")
            and name.endswith("-RCOEF.csv")
            and "rotor" in entry
        ]
        for name in polars:
            _write_merged_polar(ctx, name, tables)


def _write_merged_polar(
    ctx: SimContext, name: str, sources: Sequence[tuple[str, tuple[str, ...], list[dict[str, str]]]]
) -> None:
    """Match by POINT_ID within POL, even when a rotor omitted an earlier point."""
    source = ctx.out / name
    columns, rows = _read_group_table(source)
    tables = []
    for alias, names, records in sources:
        added = {column: f"{column}_{alias}" for column in names if column not in columns}
        tables.append(
            RotorRows(
                alias,
                tuple(added.values()),
                [{target: row[key] for key, target in added.items()} for row in records],
                [row["POINT_ID"] for row in records],
            )
        )
    row = ctx.matrix_row
    header, body, notes = merged_polar_rows(
        columns,
        rows,
        tables,
        ctx.pproc.products.rotate_columns,
        None if row is None else row.rotations,
    )
    target = ctx.target(source.with_name(source.stem + MERGED_POLAR_SUFFIX))
    write_csv_table(target, header, body)
    ctx.add(
        target,
        {
            **ctx.written_names[name],
            "kind": "merged_polar",
            "source": name,
            "rotors": [table.alias for table in tables],
        },
    )
    if notes:
        _say(ctx, target.relative_to(ctx.out).as_posix(), "; ".join(dict.fromkeys(notes)))


def _say(ctx: SimContext, key: str, text: str) -> None:
    """Name what was not written under ``skipped`` and warn it once."""
    ctx.skipped[key] = text
    warn(f"{key}: {text}", NotApplicableWarning, stacklevel=2)
