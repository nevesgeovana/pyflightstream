"""The external structural program and the archiving step that calls it (FR-462).

An FSI input with ``mode = "external"`` names a structural program of the
user's own. The solver does not call it directly: its aeroelastic execution
command calls ``pyfs-fsi external`` in the point folder at every coupling
iteration, and :func:`external_step` runs the program, then archives and
validates the call (FR-1092).

THE EXCHANGE IS THE PACKAGE BEAM'S (FR-1091): the solver writes the section
loads file :data:`~pyflightstream.fsi.state.LOADS_FILE` in the point folder,
and the program writes :data:`~pyflightstream.fsi.state.DISPLACEMENT_FILE`, one
comma-separated ``dx,dy,dz`` translation in metres per structural node, in the
order of the node file, which is the user's (one ``x,y,z`` row per node, in
metres, the grammar :func:`~pyflightstream.fsi.nodes.write_node_file` writes).
"""

from __future__ import annotations

import datetime
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Iterable
from pathlib import Path

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator, model_validator

import pyflightstream._textio as _textio
from pyflightstream._digest import one_file_key
from pyflightstream.fsi.errors import FsiInputError
from pyflightstream.fsi.nodes import read_fsidisp
from pyflightstream.fsi.state import DISPLACEMENT_FILE, LOADS_FILE

__all__ = [
    "ARCHIVE_RECORD",
    "EXTERNAL_CALLS_LOG",
    "EXTERNAL_MANIFEST",
    "EXTERNAL_NODES_FILE",
    "STEP_NAMES",
    "ExternalStructure",
    "count_structural_nodes",
    "external_step",
    "step_name_collisions",
]

#: The manifest the plan stages in each point folder: what the step runs and checks.
EXTERNAL_MANIFEST = "fsi_external.json"
#: One row per call, appended by the step (FR-1092).
EXTERNAL_CALLS_LOG = "fsi_external_calls.csv"
#: The user's node file, as the point folder holds it.
EXTERNAL_NODES_FILE = "fsi_external_nodes.csv"
#: The record of one call, written by the step into the call's archive folder.
ARCHIVE_RECORD = "call.json"
_ARCHIVE_DIR = "fsi_archive"
_ERROR_LOG = "pyfs_fsi_error.log"
_STDOUT = "fsi_external_stdout.txt"
#: The configuration a registered modal program reads (FR-3898).
MODAL_CONFIG = "modal.yaml"

#: Every name the step reads or writes in the point folder or in a call's archive
#: (FR-1092, FR-1093). A declared input or output under one of them, compared without
#: case as the file system does, would be overwritten by the step or overwrite
#: its file while the call reports success, so it is refused at reading, at plan
#: and by the step itself before the program runs.
STEP_NAMES = frozenset(
    {
        EXTERNAL_MANIFEST,
        EXTERNAL_CALLS_LOG,
        EXTERNAL_NODES_FILE,
        ARCHIVE_RECORD,
        _ARCHIVE_DIR,
        _ERROR_LOG,
        _STDOUT,
        LOADS_FILE,
        DISPLACEMENT_FILE,
    }
)
_LOG_COLUMNS = (
    "call",
    "started",
    "return_code",
    "wall_time_s",
    "node_count",
    "rows_written",
    "verdict",
    "reason",
)


class ModalProgram(BaseModel):
    """Registered identity and the user's configuration of an external modal program."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    version: str = Field(min_length=1)
    settings: dict[str, object]
    density_kg_m3: float | None = Field(
        default=None,
        gt=0.0,
        validation_alias=AliasChoices("density_kg_m3", "density"),
        serialization_alias="density",
        description="Fluid density of the steady point in kg/m^3.",
    )

    @property
    def density(self) -> float | None:
        """Fluid density in kg/m^3, absent until the steady point is staged."""
        return self.density_kg_m3


class ExternalStructure(BaseModel):
    """A resolved external structural program, as the plan hashed it (FR-1090, FR-1095).

    Attributes
    ----------
    source : str
        The FSI input file.
    source_sha256 : str
        Its digest.
    executable : str
        The program's absolute path, under the workspace's ``inputs/fsi/``.
    executable_sha256 : str
        Its digest, verified before every call.
    arguments : list of str
        The arguments the step passes the program, after its path.
    structural_nodes : str
        The node file's absolute path.
    structural_nodes_sha256 : str
        Its digest.
    node_count : int
        The number of nodes, so of rows the displacement file must hold.
    inputs : dict of str to str
        The files the program reads, by the name it reads them under in the point
        folder, each to its absolute source path.
    inputs_sha256 : dict of str to str
        Their digests, verified in the point folder before every call.
    outputs : list of str
        The files the program writes per call, archived with each call.
    timeout_s : float
        The longest one call may run.
    families : list of str
        The coupled family, one.
    max_iterations : int or None
        The cap on a steady row's coupling iterations; None takes the package's.
    convergence_threshold : float or None
        The displacement residual the solver stops at; None leaves the solver's.
    """

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    source: str
    source_sha256: str
    executable: str
    executable_sha256: str
    arguments: list[str] = Field(default_factory=list)
    structural_nodes: str
    structural_nodes_sha256: str
    node_count: int = Field(ge=0)
    modal: ModalProgram | None = Field(default=None, exclude_if=lambda value: value is None)
    inputs: dict[str, str] = Field(default_factory=dict)
    inputs_sha256: dict[str, str] = Field(default_factory=dict)
    outputs: list[str] = Field(default_factory=list)
    timeout_s: float = Field(default=3600.0, gt=0.0)
    families: list[str] = Field(min_length=1, max_length=1)
    max_iterations: int | None = Field(default=None, ge=1)
    convergence_threshold: float | None = Field(default=None, gt=0.0)

    @field_validator("inputs", "outputs")
    @classmethod
    def _names_stay_in_the_point_folder(
        cls, value: dict[str, str] | list[str]
    ) -> dict[str, str] | list[str]:
        """Refuse a declared name that leaves the point folder (X-F-1334)."""
        for name in value:
            if any(separator in name for separator in ("/", "\\", ":")) or not name.strip(". "):
                raise FsiInputError(
                    f"{name!r} is not a file name inside the point folder: a declared "
                    "input or output is a bare name, with no path separator, drive or '..'"
                )
        return value

    @model_validator(mode="after")
    def _separate_inputs_and_outputs(self) -> ExternalStructure:
        """Refuse output aliases of an input before the step removes stale outputs."""
        if self.modal is not None:
            if self.structural_nodes or self.structural_nodes_sha256 or self.outputs:
                raise FsiInputError("A modal exchange binds the mesh vertices and its own outputs.")
            if self.arguments != ["run", "--config", MODAL_CONFIG]:
                raise FsiInputError("Restore the registered modal call from the plan.")
        if self.modal is None and self.node_count < 1:
            raise FsiInputError("The structural node count must be positive.")
        inputs = {one_file_key(name) for name in self.inputs}
        overlap = [name for name in self.outputs if one_file_key(name) in inputs]
        if overlap:
            raise FsiInputError(
                f"input/output collision: {overlap!r}; use distinct names for inputs and outputs"
            )
        return self

    def provenance(self, *, portable: bool = False) -> dict[str, object]:
        """Return FSI identity, optionally without machine-specific source locations.

        Staged provenance uses file names and digests. The default retains live
        paths for pre-run source revalidation; the execution manifest separately
        retains the executable location needed by the local structural callback.
        """
        if self.modal is not None:
            return {
                "mode": "external",
                "route": "Direct RIGID",
                "interface": "modal",
                "version": self.modal.version,
                "source": Path(self.source).name if portable else self.source,
                "source_sha256": self.source_sha256,
                "executable_sha256": self.executable_sha256,
                "inputs_sha256": dict(self.inputs_sha256),
            }
        return {
            "mode": "external",
            "route": "B: SET_AEROELASTIC_STRUCTURAL_EXECUTION_COMMAND -> pyfs-fsi external",
            "source": Path(self.source).name if portable else self.source,
            "source_sha256": self.source_sha256,
            "executable": Path(self.executable).name if portable else self.executable,
            "executable_sha256": self.executable_sha256,
            "structural_nodes": Path(self.structural_nodes).name
            if portable
            else self.structural_nodes,
            "structural_nodes_sha256": self.structural_nodes_sha256,
            "node_count": self.node_count,
            "inputs_sha256": dict(self.inputs_sha256),
            "outputs": list(self.outputs),
            "arguments": list(self.arguments),
        }


def step_name_collisions(names: Iterable[str]) -> list[str]:
    """Return names identifying a file of :data:`STEP_NAMES` (FR-1093).

    Use the staged-file identity rule, including Windows trailing dots and
    spaces, so an alias cannot overwrite the archive record (REL9-001).

    Parameters
    ----------
    names : iterable of str
        Declared input or output file names.

    Returns
    -------
    list of str
        The colliding names, as declared, in their order.
    """
    owned = {one_file_key(name) for name in STEP_NAMES}
    return [name for name in names if one_file_key(name) in owned]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def count_structural_nodes(path: str | Path) -> int:
    """Count the nodes of a node file: one ``x,y,z`` row each, finite (FR-1091).

    Parameters
    ----------
    path : str or Path
        The node file.

    Returns
    -------
    int
        The number of nodes.

    Raises
    ------
    FsiInputError
        A row that is not three numbers, a value that is not finite, or no node at all.
    """
    rows = read_fsidisp(path)
    if len(rows) == 0:
        raise FsiInputError(f"{path}: the structural node file holds no node")
    if not all(math.isfinite(float(value)) for value in rows.ravel()):
        raise FsiInputError(f"{path}: a structural node coordinate is not finite")
    return len(rows)


def _next_call(directory: Path) -> int:
    archive = directory / _ARCHIVE_DIR
    taken = [
        int(child.name.removeprefix("call_"))
        for child in archive.glob("call_*")
        if child.name.removeprefix("call_").isdigit()
    ]
    return max(taken, default=0) + 1


def _append_log(directory: Path, row: dict[str, object]) -> None:
    path = directory / EXTERNAL_CALLS_LOG
    new = not path.is_file()
    with _textio.open_text(path, "a") as handle:
        writer = _textio.csv_dict_writer(handle, _LOG_COLUMNS)
        if new:
            writer.writeheader()
        writer.writerow({key: row.get(key, "") for key in _LOG_COLUMNS})


def _verify_digests(directory: Path, structure: ExternalStructure) -> str | None:
    """Return why a digest differs from the plan's, or None."""
    if structure.modal is None:
        nodes = directory / EXTERNAL_NODES_FILE
        if not nodes.is_file():
            return f"the structural node file {EXTERNAL_NODES_FILE} is missing"
        if _sha256(nodes) != structure.structural_nodes_sha256:
            return (
                f"the structural node file {EXTERNAL_NODES_FILE} changed after the plan hashed it"
            )
        if not (directory / LOADS_FILE).is_file():
            return (
                f"the loads file {LOADS_FILE} is missing: the solver's sectional loads are the "
                "aerodynamic half of the exchange, so a call without them would pass unchecked"
            )
    executable = Path(structure.executable)
    if not executable.is_file():
        return f"the executable {executable} is missing"
    if _sha256(executable) != structure.executable_sha256:
        return f"the executable {executable} changed after the plan hashed it"
    for name, expected in structure.inputs_sha256.items():
        staged = directory / name
        if not staged.is_file():
            return f"the declared input {name} is not in the point folder"
        if _sha256(staged) != expected:
            return f"the declared input {name} changed after the plan hashed it"
    return None


def _run_program(
    directory: Path, structure: ExternalStructure
) -> tuple[int | None, float, str | None]:
    """Run the program in ``directory``, no console window; return code, seconds, failure."""
    for name in structure.outputs:
        previous = directory / name
        if previous.is_file():
            previous.unlink()
    if structure.modal is not None:
        # The archive must not take the previous call's streams for this call's.
        (directory / _STDOUT).unlink(missing_ok=True)
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
    started = time.perf_counter()
    try:
        done = subprocess.run(  # noqa: S603 - the program the plan hashed, no shell
            [structure.executable, *structure.arguments],
            cwd=directory,
            capture_output=True,
            timeout=structure.timeout_s,
            check=False,
            creationflags=flags,
            # The program runs in the environment the solver gave the step,
            # passed on as it is, stated here rather than inherited unseen.
            env=dict(os.environ),
        )
    except subprocess.TimeoutExpired as timeout:
        if structure.modal is not None:
            _textio.write_text(
                directory / _STDOUT,
                ((timeout.stdout or b"") + (timeout.stderr or b"")).decode(errors="replace"),
            )
        return None, time.perf_counter() - started, f"timed out after {structure.timeout_s} s"
    except OSError as error:
        return None, time.perf_counter() - started, f"could not start: {error}"
    seconds = time.perf_counter() - started
    _textio.write_text(
        directory / _STDOUT,
        done.stdout.decode("utf-8", errors="replace")
        + done.stderr.decode("utf-8", errors="replace"),
    )
    return done.returncode, seconds, None


def _judge_displacements(
    directory: Path, structure: ExternalStructure, measurements: dict[str, float]
) -> tuple[int, str | None]:
    """Return the rows the program wrote and why they are refused, or None."""
    path = directory / DISPLACEMENT_FILE
    if not path.is_file():
        return 0, f"the program wrote no {DISPLACEMENT_FILE}"
    try:
        rows = read_fsidisp(path)
    except FsiInputError as error:
        return 0, str(error)
    if len(rows) != structure.node_count:
        return len(rows), (
            f"{DISPLACEMENT_FILE} holds {len(rows)} rows for {structure.node_count} "
            "structural nodes"
        )
    if not all(math.isfinite(float(value)) for value in rows.ravel()):
        return len(rows), f"{DISPLACEMENT_FILE} holds a value that is not finite"
    if structure.modal is not None:
        from pyflightstream.fsi._nodal_exchange import MIRROR_ROOT

        if MIRROR_ROOT in structure.inputs_sha256 and MIRROR_ROOT not in structure.inputs:
            try:
                root = json.loads((directory / MIRROR_ROOT).read_bytes())
                measurements["max_root_normal_displacement_m"] = max(
                    abs(float(rows[node - 1, 1])) for node in root
                )
            except (OSError, ValueError, TypeError, IndexError) as error:
                return len(rows), f"Cannot record the root motion from {MIRROR_ROOT}: {error}"
    return len(rows), None


def _input_digests(folder: Path, structure: ExternalStructure) -> dict[str, str]:
    """Hash present staged inputs as observed, independently of their planned digests."""
    return {
        name: _sha256(folder / name)
        for name in structure.inputs_sha256
        if (folder / name).is_file()
    }


def _archive_outputs(folder: Path, archive: Path, names: Iterable[str]) -> dict[str, str]:
    """Archive the products of an attempted call after its stale outputs were removed."""
    written = {}
    for name in names:
        produced = folder / name
        if produced.is_file():
            shutil.copy2(produced, archive / name)
            written[name] = _sha256(produced)
    return written


def _archive_step_inputs(
    folder: Path, archive: Path, structure: ExternalStructure
) -> tuple[Path, dict[str, str]]:
    """Archive the current loads and discard the previous call's displacements."""
    if structure.modal is not None:
        from pyflightstream.fsi._nodal_exchange import AERO_NODES_FILE

        loads = folder / AERO_NODES_FILE
    else:
        loads = folder / LOADS_FILE
    read = _input_digests(folder, structure)
    nodes = folder / EXTERNAL_NODES_FILE
    if nodes.is_file():
        read[nodes.name] = _sha256(nodes)
    if loads.is_file():
        shutil.copy2(loads, archive / loads.name)
        read[loads.name] = _sha256(loads)
    stale = folder / DISPLACEMENT_FILE
    if stale.is_file():
        # The previous call's answer is archived there; a program that writes
        # nothing this call must not pass on it.
        stale.unlink()
    return loads, read


def _stage_modal_loads(
    folder: Path, structure: ExternalStructure, call: int, archive: Path, read: dict[str, str]
) -> dict[str, float]:
    """Verify the preparation before writing and archiving this call's forces."""
    from pyflightstream.fsi._nodal_exchange import LOADS, write_loads
    from pyflightstream.fsi.modal_interface import MANIFEST, PROVENANCE

    proof = json.loads((folder / PROVENANCE).read_bytes())
    if proof["executable_sha256"] != structure.executable_sha256:
        raise FsiInputError("The modal launcher changed. Prepare the point again.")
    if _sha256(folder / MANIFEST) != proof["manifest_sha256"]:
        raise FsiInputError("The preparation manifest changed. Prepare the point again.")
    if proof["inputs_sha256"] != structure.inputs_sha256:
        raise FsiInputError("The preparation inputs changed. Prepare the point again.")
    terms = write_loads(folder, structure, call)
    shutil.copy2(folder / LOADS, archive / LOADS)
    read[LOADS] = _sha256(folder / LOADS)
    return terms


def _archive_modal_logs(folder: Path, archive: Path, written: dict[str, str]) -> None:
    """Keep both the launcher's console and the program's own log, when present."""
    from pyflightstream.fsi.modal_interface import LOG

    for product in (_STDOUT, LOG):
        if (folder / product).is_file():
            shutil.copy2(folder / product, archive / product)
            written[product] = _sha256(folder / product)


def _read_step_manifest(folder: Path, stamp: str) -> ExternalStructure | None:
    """Reject a damaged or conflicting plan before creating a call archive."""
    manifest = folder / EXTERNAL_MANIFEST
    try:
        structure = ExternalStructure.model_validate_json(manifest.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        with _textio.open_text(folder / _ERROR_LOG, "a") as log:
            log.write(f"{stamp} pyfs-fsi external: cannot read {manifest}: {error}\n")
        return None
    taken = step_name_collisions([*structure.inputs, *structure.outputs])
    if taken:
        # A manifest the plan would have refused: running the program would let
        # its files and the step's overwrite each other, so nothing runs.
        with _textio.open_text(folder / _ERROR_LOG, "a") as log:
            log.write(
                f"{stamp} pyfs-fsi external: {manifest} declares "
                f"{', '.join(repr(name) for name in taken)}, a name the archiving step "
                "owns; the program was not run and nothing was archived\n"
            )
        return None
    return structure


def _execute_exchange(
    folder: Path, structure: ExternalStructure, measurements: dict[str, float]
) -> tuple[int | None, float, int, str | None]:
    """Run the staged call and check only the answer it produced."""
    rows = 0
    code, seconds, reason = _run_program(folder, structure)
    if reason is None and code != 0:
        reason = f"the program returned {code}"
        if structure.modal is not None:
            reason += ": " + (folder / _STDOUT).read_text(encoding="utf-8").strip()
    if reason is None:
        rows, reason = _judge_displacements(folder, structure, measurements)
    return code, seconds, rows, reason


def external_step(directory: str | Path) -> int:
    """Run, archive and validate one call of the external structural program (FR-1092).

    Parameters
    ----------
    directory : str or Path
        The point folder the solver runs the coupling in, holding
        :data:`EXTERNAL_MANIFEST`.

    Returns
    -------
    int
        0 when the call passed every check; 1 otherwise, with the reason in
        ``pyfs_fsi_error.log``. The solver's response to a nonzero exit has not
        been measured, so this function does not guarantee that coupling
        stops. A manifest declaring an
        input or output under a name of :data:`STEP_NAMES` returns 1 before the
        program runs and before anything is archived.
    """
    folder = Path(directory)
    stamp = datetime.datetime.now().isoformat(timespec="milliseconds")
    structure = _read_step_manifest(folder, stamp)
    if structure is None:
        return 1
    call = _next_call(folder)
    archive = folder / _ARCHIVE_DIR / f"call_{call:04d}"
    archive.mkdir(parents=True, exist_ok=True)
    loads, read = _archive_step_inputs(folder, archive, structure)
    stale = folder / DISPLACEMENT_FILE
    reason = _verify_digests(folder, structure)
    terms: dict[str, float] = {}
    if structure.modal is not None and reason is None:
        try:
            terms = _stage_modal_loads(folder, structure, call, archive, read)
        except (ValueError, KeyError, TypeError, OSError) as error:
            reason = str(error)
    code: int | None = None
    seconds = 0.0
    rows = 0
    measurements: dict[str, float] = {}
    attempted = reason is None
    if reason is None:
        code, seconds, rows, reason = _execute_exchange(folder, structure, measurements)
    written = (
        _archive_outputs(folder, archive, (DISPLACEMENT_FILE, *structure.outputs))
        if attempted
        else {}
    )
    verdict = "passed" if reason is None else "failed"
    record = {
        "call": call,
        "started": stamp,
        "command": [structure.executable, *structure.arguments],
        "return_code": code,
        "wall_time_s": round(seconds, 6),
        "read_sha256": read,
        "written_sha256": written,
        "node_count": structure.node_count,
        "rows_written": rows,
        # X-F-0518. Said outright, never inferred from a missing key: a call
        # that found no loads file fails (F-776) and its record says why.
        "loads_file_present": LOADS_FILE in read,
        "verdict": verdict,
        "reason": reason or "",
    }
    if structure.modal is not None:
        record["command"] = ["modal", *structure.arguments]
        record["loads_file_present"] = loads.name in read
        record["conversion"] = terms
        record.update(measurements)
        if attempted:
            _archive_modal_logs(folder, archive, written)
        if reason is not None and stale.is_file():
            stale.unlink()
    _textio.write_text(archive / ARCHIVE_RECORD, json.dumps(record, indent=2) + "\n")
    _append_log(folder, record)
    if reason is None:
        return 0
    with _textio.open_text(folder / _ERROR_LOG, "a") as log:
        log.write(f"{stamp} pyfs-fsi external call {call} failed in {folder}: {reason}\n")
    return 1
