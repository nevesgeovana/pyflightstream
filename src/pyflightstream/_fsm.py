"""The saved-simulation reader this package reads boundary names through.

Pipeline role: a floor, like :mod:`pyflightstream._digest` and
:mod:`pyflightstream._mesh`. It imports only the base exception and the
standard library, and it is a floor BY BEHAVIOUR rather than a declared
row of the layer table, which is the same standing `_digest` has and
which ``tests/tier1_offline/test_conventions.py`` records in those words.

WHY IT EXISTS (PFS-2028.00). A boundary position identifies a surface only
within one geometry's boundary order. Another file can put a different
surface at that position. A row therefore names the mesh family and this
reader resolves its index from the geometry file, so a user need not count
boundaries or risk selecting the wrong moving set.

WHAT IT IS NOT. It is not a per-build line map, and it is not the thing
:mod:`pyflightstream.qa.probes` warns against when it says a saved
simulation is "sectioned text, every field being positional within its
section". The mesh block is SELF-DESCRIBING: it states its own boundary
count and its entries are fixed three-line records, so it is read
without knowing anything about the rest of the file, and every deviation
from that shape is refused rather than guessed at.

THE POSITION IS THE INDEX, AND THE NUMBER ON THE LINE IS NOT. Each
boundary's first line begins with an integer, and that integer is NOT
the boundary index: measured over the eight geometries of the reference
campaign, seven start theirs at 2 and one starts at 1, so a map built
from it would be off by one in seven files out of eight.

THE EVIDENCE IS A COMMITTED REPORT AND NOT THIS PARAGRAPH:
``reports/RPT-039_boundary-position-is-the-solver-index_2026-09-02.md``.
It states three measurements with their figures rather than describing
them, and the strongest is the solver answering the question itself: the
run log of the licensed 26.123 run lists that geometry's boundaries in
exactly mesh-block order. Only the report's reproducible measurements
support the index interpretation; this docstring is not independent evidence.

TWO POSITIONAL READINGS OUTSIDE THE MESH BLOCK are the line map
the paragraph above says the mesh reading is not, so each reads only the
shape it was measured on and refuses every other. :func:`saved_length_unit`
reads the first two lines of the global block, recognizing measured metre
and millimetre heads. :func:`saved_actuators` walks the physics block by its own
counts to the actuator records. ``tests/tier1_offline/test_g06_actuator_disc.py``
holds both.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import NamedTuple, TextIO

from pyflightstream._errors import PyflightstreamError

#: Names consumed by other modules. Export resolve_family for workflow
#: callers; family_of is used only within this module.
__all__ = [
    "MESH_MARKER",
    "element_count",
    "MeshReadError",
    "base_codes_row",
    "boundary_ids",
    "boundary_labels",
    "boundary_names",
    "boundary_owners",
    "boundary_surface",
    "resolve_family",
    "saved_actuators",
    "saved_base_regions",
    "saved_termination_count",
    "saved_trailing_edge_groups",
    "saved_solver_actions",
    "saved_coupling",
    "saved_length_unit",
    "saved_mesh_coordinate_unit",
    "saved_surface_section_count",
    "surface_mesh",
    "trailing_edge_midpoints",
    "without_saved_solver_actions",
]

#: Opens the mesh section of a saved simulation. It is SEARCHED for and
#: never assumed at an offset: it sits on line 16 of seven campaign
#: geometries and on line 33 of the eighth, whose CAD block precedes it.
MESH_MARKER = "$MESH_START$"

#: Each boundary's first line. The three flags never vary across the 34
#: boundaries of the campaign's eight geometries, so a line that does not
#: match means the block is not the shape this reader knows, and the read
#: is abandoned rather than continued on a guess.
_HEAD_LINE = re.compile(r"^\d+,\s*[TF],\s*[TF],\s*[TF]$")

#: Lines per boundary record: the head line, the name alone on its own
#: line, and the display colour.
_RECORD_LINES = 3

#: Lines between the marker and the count. The first is an element count
#: that is not trustworthy (one campaign geometry states 7848 where every
#: array holds 7784) and the second follows no rule that eight files
#: agree on. Neither is needed, so both are skipped rather than read.
_LINES_BEFORE_COUNT = 2

#: A boundary whose name is written as an integer cannot be told apart
#: from a POSITION in a matrix cell, which is the whole defect this
#: module exists to remove. No campaign geometry carries one; the reader
#: refuses rather than admitting a name that reintroduces the ambiguity
#: through the one door being closed.
_NUMERIC = re.compile(r"^[+-]?\d+$")

#: Trailing index of a boundary label, which is what a FAMILY name is the
#: label without. ``Blade_1``, ``Blade 2`` and ``Blade3`` all belong to
#: the family ``blade``. Spelled the same way as, and deliberately kept
#: consistent with, ``script.helpers._COMPONENT_INDEX``, which is the
#: expander this package already owned and never reached.
_FAMILY_INDEX = re.compile(r"[\s_.-]*\d+$")


class MeshReadError(PyflightstreamError, ValueError):
    """A saved simulation carries a mesh block this reader cannot trust.

    The boundary readers raise it only for a block that OPENS and then
    does not hold its shape. A file carrying no mesh block at all is not
    an error to them and reads as None: the campaign suite stages
    placeholder geometries deliberately, and FR-30c already licenses an
    undeclared inventory as permissive. The two readers of the block's
    CONTENTS, :func:`surface_mesh` and :func:`trailing_edge_midpoints`,
    refuse a file with no block, because they are asked for what the
    block holds and None would read as an empty mesh.
    """


def family_of(label: str) -> str:
    """Return the family a boundary label belongs to, case-folded.

    A label with no trailing index is its own family, so ``S`` belongs
    to ``s`` and matches only itself.
    """
    return _FAMILY_INDEX.sub("", label).casefold()


def element_count(path: str | Path) -> int | None:
    """Return the element count the mesh block STATES, or None.

    The first line after :data:`MESH_MARKER`, which is the line
    :func:`boundary_names` steps over. It is here, beside that skip, because
    the `.fsm` format has one reader. FR-82's cost table uses this reader
    rather than maintaining a second parser of the same format.

    THE NUMBER IS NOT TRUSTWORTHY TO THE UNIT, which is why
    :data:`_LINES_BEFORE_COUNT` skips it: one campaign geometry states 7848
    where every array holds 7784. It is the right order of magnitude for a
    reader comparing one row against another, and it must not be multiplied
    into anything.

    Returns
    -------
    int or None
        None for a file with no mesh block, one whose stated count is not a
        number, and one that cannot be opened. A wrong size is compared
        against other rows and a blank is not.
    """
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            for line in handle:
                if line.strip() == MESH_MARKER:
                    stated = handle.readline().strip()
                    return int(stated) if stated.isascii() and stated.isdigit() else None
    except OSError:
        return None
    return None


def _block(path: str | Path, name: str) -> list[str] | None:
    """Return the lines of one ``$<name>_START$`` block, or None when the file has none.

    Read line by line, for the reason :func:`boundary_names` gives: the mesh
    block before it can hold a single line of a megabyte. A block that opens
    and never closes is refused, since its last lines would be read as some
    other block's.
    """
    target = Path(path)
    start, end = f"${name}_START$", f"${name}_END$"
    try:
        handle = target.open(encoding="utf-8", errors="replace")
    except OSError as error:
        raise MeshReadError(f"{target.name}: cannot be read: {error}") from error
    with handle:
        for line in handle:
            if line.strip() == start:
                break
        else:
            return None
        lines: list[str] = []
        for line in handle:
            if line.strip() == end:
                return lines
            lines.append(line.rstrip("\r\n"))
    raise MeshReadError(f"{target.name}: the block {start} opens and never closes")


#: THE HEAD OF THE GLOBAL BLOCK OF EVERY SAVED SIMULATION READ, and what it is
#: read as (G05, G06): the two values its first two lines carry.
#: The measured corpus of 1586 files of builds 26.100, 26.120, 26.121,
#: 26.123 and 26.124 (none of 26.122), opens with these two
#: and no other, among them the tier-3 geometries, which their preparation put
#: in metres (``SET_SIMULATION_LENGTH_UNITS METER`` before the save), and the
#: licensed saves made from them. 1.0 is a metre in metres, and 5 is METER's
#: position in the unit list the manual prints for that command.
#: RPT-070 establishes the millimetre head on 26.124. Only these
#: two paired encodings are decoded; the unit-list order alone is not evidence.
_METRE_HEAD = (1.0, "5")

#: Reused RPT-070 evidence, not a new measurement. Report SHA-256:
#: 15397a2cc44faa2422c44cbce0b1fb572b29148f21ec13d72043c3a77f528bfd.
_MEASURED_LENGTH_HEADS = {_METRE_HEAD: "METER", (0.001, "2"): "MILLIMETER"}


class _Coupling(NamedTuple):
    enabled: bool
    mapped: int
    route: str
    command: str


def saved_coupling(path: str | Path) -> _Coupling | None:
    """Read the callback, mapped vertex count and morphing route before a coupled OPEN.

    The layout is the one of 47 coupled saves of builds 26.127 and 27.060. The
    block closes with the unsteady flag, the name of the post script, the length
    of that name and a line of two numbers. The fifth line holds the kind of
    mapping (1 for structural nodes, 2 for Direct) after the Direct variant
    (1 rigid, 2 deflected), which the node route leaves at any value.
    """
    lines = _block(path, "AEROELASTIC")
    if lines is None:
        return None
    try:
        coupled, mapped, _, iterations, _ = map(int, lines[0].split(","))
        if coupled == 0:
            return None
        if coupled != 1 or len(lines) < 9 or lines[-4].strip() not in {"T", "F"}:
            raise ValueError
        _, variant, kind, nodes, _ = map(int, lines[4].split(","))
        route = "mapped" if kind == 1 else {1: "direct", 2: "direct_deflected"}[variant]
        if kind not in (1, 2) or iterations != 1 or mapped < 0:
            raise ValueError
        if (nodes > 0) != (route == "mapped"):
            raise ValueError
        post = lines[-3].strip()
        if post != "fsi_post.txt" or int(lines[-2]) != len(post):
            raise ValueError
        if lines[2].strip() != "." or not lines[3].strip():
            raise ValueError
    except (ValueError, KeyError) as error:
        raise MeshReadError(
            f"{Path(path).name}: missing or incompatible AEROELASTIC settings. "
            "Restore the original simulation or run from the start."
        ) from error
    return _Coupling(lines[-4].strip() == "T", mapped, route, lines[3].strip())


def saved_length_unit(path: str | Path) -> str | None:
    """Return the length unit a saved simulation was saved in, as far as it is read.

    Parameters
    ----------
    path : str or Path
        A saved simulation file.

    Returns
    -------
    str or None
        ``"METER"`` or ``"MILLIMETER"`` for a measured paired scale/index
        encoding. None when the file carries no global
        block at all, which no save of the solver lacks: a placeholder staged
        by a test reads as None, as it reads as no boundary inventory.

    Raises
    ------
    MeshReadError
        If the file cannot be read, or its global block opens with any other
        head, naming the two lines: the unit it was saved in is then not one
        this package has read, and a length converted on a guess is a body of
        the wrong size that solves without a word.
    """
    block = _block(path, "GLOBAL")
    if block is None:
        return None
    scale, index = (block + ["", ""])[:2]
    try:
        read = (float(scale), index.strip())
    except ValueError:
        read = (float("nan"), index.strip())
    unit = _MEASURED_LENGTH_HEADS.get(read)
    if unit is None:
        raise MeshReadError(
            f"{Path(path).name}: its global block opens with {scale.strip()!r} and "
            f"{index.strip()!r}; this paired scale/index is not a measured unit head. "
            "Measured heads are (1.0, '5') for METER and (0.001, '2') for MILLIMETER "
            "(RPT-070); the unit it was saved in is not one this package has read"
        )
    return unit


def saved_mesh_coordinate_unit(path: str | Path) -> str | None:
    """Return the proved unit of stored mesh coordinates, independently of display units.

    The paired no-solve controls on build 8172026 imported a unit square in
    meters and selected METER/MILLIMETER. Origins of (.25, .1, .2) and
    (250, 100, 200), respectively, produced identical stored rotated vertices
    and frames within 1e-10. The selected .001 display scale must not be
    applied to these stored coordinates a second time. This result does not
    transfer the millimeter storage contract to an unmeasured build.
    """
    unit = saved_length_unit(path)
    if unit is None or unit == "METER":
        return unit
    with Path(path).open(encoding="utf-8", errors="replace") as stream:
        version = stream.readline().strip()
        build = stream.readline().strip()
    if version == "26,1" and build == "8172026" and unit == "MILLIMETER":
        return "METER"
    raise MeshReadError(
        f"{Path(path).name}: stored mesh coordinate units are not measured for "
        f"version {version!r}, build {build!r}, display unit {unit!r}. "
        "The display scale alone does not establish the stored coordinate unit"
    )


#: A number of the physics block, in either of the two forms it writes them
#: (`` 0.14000E+03`` and `` 1.20000000000000000E+02,``).
_NUMBER = re.compile(r"^[+-]?\d+(\.\d*)?([EeDd][+-]?\d+)?$")

#: The physics block's settings line, four integers and no trailing comma
#: (``1,1,1,0``, ``2,2,1,0``), the line after the three surface lists.
_SETTINGS_LINE = re.compile(r"^\d+(,\d+){3}$")

#: The lines of one actuator record after its name, as the two saves carrying
#: a disc hold them: three one-integer lines, five one-flag lines and seven
#: one-number lines, each ending in a comma.
_ACTUATOR_RECORD = (("integer", 3), ("flag", 5), ("number", 7))


class _PhysicsReader:
    """Walks the physics block line by line, refusing by name any line out of shape."""

    def __init__(self, lines: Sequence[str], name: str) -> None:
        self.lines = lines
        self.name = name
        self.at = 0

    def refuse(self, detail: str) -> MeshReadError:
        return MeshReadError(
            f"{self.name}: {detail} (physics block line {self.at}). The physics block is not "
            "the shape this reader was measured on, so nothing is read from it rather "
            "than a wrong value being guessed at"
        )

    def row(self, what: str) -> str:
        if self.at >= len(self.lines):
            raise self.refuse(f"the physics block ends before its {what}")
        line = self.lines[self.at].strip()
        self.at += 1
        return line

    def count(self, what: str) -> int:
        text = self.row(what)
        if not text.isdigit():
            raise self.refuse(f"its {what} reads {text!r}, which is not a count")
        return int(text)

    def values(self, what: str, size: int, kind: str) -> None:
        tokens = _tokens(self.row(what))
        valid = {
            "integer": lambda token: token.lstrip("+-").isdigit(),
            "flag": lambda token: token in _FLAGS,
            "number": lambda token: _NUMBER.match(token) is not None,
        }[kind]
        if len(tokens) != size or not all(valid(token) for token in tokens):
            raise self.refuse(f"its {what} reads {tokens!r} where {size} {kind}(s) stand")


def saved_actuators(path: str | Path) -> tuple[str, ...] | None:
    """Return the names of the actuators a saved simulation already carries (G06).

    A row's disc is created by ``CREATE_NEW_ACTUATOR``, which appends to the
    actuators the opened simulation holds, and every command after it cites
    the disc by that index; a caller that knows none of them would configure
    a saved actuator instead.

    THE PHYSICS BLOCK, WALKED BY ITS OWN COUNTS. After three one-number lines
    come three surface lists, each a count and that many names: the first
    followed, when not empty, by a line of flags and four lines of numbers,
    the other two by a line of integers. Then the settings line (four
    integers), one number, and the ACTUATOR COUNT, each actuator a record of
    its name and fifteen lines (:data:`_ACTUATOR_RECORD`), and after them a
    count again. The measured corpus covers 1586 files of
    builds 26.100, 26.120, 26.121, 26.123 and 26.124, the tier-3 geometries
    and the licensed saves of their rows among them: every one walks to the
    end, 1584 carry no actuator, and the two carrying one are the 26.124 saves
    of the two tier-3 disc rows, whose record names the disc their script
    created (``PROP``). Only
    one-actuator records have been read, so a second record is read by the
    same shape and refused where it differs.

    Parameters
    ----------
    path : str or Path
        A saved simulation file.

    Returns
    -------
    tuple of str or None
        The actuator names in the solver's order, empty when there is none.
        None when the file carries no physics block, which no save of the
        solver lacks: a placeholder staged by a test reads as None.

    Raises
    ------
    MeshReadError
        If the file cannot be read, or the physics block departs from the
        shape above anywhere before the line after the last actuator record,
        naming the line.
    """
    target = Path(path)
    lines = _block(target, "PHYSICS")
    if lines is None:
        return None
    physics = _PhysicsReader(lines, target.name)
    for position in range(3):
        physics.values(f"head line {position + 1}", 1, "number")
    for number, (flags, numbers, integers) in enumerate(((1, 4, 0), (0, 0, 1), (0, 0, 1)), 1):
        size = physics.count(f"surface list {number} count")
        for _ in range(size):
            physics.row(f"surface list {number} name")
        if size:
            for _ in range(flags):
                physics.values(f"surface list {number} flags", size, "flag")
            for _ in range(numbers):
                physics.values(f"surface list {number} numbers", size, "number")
            for _ in range(integers):
                physics.values(f"surface list {number} integers", size, "integer")
    settings = physics.row("settings line")
    if not _SETTINGS_LINE.match(settings):
        raise physics.refuse(f"its settings line reads {settings!r}")
    physics.values("line after the settings", 1, "number")
    names: list[str] = []
    for position in range(1, physics.count("actuator count") + 1):
        name = physics.row(f"actuator {position} name")
        if not name or _NUMBER.match(name) or set(_tokens(name)) <= _FLAGS:
            raise physics.refuse(f"actuator {position} is named {name!r}")
        for kind, lines_of_kind in _ACTUATOR_RECORD:
            for _ in range(lines_of_kind):
                physics.values(f"actuator {position} {kind} line", 1, kind)
        names.append(name)
    physics.count("count after the actuators")
    return tuple(names)


def _boundary_physics(path: str | Path):
    """Read the base and trailing-edge lists by their counts, retaining the cursor."""
    lines = _block(path, "PHYSICS")
    if lines is None:
        raise MeshReadError(f"{path}: no physics block for boundary read-back")
    return _boundary_lists(lines, str(path))


def _boundary_lists(lines: Sequence[str], name: str):
    """Read the base and trailing-edge lists of a physics block's lines, retaining the cursor."""
    reader = _PhysicsReader(lines, name)
    for position in range(3):
        reader.values(f"header {position}", 1, "number")
    size = reader.count("base-region count")
    bases = tuple(reader.row("base-region name") for _ in range(size))
    cp: tuple[float, ...] = ()
    if size:
        reader.values("base-region flags", size, "flag")
        at = reader.at
        reader.values("base-region Cp", size, "number")
        cp = tuple(float(value) for value in _tokens(lines[at]))
        for _ in range(3):
            reader.values("base-region values", size, "number")
    count = reader.count("trailing-edge group count")
    groups = tuple(reader.row("trailing-edge group name") for _ in range(count))
    if count:
        reader.values("trailing-edge group indices", count, "integer")
    return reader, bases, cp, groups


def saved_trailing_edge_groups(path: str | Path) -> tuple[str, ...]:
    """Return the physics block's ordered trailing-edge group names.

    Parameters
    ----------
    path : str or Path
        Saved simulation to inspect.

    Returns
    -------
    tuple of str
        One name per group, including repeated names from separate imports.
    """
    return _boundary_physics(path)[3]


def saved_base_regions(path: str | Path) -> tuple[tuple[str, float, int], ...]:
    """Read base-region names, Cp and model codes from the measured physics layout.

    Parameters
    ----------
    path : str or Path
        Saved simulation to inspect.

    Returns
    -------
    tuple of tuple
        Name, stored Cp and model code for each region in order.
    """
    reader, names, cp, _ = _boundary_physics(path)
    _step_to_base_codes(reader)
    if not names:
        return ()
    at = reader.at
    reader.values("base-region model codes", len(names), "integer")
    models = tuple(int(value) for value in _tokens(reader.lines[at]))
    return tuple(zip(names, cp, models, strict=True))


def base_codes_row(lines: Sequence[str]) -> int:
    """Return the position of the base-region model codes among a physics block's lines.

    The row is found by the block's own counts, because it is not the block's last row on every
    head: it stands right after the seven fluid values, where a save of head ``26,1`` holding
    base regions may end, and where a save of head ``2612,0`` (build 10052026) has six more rows
    before the block closes, measured on ten saves of that build.

    Parameters
    ----------
    lines : sequence of str
        The lines between the block's start and end markers.

    Returns
    -------
    int
        The index in ``lines`` of the row, which holds one integer per base region.

    Raises
    ------
    MeshReadError
        The block holds no base region, departs from the measured layout before the row, or the
        row is not one integer per base region.
    """
    reader, names, _, _ = _boundary_lists(lines, "the saved file")
    _step_to_base_codes(reader)
    if not names:
        raise reader.refuse("it holds no base region, so it has no row of model codes")
    at = reader.at
    reader.values("base-region model codes", len(names), "integer")
    return at


def _step_to_base_codes(reader: _PhysicsReader) -> None:
    """Move a reader past the trailing-edge groups to the row after the seven fluid values."""
    count = reader.count("third surface-list count")
    for _ in range(count):
        reader.row("third surface-list name")
    if count:
        reader.values("third surface-list indices", count, "integer")
    if not _SETTINGS_LINE.match(reader.row("settings")):
        raise reader.refuse("invalid settings line")
    reader.values("settings value", 1, "number")
    _skip_boundary_actuators(reader)
    # Nonempty post-actuator sections have not been measured for this reader.
    for label in ("section after actuators", "fluid section"):
        if reader.count(label) != 0:
            raise reader.refuse(f"nonempty {label} is not a measured boundary layout")
    reader.row("fluid name")
    for _ in range(7):
        reader.values("fluid value", 1, "number")


def _skip_boundary_actuators(reader: _PhysicsReader) -> None:
    """Step over counted actuator records before the base-model codes."""
    for _ in range(reader.count("actuator count")):
        reader.row("actuator name")
        for kind, size in _ACTUATOR_RECORD:
            for _ in range(size):
                reader.values("actuator value", 1, kind)


def saved_termination_count(path: str | Path) -> int:
    """Read the termination record's count without interpreting its internal node numbers.

    Parameters
    ----------
    path : str or Path
        Saved simulation to inspect.

    Returns
    -------
    int
        Number of recorded termination nodes; zero for an empty record.
    """
    lines = _block(path, "MESH")
    if not lines:
        raise MeshReadError(f"{path}: no mesh block for termination read-back")
    # Validate the mesh first; this also establishes the coordinate rows preceding the tail.
    _mesh_block(path)
    if lines[-1].strip() == "0":
        return 0
    if len(lines) < 4 or not lines[-4].strip().isdigit():
        raise MeshReadError(f"{path}: invalid wake-termination record count")
    count = int(lines[-4])
    for line in lines[-3:]:
        values = _tokens(line)
        if len(values) != count or any(not token.isdigit() for token in values):
            raise MeshReadError(f"{path}: invalid wake-termination record rows")
    return count


#: The last line of one saved unsteady solver action: the length of its
#: command line, its type (1 COMMAND_LINE, 0 SCRIPT) and a flag.
_ACTION_TAIL = re.compile(r"^\s*(\d+)\s*,\s*([01])\s*,\s*[TF]\s*$")

#: One saved unsteady solver action: its name, its command or script file,
#: and its type.
SavedAction = tuple[str, str, str]


def _saved_actions_in(
    lines: Sequence[str], where: str, encoding: str = "utf-8"
) -> tuple[int, tuple[SavedAction, ...]]:
    """Return the index of the action count in a SOLVER block and the actions after it.

    THE SOLVER BLOCK ENDS WITH THE UNSTEADY SOLVER ACTIONS THE SIMULATION
    WAS SAVED WITH, walked backwards from its last line: a count, then
    per action three lines, its name, its command or script file padded
    with spaces, and :data:`_ACTION_TAIL`, whose first number is the
    length of the command without its padding, counted in BYTES: a
    command with a non-ASCII character is longer than its text (16
    characters saved with the length 17 on 26.124, L4 F-008). ``encoding``
    is the one the lines were decoded with, so the bytes are counted back
    from it. In the measured corpus,
    the ten tier-3 geometries end the block with the count ``0``, and a
    26.1 save that carried a walltime clock and a stop script ends it
    with ``2`` and two such records. A count that disagrees with the
    records read is refused rather than guessed at.
    """
    entries: list[SavedAction] = []
    index = len(lines) - 1
    while index >= 2:
        tail = _ACTION_TAIL.match(lines[index])
        command = lines[index - 1].rstrip()
        if tail is None or int(tail.group(1)) != len(command.encode(encoding, "replace")):
            break
        kind = "COMMAND_LINE" if tail.group(2) == "1" else "SCRIPT"
        entries.append((lines[index - 2].strip(), command, kind))
        index -= 3
    count = lines[index].strip() if index >= 0 else ""
    if not _NUMERIC.match(count) or int(count) != len(entries):
        raise MeshReadError(
            f"{where}: the unsteady solver actions at the end of its SOLVER block do not "
            f"hold their shape (count {count!r} before {len(entries)} action record(s))"
        )
    entries.reverse()
    return index, tuple(entries)


def saved_solver_actions(path: str | Path) -> tuple[SavedAction, ...] | None:
    """Return the unsteady solver actions a saved simulation carries (FR-308).

    The solver may run an action saved in the geometry, also when a script
    creates one of the same name (which one it keeps is not measured in a
    committed report): a geometry saved on a workstation with the walltime
    clock of an earlier run carries that workstation's interpreter path,
    which another machine may fail to run when the clock fires. None when the file
    has no SOLVER block; ``()`` when it carries no action.
    """
    lines = _block(path, "SOLVER")
    if lines is None:
        return None
    return _saved_actions_in(lines, Path(path).name)[1]


def without_saved_solver_actions(text: str, where: str) -> tuple[str, tuple[SavedAction, ...]]:
    """Return ``text`` with its saved unsteady solver actions removed, and the actions.

    The count becomes ``0`` and the action records go; no other line
    changes, and the line ending of the file is kept. ``text`` is the
    whole saved simulation decoded byte for byte (latin-1), so encoding it
    back returns every other byte unchanged.
    """
    eol = "\r\n" if "\r\n" in text else "\n"
    lines = text.split(eol)
    try:
        start = next(i for i, line in enumerate(lines) if line.strip() == "$SOLVER_START$")
        end = next(i for i in range(start, len(lines)) if lines[i].strip() == "$SOLVER_END$")
    except StopIteration:
        raise MeshReadError(f"{where}: carries no closed SOLVER block") from None
    offset, actions = _saved_actions_in(lines[start + 1 : end], where, "latin-1")
    if not actions:
        return text, actions
    count_line = start + 1 + offset
    head = lines[count_line]
    kept = head[: len(head) - len(head.lstrip())] + "0"
    return eol.join([*lines[:count_line], kept, *lines[end:]]), actions


def boundary_names(path: str | Path) -> tuple[str, ...] | None:
    """Return the ordered boundary names of a saved simulation.

    The tuple is in the solver's own boundary order, so the name at
    1-based position ``i`` is the name of boundary ``i``.

    Parameters
    ----------
    path : str or Path
        A saved simulation file.

    Returns
    -------
    tuple of str or None
        The ordered names, or None when the file carries no mesh block
        at all, which is not an error: a file that is not a saved
        simulation, or a placeholder staged by a test, reads as None and
        leaves the inventory undeclared exactly as it was before this
        module existed.

    Raises
    ------
    MeshReadError
        If the file cannot be opened, naming it and the cause, or if the
        block opens and then does not hold its documented shape: an
        unreadable count, a record whose first line is not the flag
        line, a block that ends early, or a name written as an integer.

    Notes
    -----
    READ LINE BY LINE, NEVER WHOLE. These files run to 9 MB and one
    campaign geometry carries a single line of 1,013,200 bytes, so
    reading the whole text to find a name 600 bytes in would cost four
    orders of magnitude more than the answer is worth. The reader stops
    at the last boundary's colour line, which is under 700 bytes into
    seven of the eight campaign geometries and 41 KB into the eighth.
    """
    target = Path(path)
    try:
        handle = target.open(encoding="utf-8", errors="replace")
    except OSError as error:
        # REPORTED BY NAME (PFS-2029.12). An unreadable file is distinct
        # from a readable file without a mesh block. The caller decides what
        # an unreadable file means for its run; this reader only says
        # which file and why.
        raise MeshReadError(f"{target.name}: cannot be read: {error}") from error
    with handle:
        for line in handle:
            if line.strip() == MESH_MARKER:
                break
        else:
            return None
        for _ in range(_LINES_BEFORE_COUNT):
            handle.readline()
        stated = handle.readline().strip()
        try:
            count = int(stated)
        except ValueError as error:
            raise MeshReadError(
                f"{target.name}: the mesh block states its boundary count "
                f"{_LINES_BEFORE_COUNT + 1} lines after {MESH_MARKER}, and that line reads "
                f"{stated!r}, which is not a number. The block is not the shape this reader "
                "knows, so no boundary name is taken from it rather than a wrong one being "
                "guessed at"
            ) from error
        if count < 0:
            raise MeshReadError(f"{target.name}: the mesh block states {count} boundaries")
        names: list[str] = []
        for position in range(1, count + 1):
            head = handle.readline()
            if not head:
                raise MeshReadError(
                    f"{target.name}: the mesh block states {count} boundaries and ends after "
                    f"{position - 1}"
                )
            if not _HEAD_LINE.match(head.strip()):
                raise MeshReadError(
                    f"{target.name}: boundary {position} of {count} begins with {head.strip()!r} "
                    "and every boundary record in this format begins with its number and three "
                    "flags. The block is not the shape this reader knows, so no name is taken "
                    "from it"
                )
            name = handle.readline().rstrip("\r\n").strip()
            handle.readline()
            if not name:
                raise MeshReadError(
                    f"{target.name}: boundary {position} of {count} carries no name"
                )
            if _NUMERIC.match(name):
                raise MeshReadError(
                    f"{target.name}: boundary {position} of {count} is named {name!r}, and a "
                    "boundary whose name is a number cannot be told apart from a POSITION in a "
                    "run matrix cell, which is the ambiguity this release exists to remove. "
                    "Rename it in the geometry, and any name that is not a bare number will do"
                )
            names.append(name)
    return tuple(names)


def boundary_ids(path: str | Path) -> dict[str, int] | None:
    """Return the number each boundary record of a saved simulation opens with, by name.

    FR-3408: the number on a boundary's head line is the ID the solver gives
    that boundary, the one a motion's boundary list and the Aeroelastic
    toolbox's surface list hold (``IMPORT_BOUNDARY_ID_OFFSET`` in
    :mod:`pyflightstream.cases.fsi_workspace` says why for a fresh import). It
    is NOT the boundary's position, which :func:`boundary_names` gives. A name
    carried by more than one boundary is left out: its ID cannot be told by name.

    Parameters
    ----------
    path : str or Path
        A saved simulation file.

    Returns
    -------
    dict of str to int or None
        The ID of every uniquely named boundary, or None where the file carries
        no mesh block.

    Raises
    ------
    MeshReadError
        As :func:`boundary_names`.
    """
    # THE SHAPE IS CHECKED BY boundary_names, which refuses every deviation, so
    # this second read of the same few hundred bytes takes each head's number.
    names = boundary_names(path)
    if names is None:
        return None
    with Path(path).open(encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if line.strip() == MESH_MARKER:
                break
        for _ in range(_LINES_BEFORE_COUNT + 1):
            handle.readline()
        numbers: list[int] = []
        for _ in names:
            numbers.append(int(handle.readline().split(",", 1)[0]))
            for _ in range(_RECORD_LINES - 1):
                handle.readline()
    pairs = zip(numbers, names, strict=True)
    return {name: number for number, name in pairs if names.count(name) == 1}


#: A surface section record's flag line in the post block (FR-3408), as both
#: measured shapes below write it: `` T,6,3,1``.
_SECTION_FLAG_LINE = re.compile(r"^[TF],\s*\d+,\s*\d+,\s*\d+$")

#: Lines per surface section record of the post block: the name, the flag line,
#: the plane point, the boundary list and a closing pair.
_SECTION_RECORD_LINES = 5

#: Lines of the post block before its surface section count.
_POST_LINES_BEFORE_SECTIONS = 4


def saved_surface_section_count(path: str | Path) -> int | None:
    """Return how many surface sections a saved simulation carries, or None where unknown.

    FR-3408: the sections a saved file carries are its own, and a script that
    opens it adds its distributions to them, so a coupled row on a saved file
    needs their count. The post block's fifth line is that count, read on two
    saved shapes: a saved propeller sector (``0``, followed by
    nothing but closing counts) and a 26.126 save carrying 30 sections
    (``30``, followed by 30 records of five lines, each record's second line a
    flag line such as `` T,6,3,1``). A block of any other shape reads as None
    rather than as a guess, and so does a file with no post block.

    Parameters
    ----------
    path : str or Path
        A saved simulation file.

    Returns
    -------
    int or None
        The count, or None where the post block is absent or not that shape.
    """
    try:
        lines = _block(path, "POST")
    except MeshReadError:
        return None
    if lines is None or len(lines) <= _POST_LINES_BEFORE_SECTIONS:
        return None
    head = [line.strip() for line in lines[: _POST_LINES_BEFORE_SECTIONS + 1]]
    if head[0] not in {"T", "F"} or not all(_NUMERIC.match(value) for value in head[2:]):
        return None
    count = int(head[-1])
    records = lines[_POST_LINES_BEFORE_SECTIONS + 1 :]
    if count < 0 or len(records) < count * _SECTION_RECORD_LINES:
        return None
    flags = records[1 : count * _SECTION_RECORD_LINES : _SECTION_RECORD_LINES]
    if not all(_SECTION_FLAG_LINE.match(line.strip()) for line in flags):
        return None
    return count


def boundary_labels(
    names: Sequence[str],
) -> tuple[dict[str, int], tuple[str, ...]]:
    """Split ordered names into a label inventory and the ambiguous ones.

    Parameters
    ----------
    names : sequence of str
        Ordered boundary names, as :func:`boundary_names` returns them.

    Returns
    -------
    dict of str to int
        Every name carried by exactly ONE boundary, mapped to its 1-based
        index.
    tuple of str
        The names carried by more than one boundary, in first-seen order.
        They are left OUT of the inventory, because a name that means two
        surfaces cannot select either one.

    Notes
    -----
    THE DUPLICATE IS FOUND HERE AND NOT BY THE REGISTRY, and that is the
    whole reason this function exists rather than a dict comprehension at
    the call site. Building ``{name: position for ...}`` collapses a
    duplicate silently: the later position wins, the earlier boundary
    vanishes from the inventory, and the registry's own collision guard
    never fires because the collision died before the call. The result
    is an inventory smaller than the file, which caps the declared total
    below the true boundary count and turns a correct index into a
    refusal. Nothing in the format forbids two boundaries sharing a name,
    and the rename command takes a free string, so this is a real state
    and not a defensive one.
    """
    seen: dict[str, list[int]] = {}
    for index, name in enumerate(names, start=1):
        seen.setdefault(name, []).append(index)
    labels = {name: positions[0] for name, positions in seen.items() if len(positions) == 1}
    ambiguous = tuple(name for name, positions in seen.items() if len(positions) > 1)
    return labels, ambiguous


def names_of(token: str, names: Sequence[str], *, refuse_indexed: bool = True) -> list[str]:
    """Return the names one cell token selects out of a declared inventory, in its order.

    The rule, and the reason for its order, are
    :func:`resolve_family`'s: an exact name wins over a family, tried
    with its own spelling first and case folded second, and the family
    match is case folded. This is the
    same rule expressed over a SEQUENCE of names, which is what a caller
    holds when it judges by the surface rows of a loads table rather
    than by a label-to-index map, and it is the one home both readers
    call.

    An indexed token no name answers whose family the inventory carries (Blade3
    over Blade1 and Blade2) is refused rather than selecting the whole family
    (PFS-2104.001). A caller that only asks whether the family is there, and
    decides the token's fate itself (the selection of PFS-2029.25, whose rule
    for a member of a list is FR-320's), passes ``refuse_indexed=False`` and
    receives the family.
    """
    if token in names:
        return [token]
    folded = token.casefold()
    same = [name for name in names if name.casefold() == folded]
    if same:
        return same
    wanted = family_of(token)
    family = [name for name in names if family_of(name) == wanted]
    if family and wanted != folded and refuse_indexed:
        raise MeshReadError(
            f"boundary token {token!r} carries an index but matches only the family "
            f"spanning {', '.join(family)}; name an existing surface or use {wanted!r} "
            "for the whole family"
        )
    return family


def resolve_family(token: str, labels: Mapping[str, int]) -> tuple[int, ...]:
    """Resolve one cell token against a declared boundary inventory.

    Parameters
    ----------
    token : str
        One comma-separated word of a boundary-citing matrix cell.
    labels : mapping of str to int
        The declared inventory, label to 1-based index.

    Returns
    -------
    tuple of int
        Every boundary the token names, in ascending index order. Empty
        when the token names none, which the caller reports, because only
        the caller knows which row and which key asked.

    Notes
    -----
    AN EXACT LABEL WINS OVER A FAMILY, and the order is not arbitrary.
    ``Blade1`` is a label AND belongs to family ``blade``, so a family
    match tried first would silently turn a row citing one blade into a
    row citing six. Exact first means a row can always name one surface,
    and a family name is reachable precisely because no boundary is
    called ``Blade`` on its own.

    The exact match is tried case sensitive first, matching the script
    layer's own label lookup, and then case folded, because ``blade_1``
    against ``Blade_1`` names that one surface and not its family. The
    family match is case folded, matching the expander this package
    already carried for rotating a component.
    """
    return tuple(sorted(labels[name] for name in names_of(token, list(labels))))


#: The number of per-face T/F rows the mesh block carries after its 0/1
#: rows, measured on every saved simulation of the tier-3 library. A block
#: with another number is not the shape the trailing-edge reading below
#: was measured on, so it is refused rather than read by position.
_FLAG_ROWS = 5

#: Which T/F row flags which edge of a triangle, as the pair of the face's
#: vertex slots the edge joins (1-based row, 0-based slots). Rows 2, 3 and
#: 4 are the three edge slots (1,2), (2,3) and (3,1); rows 1 and 5 are set
#: on every face of the files read and carry no trailing-edge meaning that
#: has been established. The reading is measured, not documented: on the
#: solver's own saves of a straight wing these rows give exactly the
#: sixteen mid-points of its trailing edge and on a twisted blade the
#: twelve its detection marked, with every edge flagged from both of its
#: faces (RPT-065, the instrument of that report).
_EDGE_SLOT_ROWS = {2: (0, 1), 3: (1, 2), 4: (2, 0)}

#: A token of a T/F row.
_FLAGS = frozenset({"T", "F"})

#: Which of the per-face rows before the T/F rows names the face's boundary
#: (0-based among them). Measured on every saved simulation of the
#: tier-3 library: the seventh row holds each face's 1-based boundary
#: number (1032 faces of ``Body`` and 24 of ``Base`` in the two-boundary
#: body, three and four boundaries in the pusher and the twin).
_BOUNDARY_ROW = 6

#: The mesh a block holds: vertices, 0-based triangles, the T/F rows and the
#: 1-based boundary number of each face (empty when the block has no such row).
_Block = tuple[
    tuple[tuple[float, float, float], ...],
    tuple[tuple[int, int, int], ...],
    tuple[tuple[bool, ...], ...],
    tuple[int, ...],
]


def _tokens(line: str) -> list[str]:
    """Return the comma-separated tokens of one block row, blanks dropped.

    The id and per-face rows end in a comma, so a plain split leaves one
    empty token that is not a value.
    """
    return [token.strip() for token in line.split(",") if token.strip()]


class _BlockReader:
    """Reads a mesh block row by row, refusing by name any row out of shape."""

    def __init__(self, handle: TextIO, name: str) -> None:
        self.handle = handle
        self.name = name

    def refuse(self, detail: str) -> MeshReadError:
        return MeshReadError(
            f"{self.name}: {detail}. The mesh block is not the shape this reader knows, so no "
            "surface or trailing edge is read from it rather than a wrong one being guessed at"
        )

    def row(self, what: str) -> str:
        line = self.handle.readline()
        if not line:
            raise self.refuse(f"the mesh block ends before its {what}")
        return line.rstrip("\r\n")

    def count(self, what: str) -> int:
        text = self.row(what).strip()
        if not text.isdigit():
            raise self.refuse(f"its {what} reads {text!r}, which is not a count")
        return int(text)

    def sized(self, what: str, size: int, unit: str) -> list[str]:
        tokens = _tokens(self.row(what))
        if len(tokens) != size:
            raise self.refuse(
                f"its {what} holds {len(tokens)} values where the block states {size} {unit}"
            )
        return tokens


def _faces_after_records(block: _BlockReader) -> tuple[int, int, list[str]]:
    """Step over a block's header and boundary records to its faces.

    Returns the boundary count, the face count and the vertices-per-face
    row, the face id row between them held to the face count. The face
    count read here is the block's own, which every per-face row is held
    to, and not the count :func:`element_count` reads, which a campaign
    geometry states wrong.
    """
    for _ in range(_LINES_BEFORE_COUNT):
        block.row("header")
    boundaries = block.count("boundary count")
    for position in range(1, boundaries + 1):
        head = block.row(f"boundary record {position}").strip()
        if not _HEAD_LINE.match(head):
            raise block.refuse(f"boundary {position} of {boundaries} begins with {head!r}")
        block.row(f"boundary record {position}")
        block.row(f"boundary record {position}")
    faces = block.count("face count")
    block.sized("face id row", faces, "faces")
    return boundaries, faces, block.sized("vertices-per-face row", faces, "faces")


def mesh_face_counts(path: str | Path) -> tuple[int, tuple[int, ...] | None] | None:
    """Return the face count of a saved simulation's mesh block, and per boundary (FR-348).

    The count is the block's own face count, held to its face id row and
    its vertices-per-face row. The count per boundary is read from the
    row :data:`_BOUNDARY_ROW` names, in the solver's boundary order, where
    every face is a triangle (the layout that row was measured on) and the
    row holds a boundary number for each face; otherwise it is None and
    the total stands alone. Only the rows up to that one are read, never
    the vertex coordinates.

    Parameters
    ----------
    path : str or Path
        A saved simulation file.

    Returns
    -------
    tuple of (int, tuple of int or None) or None
        The face count and the count per boundary, or None when the file
        carries no mesh block.

    Raises
    ------
    MeshReadError
        If the file cannot be opened, or its block does not hold its shape
        up to the rows read.
    """
    target = Path(path)
    try:
        handle = target.open(encoding="utf-8", errors="replace")
    except OSError as error:
        raise MeshReadError(f"{target.name}: cannot be read: {error}") from error
    with handle:
        if not any(line.strip() == MESH_MARKER for line in handle):
            return None
        block = _BlockReader(handle, target.name)
        boundaries, faces, corners = _faces_after_records(block)
        if any(value != "3" for value in corners):
            return faces, None
        return faces, _faces_per_boundary(block, boundaries, faces)


def _faces_per_boundary(block: _BlockReader, boundaries: int, faces: int) -> tuple[int, ...] | None:
    """Count the faces of each boundary from the boundary row, or None where it is not there."""
    for _ in range(3):
        block.sized("vertex-index row", faces, "faces")
    for _ in range(_BOUNDARY_ROW):
        if set(block.sized("per-face flag row", faces, "faces")) <= _FLAGS:
            return None
    counts = [0] * boundaries
    for owner in block.sized("per-face flag row", faces, "faces"):
        number = int(owner) if owner.isdigit() else 0
        if not 1 <= number <= boundaries:
            return None
        counts[number - 1] += 1
    return tuple(counts)


def _mesh_block(path: str | Path, *, geometry_only: bool = False) -> _Block:
    """Read the mesh block's vertices, triangles and five T/F rows.

    Everything is located by the block's own counts, never by an absolute
    line: the boundary count gives the records to step over, the face
    count gives every per-face row's length, and the vertex count gives
    the coordinate rows'. The layout read, after the boundary records, is
    the face count, the face ids, the vertices per face, three
    vertex-index rows (1-based), the 0/1 rows, the five T/F rows, a line
    reading 0, the vertex count, and the x, y and z rows. Every deviation
    is refused by name.

    FlightStream 26.127 writes the three edge-slot rows (the second to the
    fourth of the five) as integers: 0 for an edge that carries no trailing
    edge and the trailing-edge group's number for one that does, measured by
    the IMPORT_WAKE_EDGES_FROM_FILE probe of
    reports/compat/CMP-26127_2026-11-06_marking.yaml (the second import's
    edges read 2). A nonzero integer reads as a flagged edge, 0 as not.
    """
    target = Path(path)
    try:
        handle = target.open(encoding="utf-8", errors="replace")
    except OSError as error:
        raise MeshReadError(f"{target.name}: cannot be read: {error}") from error
    with handle:
        for line in handle:
            if line.strip() == MESH_MARKER:
                break
        else:
            raise MeshReadError(
                f"{target.name}: carries no mesh block ({MESH_MARKER}), so it has no surface "
                "mesh and no trailing-edge rows to read"
            )
        block = _BlockReader(handle, target.name)
        for _ in range(_LINES_BEFORE_COUNT):
            block.row("header")
        boundaries = block.count("boundary count")
        for position in range(1, boundaries + 1):
            head = block.row(f"boundary record {position}").strip()
            if not _HEAD_LINE.match(head):
                raise block.refuse(f"boundary {position} of {boundaries} begins with {head!r}")
            block.row(f"boundary record {position}")
            block.row(f"boundary record {position}")
        faces = block.count("face count")
        block.sized("face id row", faces, "faces")
        corners = block.sized("vertices-per-face row", faces, "faces")
        odd = next((value for value in corners if value != "3"), None)
        if odd is not None:
            raise block.refuse(
                f"a face has {odd!r} vertices, and only a triangle's three edge slots have "
                "been read in this format"
            )
        try:
            slots = [
                [int(value) - 1 for value in block.sized("vertex-index row", faces, "faces")]
                for _ in range(3)
            ]
        except ValueError as error:
            raise block.refuse(f"a vertex-index row holds a non-integer ({error})") from error
        # The 0/1 rows run until the first T/F row; their number is not
        # used, and each is held to the face count like every per-face row.
        preliminary: list[list[str]] = []
        while True:
            tokens = block.sized("per-face flag row", faces, "faces")
            if set(tokens) <= _FLAGS:
                break
            preliminary.append(tokens)
        owners: tuple[int, ...] = ()
        if len(preliminary) > _BOUNDARY_ROW:
            try:
                owners = tuple(int(value) for value in preliminary[_BOUNDARY_ROW])
            except ValueError:
                owners = ()
            if any(not 1 <= owner <= boundaries for owner in owners):
                owners = ()
        flags = [tuple(token == "T" for token in tokens)]
        while True:
            line = block.row("line after the T/F rows")
            tokens = _tokens(line)
            if not tokens or not _mesh_flag_row(tokens, len(flags), geometry_only=geometry_only):
                break
            if len(tokens) != faces:
                raise block.refuse(
                    f"a T/F row holds {len(tokens)} values where the block states {faces} faces"
                )
            flags.append(tuple(_edge_flag(token) for token in tokens))
        if len(flags) != _FLAG_ROWS:
            raise block.refuse(
                f"it carries {len(flags)} T/F rows where every block read carries five"
            )
        if line.strip() != "0":
            raise block.refuse(
                f"the line after the five T/F rows reads {line.strip()!r} where every block "
                "read carries 0"
            )
        points = block.count("vertex count")
        axes: list[list[float]] = []
        for axis in "xyz":
            try:
                axes.append([float(v) for v in block.sized(f"{axis} row", points, "vertices")])
            except ValueError as error:
                raise block.refuse(f"its {axis} row holds a non-number ({error})") from error
    if any(not 0 <= index < points for slot in slots for index in slot):
        raise block.refuse(f"a face names a vertex outside the {points} the block states")
    vertices = tuple(zip(axes[0], axes[1], axes[2], strict=True))
    triangles = tuple(zip(slots[0], slots[1], slots[2], strict=True))
    return vertices, triangles, tuple(flags), owners


def _edge_flag(token: str) -> bool:
    """Read one per-face flag: T, or a nonzero trailing-edge group number (26.127)."""
    if token in _FLAGS:
        return token == "T"
    return int(token) != 0


def _mesh_flag_row(tokens, index, *, geometry_only):
    """Accept the integer edge-slot rows 26.127 writes between the first and last boolean rows.

    The three edge slots (rows 1 to 3 of the five) may hold integers: 0 for no
    trailing edge, the group's number for one (see :func:`_mesh_block`). The
    first and last rows stay strictly boolean. ``geometry_only`` is kept for
    the boundary-coordinate readers, which discard the flags either way.
    """
    del geometry_only
    if set(tokens) <= _FLAGS:
        return True
    if 1 <= index <= 3:
        try:
            [int(token) for token in tokens]
        except ValueError:
            return False
        return True
    return False


def surface_mesh(
    path: str | Path,
) -> tuple[tuple[tuple[float, float, float], ...], tuple[tuple[int, int, int], ...]]:
    """Return the surface mesh a saved simulation's mesh block holds.

    Parameters
    ----------
    path : str or Path
        A saved simulation file.

    Returns
    -------
    tuple of (x, y, z)
        The vertices in stored internal coordinates, in the block's order.
        These are not necessarily the selected simulation/display unit.
        Use :func:`saved_mesh_coordinate_unit` before a physical conversion.
    tuple of (int, int, int)
        The triangles, as 0-based indices into the vertices.

    Raises
    ------
    MeshReadError
        If the file cannot be read, carries no mesh block, or carries one
        that does not hold the shape read here: a face that is not a
        triangle, a T/F row count other than five, or a row whose length
        is not the count the block states.
    """
    vertices, triangles, _, _ = _mesh_block(path)
    return vertices, triangles


def boundary_owners(path: str | Path) -> tuple[int, ...]:
    """Return the boundary of every face of a saved simulation's mesh block, counted from 1.

    The geometry stage colours its preview by it (FR-1107). Empty where the
    block carries no boundary row this reader recognises.

    Raises
    ------
    MeshReadError
        As :func:`surface_mesh`.
    """
    return _mesh_block(path)[3]


def trailing_edge_midpoints(path: str | Path) -> tuple[tuple[float, float, float], ...]:
    """Return the mid-points of the mesh edges a saved simulation marks as trailing edges.

    The mesh block flags a trailing edge per face and per edge slot; this
    reads the three edge-slot rows and returns the mid-point of every
    flagged edge once, sorted. The mid-point is the form the wake-edge
    import reads, so a save can be compared as a set with the file that
    marked it, and a saved detection can be written back as a file
    (RPT-061, RPT-065).

    Parameters
    ----------
    path : str or Path
        A saved simulation file.

    Returns
    -------
    tuple of (x, y, z)
        The unique mid-points in stored internal coordinates, sorted.
        Use :func:`saved_mesh_coordinate_unit` before a physical conversion.
        Empty when nothing is marked.

    Raises
    ------
    MeshReadError
        As :func:`surface_mesh`.

    Notes
    -----
    Every edge is flagged from both of its faces, in whichever slot it
    occupies on each, so an edge cleared from one side is still read from
    the other. A multi-boundary file shares one face array across its
    boundaries, so the result is every boundary's trailing edge together.
    Only triangular meshes have been read.
    """
    vertices, triangles, flags, _ = _mesh_block(path)
    found: set[tuple[float, float, float]] = set()
    for row, (first, second) in _EDGE_SLOT_ROWS.items():
        for face, flagged in enumerate(flags[row - 1]):
            if flagged:
                a = vertices[triangles[face][first]]
                b = vertices[triangles[face][second]]
                found.add(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2))
    return tuple(sorted(found))


def boundary_vertices(
    path: str | Path,
) -> dict[str, tuple[tuple[float, float, float], ...]] | None:
    """Return each boundary's vertices of a saved simulation, by the boundary's name.

    A boundary's vertices are those of the faces the block's boundary row
    assigns to it, each once, in the order the block stores them. A name
    carried by more than one boundary is left out, as
    :func:`boundary_labels` leaves it out of the inventory.

    Parameters
    ----------
    path : str or Path
        A saved simulation file.

    Returns
    -------
    dict of str to tuple of (x, y, z) or None
        The vertices in stored internal coordinates
        (:func:`saved_mesh_coordinate_unit` says their unit). None when the
        block carries no boundary row, so no face can be told to a boundary.

    Raises
    ------
    MeshReadError
        As :func:`surface_mesh`.
    """
    vertices, triangles, _, owners = _mesh_block(path, geometry_only=True)
    names = boundary_names(path) or ()
    if not owners or len(owners) != len(triangles) or not names:
        return None
    labels, _ = boundary_labels(names)
    used: dict[int, set[int]] = {}
    for face, owner in zip(triangles, owners, strict=True):
        used.setdefault(owner, set()).update(face)
    return {
        name: tuple(vertices[index] for index in sorted(used.get(position, ())))
        for name, position in labels.items()
    }


def boundary_surface(
    path: str | Path, name: str
) -> tuple[tuple[tuple[float, float, float], ...], tuple[tuple[int, int, int], ...]]:
    """Return the surface of one named boundary of a saved simulation (FR-3416).

    The faces are those the block's boundary row assigns to the boundary
    ``name`` selects; the vertices are the ones those faces use, each once,
    in the order the block stores them, and the triangles index them from 0.
    A name more than one boundary carries selects none, as
    :func:`boundary_labels` leaves it out of the inventory.

    Parameters
    ----------
    path : str or Path
        A saved simulation file.
    name : str
        The boundary's name in the file.

    Returns
    -------
    tuple of (x, y, z)
        The boundary's vertices in stored internal coordinates
        (:func:`saved_mesh_coordinate_unit` says their unit).
    tuple of (int, int, int)
        Its triangles, as 0-based indices into those vertices.

    Raises
    ------
    MeshReadError
        As :func:`surface_mesh`; also when the block carries no boundary
        row, so no face can be told to a boundary, or no single boundary
        carries ``name``.
    """
    vertices, triangles, _, owners = _mesh_block(path, geometry_only=True)
    if not owners or len(owners) != len(triangles):
        raise MeshReadError(
            f"{Path(path).name}: its mesh block carries no boundary row, so no face can be "
            f"told to the boundary {name!r}"
        )
    labels, _ = boundary_labels(boundary_names(path) or ())
    position = labels.get(name)
    if position is None:
        raise MeshReadError(
            f"{Path(path).name}: no single boundary is named {name!r}; its boundaries are "
            f"{', '.join(sorted(labels)) or 'none'}"
        )
    faces = [face for face, owner in zip(triangles, owners, strict=True) if owner == position]
    used = sorted({index for face in faces for index in face})
    renumber = {old: new for new, old in enumerate(used)}
    return (
        tuple(vertices[index] for index in used),
        tuple((renumber[a], renumber[b], renumber[c]) for a, b, c in faces),
    )
