"""Tier 2 command-validity probes (SAD Section 11).

Pipeline role: produces the run evidence behind the command database.
Each probe executes exactly one database command in a minimal script on
a licensed machine and classifies it from four signals. The first is
read before the other three, because each of those would answer its
case with a different wrong word:

0. Unrecognised command: the solver's crash log names the probed
   command as one it does not recognise, so this build does not carry
   it (``removed``, RPT-026). The refusal never reaches the exported
   log, since the script aborts at the offending line.
1. Sentinel missing: the log exported after the command never appears,
   so script processing aborted at the command.
2. Log error patterns: error messages between the probe sentinels.
3. Failed effect assertion: the script continued past the command but
   its observable effect is absent. A command that runs but does
   nothing is ``broken``, not ``verified``.

The generated scripts wrap the target command between two sentinel
``PRINT`` markers, each followed by an ``EXPORT_LOG``, so the exported
log carries a delimited region that belongs to the target command
alone. The harness therefore relies on three instrument commands
(PRINT, EXPORT_LOG, CLOSE_FLIGHTSTREAM); a baseline probe validates
them before any command is judged, and a baseline failure aborts the
whole run instead of writing false evidence (a dead license must never
read as broken commands).

Two further instruments are used PER SPEC rather than per run, and
neither is baseline-validated: OUTPUT_SETTINGS_AND_STATUS for the
settings dump, and SAVEAS for the saved-simulation assertions. The
consequence is worth stating because it points the wrong way: an
instrument that fails records the TARGET rather than the harness, so a
spec that cannot rely on its instrument asks for ``strict=False`` and
gets ``unprobed`` instead of ``broken``. Both instruments bracket the
target from OUTSIDE the sentinels, so their own error lines never land
in the target's region, and a missing settings dump reads ``unprobed``
whatever ``strict`` says (PFS-2102.014).

Statuses are promoted from the resulting compat report only through
``pyfs-qa apply-compat`` (:mod:`pyflightstream.qa.compat`), never by
hand (CONTRIBUTING.md invariant 3).
"""

from __future__ import annotations

import difflib
import enum
import math
import re
import shutil
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import pyflightstream
import pyflightstream._textio as _textio
from pyflightstream._digest import optional_file_sha256, text_sha256
from pyflightstream._errors import PyflightstreamError
from pyflightstream._textio import _read_log
from pyflightstream.commands import CommandNotInVersionError, CommandRegistry
from pyflightstream.options import get_option
from pyflightstream.qa.errors import QaEvidenceError
from pyflightstream.run import (
    ExecutionResult,
    Executor,
    ExecutorRecord,
    LocalExecutor,
    invocation_record,
)
from pyflightstream.script import BrokenCommandError, CommandArgumentError, Script
from pyflightstream.script.helpers import initialize_solver
from pyflightstream.versions import FsVersion, known_versions, resolve

__all__ = [
    "unattended_profile_spec",
    "DEFAULT_ERROR_PATTERNS",
    "ProbeArtifacts",
    "ProbeEnvironmentError",
    "ProbeOutcome",
    "ProbeResult",
    "ProbeRun",
    "ProbeSpec",
    "Requires",
    "dump_changed",
    "dump_gained",
    "emit_solver_setup",
    "emit_tier_prelude",
    "file_effect",
    "fsm_changed",
    "fsm_gained",
    "generate_probe_script",
    "printed_line",
    "probe_version",
    "region_printed",
    "unrecognised_commands",
]

_BEGIN = "PYFS_PROBE_BEGIN"
_END = "PYFS_PROBE_END"
_BASELINE_MARKER = "PYFS_BASELINE_ALIVE"
_LOG_BEFORE = "log_before.txt"
_LOG_AFTER = "log_after.txt"
_LOG_FINAL = "log_final.txt"
_DUMP_BEFORE = "dump_before.txt"
_DUMP_AFTER = "dump_after.txt"
_SAVE_BEFORE = "state_before.fsm"
_SAVE_AFTER = "state_after.fsm"
_SCRIPT_NAME = "probe_script.txt"
#: Written into every probe directory the harness makes (PFS-2102.027).
_OWNED_MARKER = ".pyfs_probe"
_BASELINE_DIR = "_baseline"

#: Conservative error patterns, scanned only between the probe
#: sentinels so startup noise never blames the target command. The
#: list grows on real-log evidence, like every other probe input.
DEFAULT_ERROR_PATTERNS: tuple[str, ...] = (
    r"(?i)\berror\b",
    r"(?i)\bunable\b",
    r"(?i)\bfailed\b",
    r"(?i)\binvalid\b",
    r"(?i)not recognized",
)


#: The solver's refusal of an unknown name (26.122, RPT-026). Its
#: pipe-delimited record has Syntax in the second field, for both a real
#: command absent from the build and a token that is not a command. A
#: semantic refusal instead has Scripting and N/A in the quoted field: the
#: command exists but declines the call.
#:
#: The quoted field is the whole script line, including arguments:
#: SET_JET_WAKE_FILAMENTS_GRID_INDUCTION ENABLE in RPT-026. RPT-012
#: corroborates this shape. The pattern must accept arguments after the name.
_UNRECOGNISED_COMMAND = re.compile(
    r"ERROR\s*\|\s*Syntax\s*\|\s*'(?P<line>[^']+)'\s*\|\s*Unrecognized command",
    re.IGNORECASE,
)

#: 26.100 (build #2122026) writes an unstructured refusal without a table:
#: Unrecognized command in script <path> at line 6: <the script line>.
#: DELETE_VALAREZO_CRITERION_BOUNDARIES and the FSI motion pair confirm this
#: shape; it identifies a removed command rather than a generic abort.
_UNRECOGNISED_COMMAND_UNTABLED = re.compile(
    r"^\s*Unrecognized command in script .*? at line \d+:\s*(?P<line>\S.*)$",
    re.IGNORECASE | re.MULTILINE,
)


def unrecognised_commands(log_text: str | None) -> frozenset[str]:
    """Command names the solver refused as unrecognised, from its crash log.

    The refusal does NOT reach the exported log: the script aborts at
    the offending line, so the log after the command never appears and
    the only record is ``FlightStreamLog.txt``, which
    :class:`~pyflightstream.run.ExecutionResult` carries as ``log_text``.

    Parameters
    ----------
    log_text : str or None
        Content of the solver's crash log; None when it wrote none,
        which is the normal case for a run that completed.

    Returns
    -------
    frozenset of str
        The COMMAND of each refused line, upper-cased: the solver quotes
        the whole script line, arguments included, and only its leading
        token names the command. Empty when the log is absent or names
        none.

    Notes
    -----
    The crash log is the one log of this pipeline that reaches a reader
    without the scrubbing every exported log gets, and it does carry
    stray NUL bytes (12 in the measured 26.122 run), so they are dropped
    here rather than left to break a field separator.
    """
    if not log_text:
        return frozenset()
    names = set()
    text = log_text.replace("\x00", "")
    for pattern in (_UNRECOGNISED_COMMAND, _UNRECOGNISED_COMMAND_UNTABLED):
        for match in pattern.finditer(text):
            tokens = match.group("line").split()
            if tokens:
                names.add(tokens[0].upper())
    return frozenset(names)


class ProbeOutcome(enum.StrEnum):
    """Judgment of one probe.

    ``verified``, ``broken`` and ``removed`` are promotable evidence;
    ``unprobed`` records why no judgment exists (no probe specification
    yet, not in this run's subset, or an inconclusive execution such as
    a timeout).

    ``broken`` and ``removed`` are not interchangeable and the
    difference is the caller's, not the record keeper's. Both refuse at
    build time, so the difference is WHICH refusal and whether a waiver
    exists.

    ``broken`` means the build CARRIES the command and it misbehaves
    against its documentation. The command stays in the version view
    with its grammar, and the caller meets ``BrokenCommandError``, whose
    message says the solver accepts the line and would return numbers
    nothing marks as wrong; ``Script.allow_broken`` waives it. Both
    halves are FALSE for a build that does not carry the command: the
    solver rejects the line outright, and a waiver would emit it anyway.

    ``removed`` means the build does not carry it. The command leaves
    the view entirely, so the caller gets a refusal naming the build and
    there is no waiver to reach for.
    """

    VERIFIED = "verified"
    BROKEN = "broken"
    REMOVED = "removed"
    UNPROBED = "unprobed"


class Requires(enum.StrEnum):
    """Session state a probe needs before its sentinels (prelude tier).

    ``none`` runs on the empty session; ``sim`` opens a local
    simulation file (explicit input, never committed); ``solver`` adds
    the minimal solver setup and INITIALIZE_SOLVER; ``solution`` adds
    a short START_SOLVER run. Each tier used by a run is validated by
    its own baseline first, so a broken prelude downgrades its probes
    to unprobed instead of blaming the target commands.
    """

    NONE = "none"
    SIM = "sim"
    SOLVER = "solver"
    SOLUTION = "solution"


class ProbeEnvironmentError(PyflightstreamError, RuntimeError):
    """The probe environment is unusable, so no command was judged.

    Raised when the baseline probe fails (solver not starting, license
    checkout failure, log export not landing) or when a probe working
    directory cannot be prepared safely. Environment failures abort the
    run because recording them as broken commands would be false
    evidence.
    """


@dataclass(frozen=True)
class ProbeArtifacts:
    """Everything a probe left behind, handed to the effect assertion.

    Attributes
    ----------
    workdir : Path
        Working directory of this probe; support files and any solver
        outputs land here.
    log_before : str or None
        Log exported after the BEGIN sentinel and before the target
        command; None when the file never appeared.
    log_after : str or None
        Log exported right after the END sentinel and before the
        epilogue; None when the file never appeared (script aborted at
        the target, or halted by design). Exporting it before the
        epilogue keeps abort attribution clean: an epilogue instrument
        that aborts can never be blamed on the target.
    begin_marker, end_marker : str
        The sentinel texts delimiting the target command's log region.
    execution : ExecutionResult
        Typed outcome of the solver process.
    """

    workdir: Path
    log_before: str | None
    log_after: str | None
    begin_marker: str
    end_marker: str
    execution: ExecutionResult

    def log_final(self) -> str | None:
        """Return the log exported after the epilogue, if any."""
        return _read_log(self.workdir / _LOG_FINAL)

    def dump_before(self) -> str | None:
        """Return the settings dump taken before the target, if any."""
        return _read_log(self.workdir / _DUMP_BEFORE)

    def dump_after(self) -> str | None:
        """Return the settings dump taken after the target, if any."""
        return _read_log(self.workdir / _DUMP_AFTER)

    def saved_before(self) -> str | None:
        """Return the simulation file saved before the target, if any."""
        return _read_log(self.workdir / _SAVE_BEFORE)

    def saved_after(self) -> str | None:
        """Return the simulation file saved after the target, if any."""
        return _read_log(self.workdir / _SAVE_AFTER)

    def target_region(self) -> str:
        """Return the log lines belonging to the target command alone.

        The region runs from the last line carrying the BEGIN marker to
        the first later line carrying the END marker, both exclusive,
        in the log exported after the command. Empty when that log or
        the BEGIN marker is missing.
        """
        if self.log_after is None:
            return ""
        lines = self.log_after.splitlines()
        start = None
        for index, line in enumerate(lines):
            if self.begin_marker in line:
                start = index
        if start is None:
            return ""
        for index in range(start + 1, len(lines)):
            if self.end_marker in lines[index]:
                return "\n".join(lines[start + 1 : index])
        return "\n".join(lines[start + 1 :])


def printed_line(text: str, marker: str) -> bool:
    """Return whether ``marker`` was printed as a log message.

    A line that carries ``PRINT <marker>`` is the script command being
    echoed, not the message itself, and does not count; this keeps the
    check honest on solvers that echo script lines into the log.

    Parameters
    ----------
    text : str
        Log text to scan.
    marker : str
        Exact marker text the probe printed.

    Returns
    -------
    bool
        True when a genuine message line carries the marker.
    """
    for line in text.splitlines():
        if marker in line and f"PRINT {marker}" not in line:
            return True
    return False


@dataclass(frozen=True, kw_only=True)
class ProbeSpec:
    """How to probe one command: emission, and the observable effect.

    Attributes
    ----------
    command : str
        Database name of the target command.
    build_target : callable
        ``build_target(script, workdir)`` emits the target command
        (validated emission, never ``raw()``) and may write support
        files into ``workdir``.
    assert_effect : callable, optional
        ``assert_effect(artifacts) -> bool | None`` checks the
        observable effect: True verifies, False breaks (a command that
        runs but does nothing is broken, not verified, SAD Section
        11), None records unprobed because the current instruments
        cannot observe the effect; a probe may never guess. Mandatory
        unless ``expects_halt``.
    expects_halt : bool
        The command is expected to halt script processing (STOP); the
        halt itself is the asserted effect, so the sentinel logic
        inverts: the log before the command must exist and the one
        after it must never appear.
    requires : Requires
        Prelude tier emitted before the sentinels; see
        :class:`Requires`. Tiers above ``none`` need the local
        simulation file passed to :func:`probe_version` as ``fsm``.
    early_prelude : callable, optional
        ``early_prelude(script, workdir)`` emits setup-phase support
        right after OPEN (before the rest of the tier prelude), for
        objects that must exist before solver initialization, such as
        a named coordinate system a later-phase target cites.
    prelude : callable, optional
        ``prelude(script, workdir)`` emits spec-specific setup after
        the tier prelude and before the sentinels (for example the
        object a setter manipulates), so a broken support command is
        never blamed on the target.
    epilogue : callable, optional
        ``epilogue(script, workdir)`` emits effect instruments after
        the END sentinel (for example an export whose file the effect
        assertion reads); its log lines land outside the target
        region, so instrument errors are not blamed on the target.
    save_state : bool
        Bracket the target with SAVEAS, writing the simulation file
        before and after it (``state_before.fsm`` and
        ``state_after.fsm``) for the :func:`fsm_gained` and
        :func:`fsm_changed` assertions. This is
        the instrument for the settings the solver keeps only in the
        simulation, which the settings dump does not print: actuator
        fields, frame origins and axes, motion rotor bindings.
    dump_state : bool
        Bracket the target with OUTPUT_SETTINGS_AND_STATUS dumps
        (``dump_before.txt`` and ``dump_after.txt``) for
        state-difference effect assertions.
    effect_note : str
        One sentence naming the asserted effect; quoted in the compat
        report evidence line.
    observe : callable, optional
        ``observe(artifacts) -> str`` says what the instrument READ, in
        the form ``assert_effect`` judged it, and is appended to the
        evidence line of every judged effect (verified, broken or
        unobservable) as ``The instrument read: <reading>``. The note
        names what the probe expected and reads the same whatever the
        solver did, so a report whose verdict is to be re-judged later
        needs the reading beside it (G02). None records the note alone.
    timeout_s : float, optional
        Per-probe override of the run timeout; halting probes use a
        short one because the hidden solver may idle after the halt.
    preconditions : tuple of str
        Commands the spec's prelude emits so that the target has
        something to act on, and that the database may record ``broken``
        (a target that deletes what another command created needs that
        command). :func:`generate_probe_script` waives them like the
        target, and names each in the script as a comment, so the build
        of the script does not end in ``BrokenCommandError`` and the
        dependency stays visible in the script and the manifest.
    """

    command: str
    build_target: Callable[[Script, Path], None]
    assert_effect: Callable[[ProbeArtifacts], bool | None] | None = None
    expects_halt: bool = False
    requires: Requires = Requires.NONE
    early_prelude: Callable[[Script, Path], None] | None = None
    prelude: Callable[[Script, Path], None] | None = None
    epilogue: Callable[[Script, Path], None] | None = None
    save_state: bool = False
    dump_state: bool = False
    effect_note: str = ""
    observe: Callable[[ProbeArtifacts], str] | None = None
    timeout_s: float | None = None
    preconditions: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        """Reject a probe that could not distinguish broken from verified."""
        if not self.expects_halt and self.assert_effect is None:
            raise QaEvidenceError(
                f"probe for {self.command} declares no effect assertion; a command that "
                "runs but does nothing is broken, not verified (SAD Section 11), so "
                "every probe must assert an observable effect"
            )
        # Refuse a saved-state assertion without saved state at construction,
        # before spending a licensed run. Missing state would otherwise make the
        # assertion return False, record a working command as BROKEN and let
        # apply-compat promote that false refusal into the command database.
        if getattr(self.assert_effect, "needs_saved_state", False) and not self.save_state:
            raise QaEvidenceError(
                f"probe for {self.command} asserts on the saved simulation and declares "
                "save_state False, so no state file would be written and the run would "
                "record the command broken for want of the instrument rather than for "
                "anything the solver did. Set save_state=True"
            )


@dataclass(frozen=True)
class ProbeResult:
    """Evidence line of one command in one probe run.

    Attributes
    ----------
    command : str
        Database name of the probed command.
    outcome : ProbeOutcome
        The judgment; see :class:`ProbeOutcome`.
    detail : str
        Human-readable evidence sentence behind the judgment.
    sentinel_before, sentinel_after : bool
        Whether each sentinel marker was found printed in its exported
        log; the pair discriminates "aborted at the command" from
        "never ran".
    effect : bool or None
        Effect assertion result; None when it never ran.
    log_errors : tuple of str
        Error lines matched between the sentinels, verbatim.
    wall_time_s : float or None
        Wall-clock time of the solver process, seconds.
    return_code : int or None
        Solver process return code; None when killed on timeout.
    script_sha256 : str or None
        Hash of the generated probe script, for reproducibility.
    expected : str
        The effect the specification asserts (its ``effect_note``);
        empty when no effect was judged.
    observation : str or None
        What the specification's ``observe`` reader read from the run;
        None when it has no reader or no effect was judged. Kept apart
        from ``expected`` so a report never prints the expectation where
        the reading belongs (PFS-2003.10.03).
    """

    command: str
    outcome: ProbeOutcome
    detail: str
    sentinel_before: bool = False
    sentinel_after: bool = False
    effect: bool | None = None
    log_errors: tuple[str, ...] = ()
    wall_time_s: float | None = None
    return_code: int | None = None
    script_sha256: str | None = None
    expected: str = ""
    observation: str | None = None


@dataclass(frozen=True)
class ProbeRun:
    """One whole probe run: version, environment identity, evidence.

    Attributes
    ----------
    version : str
        Canonical FlightStream version the run targeted.
    solver_identity : tuple of str
        Verbatim log lines naming the solver version and build, taken
        from the baseline probe (FR-18: the printed version string may
        not discriminate hotfix builds; the build number does).
    fs_exe_name : str
        File name of the executable that ran (never the local path;
        executables live outside Git).
    package_version : str
        pyflightstream version that generated the probes.
    results : tuple of ProbeResult
        One evidence line per database command of this version.
    fs_exe_sha256 : str or None
        Lowercase hexadecimal sha256 of the executable's bytes, or
        ``None`` when the run went through a stand-in executor or the
        file could not be read. The NAME does not identify the binary:
        the vendor installer calls four registered builds
        ``Flightstream_2612.exe`` and three more ``FlightStream.exe``,
        so two reports can name one executable and mean two solvers.
        The digest is what separates them, and ``None`` records that
        nobody measured one rather than that the binary is unknown.
    executor : ExecutorRecord or None
        How the solver was called, read off the baseline run
        (PFS-2012.04): the executor's class name and the argv it ran.
        The report builds its executor sentence from this rather than
        asserting the default executor; ``None`` means the run was
        assembled without one, and the report then states the asserted
        sentence and says so.
    """

    version: str
    solver_identity: tuple[str, ...]
    fs_exe_name: str
    package_version: str
    results: tuple[ProbeResult, ...]
    fs_exe_sha256: str | None = None
    executor: ExecutorRecord | None = None

    def outcome_counts(self) -> dict[str, int]:
        """Return how many commands landed in each outcome."""
        counts = {outcome.value: 0 for outcome in ProbeOutcome}
        for result in self.results:
            counts[result.outcome.value] += 1
        return counts


def file_effect(name: str) -> Callable[[ProbeArtifacts], bool]:
    """Make an effect assertion: the command produced a non-empty file.

    Strict on absence: an export that runs without error and writes
    nothing is broken, not verified.

    Parameters
    ----------
    name : str
        File name relative to the probe working directory.

    Returns
    -------
    callable
        The assertion: True when the file exists and is not empty.
    """

    def check(artifacts: ProbeArtifacts) -> bool:
        path = artifacts.workdir / name
        return path.is_file() and path.stat().st_size > 0

    return check


def fsm_gained(*tokens: str, strict: bool = True) -> Callable[[ProbeArtifacts], bool | None]:
    """Make an effect assertion: a distinctive value entered the SAVED SIMULATION.

    The instrument for everything the compat reports called stored in
    binary form. The saved .fsm is sectioned text, so a value the
    command wrote is findable in it; what it is NOT is labelled, every
    field being positional within its section, which is why this reads
    the value rather than parsing a field.

    Compare changed lines, not the whole text. A short token can also
    occur in an unrelated mesh index, date or count. For example,
    ``SET_SOLVER_CONVERGENCE_ITERATIONS 37`` can change a line from 15
    to 37 even when another line already contains 37.

    So the question asked here is the one the diff answers: is there a
    line the target ADDED or CHANGED that carries this value. That is
    also the honest strength of the instrument. It cannot say WHICH
    field received the value, since the format names none; a probe that
    needed that would have to learn a per-build line map, and a wrong
    map reports a pass for a value written somewhere else.

    Values are matched in the file's own Fortran rendering as well as
    the plain one, because it stores ``0.98765`` as
    ``9.87650000000000028E-01``.

    Parameters
    ----------
    *tokens : str
        Distinctive values the target is expected to write. Every one
        of them must appear on a changed line. Pass values no default
        produces: a probe asserting ``1.0`` or ``0`` would pass on a
        command that did nothing.
    strict : bool
        Whether a missing or empty state file breaks (the default) or
        records unprobed. It governs THE INSTRUMENT ONLY, and this is
        the one place it differs from the older ``dump_gained``, whose
        ``strict`` also governs an absent token and which defaults to
        False. Here an absent token is always False, never unprobed: the
        state file was written, the target ran, and the value it was
        asked for is not on any line it changed, which is the reading
        ``broken`` has in this harness rather than an absence of
        evidence. Aligning the two signatures is
        ``PLN-20260809-0400-the-two-strict-parameters-differ``.

    Returns
    -------
    callable
        The effect assertion, called with the probe artifacts and
        returning True, False, or None for unprobed.

    Raises
    ------
    QaEvidenceError
        If no token is given. With none, ``all()`` is vacuously true and
        this passes on any change at all, which is
        :func:`fsm_changed` wearing this function's evidence line: the
        committed report would say the distinctive value was observed.
    """
    if not tokens:
        raise QaEvidenceError(
            "fsm_gained needs at least one distinctive value to look for. With none "
            "it passes on any change at all, and the report still reads that the "
            "distinctive value was observed. Pass the value the probe sets, or call "
            "fsm_changed() where there is no distinctive value to pass."
        )

    def check(artifacts: ProbeArtifacts) -> bool | None:
        after = artifacts.saved_after()
        before = artifacts.saved_before()
        if not before or not after:
            # Both state files must exist and be nonempty. An empty before-state
            # makes every after-state line appear changed and can falsely verify a
            # command that did nothing. A saved simulation is never legitimately
            # empty: an absent or zero-byte file is an instrument failure.
            return False if strict else None
        changed = "\n".join(_added_lines(before, after))
        if not changed:
            # Nothing in the saved state moved, so the command was a
            # no-op whatever it printed to the log.
            return False
        return all(
            any(re.search(form, changed) for form in _fsm_renderings(token)) for token in tokens
        )

    # Read by ProbeSpec.__post_init__, which refuses a spec asserting on
    # a saved state it never asks to be written.
    check.needs_saved_state = True  # type: ignore[attr-defined]
    return check


def fsm_changed(*, strict: bool = True) -> Callable[[ProbeArtifacts], bool | None]:
    """Make an effect assertion: the target ALTERED the saved simulation.

    The weaker sibling of :func:`fsm_gained`, for the commands whose
    effect is real and has no distinctive value to search for: a toggle
    writes T or F, a selection writes a list, a binding writes an index
    that is 1 or 2. Searching for those matches everywhere, which is how
    a probe reports a pass on a command that did nothing.

    What it asserts instead is that the saved state MOVED. A command
    that changed nothing in the simulation did nothing, whatever it
    printed to the log, and that is exactly the reading ``broken`` has
    in this harness.

    Use it deliberately and not as a default. A command whose work is
    outside the simulation (an export, a refresh of a view, a selection
    the file does not carry) legitimately changes nothing here, and this
    assertion would call it broken. Those keep their unobservable
    record and say why.

    Parameters
    ----------
    strict : bool
        Whether a missing or empty state file breaks (the default) or
        records unprobed. As in :func:`fsm_gained`, it governs the
        instrument and not the verdict: two identical states mean the
        target did nothing, which is evidence and not its absence.

    Returns
    -------
    callable
        The effect assertion, called with the probe artifacts and
        returning True, False, or None for unprobed.
    """

    def check(artifacts: ProbeArtifacts) -> bool | None:
        after = artifacts.saved_after()
        before = artifacts.saved_before()
        if not before or not after:
            # Both state files must exist and be nonempty. An empty before-state
            # makes every after-state line appear changed and can falsely verify a
            # command that did nothing. A saved simulation is never legitimately
            # empty: an absent or zero-byte file is an instrument failure.
            return False if strict else None
        return after != before

    # Read by ProbeSpec.__post_init__, which refuses a spec asserting on
    # a saved state it never asks to be written.
    check.needs_saved_state = True  # type: ignore[attr-defined]
    return check


def _added_lines(before: str, after: str) -> list[str]:
    """Lines the target added or changed, read positionally rather than by value.

    A SET difference was the first implementation and it is wrong on
    this format. The saved simulation is positional and most of its
    lines are short tokens, so a line that genuinely changed from ``0``
    to ``1`` contributes nothing to a set difference: both spellings
    occur a hundred times elsewhere in the file. Two commands that had
    really written to the state were recorded BROKEN under that reading,
    and the diff of their two files was three lines long.
    """
    old, new = before.splitlines(), after.splitlines()
    matcher = difflib.SequenceMatcher(None, old, new, autojunk=False)
    return [
        line
        for tag, _i1, _i2, first, last in matcher.get_opcodes()
        if tag in ("insert", "replace")
        for line in new[first:last]
    ]


def _fsm_renderings(token: str) -> tuple[str, ...]:
    """Return the spellings a value can take in a saved simulation.

    The file writes doubles in Fortran exponential form to seventeen
    significant digits, so ``0.98765`` is stored as
    ``9.87650000000000028E-01`` and searching for the literal text finds
    nothing. Integers are written plainly. Both are tried, plus the
    leading digits of the rendered form, since the last places carry the
    binary representation of the value rather than the value.

    Returned as regular expressions. THE TRUNCATED FORM KEEPS ITS
    EXPONENT (PFS-2102.013): the leading digits alone matched a value at
    any power of ten, so ``0.1`` was found in a changed line holding
    ``1.00000000000000000E+00``.
    """
    forms = [re.escape(token)]
    try:
        value = float(token)
    except ValueError:
        return tuple(forms)
    forms[0] = re.escape(token.removeprefix("+"))
    rendered = f"{value:.17E}"
    forms.append(re.escape(rendered))
    mantissa, _, exponent = rendered.partition("E")
    forms.append(re.escape(mantissa[:12]) + r"\d*E" + re.escape(exponent))
    # Every numeric form needs boundaries, including the plain literal:
    # otherwise 37 verifies 370 or -37, and 0.1 verifies 0.1E+01. A
    # trailing exponent digit must not extend a matched exponent either.
    sign = r"\+?" if value >= 0 else ""
    return tuple(r"(?<![\w.+-])(?:" + sign + form + r")(?![\w.+-])" for form in forms)


def dump_gained(token: str, strict: bool = False) -> Callable[[ProbeArtifacts], bool | None]:
    """Make an effect assertion: a distinctive token entered the state dump.

    The token is a value only the probe would set (for example
    ``7.2531``), searched in the OUTPUT_SETTINGS_AND_STATUS dump taken
    after the target (``dump_state`` probes). Absence means None
    (unobservable, unprobed) unless ``strict``, for settings the dump
    is known to expose, where absence is a real no-op (broken).

    Parameters
    ----------
    token : str
        Distinctive text expected in the dump after the command.
    strict : bool
        Whether an absent token breaks instead of recording unprobed. A
        missing dump file records unprobed either way: it is the
        instrument that failed.

    Returns
    -------
    callable
        True when the token appears after the target and was absent in the before-dump.
        Missing baseline evidence is None; an absent after-token is False when
        ``strict``, None when not.
    """

    def check(artifacts: ProbeArtifacts) -> bool | None:
        after = artifacts.dump_after()
        if after is None:
            # PFS-2102.014. A missing dump is the instrument failing, never
            # the target: `strict` governs an absent token only.
            return None
        if token in after:
            # F-534. A token already present in the dump taken before the
            # target proves nothing about the target: the command may have
            # done nothing. Unobservable, never verified.
            before = artifacts.dump_before()
            if before is None or token in before:
                return None
            return True
        return False if strict else None

    return check


def dump_changed() -> Callable[[ProbeArtifacts], bool | None]:
    """Make an effect assertion: the state dump differs after the target.

    A difference proves the command acted; an identical dump proves
    nothing (the dump may simply not expose that state), so it records
    None (unprobed), never False.

    Returns
    -------
    callable
        The assertion: True when the dump after the target differs from the one before, None
        otherwise.
    """

    def check(artifacts: ProbeArtifacts) -> bool | None:
        before = artifacts.dump_before()
        after = artifacts.dump_after()
        if before is None or after is None:
            return None
        return True if before != after else None

    return check


def region_printed(marker: str) -> Callable[[ProbeArtifacts], bool]:
    """Make an effect assertion: a marker was printed in the target region.

    Parameters
    ----------
    marker : str
        The text expected in the log between the BEGIN and END sentinels.

    Returns
    -------
    callable
        The assertion: True when the marker was printed in the target region.
    """

    def check(artifacts: ProbeArtifacts) -> bool:
        return printed_line(artifacts.target_region(), marker)

    return check


def emit_solver_setup(script: Script) -> None:
    """Emit the minimal steady setup preceding INITIALIZE_SOLVER.

    Constant free stream, sea-level standard atmosphere, and a short
    iteration budget: the smallest state in which the solver
    initializes and runs on an opened simulation (M2 pipeline shape).

    Parameters
    ----------
    script : Script
        The probe script, after its simulation was opened.
    """
    script.emit("SET_FREESTREAM", "CONSTANT")
    # AIR_ALTITUDE is recorded broken on 26.120 (the solver reads its
    # METERS argument as feet, CMP-26120_2026-07-23_pln012), so the
    # emitter refuses it by default. The prelude waives it because the
    # value it passes is zero, and zero feet and zero metres are the
    # same sea level: this is the one altitude the defect cannot change.
    # Any other value here would be a bug, not a waiver.
    script.allow_broken(
        "AIR_ALTITUDE",
        reason=(
            "prelude sets sea level, and the recorded METERS-as-FEET defect "
            "cannot change an altitude of zero"
        ),
    )
    script.emit("AIR_ALTITUDE", 0.0, "METERS")
    script.emit("SOLVER_SET_VELOCITY", 30.0)
    script.emit("SOLVER_SET_REF_VELOCITY", 30.0)
    script.emit("SOLVER_SET_REF_AREA", 1.0)
    script.emit("SOLVER_SET_REF_LENGTH", 1.0)
    script.emit("SOLVER_SET_ITERATIONS", 5)
    script.emit("SET_SOLVER_STEADY")


def emit_tier_prelude(
    script: Script,
    tier: Requires,
    fsm: Path,
    after_open: Callable[[Script], None] | None = None,
) -> None:
    """Emit the standard prelude of one tier (SAD Section 11).

    ``sim`` opens the local simulation file; ``solver`` adds the
    minimal steady setup of the M2 pipeline (constant free stream,
    sea-level atmosphere, short iteration budget) and
    INITIALIZE_SOLVER on all boundaries without symmetry; ``solution``
    adds START_SOLVER. Physical relevance is not the point: the tier
    only manufactures the session state the target command needs to
    act on.

    Parameters
    ----------
    script : Script
        Script under construction.
    tier : Requires
        Tier to emit; ``none`` emits nothing.
    fsm : Path
        Local simulation (.fsm) file for the OPEN command.
    after_open : callable, optional
        ``after_open(script)`` emits setup-phase support right after
        OPEN, before the solver setup (the ``early_prelude`` hook).
    """
    if tier is Requires.NONE:
        return
    script.emit("OPEN", fsm)
    if after_open is not None:
        after_open(script)
    if tier is Requires.SIM:
        return
    emit_solver_setup(script)
    initialize_solver(script)
    if tier is Requires.SOLVER:
        return
    script.emit("START_SOLVER")


def _waive_preconditions(script: Script, spec: ProbeSpec) -> None:
    """Waive and name each precondition the spec needs (see ``ProbeSpec.preconditions``).

    A precondition is waived like the target and for the same reason, and it is never
    dropped: the script carries a comment naming it and the manifest lists it in
    ``waived_commands`` when it is recorded broken.
    """
    for precondition in spec.preconditions:
        script.allow_broken(
            precondition,
            reason=(
                f"tier 2 probe of {spec.command}: the spec needs {precondition} as a "
                "precondition, and its recorded status is not what this run measures"
            ),
        )
        script.comment(
            f"precondition {precondition} is emitted as the spec needs it; "
            "if it is recorded broken it is waived here, not dropped"
        )


def generate_probe_script(
    spec: ProbeSpec,
    version: str | FsVersion,
    workdir: Path,
    registry: CommandRegistry | None = None,
    fsm: Path | None = None,
) -> Script:
    """Build the probe script for one command, sentinels included.

    The script is validated emission end to end (no ``raw()``): the
    tier prelude, the spec prelude, the BEGIN sentinel with its log
    export, the target command (bracketed by state dumps when
    ``dump_state``), the END sentinel, the spec epilogue, the final
    log export, and CLOSE_FLIGHTSTREAM so the hidden solver exits.

    Parameters
    ----------
    spec : ProbeSpec
        What to probe and how.
    version : str or FsVersion
        Target FlightStream version; emission is validated against it.
    workdir : Path
        Probe working directory; log exports point into it.
    registry : CommandRegistry, optional
        Alternative database, used by tests.
    fsm : Path, optional
        Local simulation file for tier preludes above ``none``;
        required by those tiers.

    Returns
    -------
    Script
        The rendered-ready probe script.

    Raises
    ------
    ProbeEnvironmentError
        If the spec's prelude tier opens a simulation file and ``fsm`` is not given.
    """
    # The solver runs inside the probe directory, but log exports and
    # support files are addressed absolutely so the script is valid
    # from any execution directory (a relative path made the real
    # 26.120 export fail silently: the target folder did not exist
    # under the execution directory).
    workdir = Path(workdir).resolve()
    script = Script(version, registry=registry)
    # The probe's whole purpose is to emit the command under test and see
    # what it does, so a broken record cannot be a reason to refuse here:
    # this run is the only kind that can change that record. Waived
    # unconditionally rather than behind a status test, because a waiver
    # for a command that is not broken in this version does nothing.
    script.allow_broken(
        spec.command,
        reason=(
            "tier 2 probe: emitting the command is the measurement, and this run "
            "is what can promote or re-confirm its recorded status"
        ),
    )
    script.comment(f"tier 2 probe for {spec.command}, generated by pyflightstream")
    _waive_preconditions(script, spec)
    if spec.requires is not Requires.NONE:
        if fsm is None:
            raise ProbeEnvironmentError(
                f"probe for {spec.command} needs the {spec.requires} prelude tier, "
                "which opens a local simulation file; pass fsm (CLI: --fsm)"
            )
        after_open = None
        if spec.early_prelude is not None:
            early = spec.early_prelude

            def after_open(inner: Script) -> None:
                early(inner, workdir)

        emit_tier_prelude(script, spec.requires, Path(fsm).resolve(), after_open)
    elif spec.early_prelude is not None:
        spec.early_prelude(script, workdir)
    if spec.prelude is not None:
        spec.prelude(script, workdir)
    # The saved-state pair brackets the target from OUTSIDE the
    # sentinels, which is the same attribution rule the epilogue field
    # states: an instrument that fails must not be blamed on the target.
    # SAVEAS can fail for reasons that have nothing to do with the
    # command under test, an unwritable path or a state the build
    # refuses to save, and inside the sentinels that failure lands in
    # target_region() and records the target BROKEN, which makes the
    # emitter refuse it for every user of the library.
    #
    # A PRINT and a log export sit between the target and the after-save,
    # and the whole fsm_changed instrument rests on their not moving the
    # simulation: if either did, every such probe would pass on a command
    # that did nothing. That is MEASURED rather than assumed, and the
    # measurement is the null control of RPT-022: four commands bracketed
    # by this same pair, through this same PRINT and EXPORT_LOG, came
    # back with byte-identical saved states.
    #
    # The settings dumps are instruments too and bracket the target from
    # outside for the same reason (PFS-2102.014): inside the sentinels an
    # error line or an abort of OUTPUT_SETTINGS_AND_STATUS recorded the
    # target BROKEN.
    if spec.save_state:
        script.emit("SAVEAS", workdir / _SAVE_BEFORE)
    if spec.dump_state:
        script.emit("OUTPUT_SETTINGS_AND_STATUS", workdir / _DUMP_BEFORE)
    script.emit("PRINT", f"{_BEGIN}_{spec.command}")
    script.emit("EXPORT_LOG", workdir / _LOG_BEFORE)
    spec.build_target(script, workdir)
    script.emit("PRINT", f"{_END}_{spec.command}")
    script.emit("EXPORT_LOG", workdir / _LOG_AFTER)
    if spec.dump_state:
        script.emit("OUTPUT_SETTINGS_AND_STATUS", workdir / _DUMP_AFTER)
    if spec.save_state:
        script.emit("SAVEAS", workdir / _SAVE_AFTER)
    if spec.epilogue is not None:
        spec.epilogue(script, workdir)
        script.emit("EXPORT_LOG", workdir / _LOG_FINAL)
    script.emit("CLOSE_FLIGHTSTREAM")
    return script


def probe_version(
    version: str | FsVersion,
    *,
    workroot: str | Path,
    fs_exe: str | Path | None = None,
    executor: Executor | None = None,
    commands: Sequence[str] | None = None,
    specs: Mapping[str, ProbeSpec] | None = None,
    fsm: str | Path | None = None,
    timeout_s: float | None = None,
    error_patterns: Sequence[str] = DEFAULT_ERROR_PATTERNS,
    registry: CommandRegistry | None = None,
) -> ProbeRun:
    """Probe the commands of one FlightStream version.

    Runs the baseline probe first (aborting on an unusable
    environment), validates each prelude tier the run will use, then
    one probe per command that has a specification, and records every
    remaining database command of the version as ``unprobed``, so the
    compat report carries one evidence line per command.

    Parameters
    ----------
    version : str or FsVersion
        Target version, canonical identifier (26.120); a vendor release
        name works only where it names exactly one registered build.
    workroot : str or Path
        Root directory receiving one working subdirectory per probe;
        scratch evidence, never committed (the report is the evidence).
    fs_exe : str or Path, optional
        Explicit path of the FlightStream executable (SAD Section 5:
        never read from the environment or guessed). Required unless
        ``executor`` is given.
    executor : Executor, optional
        Alternative executor, used by tests; overrides ``fs_exe``.
    commands : sequence of str, optional
        Subset to probe; every name must exist in the version's view.
        Commands outside the subset are recorded as unprobed.
    specs : mapping of str to ProbeSpec, optional
        Probe specifications; defaults to the packaged catalog in
        :mod:`pyflightstream.qa.specs`.
    fsm : str or Path, optional
        Local simulation (.fsm) file for prelude tiers above ``none``;
        explicit input, never committed. Specs needing it are recorded
        unprobed when it is absent.
    timeout_s : float, optional
        Wall-clock limit per probe, unless the spec overrides it. When omitted,
        reads the process option ``qa.probe_timeout_s``.
    error_patterns : sequence of str
        Regular expressions scanned between the sentinels.
    registry : CommandRegistry, optional
        Alternative database, used by tests.

    Returns
    -------
    ProbeRun
        One evidence line per command of the version.

    Raises
    ------
    ProbeEnvironmentError
        When no executor and no ``fs_exe`` is given, when ``fsm`` names
        no file, or when the baseline probe fails for a reason other than
        exhausted licence checkouts, or a probe directory cannot be prepared.
        Exhausted checkouts produce unprobed results with licence-denied detail.
    QaEvidenceError
        When ``commands`` names a command outside the version's view
        (a ``ValueError``), or when ``specs`` registers a specification
        under a name other than its own command, so that two
        definitions would claim one probe; refused before the solver
        is started.
    """
    if timeout_s is None:
        timeout_s = float(get_option("qa.probe_timeout_s"))
    resolved = resolve(version)
    view = (registry or CommandRegistry.load()).for_version(resolved)
    if specs is None:
        from pyflightstream.qa import specs as spec_catalog

        active_specs: Mapping[str, ProbeSpec] = spec_catalog.PROBE_SPECS
    else:
        active_specs = specs
    _refuse_conflicting_specs(active_specs)
    if executor is None:
        if fs_exe is None:
            raise ProbeEnvironmentError(
                "probe_version needs the FlightStream executable as explicit input "
                "(fs_exe); paths are never read from the environment or guessed "
                "(SAD Section 5)"
            )
        executor = LocalExecutor(fs_exe)
    # Name AND digest, from the same branch and the same path object, so
    # a report can never carry one without the other having been asked
    # for. A stand-in executor has no file, and the digest of a file that
    # does not exist is recorded as absent rather than invented.
    fs_exe_name = Path(executor.fs_exe).name if isinstance(executor, LocalExecutor) else "fake"
    fs_exe_sha256 = (
        optional_file_sha256(executor.fs_exe) if isinstance(executor, LocalExecutor) else None
    )
    workroot = Path(workroot)
    workroot.mkdir(parents=True, exist_ok=True)
    fsm_path = None if fsm is None else Path(fsm).resolve()
    if fsm_path is not None and not fsm_path.is_file():
        raise ProbeEnvironmentError(
            f"the simulation file {fsm_path} does not exist; the prelude tiers need a "
            "real local .fsm as explicit input"
        )

    available = list(view)
    if commands is not None:
        unknown = sorted(set(commands) - set(available))
        if unknown:
            raise QaEvidenceError(
                f"cannot probe {', '.join(unknown)}: not available in FlightStream "
                f"{resolved.canonical}. Probes only run database commands of the "
                "target version."
            )
    # An EMPTY list is not the same as None and is not a mistake: it
    # asks for the baseline and nothing else, which is how a build that
    # records no commands yet gets its solver_identity into a committed
    # report. `None` still means every command with a spec.
    requested = None if commands is None else set(commands)

    solver_identity, invocation, licence_denied = _run_baseline(
        executor, resolved, workroot, timeout_s, registry
    )

    planned = [
        active_specs[name]
        for name in available
        if name in active_specs and (requested is None or name in requested)
    ]
    tier_failures = (
        {}
        if licence_denied
        else _validate_tiers(planned, resolved, executor, workroot, fsm_path, timeout_s, registry)
    )

    results: list[ProbeResult] = []
    for name in available:
        decided = _unprobed_or_spec(
            name,
            active_specs.get(name),
            requested,
            fsm_path=fsm_path,
            tier_failures=tier_failures,
            licence_denied=licence_denied,
        )
        if isinstance(decided, ProbeResult):
            results.append(decided)
        else:
            results.append(
                _run_probe(
                    decided,
                    resolved,
                    executor,
                    workroot,
                    timeout_s,
                    error_patterns,
                    registry,
                    fsm_path,
                )
            )
    return ProbeRun(
        version=resolved.canonical,
        solver_identity=solver_identity,
        fs_exe_name=fs_exe_name,
        package_version=pyflightstream.__version__,
        results=tuple(results),
        fs_exe_sha256=fs_exe_sha256,
        executor=invocation,
    )


def _refuse_conflicting_specs(specs: Mapping[str, ProbeSpec]) -> None:
    """Refuse a specification registered under a name other than its command.

    The catalog's own registry refuses a second specification of one
    command; a mapping handed to :func:`probe_version` is checked here, so
    a probe identity never carries a definition of another command and two
    definitions never claim one command. Runs before the baseline, so a
    refusal starts no solver.
    """
    for name, spec in specs.items():
        if spec.command != name:
            raise QaEvidenceError(
                f"the probe registered as {name} defines the effect of {spec.command}; "
                "one command keeps one probe specification, under its own name. "
                f"Register it as {spec.command}, or remove one of the two definitions."
            )


def _unprobed_or_spec(
    name: str,
    spec: ProbeSpec | None,
    requested: set[str] | None,
    *,
    fsm_path: Path | None,
    tier_failures: Mapping[Requires, str],
    licence_denied: bool = False,
) -> ProbeResult | ProbeSpec:
    """Return the unprobed result a command earns without a run, else the spec to run."""
    if requested is not None and name not in requested:
        return ProbeResult(name, ProbeOutcome.UNPROBED, "not probed in this run")
    if licence_denied:
        return ProbeResult(name, ProbeOutcome.UNPROBED, _LICENCE_DENIED)
    if spec is None:
        return ProbeResult(
            name, ProbeOutcome.UNPROBED, "no probe specification for this command yet"
        )
    if spec.requires is not Requires.NONE and fsm_path is None:
        return ProbeResult(
            name,
            ProbeOutcome.UNPROBED,
            f"needs the {spec.requires} prelude tier; supply a local simulation "
            "file (--fsm) to probe it",
        )
    if spec.requires in tier_failures:
        return ProbeResult(
            name,
            ProbeOutcome.UNPROBED,
            f"the {spec.requires} prelude tier failed its baseline, so the "
            f"command was not judged: {tier_failures[spec.requires]}",
        )
    return spec


def _validate_tiers(
    planned: Sequence[ProbeSpec],
    version: FsVersion,
    executor: Executor,
    workroot: Path,
    fsm: Path | None,
    timeout_s: float,
    registry: CommandRegistry | None,
) -> dict[Requires, str]:
    """Run one baseline per prelude tier the planned specs use.

    A tier whose baseline fails downgrades its probes to unprobed with
    the failure recorded; a broken prelude must never read as broken
    target commands.
    """
    failures: dict[Requires, str] = {}
    tiers = {spec.requires for spec in planned} - {Requires.NONE}
    if fsm is None:
        return failures
    for tier in sorted(tiers, key=list(Requires).index):
        workdir = _fresh_dir(workroot / f"_tier_{tier.value}")
        script = Script(version, registry=registry)
        script.comment(f"prelude tier baseline: {tier.value}")
        try:
            emit_tier_prelude(script, tier, fsm)
        except (CommandNotInVersionError, CommandArgumentError, BrokenCommandError) as absent:
            # A prelude grammar refusal is a tier failure, like a missing command
            # row. For example, AIR_ALTITUDE takes one argument on 25.000. The fixed
            # prelude cannot be emitted on every edition, so mark this tier's probes
            # unprobed with the reason and continue the other tiers.
            failures[tier] = (
                f"the prelude cannot be emitted on this build: {absent}. The tier is "
                "a fixed sequence, so a command it needs that this edition does not "
                "record stops the whole tier rather than one probe"
            )
            continue
        marker = f"{_BASELINE_MARKER}_{tier.value.upper()}"
        script.emit("PRINT", marker)
        script.emit("EXPORT_LOG", workdir / _LOG_AFTER)
        script.emit("CLOSE_FLIGHTSTREAM")
        script_path = workdir / _SCRIPT_NAME
        _textio.write_text(script_path, script.render())
        execution = executor.run_script(script_path, working_dir=workdir, timeout_s=timeout_s)
        log_text = _read_log(workdir / _LOG_AFTER)
        if isinstance(execution, ExecutionResult) and _licence_denied(execution, marker):
            failures[tier] = _LICENCE_DENIED
        elif log_text is None or not printed_line(log_text, marker):
            failures[tier] = f"prelude did not reach its sentinel ({execution.diagnosis()})"
    return failures


def _fresh_dir(workdir: Path) -> Path:
    """Create an empty probe directory, wiping only what the harness owns.

    A stale log in a reused directory would fake a probe signal, so the
    directory is recreated; anything not created by a previous probe
    (neither the ownership marker nor a probe script inside a non-empty
    directory) is refused instead of deleted.

    Write the ownership marker when creating the directory, before
    building the script. A prelude can write support files before a
    target refuses to build; the marker lets a later run recognize and
    clean that owned directory even without a completed script.
    """
    workdir = workdir.resolve()
    if workdir.exists():
        contents = list(workdir.iterdir())
        owned = (workdir / _OWNED_MARKER).is_file() or (workdir / _SCRIPT_NAME).is_file()
        if contents and not owned:
            raise ProbeEnvironmentError(
                f"refusing to wipe {workdir}: it is not empty and holds no probe script, "
                "so it was not created by the probe harness. Choose a clean workroot."
            )
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True)
    _textio.write_text(workdir / _OWNED_MARKER, "made by the pyflightstream probe harness\n")
    return workdir


def _newest_build_recording(
    registry: CommandRegistry | None, commands: Sequence[str]
) -> FsVersion | None:
    """Return the latest registered build whose database rows cover ``commands``.

    Used only to borrow an instrument GRAMMAR for a build that records
    nothing yet. The newest is chosen rather than the nearest, because
    the nearest in release order is not the nearest in grammar: the
    database records what its editions document, and a build with no
    rows has no neighbours in that sense at all.

    Parameters
    ----------
    registry : CommandRegistry or None
        Database to read; None loads the installed one.
    commands : sequence of str
        Every command the borrowed script emits.

    Returns
    -------
    FsVersion or None
        The donor build, or None when no registered build records all
        of them, which would mean the harness has no instruments.
    """
    loaded = registry or CommandRegistry.load()
    for candidate in reversed(list(known_versions())):
        view = loaded.for_version(candidate)
        available = set(view)
        if all(name in available for name in commands):
            return candidate
    return None


def _run_baseline(
    executor: Executor,
    version: FsVersion,
    workroot: Path,
    timeout_s: float,
    registry: CommandRegistry | None,
) -> tuple[tuple[str, ...], ExecutorRecord, bool]:
    """Validate the probe instruments and capture the solver identity.

    The baseline script is PRINT plus EXPORT_LOG plus
    CLOSE_FLIGHTSTREAM, the instrument set every probe relies on. Its
    failure means the environment (executable, license, log export) is
    unusable, and the run aborts instead of producing false evidence.

    Returns the identity lines and the record of how the solver was
    called, read off this very run (PFS-2012.04): the baseline is the
    one script every probe run executes, so its invocation is the one
    the report can state for the run.
    """
    workdir = _fresh_dir(workroot / _BASELINE_DIR)
    log_path = workdir / _LOG_AFTER
    script = Script(version, registry=registry)
    script.comment("tier 2 baseline probe: validates the probe instruments")
    try:
        script.emit("PRINT", _BASELINE_MARKER)
        script.emit("EXPORT_LOG", log_path)
        script.emit("CLOSE_FLIGHTSTREAM")
    except CommandNotInVersionError:
        # A newly registered build has no command rows, so borrow instrument
        # availability from the newest build recording the instruments. Grammar
        # still comes from the database: EXPORT_LOG uses param_lines, with its
        # filename on a separate line.
        #
        # Availability is provisional. The empirical baseline check below must
        # confirm the borrowed instruments; otherwise report the build unusable
        # instead of judging its commands.
        donor = _newest_build_recording(registry, ("PRINT", "EXPORT_LOG", "CLOSE_FLIGHTSTREAM"))
        if donor is None:
            raise ProbeEnvironmentError(
                "no registered build records the probe instruments (PRINT, EXPORT_LOG, "
                "CLOSE_FLIGHTSTREAM), so the baseline cannot be built for "
                f"{version.canonical}, which records none of its own"
            ) from None
        script = Script(donor, registry=registry)
        script.comment("tier 2 baseline probe: validates the probe instruments")
        script.comment(
            f"{version.canonical} records no commands yet, so the instrument grammar is "
            f"borrowed from {donor.canonical}; the log check below is what tests it"
        )
        script.emit("PRINT", _BASELINE_MARKER)
        script.emit("EXPORT_LOG", log_path)
        script.emit("CLOSE_FLIGHTSTREAM")
    script_path = workdir / _SCRIPT_NAME
    _textio.write_text(script_path, script.render())
    execution = executor.run_script(script_path, working_dir=workdir, timeout_s=timeout_s)
    log_text = _read_log(log_path)
    if _licence_denied(execution, _BASELINE_MARKER):
        return (), invocation_record(executor, execution), True
    if log_text is None or not printed_line(log_text, _BASELINE_MARKER):
        # Describe the observed failure and quote the solver's output from every
        # channel. Standard output carries evidence emitted before the script is
        # accepted; guessed causes would obscure that evidence.
        raise ProbeEnvironmentError(
            "baseline probe failed: the PRINT sentinel never reached the exported log, "
            "so no command was judged. A run that never reached the script prints its "
            "reason on standard output and writes no log at all, so read what the "
            f"solver said before guessing at the environment. Solver said: "
            f"{execution.diagnosis()}"
        )
    identity = tuple(
        _in_probe_folder(line.strip(), workdir)
        for line in log_text.splitlines()
        if ("version" in line.lower() or "build" in line.lower()) and _BASELINE_MARKER not in line
    )[:5]
    return identity, invocation_record(executor, execution), False


def _run_probe(
    spec: ProbeSpec,
    version: FsVersion,
    executor: Executor,
    workroot: Path,
    timeout_s: float,
    error_patterns: Sequence[str],
    registry: CommandRegistry | None,
    fsm: Path | None = None,
) -> ProbeResult:
    """Run one probe end to end and judge its three signals."""
    workdir = _fresh_dir(workroot / spec.command)
    try:
        script = generate_probe_script(spec, version, workdir, registry=registry, fsm=fsm)
    except (
        CommandNotInVersionError,
        CommandArgumentError,
        BrokenCommandError,
        QaEvidenceError,
    ) as unbuildable:
        # A probe can fail to build because a support command has no row for
        # the edition or because the edition's grammar refuses a spec value.
        # For example, the February 2026 build calls ROTARY motion EUCLIDEAN.
        # Neither failure judges the target command: report it unjudged and
        # name the cause.
        return ProbeResult(
            spec.command,
            ProbeOutcome.UNPROBED,
            f"the probe script could not be built on this build: {unbuildable}. The "
            "target was not judged, because what does not fit is the script around it "
            "rather than the command itself",
        )
    text = script.render()
    script_path = workdir / _SCRIPT_NAME
    _textio.write_text(script_path, text)
    sha = text_sha256(text)
    limit = spec.timeout_s if spec.timeout_s is not None else timeout_s
    execution = executor.run_script(script_path, working_dir=workdir, timeout_s=limit)
    artifacts = ProbeArtifacts(
        workdir=workdir,
        log_before=_read_log(workdir / _LOG_BEFORE),
        log_after=_read_log(workdir / _LOG_AFTER),
        begin_marker=f"{_BEGIN}_{spec.command}",
        end_marker=f"{_END}_{spec.command}",
        execution=execution,
    )
    return _judge(spec, artifacts, error_patterns, sha, limit)


def _judge(
    spec: ProbeSpec,
    artifacts: ProbeArtifacts,
    error_patterns: Sequence[str],
    script_sha256: str,
    timeout_s: float,
) -> ProbeResult:
    """Turn the probe signals into one evidence line."""
    execution = artifacts.execution
    sentinel_before = artifacts.log_before is not None and printed_line(
        artifacts.log_before, artifacts.begin_marker
    )
    sentinel_after = artifacts.log_after is not None and printed_line(
        artifacts.log_after, artifacts.end_marker
    )
    common = {
        "command": spec.command,
        "sentinel_before": sentinel_before,
        "sentinel_after": sentinel_after,
        "wall_time_s": execution.wall_time_s,
        "return_code": execution.return_code,
        "script_sha256": script_sha256,
    }
    refusal = _licence_refusal(execution, artifacts.begin_marker)
    if refusal:
        # FR-3223: unprobed, never broken, and the solver's refusal lines are
        # the evidence kept with it; the baseline's evidence stays on the run.
        return ProbeResult(
            outcome=ProbeOutcome.UNPROBED, detail=_LICENCE_DENIED, log_errors=refusal, **common
        )
    # Read BEFORE every branch below, INCLUDING the halting one, because
    # each of them would answer this case with a different wrong word. An
    # unrecognised command aborts the script exactly as any other abort
    # does, so the sentinel evidence cannot tell them apart; the generic
    # error patterns already match "not recognized" and would return
    # broken; and a halting spec reads the very same signature (log
    # before present, log after absent) as SUCCESS, so a build that did
    # not carry STOP would have recorded it verified. The signal is the
    # solver's own wording NAMING THIS COMMAND: a prelude line the build
    # does not carry aborts the same script and says nothing about the
    # target.
    refused = unrecognised_commands(_solver_errors_text(execution))
    solver_said = _in_probe_folder(_solver_errors_text(execution), artifacts.workdir)
    if spec.expects_halt and not refused:
        return _judge_halt(spec, artifacts, common)
    if execution.timed_out and not refused:
        return ProbeResult(
            outcome=ProbeOutcome.UNPROBED,
            detail=(
                f"probe timed out after {timeout_s:g} s and the process was killed; "
                "inconclusive, rerun with a larger timeout or probe by hand"
            ),
            **common,
        )
    if spec.command in refused:
        return ProbeResult(
            outcome=ProbeOutcome.REMOVED,
            detail=(
                "the solver refused the name as an unrecognised command, so this build "
                "does not carry it; measured, not read off an edition's silence"
            ),
            **common,
        )
    if refused:
        # Something else in the script is not a command of this build.
        # The target never ran, so it is unjudged rather than broken,
        # and naming the offender is what makes the spec fixable.
        return ProbeResult(
            outcome=ProbeOutcome.UNPROBED,
            detail=(
                "the script aborted on a name this build does not carry ("
                + ", ".join(sorted(refused))
                + "), which is not the probed command; inconclusive. That name is "
                "emitted by this probe's specification or by the prelude tier it "
                "requires, so stop emitting it on this build, or record its absence, "
                "before the target can be judged"
            ),
            **common,
        )
    if artifacts.log_after is None:
        if artifacts.log_before is None:
            return ProbeResult(
                outcome=ProbeOutcome.UNPROBED,
                detail=(
                    "the probe prelude did not reach the BEGIN sentinel although the "
                    "baseline passed; the target was not judged. Inspect the prelude "
                    f"and its support commands (return code {execution.return_code}). "
                    + "; ".join(_scan_errors(solver_said, error_patterns)[:3])
                ),
                **common,
            )
        said = _scan_errors(solver_said, error_patterns)
        return ProbeResult(
            outcome=ProbeOutcome.BROKEN,
            detail=(
                "script processing aborted at the command: the log exported before it "
                "exists, the one after it never appeared (END sentinel missing)"
                + (f"; the solver said: {'; '.join(said[:2])}" if said else "")
            ),
            log_errors=tuple(said),
            **common,
        )
    if not sentinel_before or not sentinel_after:
        return ProbeResult(
            # F-535. The detail blames the probe grammar, so the verdict is
            # inconclusive; a promotable BROKEN contradicted its own detail.
            outcome=ProbeOutcome.UNPROBED,
            detail=(
                "the exported logs lack a printed BEGIN or END sentinel; the target "
                "may have consumed an instrument line as an argument. Inspect the "
                "probe grammar before promoting its observed effect"
            ),
            **common,
        )
    matches = [
        _in_probe_folder(line, artifacts.workdir)
        for line in _scan_errors(artifacts.target_region(), error_patterns)
    ]
    if matches:
        return ProbeResult(
            outcome=ProbeOutcome.BROKEN,
            detail=(
                "the solver logged errors between the probe sentinels: " + "; ".join(matches[:3])
            ),
            log_errors=tuple(matches),
            **common,
        )
    return _judge_effect(spec, artifacts, common, "")


def _target_was_written(spec: ProbeSpec, artifacts: ProbeArtifacts) -> bool:
    """Say whether a script of the probe holds the command; True where no script was kept."""
    if not (artifacts.workdir / _SCRIPT_NAME).is_file():
        return True
    line = re.compile(rf"^{re.escape(spec.command)}\b", re.MULTILINE)
    return any(line.search(_read_log(path) or "") for path in artifacts.workdir.glob("*.txt"))


def _judge_effect(
    spec: ProbeSpec, artifacts: ProbeArtifacts, common: dict[str, object], epilogue_note: str
) -> ProbeResult:
    """Read an effect instrument and record its verdict or its own failure."""
    if spec.epilogue is not None and artifacts.log_final() is None:
        epilogue_note = (
            " (the epilogue instruments aborted after the target; the effect was "
            "judged from the artifacts they left)"
        )
    # WHAT THE INSTRUMENT READ, beside the note (G02). The note is fixed text
    # naming the effect the probe expected, so an evidence line made of it
    # alone reads the same whatever the solver did, and a report could not be
    # re-judged from what it recorded: the import probe's line said "16 trailing
    # edges imported for boundary Wing" for 116 edges, for 16 on "Winglet" and
    # for a second import beside the first, under the judge of that day.
    try:
        effect = spec.assert_effect(artifacts)
        observed = None if spec.observe is None else str(spec.observe(artifacts))
    except Exception as error:  # noqa: BLE001 - any instrument failure, by design
        # PFS-2102.028. The run collects every result before it returns, so
        # one instrument that raised (a saved state that cannot be read)
        # ended the whole probe run and lost every other command's evidence.
        # An instrument failure is the harness's, never the target's.
        return ProbeResult(
            outcome=ProbeOutcome.UNPROBED,
            detail=(
                f"the effect instrument of this probe failed ({type(error).__name__}: "
                f"{error}), so the target was not judged{epilogue_note}"
            ),
            **common,
        )
    reading = "" if observed is None else f". The instrument read: {observed}"
    common = {**common, "expected": spec.effect_note, "observation": observed}
    if effect is None and not _target_was_written(spec, artifacts):
        return ProbeResult(
            outcome=ProbeOutcome.UNPROBED,
            detail=(
                "the probe did not write the command, because a program or file that it needs "
                f"is missing; the solver did not run it. Asserted effect: {spec.effect_note}"
            ),
            effect=None,
            **common,
        )
    if effect is None:
        return ProbeResult(
            outcome=ProbeOutcome.UNPROBED,
            detail=(
                "the command ran without a script abort or logged error, but its "
                "effect is not observable with the current instruments; asserted "
                f"effect: {spec.effect_note}{epilogue_note}{reading}"
            ),
            effect=None,
            **common,
        )
    if not effect:
        return ProbeResult(
            outcome=ProbeOutcome.BROKEN,
            detail=(
                "the command ran (script processing continued past it) but its effect "
                f"was not observed; expected: {spec.effect_note}{epilogue_note}{reading}"
            ),
            effect=False,
            **common,
        )
    return ProbeResult(
        outcome=ProbeOutcome.VERIFIED,
        detail=(
            "script processing continued past the command, no error between the "
            f"sentinels, and the effect was observed: {spec.effect_note}{epilogue_note}"
            f"{reading}"
        ),
        effect=True,
        **common,
    )


def _judge_halt(
    spec: ProbeSpec, artifacts: ProbeArtifacts, common: dict[str, object]
) -> ProbeResult:
    """Judge a probe whose expected effect is halting the script.

    Killing the process at the timeout is not a failure here: a hidden
    solver may idle after the halt, and the halt evidence is the pair
    of logs, not the exit.
    """
    if artifacts.log_before is None or not common["sentinel_before"]:
        return ProbeResult(
            outcome=ProbeOutcome.UNPROBED,
            detail=(
                "the log exported before the command is missing or lacks its sentinel "
                "although the baseline probe passed; inconclusive"
            ),
            **common,
        )
    if artifacts.log_after is not None:
        return ProbeResult(
            outcome=ProbeOutcome.BROKEN,
            detail=(
                "the command was expected to halt script processing, but the log after "
                "it was exported (processing continued)"
            ),
            effect=False,
            **common,
        )
    killed = (
        " (the idle hidden process was killed at the timeout)"
        if (artifacts.execution.timed_out)
        else ""
    )
    return ProbeResult(
        outcome=ProbeOutcome.VERIFIED,
        detail=(
            "script processing halted at the command: the log before it exists, the "
            f"one after it never appeared; expected: {spec.effect_note}{killed}"
        ),
        effect=True,
        **common,
    )


_LICENCE_DENIED = (
    "licence-denied: the solver refused its licence before the probe marker (every "
    "recorded checkout attempt lacked Success!, or it raised its licence error dialog); "
    "restore licence access and rerun before judging the command"
)

#: The title of the dialog the solver raises when it refuses its licence,
#: and the text it carried, as measured on a build whose licence had
#: expired (2026-10-21): the solver printed no checkout line, ran no
#: script line, and the executor stopped it over the dialog and appended
#: the dialog's lines to the standard error (return code 1).
_LICENCE_DIALOG_TITLE = "FlightStream License Error"
_LICENCE_DIALOG_TEXT = "License has expired"


def _licence_refusal(execution: ExecutionResult, marker: str) -> tuple[str, ...]:
    """Return the solver's licence refusal lines, verbatim, or nothing when it did not refuse.

    Two measured forms, both read only before the probe marker: checkout
    attempts that all lack ``Success!`` (a successful fallback is the
    control that keeps this from firing), and the licence error dialog the
    executor captured, whose block (title, button, text) is the refusal log.
    """
    attempts: list[str] = []
    dialog: list[str] = []
    for text in (execution.log_text, execution.stdout, execution.stderr):
        in_dialog = False
        for line in (text or "").replace("\x00", "").splitlines():
            if printed_line(line, marker) or printed_line(line, "PYFS_LICENCE_PROBE_REACHED"):
                break
            if re.match(r"\s*(Checking out .*|Attempting .* checkout)\.\.\.", line):
                attempts.append(line)
            if _LICENCE_DIALOG_TITLE in line or _LICENCE_DIALOG_TEXT in line:
                in_dialog = True
            elif not line.strip():
                in_dialog = False
            if in_dialog:
                dialog.append(line.strip())
    if dialog:
        return tuple(dialog)
    if attempts and not any("Success!" in line for line in attempts):
        return tuple(line.strip() for line in attempts)
    return ()


def _licence_denied(execution: ExecutionResult, marker: str) -> bool:
    """Whether the solver refused its licence before the marker (:func:`_licence_refusal`)."""
    return bool(_licence_refusal(execution, marker))


def _solver_errors_text(execution: ExecutionResult) -> str:
    """Return every channel the solver reports a script abort on, joined.

    26.124 writes the abort into ``FlightStreamLog.txt`` (``log_text``);
    26.125 writes no such file under ``-hidden`` and prints the same
    ``ERROR | Syntax | ... | Unrecognized command`` lines to its standard
    output instead (build #10052026, a two-line script with an unknown
    name: no file in the working directory, the lines on stdout).
    Read both channels to distinguish a removed command from an abort.
    """
    return "\n".join(text for text in (execution.log_text, execution.stdout) if text)


def _in_probe_folder(text: str, workdir: Path) -> str:
    """Replace the probe folder's machine path in solver text with a fixed token.

    The solver quotes the script it ran by its full path, and an abort's own
    lines now reach the committed compat report, which carries no machine's
    paths; the folder is the probe's, so the token loses nothing.
    """
    folder = Path(workdir).resolve()
    for spelling in (str(folder), folder.as_posix(), str(workdir), Path(workdir).as_posix()):
        text = text.replace(spelling, "<probe folder>")
    return text


def _scan_errors(region: str, error_patterns: Sequence[str]) -> list[str]:
    """Return the region lines matching any error pattern, verbatim."""
    compiled = [re.compile(pattern) for pattern in error_patterns]
    matches = []
    for line in region.splitlines():
        if any(pattern.search(line) for pattern in compiled):
            matches.append(line.strip()[:160])
    return matches


# The probe specification catalog lives in pyflightstream.qa.specs,
# one evidence-backed specification per command; probe_version imports
# it lazily so the catalog can build on the machinery of this module.


def unattended_profile_spec(point: tuple[float, float, float]) -> ProbeSpec:
    """Prepare G52's receipt against an explicitly supplied solved surface point.

    Use only with build 26.125 and a saved, solved control state. The session
    selects the upper-wing point from its control export, as RPT-075 describes.
    This spec is deliberately absent from the generic probe catalog: its
    geometry-dependent input must never be guessed. A nonempty file proves
    export completion only; inspection of its format and product acceptance
    remain separate, and the product stays disabled.

    Parameters
    ----------
    point : tuple of float
        Three finite reference-frame coordinates selected from the solved control.

    Returns
    -------
    ProbeSpec
        Unregistered, bounded probe for the 26.125 unattended-profile receipt.

    Raises
    ------
    QaEvidenceError
        If the point is invalid, or the generated target uses another build.
    """
    if len(point) != 3 or not all(math.isfinite(value) for value in point):
        raise QaEvidenceError("profile probe point requires three finite reference coordinates")

    def target(script: Script, workdir: Path) -> None:
        if script.version.canonical != "26.125":
            raise QaEvidenceError(
                "the unattended boundary-layer velocity-profile receipt is scoped to build "
                f"26.125, not {script.version.canonical}"
            )
        script.emit("EXPORT_BL_VELOCITY_PROFILE", 1, *point, workdir / "profile.txt")

    def observe(artifacts: ProbeArtifacts) -> str:
        path = artifacts.workdir / "profile.txt"
        size = path.stat().st_size if path.is_file() else 0
        return f"profile.txt: {size} bytes; format and physical interpretation not yet accepted"

    return ProbeSpec(
        command="EXPORT_BL_VELOCITY_PROFILE",
        build_target=target,
        requires=Requires.SIM,
        assert_effect=file_effect("profile.txt"),
        observe=observe,
        timeout_s=120.0,
        effect_note="a nonempty profile file and the after-target sentinel complete unattended",
    )
