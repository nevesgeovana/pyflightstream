"""Resolve an FSI input of ``mode = "external"`` to the program it names (FR-462).

The input names a structural program of the user's own and its node file, both
under the workspace's ``inputs/fsi/``, the files the program reads and writes,
and the one family the program's structure couples to. The plan reads it,
refuses what FR-1093 names, counts the nodes, and hashes the program, the
node file and every declared input, so the archiving step (``pyfs-fsi
external``) can verify at every call that it runs what the plan hashed.
"""

from __future__ import annotations

import hashlib
import tomllib
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from pyflightstream._errors import PyflightstreamError
from pyflightstream.fsi.errors import FsiInputError
from pyflightstream.fsi.external import (
    STEP_NAMES,
    ExternalStructure,
    ModalProgram,
    count_structural_nodes,
    step_name_collisions,
)

__all__ = [
    "ExternalFsiInput",
    "FsiExternalSetupError",
    "resolve_external_fsi",
]


class FsiExternalSetupError(PyflightstreamError, ValueError):
    """An external FSI input cannot name a program the plan can hash and the step can run."""


class _ExternalTable(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    executable: str = Field(min_length=1)
    arguments: list[str] = Field(default_factory=list)
    structural_nodes: str = Field(min_length=1)
    #: Kept for the use case's spelling: the flag is recorded with the input and
    #: never emitted as a solver command.
    export_load_distributions: bool = False
    inputs: list[str] = Field(default_factory=list)
    outputs: list[str] = Field(default_factory=list)
    timeout_s: float = Field(default=3600.0, gt=0.0)


class _ModalTable(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    program: str = Field(min_length=1)
    inputs: list[str]
    settings: dict[str, Any]
    timeout_s: float = Field(default=3600.0, gt=0.0)


class _CouplingTable(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    families: list[str] = Field(min_length=1)
    max_iterations: int | None = Field(default=None, ge=1)
    convergence_threshold: float | None = Field(default=None, gt=0.0)


class ExternalFsiInput(BaseModel):
    """The ``inputs/fsi/f<id>.toml`` of an external structural program (FR-1090).

    Attributes
    ----------
    mode : {'external'}
        The mode.
    external : table
        ``executable``, ``arguments``, ``structural_nodes``, ``inputs``,
        ``outputs``, ``timeout_s``.
    coupling : table
        ``families`` (one), ``max_iterations``, ``convergence_threshold``.
    """

    model_config = ConfigDict(extra="forbid")

    mode: Literal["external"]
    external: _ExternalTable | _ModalTable
    coupling: _CouplingTable


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _under(root: Path, stated: str, *, what: str, source: Path) -> Path:
    """Resolve a file the input names under ``root``, refusing one outside or absent."""
    path = (root / stated).resolve()
    if root not in path.parents or not path.is_file():
        raise FsiExternalSetupError(
            f"{source}: {what} {stated!r} is not a file under {root}; stage it in the "
            "workspace's inputs/fsi/ so the plan can hash it and the run can repeat it."
        )
    return path


def _refuse_the_declared_names(source: Path, inputs: list[str], outputs: list[str]) -> None:
    """Refuse a declared name the external record refuses, or one the archiving step owns.

    A declared input or output is a bare file name of the point folder: no separator, no
    drive colon and not dots only (X-F-1334), refused here as a setup error rather than
    left to the record's validation.
    """
    for kind, names in (("input", inputs), ("output", outputs)):
        for name in names:
            if Path(name).name != name or not name.strip(". ") or any(c in name for c in "/\\:"):
                raise FsiExternalSetupError(
                    f"{source}: declared {kind} {name!r} is not a bare file name of the "
                    "point folder."
                )
        taken = step_name_collisions(names)
        if taken:
            raise FsiExternalSetupError(
                f"{source}: declared {kind} {', '.join(repr(name) for name in taken)}: a name "
                "the archiving step owns in the point folder or in each call's archive "
                f"({', '.join(sorted(STEP_NAMES))}); the step's file and the program's would "
                "overwrite each other. Rename it."
            )


def _refuse_the_beam_keys(source: Path, data: dict[str, object]) -> None:
    """Refuse ``show_console`` and ``morphing`` by name (FR-1093)."""
    table = data.get("external")
    if isinstance(table, dict) and "show_console" in table:
        raise FsiExternalSetupError(
            f"{source}: [external] show_console: a console window per coupling call would "
            "open on the desktop; the step always runs the program with no window. Remove it."
        )
    if "morphing" in data or (isinstance(table, dict) and "morphing" in table):
        raise FsiExternalSetupError(
            f"{source}: morphing: the solver's direct mesh morphing is a route of the "
            "package's beam; an external program is coupled through the aeroelastic "
            "toolbox's interpolation. Remove it."
        )


def _modal_settings(table: _ModalTable, staged: dict[str, str]) -> dict[str, Any]:
    settings = table.settings
    for group, value in settings.items():
        if group in ("aero", "output"):
            keys = ", ".join(f"{group}.{key}" for key in value) if isinstance(value, dict) else ""
            raise FsiExternalSetupError(
                f"Remove external.settings.{group} ({keys}). The package supplies the SI "
                "grid in the global frame, force_scale = 1.0, the basis, log, state and "
                "FSIDisp.txt with three columns."
            )
        if not isinstance(value, dict):
            raise FsiExternalSetupError(f"external.settings.{group} must be a table.")
    runtime = settings.get("runtime", {})
    for key, fixed in (("load_file", "fsi_nodal_loads.txt"), ("iteration_source", "header")):
        if key in runtime:
            raise FsiExternalSetupError(f"Remove runtime.{key}. The package sets it to {fixed}.")
    structural = settings.get("structural", {})
    for key in ("op2", "punch", "coords", "mass_distribution"):
        if key in structural and (
            not isinstance(structural[key], str) or structural[key] not in staged
        ):
            raise FsiExternalSetupError(
                f"structural.{key}: declare {structural[key]!r} by staged name in inputs."
            )
    return settings


def resolve_external_fsi(path: str | Path) -> ExternalStructure:
    """Read, check and hash an external FSI input (FR-1090, FR-1093, FR-1095).

    Parameters
    ----------
    path : str or Path
        The FSI input file, under ``inputs/fsi/``.

    Returns
    -------
    ExternalStructure
        The program, its node file and declared inputs, hashed.

    Raises
    ------
    FsiExternalSetupError
        ``show_console`` or ``morphing`` stated, a key the input does not define, a
        program, node file or declared input outside ``inputs/fsi/`` or absent, a
        node file with no node, more than one coupled family, or a declared input
        or output that is not a bare file name or is named, without case, as a file the
        archiving step owns
        (:data:`~pyflightstream.fsi.external.STEP_NAMES`, ``call.json`` among them).
    """
    source = Path(path).resolve()
    root = source.parent
    raw = source.read_bytes()
    try:
        data = tomllib.loads(raw.decode("utf-8-sig"))
    except (tomllib.TOMLDecodeError, UnicodeError) as error:
        raise FsiExternalSetupError(f"{source}: invalid FSI input: {error}") from error
    _refuse_the_beam_keys(source, data)
    try:
        spec = ExternalFsiInput.model_validate(data)
    except ValidationError as error:
        raise FsiExternalSetupError(f"{source}: invalid external FSI input: {error}") from error
    if len(spec.coupling.families) != 1:
        raise FsiExternalSetupError(
            f"{source}: [coupling] families = {spec.coupling.families}: the external route "
            "couples one family, the wing fed by one section distribution, as the beam's "
            "fixed-wing route does; name one."
        )
    table = spec.external
    modal = None
    if isinstance(table, _ModalTable):
        from pyflightstream.fsi._modal_interface import CONFIG
        from pyflightstream.workspace.structural_programs import resolve_program

        try:
            executable, version = resolve_program(root.parent, table.program)
        except ValueError as error:
            raise FsiExternalSetupError(f"{source}: {error}") from error
        arguments = ["run", "--config", CONFIG]
        outputs: list[str] = []
        nodes_name = nodes_digest = ""
        node_count = 0  # The plan binds the surface when it resolves the OBJ.
    else:
        executable = _under(root, table.executable, what="executable", source=source)
        nodes = _under(root, table.structural_nodes, what="structural_nodes", source=source)
        try:
            node_count = count_structural_nodes(nodes)
        except FsiInputError as error:
            raise FsiExternalSetupError(f"{source}: structural_nodes: {error}") from error
        nodes_name, nodes_digest = str(nodes), _digest(nodes)
        arguments = list(table.arguments)
        outputs = list(table.outputs)
    inputs: dict[str, str] = {}
    digests: dict[str, str] = {}
    staged_keys: set[str] = set()
    for stated in spec.external.inputs:
        if isinstance(table, _ModalTable) and (
            Path(stated).is_absolute() or ".." in Path(stated).parts
        ):
            raise FsiExternalSetupError(
                f"{source}: use a relative name under inputs/fsi: {stated!r}"
            )
        found = _under(root, stated, what="declared input", source=source)
        if isinstance(table, _ModalTable) and found.name.casefold() in staged_keys:
            raise FsiExternalSetupError(f"{source}: duplicate staged input: {found.name}")
        staged_keys.add(found.name.casefold())
        if found.name in inputs:
            raise FsiExternalSetupError(
                f"{source}: two declared inputs share the name {found.name!r}, and both would "
                "be staged under it in the point folder; rename one."
            )
        inputs[found.name] = str(found)
        digests[found.name] = _digest(found)
    _refuse_the_declared_names(source, list(inputs), outputs)
    if isinstance(table, _ModalTable):
        if not inputs:
            raise FsiExternalSetupError(f"{source}: declare structural inputs in external.inputs.")
        modal = ModalProgram(version=version, settings=_modal_settings(table, inputs))
    return ExternalStructure(
        source=str(source),
        source_sha256=hashlib.sha256(raw).hexdigest(),
        executable=str(executable),
        executable_sha256=_digest(executable),
        arguments=arguments,
        structural_nodes=nodes_name,
        structural_nodes_sha256=nodes_digest,
        node_count=node_count,
        modal=modal,
        inputs=inputs,
        inputs_sha256=digests,
        outputs=outputs,
        timeout_s=spec.external.timeout_s,
        families=list(spec.coupling.families),
        max_iterations=spec.coupling.max_iterations,
        convergence_threshold=spec.coupling.convergence_threshold,
    )
