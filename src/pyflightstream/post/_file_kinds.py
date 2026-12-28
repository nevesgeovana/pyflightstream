"""Bind each written table to the ordered columns of its own schema (FR-3779)."""

from __future__ import annotations

import csv
import re
from collections.abc import Iterator, Mapping
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from typing import Any

from pyflightstream.post._block_scope import after_run_block
from pyflightstream.post._family_columns import ColumnSpec
from pyflightstream.post._manifest_schema import (
    _column_entry,
    expected_header,
    manifest_sections,
    run_block_section,
)
from pyflightstream.post._product_columns import complete_column, product_column


def _visual_columns(path: Path) -> list[str]:
    """Read only declarations from a Tecplot or legacy VTK dataset."""
    with path.open(encoding="utf-8", errors="replace") as stream:
        if path.suffix == ".dat":
            names: list[str] = []
            reading = False
            for line in stream:
                line = line.strip()
                if line.startswith(("ZONE ", "DATASETAUXDATA ")):
                    break
                if line.startswith("VARIABLES"):
                    reading = True
                if reading:
                    names.extend(re.findall(r'"([^"]+)"', line))
            return names
        names = ["X", "Y", "Z"]
        for line in stream:
            if line.startswith(("SCALARS ", "VECTORS ", "NORMALS ")):
                names.append(line.split()[1])
        return names


def _header(path: Path) -> list[str]:
    """Read one header, excluding external solver inputs and verbatim logs."""
    if path.suffix == ".csv":
        if path.parent.name == "structure" and path.name.endswith("_history.csv"):
            return []
        with path.open(encoding="utf-8-sig", newline="") as stream:
            return next(csv.reader(stream), [])
    if path.suffix not in {".vtk", ".dat"}:
        return []
    if path.parent.name == "polars":
        with path.open(encoding="utf-8") as stream:
            names = stream.readline().split()
        return names if names[:1] == ["POL"] else []
    if path.parent.name in {"fields", "surfaces", "streamlines"} and not path.name.endswith(
        (".inflow.dat", ".inflow_installed.dat")
    ):
        return _visual_columns(path)
    return []


def _kind_of(path: Path, entry: Mapping[str, Any]) -> str:
    """Use the product tree's names. Keep acquisition and correction tags separate."""
    stem = path.stem
    if match := re.search(r"(FAM-)?(DIM|ACOEF|RCOEF)(?:-P\d+)?$", stem):
        return f"{match[1] or ''}{match[2]}"
    for suffix, kind in (
        ("_sections", "sections"),
        ("_cp", "cp"),
        ("_plots", "plots"),
        ("_settings", "settings"),
        ("_probes", "probes"),
        ("_probes_history", "probes_history"),
        ("_cn_slope", "cn_slope"),
        ("_qs_positions", "clockings"),
        ("_qs_avg", "average"),
    ):
        if stem.endswith(suffix):
            return kind
    # A partial post reads the kind it wrote on the preceding pass.
    return re.sub(r"@[a-f0-9]{12}$", "", str(entry.get("kind") or path.parent.name))


def _known_columns(document: dict[str, Any]) -> dict[str, ColumnSpec]:
    """Collect the published frame and family definitions, including optional columns."""
    specs: dict[str, ColumnSpec] = {}
    for entry in document["kinds"].values():
        for column in entry["columns"]:
            complete_column(column)
            name = column["name"]
            specs.setdefault(
                name,
                ColumnSpec(
                    name,
                    column["unit"],
                    column["frame"],
                    column["quantity"],
                    column["definition"],
                    column["sign"],
                ),
            )
    return specs


def _own_block(header: list[str], base: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Expand the exact identifiers and rotor sets of a matrix subset."""
    if not header or header[:3] != ["POL", "POINT_ID", "POINT"]:
        return []
    by_name = {item["name"]: item for item in base}
    if all(name in by_name for name in header):
        return [by_name[name] for name in header]
    ids = [int(key[3:]) for key in header if re.fullmatch(r"RPM\d+", key)]
    names = header[3 : header.index("RUN_TYPE")] if "RUN_TYPE" in header else []
    # Read a saved older block too. FLUID precedes MACH only on new tables.
    by_column = {item["name"]: item for item in run_block_section(names, ids)}
    by_column.update(by_name)
    return [by_column[key] for key in header if key in by_column]


def _posted_headers(
    out: Path, document: dict[str, Any]
) -> Iterator[tuple[Path, dict[str, Any], list[str]]]:
    for relative, entry in document.get("products", {}).items():
        path = out / relative
        if not isinstance(entry, dict) or not path.is_relative_to(out) or ".." in path.parts:
            continue
        if path.suffix not in {".csv", ".dat", ".vtk"} or not path.is_file():
            continue
        if header := _header(path):
            yield path, entry, header


def state_written_columns(out: Path, document: dict[str, Any]) -> None:
    """Describe the products retained by this post, including partial and additional posts.

    The caller owns the manifest lock. Group by layout so a campaign with different
    probes, equations or references retains each distinct, ordered set of columns.
    """
    tables = _posted_headers(out, document)
    known: dict[str, ColumnSpec] | None = None
    layouts: dict[tuple[str, tuple[str, ...]], str] = {}
    for path, entry, header in tables:
        if known is None:
            if "run_block" not in document:
                document.update(manifest_sections())
            known = _known_columns(document)
            for column in document["run_block"]:
                complete_column(column)
        base = _kind_of(path, entry)
        layout = (base, tuple(header))
        if layout not in layouts:
            rotors = tuple(entry.get("rotors") or ())
            layouts[layout] = _describe(
                document, path, base, header, _with_merged_columns(path, header, known, rotors)
            )
        name = layouts[layout]
        if entry.get("kind") in (None, name):
            entry["kind"] = name
            entry.pop("column_kind", None)
        else:
            entry["column_kind"] = name


def _with_merged_columns(
    path: Path, header: list[str], known: Mapping[str, ColumnSpec], rotors: tuple[str, ...]
) -> Mapping[str, ColumnSpec]:
    """Give each merged column the definition of the rotor column that it repeats."""
    if not path.stem.endswith("_merge"):
        return known
    merged = {}
    for name in header:
        for alias in rotors:
            source = known.get(name.removesuffix(f"_{alias}"))
            if name not in known and name.endswith(f"_{alias}") and source is not None:
                merged[name] = replace(source, name=name)
    return {**known, **merged}


def _describe(
    document: dict[str, Any],
    path: Path,
    base: str,
    header: list[str],
    known: Mapping[str, ColumnSpec],
) -> str:
    """Resolve a table layout without assuming that two polars share their reference."""
    kinds = document["kinds"]
    if (
        base in kinds
        and base in {"FAM-DIM", "DIM", "FAM-ACOEF", "ACOEF", "FAM-RCOEF", "RCOEF", "sections", "cp"}
        and expected_header(document, base) == header
    ):
        return base
    n = after_run_block(header) if header[:3] == ["POL", "POINT_ID", "POINT"] else 0
    common = document["run_block"]
    block = _own_block(header[:n], common)
    for column in block:
        complete_column(column)
    own = header[n:]
    definitions = [
        _column_entry(
            product_column(name, path.parent.name, known, installed="_installed" in path.stem)
        )
        for name in own
    ]
    entry: dict[str, Any] = {
        "run_block": bool(block),
        "columns": definitions,
        "rows": "one per sample or record of " + base,
        "keys": [
            key
            for key in ("POL", "POINT_ID", "STEP", "FAMILY_ID", "GROUP_ID", "ROTOR_ID")
            if key in header
        ],
    }
    if block and block != common:
        entry["block"] = block
    name = base
    if name in kinds and kinds[name] == entry:
        return name
    if name in kinds:
        # The signature is of the layout, never of the output path. This
        # remains stable across an additional post or a partial matrix.
        token = sha256("\x00".join(header).encode("utf-8")).hexdigest()[:12]
        name = f"{base}@{token}"
    kinds[name] = entry
    return name
