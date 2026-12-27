"""The run block row of each point of a simulation, from what the post resolved (FR-3778).

:func:`point_block_rows` reads the simulation context the stage built and
returns one row of :func:`pyflightstream.post._run_block.run_block_row` per
point, which :func:`pyflightstream.post._block_scope.run_blocks` then lays at the
head of every table written for the point. Nothing is invented: a value the
record does not state is ``NA``.
"""

from __future__ import annotations

import math
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

from pyflightstream._errors import ProductError, PyflightstreamError
from pyflightstream._tokens import CONTEXT_COLUMNS
from pyflightstream.cases import classify_outputs
from pyflightstream.post._block_scope import (
    collect_block,
    collected_block,
    rotor_ids_from,
    run_blocks,
)
from pyflightstream.post._run_block import RUN_TYPES, RotorRunValues, run_block_row
from pyflightstream.post._section_tables import sections_split, write_cp_table
from pyflightstream.post._stage import SECTIONS_DIR
from pyflightstream.post._tables import context_row
from pyflightstream.post.axes import rotor_frame

if TYPE_CHECKING:
    from pyflightstream.cases.matrix import MatrixRow
    from pyflightstream.post._sim import SimContext
    from pyflightstream.post.polar import PolarPoint
    from pyflightstream.workspace import RunRecord

__all__ = [
    "fill_missing_blocks",
    "finish_sections",
    "point_block_rows",
    "rotor_ids_of",
    "run_block_identifiers",
    "run_block_scope",
    "split_of",
]

_MOMENT_POINT = ("XMOM", "YMOM", "ZMOM")


def fill_missing_blocks(
    records: Sequence[RunRecord], series: set[str], matrix_row: MatrixRow | None
) -> None:
    """Use the record for a series-only point where loads are unavailable."""
    # The points with loads hold the first numbers; a series-only point takes the next one.
    taken = sum(collected_block(record.run_id) is not None for record in records)
    for record in records:
        if record.run_id in series and collected_block(record.run_id) is None:
            taken += 1
            _record_only_block(record, taken, matrix_row)


def _record_only_block(record: RunRecord, index: int, matrix_row: MatrixRow | None) -> None:
    """State the identity of a series-only point even if its loads are unavailable."""
    conditions: dict[str, object] = dict(record.flight_condition or {})
    if record.mach is not None:
        conditions["MACH"] = record.mach
    conditions["FLUID"] = getattr(record, "fluid", None) or "AIR"
    row = run_block_row(
        pol=str(record.sim_id),
        point_id=index,
        point=str(record.point_name or record.run_id.rsplit("/", 1)[-1]),
        run_type=_run_type(record),
        condition=conditions,
        identifiers=getattr(matrix_row, "identifiers", None),
    )
    collect_block(record.run_id, row)


def rotor_ids_of(ctx: SimContext) -> dict[str, int]:
    """Return the declared id of each rotor alias of the simulation's reference.

    Examples
    --------
    >>> rotor_ids_of.__name__
    'rotor_ids_of'
    """
    return rotor_ids_from(getattr(ctx.live, "rotors", None) or {})


def run_block_identifiers(ctx: SimContext) -> dict[str, object]:
    """Return the row's identifiers the run block carries; the refused ones are named.

    THE PLAN OF THE RUN BLOCK REFUSES A NAME IT WRITES (lane I2): an identifier
    spelled ``ALPHA`` or ``POL`` is a column the block already holds, and it cost
    the simulation every polar file; it is refused by name, under ``skipped`` as
    ``run_block/<sim>#identifiers`` and in a warning, and every table is written
    without it.

    Examples
    --------
    >>> run_block_identifiers.__name__
    'run_block_identifiers'
    """
    from pyflightstream._errors import PyflightstreamWarning, warn
    from pyflightstream.post._run_block import block_identifiers

    stated = dict(getattr(ctx.matrix_row, "identifiers", {}) or {})
    kept, refused = block_identifiers(stated, tuple(rotor_ids_of(ctx).values()))
    key = f"run_block/{ctx.sim_id}#identifiers"
    if refused and key not in ctx.skipped:
        ctx.skipped[key] = (
            f"POL {ctx.sim_id}: IDENTIFIERS names {', '.join(refused)}, which the run block "
            "already writes, so the run block and every table that opens with it are written "
            "without them; rename the identifier"
        )
        warn(ctx.skipped[key], PyflightstreamWarning, stacklevel=3)
    return kept


def _run_type(record: object) -> str:
    recipe = str(getattr(record, "recipe", "") or "")
    return recipe if recipe in RUN_TYPES else "steady"


def _speeds(ctx: SimContext, point: PolarPoint) -> dict[str, float | None]:
    from pyflightstream.post._condition import row_rotor_speeds
    from pyflightstream.post._rotor_plan import _recorded_rotor_rpm

    record = ctx.record_of.get(point.name)
    rotors = getattr(ctx.live, "rotors", None) or {}
    own = row_rotor_speeds(record, point.loads_path)
    speeds: dict[str, float | None] = {}
    for alias in rotors:
        rpm = None
        if record is not None:
            rpm = _recorded_rotor_rpm(record, str(alias), len(rotors))
        if rpm is None:
            rpm = next(
                (v for k, v in own.items() if str(k).casefold() == str(alias).casefold()), None
            )
        speeds[str(alias)] = rpm
    return speeds


def _machs(
    record: object, block: object, rpm: float | None, point: PolarPoint, shaft: tuple[float, ...]
) -> tuple[float | None, float | None]:
    from pyflightstream.post._condition import _free_stream_and_sound, mach_cells

    if record is None or rpm is None:
        return None, None
    try:
        air = _free_stream_and_sound(record)  # type: ignore[arg-type]
    except (PyflightstreamError, ValueError):
        return None, None
    (mtip, mhel), _madv = mach_cells(
        air,
        float(rpm),
        float(getattr(block, "diameter_m", 0.0) or 0.0),
        (point.alpha_deg, point.beta_deg),
        shaft,  # type: ignore[arg-type]
    )
    return (
        mtip if isinstance(mtip, float) else None,
        mhel if isinstance(mhel, float) else None,
    )


def _window(ctx: SimContext, point: PolarPoint) -> dict[str, object]:
    # A point of an averaged simulation that resolved no window of its own is
    # averaged over the simulation's (the polar step reads it so too).
    span = ctx.point_windows.get(point.name, ctx.window)
    if span is None:
        return {}
    steps = span[1] - span[0] + 1
    out: dict[str, object] = {"FIRST_STEP": span[0], "LAST_STEP": span[1], "STEPS": steps}
    reductions = getattr(ctx.record_of.get(point.name), "reductions", None)
    per_rev = reductions.get("steps_per_revolution") if isinstance(reductions, Mapping) else None
    if isinstance(per_rev, int | float) and not isinstance(per_rev, bool) and per_rev > 0:
        revs = steps / float(per_rev)
        out["WINDOW_REVS"] = revs
        out["WINDOW_PASSAGES"] = _passages(ctx, revs)
    return out


def _passages(ctx: SimContext, revs: float) -> float | None:
    rotors = getattr(ctx.live, "rotors", None) or {}
    clock = str((getattr(ctx.matrix_row, "variables", {}) or {}).get("CLOCK_MOTION", "") or "")
    block = next((b for a, b in rotors.items() if str(a).casefold() == clock.casefold()), None)
    if block is None and len(rotors) == 1:
        block = next(iter(rotors.values()))
    blades = getattr(block, "blade_count", None) if block is not None else None
    return revs * blades if isinstance(blades, int) and blades > 0 else None


def _reduction_periods(ctx: SimContext) -> dict[str, dict[str, float]]:
    """Read the clock and named rotors' periods from each point's recorded plan."""
    out: dict[str, dict[str, float]] = {}
    for point, record in ctx.record_of.items():
        plan = getattr(record, "reductions", None)
        if not isinstance(plan, Mapping):
            continue
        blocks = plan.get("rotors")
        entries = dict(blocks) if isinstance(blocks, Mapping) else {}
        entries[""] = plan
        periods: dict[str, float] = {}
        for alias, entry in entries.items():
            value = entry.get("steps_per_revolution") if isinstance(entry, Mapping) else None
            if (
                isinstance(value, int | float)
                and not isinstance(value, bool)
                and math.isfinite(value)
                and value > 0
            ):
                periods[str(alias)] = float(value)
        out[point] = periods
    return out


def point_block_rows(ctx: SimContext) -> dict[str, dict[str, object]]:
    """Return the run block row of every point of the simulation, by point name.

    Parameters
    ----------
    ctx : SimContext
        What the first part of the simulation's post resolved.

    Returns
    -------
    dict of str to dict
        The point name to its row, in the order of the run block. ``POINT_ID``
        is the point's 1-based position in the simulation's sweep order.

    Examples
    --------
    >>> point_block_rows.__name__
    'point_block_rows'
    """
    rotors = getattr(ctx.live, "rotors", None) or {}
    identifiers = run_block_identifiers(ctx)
    variables = getattr(ctx.matrix_row, "variables", {}) or {}
    lengths = ctx.reference.as_lengths()
    moment = ctx.reference.as_moment_point()
    rows: dict[str, dict[str, object]] = {}
    for index, point in enumerate(ctx.points):
        record = ctx.record_of.get(point.name)
        stated = dict(zip(CONTEXT_COLUMNS, context_row(ctx.condition(point), lengths), strict=True))
        stated.update(
            zip(_MOMENT_POINT, context_row(moment, None, columns=_MOMENT_POINT), strict=True)
        )
        stated = {key: value for key, value in stated.items() if value is not None}
        stated.update(_window(ctx, point))
        if variables.get("ACTUATOR_THRUST") is not None:
            stated["THRUST"] = variables.get("ACTUATOR_THRUST")
        speeds = _speeds(ctx, point)
        values = []
        for alias, block in rotors.items():
            rotor_id = int(getattr(block, "id", 0) or 0)
            frame = rotor_frame(getattr(block, "axis_vector", (0.0, 0.0, 1.0)), rotor_id)
            rpm = speeds.get(str(alias))
            shaft = tuple(float(v) for v in frame.body_to_rotor[0])
            mtip, mhel = _machs(record, block, rpm, point, shaft)
            values.append(
                RotorRunValues(
                    rotor_id=rotor_id,
                    diameter_m=float(getattr(block, "diameter_m", 0.0) or 0.0),
                    pitch_deg=frame.pitch_deg,
                    toe_deg=frame.toe_deg,
                    rpm=rpm,
                    mtip=mtip,
                    mhel=mhel,
                )
            )
        rows[point.name] = run_block_row(
            pol=str(ctx.sim_id),
            point_id=index + 1,
            point=point.name,
            run_type=_run_type(record),
            condition=stated,
            identifiers=identifiers,
            rotors=sorted(values, key=lambda value: value.rotor_id),
        )
    return rows


@contextmanager
def run_block_scope(ctx: SimContext) -> Iterator[None]:
    """Open the tables the simulation's steps write with their point's run block.

    A refusal to build the rows (an identifier that spells a block column, say)
    is named under ``skipped`` and the tables are written without a block, so
    the one defect costs the block and not the post.

    Parameters
    ----------
    ctx : SimContext
        What the first part of the simulation's post resolved.

    Yields
    ------
    None
        The block.
    """
    try:
        rows = point_block_rows(ctx)
    except ProductError as error:
        ctx.skipped[f"run_block/{ctx.sim_id}"] = str(error)
        rows = {}
    for name, row in rows.items():
        record = ctx.record_of.get(name)
        if record is not None:
            collect_block(record.run_id, row)
    with run_blocks(rows, rotor_ids_of(ctx), _reduction_periods(ctx)):
        yield


def split_of(ctx: SimContext) -> str:
    """Return the pproc's ``[sections] split``, ``point`` where it states none.

    The pproc model refuses any other value when the pproc is read; a pproc
    built in Python past that check is refused here.

    Raises
    ------
    ProductError
        If the pproc states a value that is not ``point``, ``family`` or ``both``.
    """
    return sections_split(ctx.pproc.sections.split)


def _entry(ctx: SimContext, point: PolarPoint, *, family: bool = False) -> dict[str, object]:
    entry: dict[str, object] = {"runs": ctx.sources[point.name], "kind": "instant"}
    if family:
        entry["split"] = "family"
    return entry


def finish_sections(
    ctx: SimContext, point: PolarPoint, done: Path, family_files: list[Path], split: str
) -> None:
    """Index the family files, drop the point table when only families are asked, write Cp.

    Parameters
    ----------
    ctx : SimContext
        The simulation being posted.
    point : PolarPoint
        The point.
    done : Path
        The point's sections table, already written and carried on.
    family_files : list of Path
        The per-family sections tables the writer made.
    split : {'point', 'family', 'both'}
        ``[sections] split``.
    """
    for path in family_files:
        ctx.add(path, _entry(ctx, point, family=True))
    if split == "family":
        # The point table was written for the products cut from it; only the
        # family files were asked for.
        key = done.relative_to(ctx.out).as_posix()
        ctx.written[:] = [path for path in ctx.written if path != done]
        ctx.written_names.pop(key, None)
        done.unlink(missing_ok=True)
    _cp_products(ctx, point, split)


def _cp_products(ctx: SimContext, point: PolarPoint, split: str) -> None:
    from pyflightstream.post._condition import _last_time_step, _section_rotors

    record = ctx.record_of[point.name]
    exports = classify_outputs(record.outputs, package_version=record.package_version)
    if "sections" not in exports:
        return
    source = ctx.workspace.sim_dir(record.sim_id) / exports["sections"]
    if not source.is_file():
        return
    relative = f"{SECTIONS_DIR}/{point.name}_cp.csv"
    target = ctx.target(ctx.out / relative)
    family_files: list[Path] = []
    try:
        done = write_cp_table(
            target,
            source.read_text(encoding="utf-8", errors="replace"),
            layout=record.sections_layout,
            rotors=_section_rotors(ctx.live, ctx.aliases, record),
            inventory=record.inventory,
            rotor_ids=rotor_ids_of(ctx),
            step=_last_time_step(record),
            condition=ctx.condition(point),
            reference=ctx.reference,
            pol=ctx.sim_id,
            split=split,
            family_files=family_files,
        )
    except (ProductError, PyflightstreamError, OSError) as error:
        ctx.skipped[relative] = str(error)
        return
    if done is None:
        ctx.skipped[relative] = "the Cp export holds no cut point, so no Cp table is written"
        return
    if split in ("point", "both"):
        ctx.add(done, _entry(ctx, point))
    for path in family_files:
        ctx.add(path, _entry(ctx, point, family=True))
