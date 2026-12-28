"""Prepare and record the external modal program in one steady point folder."""

import hashlib
import json
from pathlib import Path
from typing import Any

import yaml

from pyflightstream._textio import write_text
from pyflightstream.fsi import external
from pyflightstream.fsi._nodal_exchange import GRID, LOADS, MIRROR_ROOT, mirror_root, vertex_table
from pyflightstream.fsi.errors import FsiInputError
from pyflightstream.fsi.external import DISPLACEMENT_FILE, ExternalStructure

__all__ = [
    "CONFIG",
    "MANIFEST",
    "MIRROR_ROOT",
    "PROVENANCE",
    "RESERVED",
    "call_failure",
    "prepare_modal",
    "stage_modal",
    "validate_mirror_mesh",
]

CONFIG = external.MODAL_CONFIG
BASIS = "modal_basis"
MANIFEST = BASIS + "/manifest.json"
LOG = "modal.log"
STATE = "modal.state"
PROVENANCE = "fsi-provenance.json"
PREP = "modal_prep.txt"
RESERVED = {CONFIG, GRID, LOADS, BASIS, LOG, STATE, PREP, "FSInodes.txt", PROVENANCE}


def validate_mirror_mesh(mesh: Path) -> None:
    """Check the mirror root against the wing's original vertex order.

    Parameters
    ----------
    mesh : Path
        Wing OBJ with global vertex coordinates in metres.

    Raises
    ------
    FsiInputError
        If the mesh cannot identify the root on the mirror plane.
    OSError
        If the mesh cannot be read.
    """
    grid, _ = vertex_table(mesh)
    mirror_root(grid)


def stage_modal(
    structure: ExternalStructure, mesh: Path, density: float, *, mirror: bool = False
) -> tuple[ExternalStructure, dict[str, bytes]]:
    """Bind the steady point's density and vertex table to its exchange files.

    Parameters
    ----------
    structure : ExternalStructure
        Registered modal program and its structural inputs.
    mesh : Path
        Wing OBJ with global vertex coordinates in metres.
    density : float
        Fluid density in kg/m^3 for this point.
    mirror : bool, optional
        Bind the root on the mirror plane to the staged OBJ vertex order.

    Returns
    -------
    ExternalStructure
        Point plan with the vertex count, density and staged input digests.
    dict of str to bytes
        Vertex table and configuration keyed by their point file names.

    Raises
    ------
    FsiInputError
        If the mesh has no vertices or their coordinates are invalid.
    """
    modal = structure.modal
    assert modal is not None
    grid, count = vertex_table(mesh)
    runtime = modal.settings.get("runtime", {})
    assert isinstance(runtime, dict)
    settings = {
        **modal.settings,
        "aero": {"grid": GRID, "units": "SI", "frame": "global", "force_scale": 1.0},
        "output": {
            "basis": BASIS,
            "fsidisp": DISPLACEMENT_FILE,
            "fsidisp_columns": "3",
            "log": LOG,
            "state": STATE,
        },
        "runtime": {
            **runtime,
            "load_file": LOADS,
            "iteration_source": "header",
        },
    }
    files = {GRID: grid, CONFIG: yaml.safe_dump(settings, sort_keys=False).encode()}

    if mirror:
        # Bind the root to the staged OBJ order, even after the wing moves.
        files[MIRROR_ROOT] = json.dumps(mirror_root(grid)).encode()
    hashes = {name: hashlib.sha256(payload).hexdigest() for name, payload in files.items()}
    return structure.model_copy(
        update={
            "node_count": count,
            "modal": modal.model_copy(update={"density_kg_m3": density}),
            "inputs_sha256": {**structure.inputs_sha256, **hashes},
        }
    ), files


def _manifest(folder: Path, structure: ExternalStructure) -> dict[str, Any]:
    """Read only the exchange identity from the preparation report."""
    assert structure.modal is not None
    path = folder / MANIFEST
    data = json.loads(path.read_bytes())
    version = data["provenance"].get("tool_version")
    if not version or version != structure.modal.version:
        raise FsiInputError(
            f"{path}: tool_version {version!r} differs from registered version "
            f"{structure.modal.version!r}. Check structural_programs.toml."
        )
    if data["counts"]["n_aero"] != structure.node_count:
        raise FsiInputError(f"{path}: counts.n_aero differs from the OBJ vertex count.")
    if not data["content_hash"] or not data["schema_version"]:
        raise FsiInputError(f"{path}: missing content_hash or schema_version.")
    return {
        "tool_version": version,
        "content_hash": data["content_hash"],
        "schema_version": data["schema_version"],
        "counts": {"n_aero": structure.node_count},
    }


def prepare_modal(folder: Path, structure: ExternalStructure) -> None:
    """Prepare the modal basis and record its identity before the solver starts.

    Parameters
    ----------
    folder : Path
        Fresh point folder containing the staged files.
    structure : ExternalStructure
        Point plan with the registered program version and input digests.

    Raises
    ------
    FsiInputError
        If inputs changed, outputs already exist, preparation fails or the manifest
        disagrees with the registered version or vertex count.
    """
    if structure.modal is None or structure.node_count < 1:
        raise FsiInputError("Rebuild the external modal program plan with the wing vertices.")
    reason = external._verify_digests(folder, structure)
    if reason:
        raise FsiInputError(reason)
    for name in (
        BASIS,
        STATE,
        LOG,
        PREP,
        PROVENANCE,
        DISPLACEMENT_FILE,
        external.EXTERNAL_CALLS_LOG,
        external._ARCHIVE_DIR,
    ):
        if (folder / name).exists():
            raise FsiInputError(f"{folder / name} already exists. Prepare in a fresh point folder.")
    job = structure.model_copy(update={"arguments": ["prep", "--config", CONFIG]})
    code, _, reason = external._run_program(folder, job)
    report = folder / PREP
    streams = folder / external._STDOUT
    if streams.is_file():
        streams.replace(report)
    if reason or code != 0:
        message = report.read_text(encoding="utf-8") if report.is_file() else ""
        raise FsiInputError(
            f"prep {reason or f'returned {code}'}: {message.strip()} (see {report})"
        )
    try:
        facts = _manifest(folder, structure)
    except (ValueError, KeyError, TypeError, AttributeError, OSError) as error:
        raise FsiInputError(f"prep: check {folder / MANIFEST} and {report}: {error}") from error
    record = {
        **structure.provenance(portable=True),
        **facts,
        "manifest_sha256": external._sha256(folder / MANIFEST),
        "archive": "fsi_archive",
        "density_kg_m3": structure.modal.density_kg_m3 if structure.modal else None,
    }
    if reason := external._verify_digests(folder, structure):
        raise FsiInputError(f"prep: {reason}")
    write_text(folder / PROVENANCE, json.dumps(record, indent=2) + "\n")


def call_failure(folder: Path) -> str | None:
    """Check the archived calls after the steady solve.

    Parameters
    ----------
    folder : Path
        Point folder containing the external program's call archive.

    Returns
    -------
    str or None
        First missing, unreadable or failed call, or None if every call passed.
    """
    found = (folder / external._ARCHIVE_DIR).glob("call_*")
    calls = sorted(found, key=lambda path: (len(path.name), path.name))
    if not calls:
        return "external modal program: missing call 1"
    for number, archive in enumerate(calls, 1):
        try:
            record = json.loads((archive / external.ARCHIVE_RECORD).read_bytes())
            if record["call"] != number:
                return f"external modal program: missing call {number}"
            if record["verdict"] != "passed":
                return f"external modal program call {number}: {record['reason']}"
        except (OSError, ValueError, TypeError, KeyError) as error:
            return f"external modal program call {number}: {error}"
    return None
