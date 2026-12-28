"""Tier 1: probe generator and runner against a fake solver.

The fake interprets the rendered probe scripts (PRINT, EXPORT_LOG,
RUN_SCRIPT, STOP, CLOSE_FLIGHTSTREAM) so every classification path of
the harness is exercised without FlightStream: verified, aborted,
no-effect, log errors, halt semantics, timeouts, and the baseline
environment guard.
"""

from pathlib import Path

import pytest

from pyflightstream.qa import (
    PROBE_SPECS,
    ProbeEnvironmentError,
    ProbeOutcome,
    ProbeSpec,
    Requires,
    generate_probe_script,
    probe_version,
)

# Historical log-only evidence stays judged by the instrument that produced it.
from pyflightstream.qa.specs import HISTORICAL_PROBE_SPECS
from pyflightstream.run import ExecutionResult, LocalExecutor
from tests.tier1_offline._no_evidence import registry_without_version

PILOT = ["PRINT", "STOP", "RUN_SCRIPT"]


@pytest.mark.parametrize(
    "before, after, expected",
    [
        (None, b"other", None),
        (b"other", b"other", None),
        (b"PYFS_ACT_DOOMED", b"PYFS_ACT_DOOMED", False),
        (b"PYFS_ACT_DOOMED", b"other", True),
    ],
)
def test_p0430_f6_04_actuator_deletion_needs_before_control(tmp_path, before, after, expected):
    from types import SimpleNamespace

    if before is not None:
        (tmp_path / "state_before.fsm").write_bytes(before)
    (tmp_path / "state_after.fsm").write_bytes(after)
    (tmp_path / "saved.fsm").write_bytes(after)
    assert (
        PROBE_SPECS["DELETE_ACTUATOR"].assert_effect(SimpleNamespace(workdir=tmp_path)) is expected
    )


@pytest.mark.parametrize(
    "command",
    [
        "SET_CCS_TE_BLEND_LENGTH",
        "CCS_WING_MESH_SUBDIVISIONS",
        "NEW_CCS_WING_CONTROL_SURFACE",
        "SET_CAD_CREATE_SPLINE_SEGMENTS",
        "SET_CAD_CREATE_SPLINE_LOFT",
        "SET_CAD_CREATE_MERGE_TOLERANCE",
    ],
)
def test_p0430_f6_04_blend_lofts_export_before_invalidation(tmp_path, command):
    from pyflightstream.script import Script

    script = Script("26.125")
    spec = PROBE_SPECS[command]
    spec.prelude(script, tmp_path)
    spec.build_target(script, tmp_path)
    spec.epilogue(script, tmp_path)
    text = script.render()
    assert text.index("reference.obj") < text.index(command)
    assert "DELETE_SURFACES" in text
    assert text.index("reference.obj") < text.index("DELETE_SURFACES")
    assert text.index("DELETE_SURFACES") < text.index("PYFS_VARIANT")


def test_p0430_f6_04_registered_external_probe_uses_working_frame(tmp_path):
    script = generate_probe_script(
        PROBE_SPECS["SET_AEROELASTIC_STRUCTURAL_EXECUTION_COMMAND"], "26.125", tmp_path
    )
    text = script.render()
    assert "NEW_SURFACE_SECTION_DISTRIBUTION" in text
    # The section frame is the argument immediately following each creation command.
    lines = text.splitlines()
    frames = [
        lines[i + 1] for i, line in enumerate(lines) if line == "NEW_SURFACE_SECTION_DISTRIBUTION"
    ]
    assert frames and all(frame == "FRAME 1" for frame in frames)


def test_p0420_p2_1a_observer_header_without_samples_is_no_control(tmp_path):
    """A control name alone is not a nonempty observer signal."""
    from types import SimpleNamespace

    from pyflightstream.qa._spec_ccs_noise import _SIGNALS

    (tmp_path / _SIGNALS).write_text("Observer: PYFS_CTRL\n", encoding="utf-8")
    assert (
        PROBE_SPECS["DELETE_ALL_ACOUSTIC_OBSERVERS"].assert_effect(
            SimpleNamespace(workdir=tmp_path)
        )
        is None
    )


@pytest.mark.parametrize("name", ["vsection.vtk", "vsection_2.vtk"])
def test_p0420_p2_1a_empty_section_control_proves_no_deletion(tmp_path, name):
    """A surviving section must contain exported data, not just an empty file."""
    from types import SimpleNamespace

    (tmp_path / name).write_bytes(b"")
    assert (
        PROBE_SPECS["DELETE_VOLUME_SECTION"].assert_effect(SimpleNamespace(workdir=tmp_path))
        is None
    )


def test_p0420_p2_1a_vorticity_lift_name_probe_keeps_effect_unprobed(tmp_path):
    """The documented 26.125 spelling is probeable without guessing its effect."""
    assert "SET_VORTICITY_LIFT_MODEL" in PROBE_SPECS
    spec = PROBE_SPECS["SET_VORTICITY_LIFT_MODEL"]
    from pyflightstream.script import Script

    script = Script("26.125")
    spec.build_target(script, tmp_path)
    assert "SET_VORTICITY_LIFT_MODEL ENABLE" in script.render()
    assert spec.assert_effect(None) is None


def test_p0420_direct_unprobed_hotfix_does_not_inherit_verified():
    """P0420-P1-1b, FR-03: 26.122's own inconclusive run is not a verified run."""
    from pyflightstream.commands import CommandRegistry, Status
    from pyflightstream.versions import resolve

    evidence = CommandRegistry.load().commands["SET_INVISCID_LOADS"].evidence_in(resolve("26.122"))
    assert evidence.record.status is Status.DOCUMENTED
    assert not evidence.inherited


def test_x_f_0163_the_motion_start_time_entry_cites_its_storage_and_read_back():
    """X-F-0163 (L4, 26.124): the start time is stored and survives reopening, with its evidence."""
    from pyflightstream.commands import CommandRegistry
    from pyflightstream.versions import resolve

    entry = CommandRegistry.load().commands["SET_MOTION_START_TIME"]
    note = entry.evidence_in(resolve("26.124")).record.note
    assert note is not None
    assert "X-F-0163/analysis.json" in note and "survives NEW_SIMULATION, OPEN and SAVEAS" in note


def test_p0420_record_unprobed_build_keeps_manual_evidence_and_report(tmp_path):
    """P0420-P1-1b, FR-03: direct inconclusive evidence supersedes inherited verification."""
    import shutil

    import yaml

    from pyflightstream.commands import CommandEntry, Status
    from pyflightstream.qa import compat
    from pyflightstream.qa.errors import QaEvidenceError
    from pyflightstream.versions import resolve

    record = getattr(compat, "record_unprobed_build", None)
    assert callable(record), "an explicit supported route must record inconclusive build evidence"
    source = Path(__file__).resolve().parents[2]
    chapters = tmp_path / "commands"
    chapters.mkdir()
    for name in ("_meta.yaml", "solver_analysis.yaml"):
        shutil.copyfile(source / "src/pyflightstream/commands" / name, chapters / name)
    # The lane's live row may already carry the correction. This fixture
    # represents the inherited-only predecessor, without copying its output.
    chapter = chapters / "solver_analysis.yaml"
    text = chapter.read_text(encoding="utf-8")
    start = text.index("SET_INVISCID_LOADS:")
    end = text.index("SET_VORTICITY_LIFT_MODEL:", start)
    block = (
        "\n".join(
            line for line in text[start:end].splitlines() if not line.startswith('    "26.122":')
        )
        + "\n\n"
    )
    chapter.write_text(text[:start] + block + text[end:], encoding="utf-8")
    report = tmp_path / "reports/compat/CMP-26122_2026-08-11_full.yaml"
    report.parent.mkdir(parents=True)
    shutil.copyfile(source / "reports/compat" / report.name, report)
    before = chapter.read_bytes()
    with pytest.raises(QaEvidenceError, match="cite a page"):
        record(
            report,
            "SET_INVISCID_LOADS",
            manual_ref="FSM-26.120 p.351",
            repo_root=tmp_path,
            commands_dir=chapters,
        )
    assert chapter.read_bytes() == before
    record(
        report,
        "SET_INVISCID_LOADS",
        manual_ref="FSM-26.122 p.349",
        repo_root=tmp_path,
        commands_dir=chapters,
    )
    body = yaml.safe_load(chapter.read_text(encoding="utf-8"))["SET_INVISCID_LOADS"]
    entry = CommandEntry(name="SET_INVISCID_LOADS", chapter="solver_analysis.yaml", **body)
    evidence = entry.evidence_in(resolve("26.122"))
    assert not evidence.inherited
    assert evidence.record.status is Status.DOCUMENTED
    assert evidence.record.report == report.relative_to(tmp_path).as_posix()
    assert "unprobed" in evidence.record.note
    assert "FSM-26.122 p.349" in evidence.record.note
    before = chapter.read_bytes()
    with pytest.raises(QaEvidenceError, match="explicit"):
        record(
            report,
            "SET_INVISCID_LOADS",
            manual_ref="FSM-26.122 p.349",
            repo_root=tmp_path,
            commands_dir=chapters,
        )
    assert chapter.read_bytes() == before
    document = yaml.safe_load(report.read_text(encoding="utf-8"))
    document["commands"]["SET_INVISCID_LOADS"]["outcome"] = "verified"
    report.write_text(yaml.safe_dump(document), encoding="utf-8")
    with pytest.raises(QaEvidenceError, match="must record unprobed"):
        record(
            report,
            "SET_INVISCID_LOADS",
            manual_ref="FSM-26.122 p.349",
            repo_root=tmp_path,
            commands_dir=chapters,
        )
    assert chapter.read_bytes() == before


class FakeFlightStream:
    """Interprets probe scripts the way a healthy solver would.

    Failure modes are switched on per test: ``abort_on`` stops script
    processing at a command, ``ignore`` makes a command a silent no-op,
    ``mute_effects`` drops PYFS_EFFECT messages (a PRINT that does
    nothing), ``error_after_message`` logs an error line after a
    message, ``hang_on_message`` simulates a hang at a message,
    ``hang_on_halt`` leaves the hidden process idling after a halt, and
    ``dead`` simulates a solver that never starts (license failure).
    """

    def __init__(
        self,
        *,
        abort_on=None,
        ignore=(),
        mute_effects=False,
        error_after_message=None,
        hang_on_message=None,
        hang_on_halt=False,
        dead=False,
    ):
        self.abort_on = abort_on
        self.ignore = set(ignore)
        self.mute_effects = mute_effects
        self.error_after_message = error_after_message
        self.hang_on_message = hang_on_message
        self.hang_on_halt = hang_on_halt
        self.dead = dead
        self.log: list[str] = []

    def run_script(self, script_path, working_dir, timeout_s=None):
        if self.dead:
            return ExecutionResult(
                return_code=1,
                wall_time_s=0.01,
                timed_out=False,
                log_text="license checkout failed",
                stdout="",
                stderr="",
            )
        self.log = ["FlightStream version 26.1 build #0000000"]
        status = self._process_file(Path(script_path))
        if status == "hang" or (status == "halt" and self.hang_on_halt):
            return ExecutionResult(
                return_code=None,
                wall_time_s=float(timeout_s or 60.0),
                timed_out=True,
                log_text=None,
                stdout="",
                stderr="",
            )
        return ExecutionResult(
            return_code=0, wall_time_s=0.05, timed_out=False, log_text=None, stdout="", stderr=""
        )

    def _process_file(self, path):
        lines = path.read_text(encoding="utf-8").splitlines()
        index = 0
        while index < len(lines):
            line = lines[index].strip()
            index += 1
            if not line or line.startswith("#"):
                continue
            token = line.split()[0]
            if token == self.abort_on:
                return "abort"
            if token == "PRINT":
                message = line[len("PRINT ") :]
                if self.hang_on_message and self.hang_on_message in message:
                    return "hang"
                self._say(message)
                if self.error_after_message and self.error_after_message in message:
                    self.log.append("ERROR: unable to comply")
            elif token == "EXPORT_LOG":
                target = lines[index].strip()
                index += 1
                Path(target).write_text("\n".join(self.log) + "\n", encoding="utf-8")
                self.log.append(f"Log exported to: {target}")
            elif token == "RUN_SCRIPT":
                target = lines[index].strip()
                index += 1
                if "RUN_SCRIPT" not in self.ignore:
                    nested = self._process_file(Path(target))
                    if nested != "done":
                        return nested
            elif token == "STOP":
                if "STOP" not in self.ignore:
                    return "halt"
            elif token == "CLOSE_FLIGHTSTREAM":
                return "done"
        return "done"

    def _say(self, message):
        if self.mute_effects and "PYFS_EFFECT" in message:
            return
        self.log.append(message)


def run_pilot(tmp_path, executor, commands=PILOT):
    run = probe_version(
        "26.120", workroot=tmp_path / "probes", executor=executor, commands=commands
    )
    return {result.command: result for result in run.results}, run


def test_generated_script_wraps_target_between_sentinels(tmp_path):
    script = generate_probe_script(PROBE_SPECS["PRINT"], "26.120", tmp_path)
    text = script.render()
    assert not script.raw_flag
    lines = text.splitlines()
    begin = lines.index("PRINT PYFS_PROBE_BEGIN_PRINT")
    target = lines.index("PRINT PYFS_EFFECT_PRINT")
    end = lines.index("PRINT PYFS_PROBE_END_PRINT")
    assert begin < target < end
    assert "EXPORT_LOG" in lines[begin:target] and "EXPORT_LOG" in lines[end:]
    assert lines[-1] == "CLOSE_FLIGHTSTREAM" or lines[-2] == "CLOSE_FLIGHTSTREAM"


def test_p0420_p2_1a_duplicate_probe_registration_is_refused():
    """Registering PRINT twice must preserve the first command-effect specification."""
    import os
    import subprocess
    import sys

    code = """
import importlib
from pyflightstream.qa import specs
from pyflightstream.qa.errors import QaEvidenceError
original = specs.PROBE_SPECS['PRINT']
try:
    importlib.reload(specs)
except QaEvidenceError as error:
    assert 'PRINT' in str(error) and 'already' in str(error)
else:
    raise AssertionError('duplicate catalog import replaced registered probes')
assert specs.PROBE_SPECS['PRINT'] is original
"""
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, env=dict(os.environ)
    )
    assert result.returncode == 0, result.stderr


def test_p0420_p2_1a_probe_catalog_is_read_only():
    """The published catalog refuses replacement of a registered probe."""
    from types import MappingProxyType

    assert isinstance(PROBE_SPECS, MappingProxyType)
    with pytest.raises(TypeError):
        PROBE_SPECS["PRINT"] = PROBE_SPECS["PRINT"]


@pytest.mark.requirement("FR-1602")
def test_p0430_conflicting_probe_definitions_are_refused_before_the_solver_starts(tmp_path):
    """FR-1602: two definitions claiming one probe (a specification registered under a
    name that is not its command) are refused before the campaign starts the solver."""
    from pyflightstream.qa.errors import QaEvidenceError

    executor = FakeFlightStream()
    started = []
    solve = executor.run_script

    def record(*args, **kwargs):
        started.append(args)
        return solve(*args, **kwargs)

    executor.run_script = record
    with pytest.raises(QaEvidenceError, match=r"registered as STOP defines the effect of PRINT"):
        probe_version(
            "26.120",
            workroot=tmp_path / "probes",
            executor=executor,
            commands=["PRINT", "STOP"],
            specs={"PRINT": PROBE_SPECS["PRINT"], "STOP": PROBE_SPECS["PRINT"]},
        )
    assert started == [], "no solver invocation before the refusal"
    assert not (tmp_path / "probes").exists()


@pytest.mark.parametrize(
    "before,after,expected",
    [
        (150000, 90000, True),
        (150000, 150000, False),
        (150000, 160000, False),
        (90000, 90000, None),
        (None, 90000, None),
        (150000, None, None),
    ],
)
def test_p0420_p2_1a_new_simulation_needs_a_measured_change(tmp_path, before, after, expected):
    """An already small save cannot prove NEW_SIMULATION; compare bracketed states."""
    from tests.tier1_offline._p0340_probe_support import artifacts_in

    for name, size in (("state_before.fsm", before), ("state_after.fsm", after)):
        if size is not None:
            (tmp_path / name).write_bytes(b"x" * size)
    # The previous instrument used only this absolute-size artifact.
    if after is not None:
        (tmp_path / "after_new.fsm").write_bytes(b"x" * after)
    spec = PROBE_SPECS["NEW_SIMULATION"]
    assert spec.assert_effect(artifacts_in(tmp_path)) is expected
    assert spec.save_state


@pytest.mark.parametrize("tier", [False, True])
def test_p0420_p2_1a_broken_support_does_not_abort_campaign(tmp_path, tier):
    """A broken support command leaves its target unjudged and other probes runnable."""
    from pyflightstream.commands import CommandRegistry, VersionStatus
    from pyflightstream.script import BrokenCommandError

    def refuses(*args, **kwargs):
        raise BrokenCommandError("BROKEN_SUPPORT is broken; choose a supported build")

    fsm = tmp_path / "model.fsm"
    fsm.write_text("offline", encoding="utf-8")
    spec = ProbeSpec(
        command="RUN_SCRIPT",
        build_target=refuses,
        assert_effect=lambda a: True,
        requires=Requires.SIM if tier else Requires.NONE,
    )
    commands = dict(CommandRegistry.load().commands)
    if tier:
        commands["OPEN"] = commands["OPEN"].model_copy(
            update={"versions": {"26.120": VersionStatus(status="broken", report="offline.yaml")}}
        )
    result = probe_version(
        "26.120",
        workroot=tmp_path / "run",
        executor=FakeFlightStream(),
        commands=["PRINT", "RUN_SCRIPT"],
        specs={"PRINT": PROBE_SPECS["PRINT"], "RUN_SCRIPT": spec},
        fsm=fsm,
        registry=CommandRegistry(commands),
    )
    by_name = {r.command: r for r in result.results}
    assert by_name["PRINT"].outcome is ProbeOutcome.VERIFIED
    assert by_name["RUN_SCRIPT"].outcome is ProbeOutcome.UNPROBED
    assert ("OPEN" if tier else "BROKEN_SUPPORT") in by_name["RUN_SCRIPT"].detail


#: What the executor appends to stderr when it stops a solver over its
#: licence error dialog, as measured on a build whose licence had expired
#: (the L4 batch of 2026-10-21): the dialog title, its button, its text.
#: No checkout line is printed and no script line runs; return code 1.
_MEASURED_LICENCE_DIALOG = (
    "\n2026-10-21T12:46:15+00:00 solver modal/error detected pid=17156; "
    "terminating this owned solver process without clicking its dialog.\n"
    "FlightStream License Error\n"
    "OK\n"
    "License has expired. Contact Altair for assistance.\n"
)


@pytest.mark.requirement("FR-3223")
@pytest.mark.parametrize("baseline", [False, True])
def test_p0430_a_licence_error_dialog_is_unprobed_licence_denied_with_its_log(tmp_path, baseline):
    """The measured refusal of an expired licence is unprobed, never broken.

    The solver raises a "FlightStream License Error" dialog before any
    script line runs, so neither sentinel is printed and the return code
    is 1, which the generic reading would call an abort. The probe records
    it unprobed with reason licence-denied and keeps the dialog lines as
    the refusal log; a refusal on the target keeps the baseline's evidence
    (the solver identity it read), and a refusal on the baseline judges
    nothing.
    """

    class Expired(FakeFlightStream):
        def run_script(self, script_path, working_dir, timeout_s=None):
            if baseline or Path(working_dir).name == "PRINT":
                return ExecutionResult(
                    return_code=1,
                    wall_time_s=2.1,
                    timed_out=False,
                    log_text=None,
                    stdout="",
                    stderr=_MEASURED_LICENCE_DIALOG,
                )
            return super().run_script(script_path, working_dir, timeout_s)

    run = probe_version("26.124", workroot=tmp_path, executor=Expired(), commands=["PRINT"])
    result = next(r for r in run.results if r.command == "PRINT")
    assert result.outcome is ProbeOutcome.UNPROBED
    assert result.detail.startswith("licence-denied")
    if baseline:
        assert run.solver_identity == ()
    else:
        assert "License has expired. Contact Altair for assistance." in result.log_errors
        assert "FlightStream License Error" in result.log_errors
        assert result.return_code == 1
        assert any("build" in line for line in run.solver_identity), (
            "a refusal on the target dropped the baseline's evidence"
        )


@pytest.mark.parametrize("baseline", [False, True])
def test_p0420_p2_1a_licence_refusal_is_unprobed(tmp_path, baseline):
    """Refusal text is inferred from the checkout format, not observed.

    The fixture is the measured L0 log with EDU Success! changed to Not available.;
    NULs are removed and the local script path is scrubbed. No refusal was provoked.
    """
    text = (Path(__file__).parent / "fixtures/p0420/licence-inferred.txt").read_text(
        encoding="utf-8"
    )

    class Checkout(FakeFlightStream):
        def run_script(self, script_path, working_dir, timeout_s=None):
            if baseline or Path(working_dir).name == "PRINT":
                return ExecutionResult(
                    return_code=0,
                    wall_time_s=0.01,
                    timed_out=False,
                    log_text=text,
                    stdout="",
                    stderr="",
                )
            return super().run_script(script_path, working_dir, timeout_s)

    try:
        run = probe_version("26.124", workroot=tmp_path, executor=Checkout(), commands=["PRINT"])
    except ProbeEnvironmentError as error:
        pytest.fail(f"licence refusal must produce an unprobed result: {error}")
    result = next(r for r in run.results if r.command == "PRINT")
    assert result.outcome is ProbeOutcome.UNPROBED
    assert result.detail.startswith("licence-denied")


@pytest.mark.parametrize(
    "checkout,expected",
    [
        ("Checking out Altair units...Not available.", True),
        ("Attempting EDU feature checkout...Success!", False),
        ("Error loading input file", False),
        (
            "Checking out Altair units...Not available.\n"
            "Attempting EDU feature checkout...Success!",
            False,
        ),
        ("PYFS_PROBE_BEGIN_PRINT\nChecking out Altair units...Not available.", False),
    ],
)
def test_p0420_p2_1a_checkout_controls_keep_other_failure_classes(tmp_path, checkout, expected):
    """Successful fallback and non-checkout failures do not become licence denial."""
    from dataclasses import replace

    class Checkout(FakeFlightStream):
        def run_script(self, script_path, working_dir, timeout_s=None):
            result = super().run_script(script_path, working_dir, timeout_s)
            return replace(result, stdout=checkout) if Path(working_dir).name == "PRINT" else result

    run = probe_version("26.124", workroot=tmp_path, executor=Checkout(), commands=["PRINT"])
    result = next(r for r in run.results if r.command == "PRINT")
    assert result.detail.startswith("licence-denied") is expected


def test_probe_spec_requires_an_effect_assertion():
    with pytest.raises(ValueError, match="runs but does nothing"):
        ProbeSpec(command="STOP", build_target=lambda script, workdir: None)


def test_pilot_family_verified_on_a_healthy_solver(tmp_path):
    results, run = run_pilot(tmp_path, FakeFlightStream())
    for name in PILOT:
        assert results[name].outcome is ProbeOutcome.VERIFIED, results[name].detail
    counts = run.outcome_counts()
    assert counts["verified"] == 3 and counts["broken"] == 0
    assert counts["unprobed"] == len(run.results) - 3
    assert results["OPEN"].detail == "not probed in this run"
    assert any("build" in line for line in run.solver_identity)
    assert results["PRINT"].script_sha256 and results["PRINT"].sentinel_after


def test_aborting_command_is_broken(tmp_path):
    results, _ = run_pilot(tmp_path, FakeFlightStream(abort_on="RUN_SCRIPT"))
    result = results["RUN_SCRIPT"]
    assert result.outcome is ProbeOutcome.BROKEN
    assert "aborted" in result.detail
    assert result.sentinel_before and not result.sentinel_after


def test_command_without_observable_effect_is_broken(tmp_path):
    results, _ = run_pilot(tmp_path, FakeFlightStream(mute_effects=True))
    result = results["PRINT"]
    assert result.outcome is ProbeOutcome.BROKEN
    assert result.effect is False
    assert "effect was not observed" in result.detail


def test_error_between_the_sentinels_is_broken(tmp_path):
    fake = FakeFlightStream(error_after_message="PYFS_EFFECT_PRINT")
    results, _ = run_pilot(tmp_path, fake, commands=["PRINT"])
    result = results["PRINT"]
    assert result.outcome is ProbeOutcome.BROKEN
    assert result.log_errors and "unable to comply" in result.log_errors[0]


def test_stop_that_does_not_halt_is_broken(tmp_path):
    results, _ = run_pilot(tmp_path, FakeFlightStream(ignore={"STOP"}))
    result = results["STOP"]
    assert result.outcome is ProbeOutcome.BROKEN
    assert "expected to halt" in result.detail


def test_halt_with_an_idling_killed_process_is_still_verified(tmp_path):
    results, _ = run_pilot(tmp_path, FakeFlightStream(hang_on_halt=True))
    result = results["STOP"]
    assert result.outcome is ProbeOutcome.VERIFIED
    assert "killed at the timeout" in result.detail


def test_timeout_outside_a_halt_is_inconclusive_not_broken(tmp_path):
    fake = FakeFlightStream(hang_on_message="PYFS_EFFECT_PRINT")
    results, _ = run_pilot(tmp_path, fake, commands=["PRINT"])
    result = results["PRINT"]
    assert result.outcome is ProbeOutcome.UNPROBED
    assert "timed out" in result.detail


def test_dead_solver_aborts_the_run_with_an_environment_error(tmp_path):
    with pytest.raises(ProbeEnvironmentError, match="baseline probe failed"):
        run_pilot(tmp_path, FakeFlightStream(dead=True))


def test_unknown_requested_command_is_refused(tmp_path):
    with pytest.raises(ValueError, match="NOT_A_COMMAND"):
        run_pilot(tmp_path, FakeFlightStream(), commands=["NOT_A_COMMAND"])


def test_foreign_probe_directory_is_refused_not_wiped(tmp_path):
    foreign = tmp_path / "probes" / "PRINT"
    foreign.mkdir(parents=True)
    (foreign / "keep_me.txt").write_text("not a probe artifact", encoding="utf-8")
    with pytest.raises(ProbeEnvironmentError, match="refusing to wipe"):
        run_pilot(tmp_path, FakeFlightStream(), commands=["PRINT"])
    assert (foreign / "keep_me.txt").exists()


def test_every_catalog_spec_builds_a_validated_script(tmp_path):
    """On 26.120, or on 26.124 for a command 26.120 does not carry: the wake-edge
    import is documented from 26.122 on and its probe is built for the 26.124
    grammar, the one build it was run on (RPT-061)."""
    from pyflightstream.commands import CommandRegistry

    fsm = tmp_path / "dummy.fsm"
    flagship = CommandRegistry.load().for_version("26.120")
    for spec in PROBE_SPECS.values():
        workdir = tmp_path / spec.command
        workdir.mkdir()
        version = "26.120" if spec.command in flagship else "26.124"
        if spec.build_target.__module__.endswith("._spec_0460_marking"):
            version = "26.124"  # Saved layouts are measured only on 26.124/26.125.
        if spec.command not in CommandRegistry.load().for_version(version):
            # A command the 26.125 manual documents first (FR-423) is built on 26.125;
            # a command the manual dropped at 26.12 (VOLUME_SECTION_BOUNDARY_LAYER,
            # FR-334) on the last build whose database holds it.
            in_26125 = spec.command in CommandRegistry.load().for_version("26.125")
            version = "26.125" if in_26125 else "26.101"
        if spec.command not in CommandRegistry.load().for_version(version):
            # A name measured refused on the builds above (the FSI motion pair
            # and the Valarezo erase, PFS-2135.061, RPT-166) is built on a build
            # whose row still documents it; one refused on every build that
            # records it has no build to render on.
            versions = CommandRegistry.load().commands[spec.command].versions
            carrying = [v for v, row in versions.items() if row.status != "removed"]
            if not carrying:
                continue
            version = carrying[-1]
        script = generate_probe_script(spec, version, workdir, fsm=fsm)
        assert not script.raw_flag, spec.command
        text = script.render()
        assert f"PYFS_PROBE_BEGIN_{spec.command}" in text


def test_tiered_spec_without_fsm_is_unprobed(tmp_path):
    results, _ = run_pilot(tmp_path, FakeFlightStream(), commands=["SOLVER_SET_AOA"])
    result = results["SOLVER_SET_AOA"]
    assert result.outcome is ProbeOutcome.UNPROBED
    assert "--fsm" in result.detail


def test_failed_tier_baseline_downgrades_to_unprobed(tmp_path):
    fsm = tmp_path / "model.fsm"
    fsm.write_text("fake simulation", encoding="utf-8")
    # The fake aborts on OPEN, so every tier prelude fails its baseline.
    run = probe_version(
        "26.120",
        workroot=tmp_path / "probes",
        executor=FakeFlightStream(abort_on="OPEN"),
        commands=["SOLVER_SET_AOA"],
        fsm=fsm,
    )
    results = {result.command: result for result in run.results}
    result = results["SOLVER_SET_AOA"]
    assert result.outcome is ProbeOutcome.UNPROBED
    assert "prelude tier failed its baseline" in result.detail


def test_unobservable_effect_is_unprobed_not_broken(tmp_path):
    spec = ProbeSpec(
        command="PRINT",
        build_target=lambda script, workdir: script.emit("PRINT", "PYFS_EFFECT_PRINT"),
        assert_effect=lambda artifacts: None,
        effect_note="nothing observes this",
    )
    run = probe_version(
        "26.120",
        workroot=tmp_path / "probes",
        executor=FakeFlightStream(),
        commands=["PRINT"],
        specs={"PRINT": spec},
    )
    result = {r.command: r for r in run.results}["PRINT"]
    assert result.outcome is ProbeOutcome.UNPROBED
    assert "not observable" in result.detail


def test_after_log_is_exported_before_the_epilogue(tmp_path):
    # Abort attribution: an epilogue instrument that aborts must never
    # be blamed on the target, so log_after is exported first.
    spec = PROBE_SPECS["DELETE_VOLUME_SECTION"]
    lines = (
        generate_probe_script(spec, "26.120", tmp_path, fsm=tmp_path / "dummy.fsm")
        .render()
        .splitlines()
    )
    after_at = next(i for i, line in enumerate(lines) if line.endswith("log_after.txt"))
    epilogue_at = next(
        i for i, line in enumerate(lines) if line.startswith("EXPORT_VOLUME_SECTION_VTK")
    )
    final_at = next(i for i, line in enumerate(lines) if line.endswith("log_final.txt"))
    assert after_at < epilogue_at < final_at


def test_f550_the_delete_probe_exports_the_survivor_by_its_new_index(tmp_path):
    """F-550 (L4, 26.124): after a delete the survivor is index 1; exporting index 2 aborts."""
    spec = PROBE_SPECS["DELETE_VOLUME_SECTION"]
    lines = (
        generate_probe_script(spec, "26.124", tmp_path, fsm=tmp_path / "dummy.fsm")
        .render()
        .splitlines()
    )
    target_at = lines.index("DELETE_VOLUME_SECTION 1")
    after = [line for line in lines[target_at:] if line.startswith("EXPORT_VOLUME_SECTION_VTK")]
    assert len(after) == 1 and after[0].split()[1] == "1", after


@pytest.mark.parametrize("name", ["CDo", "CDv"])
def test_f563_the_inviscid_probe_reads_the_viscous_column_named_on_each_build(tmp_path, name):
    """F-563 (L4, 26.124 CDo, 26.125 CDv): field 6 is the viscous drag once the header says so."""
    from types import SimpleNamespace

    def sheet(column, value):
        fields = ["B", "+0.01", "+0.0", "+0.2", "+0.2", "+0.01", value, "0", "0", "0"]
        return f"Surface, Cx, Cy, Cz, CL, CDi, {column}, CMx, CMy, CMz\n{','.join(fields)}\n"

    spec = PROBE_SPECS["SET_INVISCID_LOADS"]
    artifacts = SimpleNamespace(workdir=tmp_path)
    path = tmp_path / "loads_inviscid.txt"
    path.write_text(sheet(name, "+0.0000000"), encoding="utf-8")
    assert spec.assert_effect(artifacts) is True
    path.write_text(sheet(name, "+0.0321883"), encoding="utf-8")
    assert spec.assert_effect(artifacts) is False
    path.write_text(sheet("CMx", "+0.0000000"), encoding="utf-8")
    assert spec.assert_effect(artifacts) is None, "field 6 is not a viscous drag column"


def test_early_prelude_lands_between_open_and_setup(tmp_path):
    spec = PROBE_SPECS["SET_SOLVER_ANALYSIS_LOADS_FRAME"]
    # SOLVER AND NOT SOLUTION since 0.27.0 (B05): the loads frame is an init
    # command on the evidence of RPT-064, so the solution tier, which ends at
    # START_SOLVER, would put the target where the phase guard refuses it.
    assert spec.requires is Requires.SOLVER
    script = generate_probe_script(spec, "26.120", tmp_path, fsm=tmp_path / "dummy.fsm")
    lines = script.render().splitlines()
    open_at = lines.index("OPEN")
    create_at = lines.index("CREATE_NEW_COORDINATE_SYSTEM")
    target_at = lines.index("SET_SOLVER_ANALYSIS_LOADS_FRAME 2")
    start_at = lines.index("START_SOLVER")
    sheet_at = lines.index("EXPORT_PROBE_POINTS")
    assert open_at < create_at < lines.index("INITIALIZE_SOLVER") < target_at < start_at, (
        "the frame is probed where a workflow emits it: initialised, not yet started"
    )
    assert start_at < sheet_at, (
        "the sheet is exported after the solve, so it says whether the frame survived it"
    )


# --- the saved-state instrument ----------------------------------------------
#
# Every defect this instrument has had was found by reading a diff by
# hand, never by the suite, and each one wrote FALSE EVIDENCE: three
# marked a working command broken, and one marked a command that did
# nothing verified. The four tests below are those four defects, pinned.


def _state(tmp_path, before: str | None, after: str | None):
    """A ProbeArtifacts over a workdir holding whichever states are given."""
    from pyflightstream.qa.probes import ProbeArtifacts
    from pyflightstream.run import ExecutionResult

    if before is not None:
        (tmp_path / "state_before.fsm").write_text(before, encoding="utf-8")
    if after is not None:
        (tmp_path / "state_after.fsm").write_text(after, encoding="utf-8")
    return ProbeArtifacts(
        workdir=tmp_path,
        log_before="",
        log_after="",
        begin_marker="B",
        end_marker="E",
        execution=ExecutionResult(
            return_code=0, wall_time_s=0.05, timed_out=False, log_text=None, stdout="", stderr=""
        ),
    )


# One pair of states, carrying both traps at once, because both defects
# came from the same wrong idea about this format. Exactly one line
# moves, from 0 to 37. The gained value 37 already sits on an UNCHANGED
# line, and the departing value 0 sits on another, so the SET of lines is
# byte-identical before and after while the files are not.
_BEFORE = "0\n37\nnaca0012\n0\n1\n37\n"
_AFTER = "0\n37\nnaca0012\n37\n1\n37\n"


def test_a_value_on_a_changed_line_is_found_even_when_it_occurs_elsewhere(tmp_path):
    """Defect 1: searching the WHOLE after-state and the whole before-state.

    SET_SOLVER_CONVERGENCE_ITERATIONS wrote 37 and was recorded BROKEN,
    because 37 also sat innocently in the before-state, so the
    already-present rule fired. The question is about the changed lines
    and nothing else.
    """
    from pyflightstream.qa.probes import fsm_gained

    assert fsm_gained("37")(_state(tmp_path, _BEFORE, _AFTER)) is True


def test_a_changed_line_of_short_tokens_is_not_read_as_a_set(tmp_path):
    """Defect 2: comparing SETS of lines on a positional format.

    SET_VISCOUS_EXCLUDED_BOUNDARIES and SET_VORTICITY_DRAG_BOUNDARIES
    were recorded BROKEN with a three-line diff, because their changed
    lines carry tokens that occur a hundred times elsewhere, so the set
    of lines was identical before and after.
    """
    from pyflightstream.qa.probes import _added_lines, fsm_changed

    assert _added_lines(_BEFORE, _AFTER) == ["37"]
    assert set(_AFTER.splitlines()) == set(_BEFORE.splitlines()), (
        "the fixture must reproduce the trap: identical SETS, different files"
    )
    assert fsm_changed()(_state(tmp_path, _BEFORE, _AFTER)) is True


def test_a_missing_before_state_is_never_evidence(tmp_path):
    """Defect 4, and the only one that wrote a false VERIFIED.

    A missing before-state read as the empty string makes every line of
    the after-state look changed, so both assertions passed on a command
    that did nothing, and apply-compat promotes that. A false positive
    is worse than a false negative here because nothing downstream
    re-reads it.
    """
    from pyflightstream.qa.probes import fsm_changed, fsm_gained

    only_after = _state(tmp_path, None, _AFTER)
    assert fsm_gained("37")(only_after) is False
    assert fsm_changed()(only_after) is False
    assert fsm_gained("37", strict=False)(only_after) is None
    assert fsm_changed(strict=False)(only_after) is None


def test_a_state_that_did_not_move_is_broken_not_verified(tmp_path):
    """The no-op reading, which is what `broken` means in this harness."""
    from pyflightstream.qa.probes import fsm_changed, fsm_gained

    unchanged = _state(tmp_path, _BEFORE, _BEFORE)
    assert fsm_changed()(unchanged) is False
    assert fsm_gained("37")(unchanged) is False


def test_a_value_is_matched_in_the_form_the_file_stores_it(tmp_path):
    """The file writes 0.98765 as 9.87650000000000028E-01.

    Searching for the literal the script passed finds nothing, so the
    renderings are what make the instrument work at all.
    """
    from pyflightstream.qa.probes import fsm_gained

    before = "1\n 1.00000000000000000E+00\n2\n"
    after = "1\n 9.87650000000000028E-01\n2\n"
    assert fsm_gained("0.98765")(_state(tmp_path, before, after)) is True
    assert fsm_gained("0.12345")(_state(tmp_path, before, after)) is False


def test_fsm_gained_refuses_to_assert_nothing():
    """With no token, `all()` is vacuously true and the report still reads
    that the distinctive value was observed."""
    import pytest as _pytest

    from pyflightstream.qa.errors import QaEvidenceError
    from pyflightstream.qa.probes import fsm_gained

    with _pytest.raises(QaEvidenceError, match="at least one distinctive value"):
        fsm_gained()


def test_the_saved_state_pair_brackets_the_target_from_outside_the_sentinels():
    """An instrument failure must not be recorded against the target.

    SAVEAS can fail for reasons that have nothing to do with the command
    under test, and inside the sentinels that failure lands in
    `target_region()` and records the target BROKEN, which makes the
    emitter refuse it for every user. This is the rule the `epilogue`
    field already states and that `save_state` did not follow when it
    was written.
    """
    from pathlib import Path

    from pyflightstream.qa.probes import generate_probe_script
    from pyflightstream.qa.specs import PROBE_SPECS

    rendered = generate_probe_script(
        PROBE_SPECS["SOLVER_MINIMUM_CP"],
        version="26.121",
        workdir=Path("wd"),
        fsm=Path("x.fsm"),
    ).render()
    lines = rendered.splitlines()
    saves = [i for i, line in enumerate(lines) if line.startswith("SAVEAS")]
    begin = next(i for i, line in enumerate(lines) if "PYFS_PROBE_BEGIN" in line)
    end = next(i for i, line in enumerate(lines) if "PYFS_PROBE_END" in line)
    assert len(saves) == 2, rendered
    assert saves[0] < begin, "the before-save must not sit inside the target region"
    assert saves[1] > end, "the after-save must not sit inside the target region"


def test_the_axis_probe_passes_a_unit_vector_so_the_value_asserted_is_the_value_stored():
    """Defect 3: the solver NORMALISES a direction whatever the flag says.

    The probe first passed 0.61234, 0.79012 with the normalise flag
    FALSE and the file stored that vector divided by its magnitude, so
    the assertion looked for a value the solver had never written and
    recorded the command broken. A unit vector removes the difference.
    Pinned numerically because a later edit to those numbers would
    reintroduce it, and the fix is otherwise held only by a note.
    """
    import math

    from pyflightstream.qa.specs import PROBE_SPECS
    from pyflightstream.script import Script

    script = Script(version="26.121")
    script.emit("CREATE_NEW_COORDINATE_SYSTEM")
    PROBE_SPECS["SET_COORDINATE_SYSTEM_AXIS"].build_target(script, None)
    axis = script.render().strip().splitlines()[-1].split()
    x, y, z = (float(value) for value in axis[3:6])
    assert math.isclose(math.sqrt(x * x + y * y + z * z), 1.0, rel_tol=1e-12), (
        f"the probe passes {x}, {y}, {z}, which the solver will normalise, so the "
        "value the assertion looks for is not the value the file stores (RPT-020)"
    )


def test_an_empty_before_state_is_the_same_non_evidence_as_a_missing_one(tmp_path):
    """The door beside defect 4, which the first repair left open.

    The repair tested `is None`, the reader's answer for an ABSENT file.
    A SAVEAS that failed after creating its file, or was interrupted
    mid-write, leaves a ZERO-BYTE state that reads as the empty string,
    and every line of the after-state then looks changed: the same false
    VERIFIED through the other door, with the suite green.
    """
    from pyflightstream.qa.probes import fsm_changed, fsm_gained

    empty_before = _state(tmp_path, "", _AFTER)
    assert fsm_gained("37")(empty_before) is False
    assert fsm_gained("naca0012")(empty_before) is False, (
        "naca0012 was in the file BEFORE the target ran; an empty before-state is "
        "what makes it look gained"
    )
    assert fsm_changed()(empty_before) is False
    assert fsm_gained("37", strict=False)(empty_before) is None
    assert fsm_changed(strict=False)(empty_before) is None


# A file of realistic size, because difflib changes behaviour at 200
# elements and every real saved simulation is far past that. Built from
# a small repeating vocabulary so most lines are POPULAR, which is the
# condition difflib's autojunk heuristic keys on.
def _large_pair(changed_to: str) -> tuple[str, str]:
    """Return (before, after) of 300 lines differing on exactly one."""
    vocabulary = ["0", "1", "2", "T", "F", "0.0", "1.0", "naca0012"]
    lines = [vocabulary[index % len(vocabulary)] for index in range(300)]
    before = list(lines)
    after = list(lines)
    before[150] = "0.11111"
    after[150] = changed_to
    return "\n".join(before) + "\n", "\n".join(after) + "\n"


def test_the_diff_reads_a_realistic_file_and_not_only_a_toy_one(tmp_path):
    """difflib marks popular lines junk above 200 elements, and .fsm files are big.

    The small fixture above pins the SET reading and pins nothing about
    size: the earlier `ndiff` implementation returns the same answer on
    six lines and a different one on three hundred, because `ndiff`
    leaves autojunk ON and every short token in a saved simulation is
    popular. Junk lines stop matching, whole blocks get reported as
    replaced, and lines the target never touched land in the added set.
    """
    from pyflightstream.qa.probes import _added_lines, fsm_gained

    before, after = _large_pair("8.76539999999999986E-01")
    assert _added_lines(before, after) == ["8.76539999999999986E-01"], (
        "exactly one line moved, so exactly one line is added; anything more means "
        "popular lines are being reported as changed"
    )
    artifacts = _state(tmp_path, before, after)
    assert fsm_gained("0.87654")(artifacts) is True
    # And the reading that a looser diff gets wrong: a value sitting only
    # on lines the target never touched was not gained by it.
    assert fsm_gained("naca0012")(artifacts) is False, (
        "naca0012 occurs on 37 unchanged lines and on no changed one; reporting it "
        "gained is the false VERIFIED a junk-tolerant diff produces at this size"
    )


def test_a_distinctive_value_is_found_whatever_the_diff_algorithm_does(tmp_path):
    """The property the eighteen saved-state verifications rest on.

    Those runs were made on 2026-08-08 with `_added_lines` implemented
    over `difflib.ndiff`, and the release review replaced it. Re-running
    them needs the licensed solver, so what makes the committed statuses
    trustworthy without a re-run is that the correction CANNOT flip a
    verdict in the unsafe direction, and this is that argument made
    mechanical rather than asserted in a report.

    A token absent from the before-state and present in the after-state
    is on a line no diff algorithm can match to a before-line, so every
    correct diff puts it in the added set. The two implementations can
    only disagree about POPULAR lines, which is exactly what autojunk
    keys on, and a popular line carries no distinctive value by
    definition: `fsm_gained` refuses an empty token list and its
    docstring requires values no default produces. So the change removes
    false positives and cannot create false negatives for any token the
    function is allowed to be asked about.
    """
    from pyflightstream.qa.probes import _added_lines, fsm_gained

    for distinctive in ("8.76539999999999986E-01", "2.52735905991766747E+05", "37.125"):
        before, after = _large_pair(distinctive)
        assert distinctive not in before, "the fixture must make the token genuinely new"
        assert distinctive in _added_lines(before, after), (
            f"{distinctive} is present after and absent before, so it cannot sit on a "
            "line matched to the before-state; a diff that misses it is wrong"
        )
        assert fsm_gained(distinctive)(_state(tmp_path, before, after)) is True


# ---------------------------------------------------------------------
# Registering a build before it has any command rows (v0.6.0).
#
# This whole path shipped unguarded and produced the seven committed
# identity reports, so every registered build number came through code
# nothing in tier 1 exercised. A QA pass measured that and these close
# it. The fake above reads EXPORT_LOG's target from the FOLLOWING line,
# which is the property that makes the second test able to fail: the
# first version of the borrowed baseline wrote that filename inline, the
# real 25.0 solver read the next command as the filename, and the run
# hung with the command to close it eaten.
# ---------------------------------------------------------------------


def test_a_build_with_no_command_rows_still_gets_a_baseline(tmp_path):
    """A build with no rows must still be identifiable.

    Registering a build precedes probing it, so the first run against a
    new build has no rows to build its instruments from. Refusing there
    would make the build's own build number unobtainable, since the
    registry admits one only from a report and a report needs a run.

    25.000 was that build for one day and is not any more: its own
    manual edition was read on 2026-08-10 and it records 241 commands,
    the three probe instruments among them. So the state is made rather
    than found, which also keeps the test true of the NEXT build
    registered rather than of one particular one.
    """
    empty = registry_without_version("25.000")
    run = probe_version(
        "25.000",
        workroot=tmp_path / "probes",
        executor=FakeFlightStream(),
        commands=[],
        registry=empty,
    )
    assert run.solver_identity, "the baseline ran but captured no identity line"
    assert run.results == (), "identity-only judged a command"


def test_the_borrowed_baseline_puts_the_export_filename_on_its_own_line(tmp_path):
    """The grammar is borrowed from the database, never written by hand.

    EXPORT_LOG is `param_lines`: the filename goes on the line after the
    command. Written inline, the solver reads the NEXT COMMAND as the
    filename, exports the log into a file named after it, and then never
    closes because the closing command has been eaten. That is what the
    first version of this fallback did, and it cost a day of diagnosis
    pointed at a licence server.
    """
    empty = registry_without_version("25.000")
    probe_version(
        "25.000",
        workroot=tmp_path / "probes",
        executor=FakeFlightStream(),
        commands=[],
        registry=empty,
    )

    # The SCRIPT, not the log it exports: the exported log also carries
    # the sentinel, and matching on the sentinel alone picks it up.
    scripts = sorted((tmp_path / "probes").rglob("probe_script.txt"))
    baselines = [p for p in scripts if "PYFS_BASELINE_ALIVE" in p.read_text(encoding="utf-8")]
    assert baselines, f"no baseline script written; found {[p.name for p in scripts]}"

    lines = [
        line.strip()
        for line in baselines[0].read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    export = lines.index("EXPORT_LOG")
    assert lines[export] == "EXPORT_LOG", "the filename is on the command's own line"
    assert lines[export + 1] != "CLOSE_FLIGHTSTREAM", (
        "the line after EXPORT_LOG is the next command, so the solver would read that "
        "command as the export filename"
    )
    assert lines[export + 1].lower().endswith(".txt")
    assert "CLOSE_FLIGHTSTREAM" in lines[export + 1 :]


def test_the_donor_is_the_newest_build_that_records_every_instrument():
    """Newest, so a borrowed grammar is the most recent statement of it."""
    from pyflightstream.commands import CommandRegistry
    from pyflightstream.qa.probes import _newest_build_recording
    from pyflightstream.versions import known_versions

    registry = CommandRegistry.load()
    donor = _newest_build_recording(registry, ("PRINT", "EXPORT_LOG", "CLOSE_FLIGHTSTREAM"))
    assert donor is not None
    recording = [
        version
        for version in known_versions()
        if all(
            name in registry.for_version(version.canonical)
            for name in ("PRINT", "EXPORT_LOG", "CLOSE_FLIGHTSTREAM")
        )
    ]
    assert recording, "no build records the instruments; the fallback would refuse"
    assert donor.canonical == recording[-1].canonical


def test_no_donor_at_all_is_refused_rather_than_guessed():
    """With nothing to borrow from, the baseline cannot be built.

    Named because the alternative is worse than a refusal: writing the
    three instruments by hand is exactly what produced the defect this
    fallback exists to prevent.
    """
    from pyflightstream.commands import CommandRegistry
    from pyflightstream.qa.probes import _newest_build_recording

    registry = CommandRegistry.load()
    assert _newest_build_recording(registry, ("NO_SUCH_COMMAND_AT_ALL",)) is None


def test_commands_none_and_commands_empty_mean_opposite_things(tmp_path):
    """One character apart in a caller, and inverted in meaning.

    `commands=None` is every command with a probe spec; `commands=[]` is
    none of them, the baseline alone, which is what --identity-only
    passes. A caller that confuses them either spends a licensed run on
    the whole suite or judges nothing while believing it swept.
    """
    everything = probe_version(
        "26.120", workroot=tmp_path / "all", executor=FakeFlightStream(), commands=None
    )
    nothing = probe_version(
        "26.120", workroot=tmp_path / "none", executor=FakeFlightStream(), commands=[]
    )
    judged = {ProbeOutcome.VERIFIED, ProbeOutcome.BROKEN}
    assert any(r.outcome in judged for r in everything.results), "commands=None judged nothing"
    assert not any(r.outcome in judged for r in nothing.results), "commands=[] judged something"
    # A build that HAS rows still gets one line per row, marked
    # unprobed, which is what distinguishes this from a build with no
    # rows at all: there the result tuple really is empty.
    assert nothing.results, "a build with rows should still be listed as unprobed"
    assert nothing.solver_identity == everything.solver_identity


# --- the removed outcome (PLN-20260809-0300) ---------------------------------
#
# A build that does not carry a command used to record BROKEN, which is
# a different claim: broken keeps the command in the version view with
# its grammar, so the emitter goes on offering a line the solver
# rejects. The wording below is MEASURED (RPT-026), not invented, and so
# is the negative control: the solver answers a semantic refusal in the
# same pipe-delimited shape with a different second field.

_UNRECOGNISED_LOG = (
    "FlightStream version 26.1, build #8092026\n"
    " \n"
    "ERROR | Syntax | 'SET_JET_WAKE_FILAMENTS_GRID_INDUCTION' | Unrecognized command in "
    r"script 'C:\runs\script.txt' at line 5 | Check command spelling and syntax."
    "\n"
    " \n"
    r"ERROR | Scripting | N/A | Error in script 'C:\runs\script.txt' at line 5: "
    "'SET_JET_WAKE_FILAMENTS_GRID_INDUCTION' | Review command syntax and arguments.\n"
)

_SEMANTIC_REFUSAL_LOG = (
    "FlightStream version 26.1, build #8092026\n"
    " \n"
    "ERROR | Scripting | N/A | Start time cannot be set for rotary motion. | Review "
    "script input and command sequence.\n"
    " \n"
    r"ERROR | Scripting | N/A | Error in script 'C:\runs\script.txt' at line 10: "
    "'SET_MOTION_START_TIME 1 0.05' | Review command syntax and arguments.\n"
)


def test_the_unrecognised_reader_finds_the_measured_wording():
    from pyflightstream.qa.probes import unrecognised_commands

    assert unrecognised_commands(_UNRECOGNISED_LOG) == frozenset(
        {"SET_JET_WAKE_FILAMENTS_GRID_INDUCTION"}
    )
    assert unrecognised_commands(None) == frozenset()
    assert unrecognised_commands("") == frozenset()


def test_a_semantic_refusal_is_not_read_as_an_absent_command():
    """The negative control, and it is real solver output rather than a fixture idea.

    SET_MOTION_START_TIME against a rotary motion aborts the script and
    writes a crash log, exactly as an absent command does. Reading that
    as removed would drop a working command out of the version view for
    every caller on the build. The second field is what separates them:
    Syntax quotes the line it did not recognise, Scripting carries N/A
    and a sentence about the call.
    """
    from pyflightstream.qa.probes import unrecognised_commands

    assert unrecognised_commands(_SEMANTIC_REFUSAL_LOG) == frozenset()


def _aborted(tmp_path, log_text: str):
    """Artifacts of a run that aborted at the target: no log after it."""
    from pyflightstream.qa.probes import ProbeArtifacts
    from pyflightstream.run import ExecutionResult

    return ProbeArtifacts(
        workdir=tmp_path,
        log_before="B_SET_JET_WAKE_FILAMENTS_GRID_INDUCTION",
        log_after=None,
        begin_marker="B_SET_JET_WAKE_FILAMENTS_GRID_INDUCTION",
        end_marker="E_SET_JET_WAKE_FILAMENTS_GRID_INDUCTION",
        execution=ExecutionResult(
            return_code=0,
            wall_time_s=0.9,
            timed_out=False,
            log_text=log_text,
            stdout="",
            stderr="",
        ),
    )


def _judge_one(command: str, artifacts):
    from pyflightstream.qa.probes import DEFAULT_ERROR_PATTERNS, ProbeSpec, _judge

    spec = ProbeSpec(
        command=command,
        build_target=lambda script, workdir: None,
        assert_effect=lambda artifacts: True,
        effect_note="not reached: every case below aborts before the effect is read",
    )
    return _judge(spec, artifacts, DEFAULT_ERROR_PATTERNS, "sha", 60.0)


def test_a_build_that_refuses_the_name_records_removed_not_broken(tmp_path):
    """The defect this outcome exists for, pinned.

    Same signals as any other abort: the log before the command exists,
    the one after it never appeared. What distinguishes it is the
    solver's own wording naming THIS command, which is why the crash log
    is read at all: the refusal never reaches the exported log, because
    the script stops at the offending line.
    """
    from pyflightstream.qa.probes import ProbeOutcome

    result = _judge_one(
        "SET_JET_WAKE_FILAMENTS_GRID_INDUCTION", _aborted(tmp_path, _UNRECOGNISED_LOG)
    )
    assert result.outcome is ProbeOutcome.REMOVED
    assert "does not carry it" in result.detail


def test_an_abort_on_someone_elses_missing_command_is_unprobed(tmp_path):
    """A prelude line the build lacks aborts the same script.

    The target never ran, so it is unjudged. Recording it removed would
    delete a command from the version view on the strength of a
    different command's absence, and recording it broken is the defect
    this whole outcome replaces. Naming the offender is what makes the
    probe specification fixable.
    """
    from pyflightstream.qa.probes import ProbeOutcome

    result = _judge_one("SET_SOLVER_ITERATIONS", _aborted(tmp_path, _UNRECOGNISED_LOG))
    assert result.outcome is ProbeOutcome.UNPROBED
    assert "SET_JET_WAKE_FILAMENTS_GRID_INDUCTION" in result.detail


#: The shape the harness ACTUALLY produces, and the one RPT-026's first
#: arm did not. The catalog holds 109 specifications; of the 87 whose
#: target line renders in isolation, 49 carry arguments on that line.
#: Measured on 26.122, the solver quotes the whole line, so a detector
#: keyed on a bare token missed every one of them.
_UNRECOGNISED_LOG_WITH_ARGUMENT = (
    "FlightStream version 26.1, build #8092026\n"
    " \n"
    "ERROR | Syntax | 'SET_JET_WAKE_FILAMENTS_GRID_INDUCTION ENABLE' | Unrecognized "
    r"command in script 'C:\runs\script.txt' at line 5 | Check command spelling and syntax."
    "\n"
)


def test_the_reader_takes_the_command_out_of_a_line_that_carries_arguments():
    """The defect the QA pass found, pinned by the re-measurement.

    The solver's Syntax field quotes the WHOLE SCRIPT LINE. RPT-026's
    first arm spliced a target with no arguments, which made the two
    shapes indistinguishable, and the detector was written against a
    bare token. For the 49 argument-bearing specifications the removal
    then fell through to the wrong branch, under a detail asserting the
    offender was not the probed command when it was.
    """
    from pyflightstream.qa.probes import unrecognised_commands

    assert unrecognised_commands(_UNRECOGNISED_LOG_WITH_ARGUMENT) == frozenset(
        {"SET_JET_WAKE_FILAMENTS_GRID_INDUCTION"}
    )


def test_a_removal_is_recorded_when_the_refused_line_carries_arguments(tmp_path):
    """The same defect at the decision, not only at the extractor."""
    from pyflightstream.qa.probes import ProbeOutcome

    result = _judge_one(
        "SET_JET_WAKE_FILAMENTS_GRID_INDUCTION",
        _aborted(tmp_path, _UNRECOGNISED_LOG_WITH_ARGUMENT),
    )
    assert result.outcome is ProbeOutcome.REMOVED


def test_the_crash_log_is_read_through_its_stray_nul_bytes():
    """The crash log is the one log of this pipeline nothing scrubs.

    Measured on 26.122: it carries 12 NUL bytes. Every other log read
    goes through the scrubbing in `_read_log` (RPT-001 finding 2), and
    this one reaches the detector straight off `ExecutionResult`.
    """
    from pyflightstream.qa.probes import unrecognised_commands

    polluted = _UNRECOGNISED_LOG_WITH_ARGUMENT.replace(" | Unrecognized", "\x00 | Unrecognized")
    assert unrecognised_commands(polluted) == frozenset({"SET_JET_WAKE_FILAMENTS_GRID_INDUCTION"})


def test_a_semantic_refusal_reaches_the_decision_as_broken(tmp_path):
    """The negative control at `_judge`, where the measured case lands.

    The sibling above asserts the EXTRACTOR returns nothing. Nothing
    asserted what the judgment was, and the judgment is what writes a
    status: reading a semantic refusal as `removed` would delete a
    working command from the version view for every caller on the build.
    """
    from pyflightstream.qa.probes import ProbeOutcome

    result = _judge_one("SET_MOTION_START_TIME", _aborted(tmp_path, _SEMANTIC_REFUSAL_LOG))
    assert result.outcome is ProbeOutcome.BROKEN


def test_a_halting_spec_does_not_read_a_refusal_as_a_successful_halt(tmp_path):
    """The branch that bypassed the signal, pinned.

    `_judge` dispatched to `_judge_halt` before the crash log was read,
    and a halting spec reads exactly the signature an unrecognised
    command leaves (log before present, log after absent) as SUCCESS. On
    a build not carrying STOP the run would have recorded it verified,
    and `apply_compat` would have promoted that.
    """
    from pyflightstream.qa.probes import DEFAULT_ERROR_PATTERNS, ProbeOutcome, ProbeSpec, _judge

    spec = ProbeSpec(
        command="STOP",
        build_target=lambda script, workdir: None,
        expects_halt=True,
        effect_note="script processing halts",
    )
    log = _UNRECOGNISED_LOG_WITH_ARGUMENT.replace(
        "SET_JET_WAKE_FILAMENTS_GRID_INDUCTION ENABLE", "STOP"
    )
    result = _judge(spec, _aborted(tmp_path, log), DEFAULT_ERROR_PATTERNS, "sha", 60.0)
    assert result.outcome is ProbeOutcome.REMOVED


def test_the_start_time_prelude_creates_a_motion_that_accepts_it():
    """The specification fix has to be falsifiable, or it reverts silently.

    The family's shared prelude creates a ROTARY motion and this is the
    one setter a rotary motion refuses, which recorded the command
    broken on four builds (RPT-026).
    """
    from pathlib import Path as _Path

    from pyflightstream.qa.specs import PROBE_SPECS
    from pyflightstream.script import Script

    script = Script(version="26.122")
    PROBE_SPECS["SET_MOTION_START_TIME"].prelude(script, _Path("."))
    assert script.render().splitlines() == ["CREATE_NEW_MOTION 6DOF"]


def test_an_abort_with_no_crash_log_is_still_broken(tmp_path):
    """The outcome the new branch must not swallow.

    NEW_OFF_BODY_STREAMLINE on 26.122 aborted with return code
    3221225477, an access violation, and wrote no crash log at all. The
    command is carried by the build and it crashes the solver, which is
    broken in the strongest sense.
    """
    from pyflightstream.qa.probes import ProbeOutcome

    result = _judge_one("NEW_OFF_BODY_STREAMLINE", _aborted(tmp_path, None))
    assert result.outcome is ProbeOutcome.BROKEN


#: A record on the SAME channel that must NOT be read as a refusal.
#: Committed evidence, not invented: RPT-012 recorded it on 26.101 and
#: the command it names RAN. Three of the pattern's four discriminators
#: (the ERROR level, the quoting of the third field, and the phrase
#: itself) had no negative control until this fixture; widening any of
#: them turns a successful run into an irreversible `removed`.
_UNEXPECTED_ARGUMENT_LOG = (
    "FlightStream version 26.1, build #5012026\n"
    " \n"
    "WARNING | Syntax | INITIALIZE_SOLVER | Unexpected argument "
    "CREATE_BULK_SEPARATION | Review command syntax and arguments.\n"
)


def test_an_unexpected_argument_warning_is_not_a_refusal():
    """The discriminators the semantic-refusal control does not reach.

    That control is a `Scripting` record, so it only ever exercised the
    second field. This one is `Syntax` like a real refusal, carries an
    unquoted third field and a different phrase, and above all it is a
    WARNING for a command that ran.
    """
    from pyflightstream.qa.probes import unrecognised_commands

    assert unrecognised_commands(_UNEXPECTED_ARGUMENT_LOG) == frozenset()


def test_a_lower_case_echo_still_matches_the_probed_command():
    """`re.IGNORECASE` and the upper-casing are a matched pair.

    The flag deliberately admits a mixed-case echo; without the
    normalisation `spec.command in refused` would then miss and the
    removal would be reported as another command's absence.
    """
    from pyflightstream.qa.probes import unrecognised_commands

    lowered = (
        _UNRECOGNISED_LOG_WITH_ARGUMENT.replace(
            "SET_JET_WAKE_FILAMENTS_GRID_INDUCTION ENABLE",
            "set_jet_wake_filaments_grid_induction enable",
        )
        .replace("ERROR | Syntax", "error | syntax")
        .replace("Unrecognized command", "unrecognized command")
    )
    assert unrecognised_commands(lowered) == frozenset({"SET_JET_WAKE_FILAMENTS_GRID_INDUCTION"})


def test_a_halting_spec_whose_prelude_hits_an_absent_command_is_unprobed(tmp_path):
    """The half of the halting guard the first test did not reach.

    `_judge_halt` reads log-before-present and log-after-absent as
    SUCCESS, which is exactly the signature an abort in the PRELUDE
    leaves. Narrowing the guard to the target-refused case survives
    every other test in this file, and the surviving mutant promotes
    `verified` for a command that never ran.
    """
    from pyflightstream.qa.probes import DEFAULT_ERROR_PATTERNS, ProbeOutcome, ProbeSpec, _judge

    spec = ProbeSpec(
        command="STOP",
        build_target=lambda script, workdir: None,
        expects_halt=True,
        effect_note="script processing halts",
    )
    log = _UNRECOGNISED_LOG_WITH_ARGUMENT.replace(
        "SET_JET_WAKE_FILAMENTS_GRID_INDUCTION ENABLE", "SET_MOTION_ROTOR_RPM 1 4567.8"
    )
    result = _judge(spec, _aborted(tmp_path, log), DEFAULT_ERROR_PATTERNS, "sha", 60.0)
    assert result.outcome is ProbeOutcome.UNPROBED
    assert "SET_MOTION_ROTOR_RPM" in result.detail


def test_a_timed_out_run_whose_log_names_the_command_still_records_removal(tmp_path):
    """Which way the timeout guard leans, stated so it cannot drift.

    A refusal aborts the script, so a process that ALSO hung is telling
    us two things and the refusal is the specific one. The alternative
    reading, that a timeout makes everything inconclusive, would lose a
    genuine removal whenever the hidden solver idles; the guard leans
    the other way deliberately.
    """
    from pyflightstream.qa.probes import ProbeArtifacts, ProbeOutcome
    from pyflightstream.run import ExecutionResult

    artifacts = ProbeArtifacts(
        workdir=tmp_path,
        log_before="B",
        log_after=None,
        begin_marker="B",
        end_marker="E",
        execution=ExecutionResult(
            return_code=None,
            wall_time_s=60.0,
            timed_out=True,
            log_text=_UNRECOGNISED_LOG_WITH_ARGUMENT,
            stdout="",
            stderr="",
        ),
    )
    result = _judge_one("SET_JET_WAKE_FILAMENTS_GRID_INDUCTION", artifacts)
    assert result.outcome is ProbeOutcome.REMOVED


def test_the_shared_motion_prelude_stays_rotary_for_the_rotor_setters():
    """The family default, not only the setter that diverged from it.

    Six setters ride the shared prelude and two of them exist for
    rotary motion alone, so flipping the shared prelude to 6DOF would
    record those broken: the same defect this change repaired for
    SET_MOTION_START_TIME, in the opposite direction.
    """
    from pathlib import Path as _Path

    from pyflightstream.qa.specs import PROBE_SPECS
    from pyflightstream.script import Script

    expected = {
        "SET_MOTION_ROTOR_RPM": "CREATE_NEW_MOTION ROTARY",
        "SET_MOTION_ROTOR_AXIS": "CREATE_NEW_MOTION ROTARY",
        "SET_MOTION_BOUNDARIES": "CREATE_NEW_MOTION ROTARY",
        "SET_MOTION_START_TIME": "CREATE_NEW_MOTION 6DOF",
    }
    for command, line in expected.items():
        script = Script(version="26.122")
        PROBE_SPECS[command].prelude(script, _Path("."))
        assert script.render().splitlines() == [line], command


# One-axis variants of the measured record above. CONSTRUCTED, not
# measured, and labelled so: each differs from a genuine refusal in
# EXACTLY ONE of the pattern's discriminators, which is what makes it
# able to kill a mutation of that discriminator alone. The measured
# RPT-012 record differs in two at once, so it proves the conjunction
# and no single field; that is why it let two mutants live.
_WARNING_LEVEL_REFUSAL = (
    "WARNING | Syntax | 'SET_JET_WAKE_FILAMENTS_GRID_INDUCTION ENABLE' | Unrecognized "
    "command in script 'C:/runs/script.txt' at line 5 | Check command spelling.\n"
)
_UNQUOTED_FIELD_REFUSAL = (
    "ERROR | Syntax | SET_JET_WAKE_FILAMENTS_GRID_INDUCTION ENABLE | Unrecognized "
    "command in script 'C:/runs/script.txt' at line 5 | Check command spelling.\n"
)
_SCRIPTING_CHANNEL_REFUSAL = (
    "ERROR | Scripting | 'SET_JET_WAKE_FILAMENTS_GRID_INDUCTION ENABLE' | Unrecognized "
    "command in script 'C:/runs/script.txt' at line 5 | Check command spelling.\n"
)
_TRUNCATED_PHRASE_REFUSAL = (
    "ERROR | Syntax | 'SET_JET_WAKE_FILAMENTS_GRID_INDUCTION ENABLE' | Unrecognized "
    "argument ENABLE in script 'C:/runs/script.txt' at line 5 | Review arguments.\n"
)
_QUOTED_UNEXPECTED_ARGUMENT = (
    "ERROR | Syntax | 'INITIALIZE_SOLVER CREATE_BULK_SEPARATION' | Unexpected argument "
    "CREATE_BULK_SEPARATION | Review command syntax and arguments.\n"
)


@pytest.mark.parametrize(
    ("label", "log"),
    [
        ("the level is not ERROR", _WARNING_LEVEL_REFUSAL),
        ("the offending field is not quoted", _UNQUOTED_FIELD_REFUSAL),
        ("the phrase is not Unrecognized command", _QUOTED_UNEXPECTED_ARGUMENT),
        ("the channel is Scripting, not Syntax", _SCRIPTING_CHANNEL_REFUSAL),
        ("the phrase only shares its first word", _TRUNCATED_PHRASE_REFUSAL),
    ],
)
def test_each_discriminator_alone_keeps_a_record_out_of_the_refusal_set(label, log):
    """Every discriminator carries weight, one at a time.

    A removal is irreversible: the command leaves the version view, so
    it cannot be re-probed by the ordinary path. A pattern that widens
    by one field therefore turns some class of successful run into a
    permanent deletion, and the class differs per field. Nothing here
    should be read as a measurement; these are minimal variants built
    to make each field falsifiable on its own.
    """
    from pyflightstream.qa.probes import unrecognised_commands

    assert unrecognised_commands(log) == frozenset(), label


def test_no_effect_note_states_a_finding_instead_of_the_asserted_effect():
    """The class behind one corrected note, guarded rather than the note.

    An `effect_note` is stamped verbatim into every report of every
    build, so a cross-build failure narrative in one becomes a sentence
    the report asserts about builds where it is false. AIR_ALTITUDE
    carried one and the 26.122 run recorded `verified` beside the words
    "the METERS units argument reads ignored", which its own
    `effect: true` contradicts (see the erratum beside that report).
    Fixing the one note leaves the class open; this closes it.
    """
    from pyflightstream.qa.specs import PROBE_SPECS

    findings = ("instead", "reads ignored", "was not observed", "the first full sweep")
    offenders = [
        f"{name}: {spec.effect_note}"
        for name, spec in PROBE_SPECS.items()
        if any(marker in spec.effect_note for marker in findings)
    ]
    assert not offenders, (
        "an effect_note states what the probe ASSERTS, never what a past run found: "
        + "; ".join(offenders)
    )


# --- PFS-2026.17: the probe run records the digest of what it ran ----------


class LocalFake(LocalExecutor):
    """A real :class:`LocalExecutor` over a stand-in file.

    The harness names and now hashes the executable only when the
    executor IS a ``LocalExecutor``, so the fake solver alone cannot
    exercise that branch: it is not one. This subclass keeps the type
    (and therefore the identity fields) while the script is interpreted
    by :class:`FakeFlightStream`, so no process is started.
    """

    def __init__(self, fs_exe, fake):
        super().__init__(fs_exe)
        self._fake = fake

    def run_script(self, script_path, working_dir, timeout_s=None):
        return self._fake.run_script(script_path, working_dir, timeout_s)


def test_the_probe_run_records_the_digest_of_the_executable_it_ran(tmp_path):
    """Reproduction (PFS-2026.17).

    ``Flightstream_2612.exe`` is the recorded name of four registered
    builds, so a run identified by name alone cannot say which binary
    produced it. The run records the digest of the file it invoked.
    """
    import hashlib

    stand_in = tmp_path / "Flightstream_2612.exe"
    stand_in.write_bytes(b"not a solver, but a file with a digest")
    expected = hashlib.sha256(stand_in.read_bytes()).hexdigest()
    run = probe_version(
        "26.120",
        workroot=tmp_path / "probes",
        executor=LocalFake(stand_in, FakeFlightStream()),
        commands=PILOT,
    )
    assert run.fs_exe_name == "Flightstream_2612.exe"
    assert getattr(run, "fs_exe_sha256", None) == expected, (
        "the run names the executable and does not identify it; two builds share this "
        "basename and only the digest separates them"
    )


def test_a_run_behind_a_stand_in_executor_records_no_digest(tmp_path):
    """No path, no digest, and never a fabricated one."""
    _, run = run_pilot(tmp_path, FakeFlightStream())
    assert run.fs_exe_name == "fake"
    assert getattr(run, "fs_exe_sha256", "MISSING") is None


# --- G02: the wake-edge import probe, the form 26.124 reads (RPT-061) ----------


def _wake_edge_region(tmp_path, line: str | None):
    """Artifacts whose target region holds ``line``, or nothing."""
    from pyflightstream.qa.probes import ProbeArtifacts

    body = "" if line is None else f"{line}\r\n\x00\r\n"
    log_after = f"B\r\n\x00\r\n{body}E\r\n"
    return ProbeArtifacts(
        workdir=tmp_path,
        log_before="B\r\n",
        log_after=log_after,
        begin_marker="B",
        end_marker="E",
        execution=ExecutionResult(
            return_code=0, wall_time_s=0.05, timed_out=False, log_text=None, stdout="", stderr=""
        ),
    )


def test_the_wake_edge_import_probe_emits_the_measured_grammar_and_counts_the_edges(tmp_path):
    """The probe emits the import line the package emits, reads a node file of the
    wing's trailing-edge mid-points, and verifies only on the solver's own count.

    The 16 points are derived here from the wing's triangles by EDGE, a different
    route from the specification's own derivation by station, so the file is
    scored against the mesh and not against itself. The assertion is strict: a
    silent import is a file that marked nothing, which is broken, not unprobed.
    """
    import numpy

    from pyflightstream.qa.geometry import WingSpec, wing_triangles
    from pyflightstream.qa.probes import generate_probe_script
    from pyflightstream.script import Script, helpers

    spec = HISTORICAL_PROBE_SPECS["IMPORT_WAKE_EDGES_FROM_FILE"]
    lines = generate_probe_script(spec, "26.124", tmp_path).render().splitlines()
    (at,) = [i for i, line in enumerate(lines) if line.startswith("IMPORT_WAKE_EDGES_FROM_FILE")]
    assert lines[at] == "IMPORT_WAKE_EDGES_FROM_FILE STANDARD 0.0001 METER"
    node_file = Path(lines[at + 1])
    assert node_file.parent == tmp_path and node_file.is_file()
    assert "NEW_SIMULATION" in lines[:at] and "FILE_TYPE STL" in lines[:at], (
        "the prelude does not import the wing into a new simulation"
    )

    text = node_file.read_text(encoding="utf-8")
    assert text.startswith("16\n0,0,0\n")
    written = numpy.array([[float(v) for v in row.split(",")] for row in text.splitlines()[2:]])

    triangles = wing_triangles(
        WingSpec(naca="0012", chord_m=1.0, span_m=8.0, n_chord=12, n_span=16)
    )
    aft = triangles[..., 0].max()
    edges = set()
    for triangle in triangles:
        for a, b in ((0, 1), (1, 2), (2, 0)):
            p, q = triangle[a], triangle[b]
            if p[0] == aft and q[0] == aft and p[1] != q[1]:
                edges.add((round((p[1] + q[1]) / 2, 12), float(p[0])))
    expected_y = sorted({y for y, _ in edges})
    assert len(expected_y) == 16
    assert numpy.allclose(written[:, 1], expected_y, rtol=0.0, atol=1e-12)
    assert numpy.allclose(written[:, 0], aft, rtol=0.0, atol=0.0)
    assert numpy.all(numpy.abs(written[:, 2]) < 1e-12)

    # The same line and the same file the marking helper writes, so the probe
    # verifies the form the package emits and the two cannot drift apart.
    marked = Script(version="26.124")
    helpers.mark_wake_edges(
        marked,
        edge_type="STANDARD",
        tolerance=0.0001,
        units="METER",
        node_file=str(node_file),
        midpoints=written.tolist(),
    )
    assert marked.render().splitlines()[:2] == lines[at : at + 2]
    assert marked.pending_input_files[str(node_file)] == text

    check = spec.assert_effect
    assert check(_wake_edge_region(tmp_path, "16 trailing edges imported for boundary Wing"))
    assert (
        check(_wake_edge_region(tmp_path, "15 trailing edges imported for boundary Wing")) is False
    )
    assert check(_wake_edge_region(tmp_path, None)) is False


_SIXTEEN_ON_WING = "16 trailing edges imported for boundary Wing"


@pytest.mark.parametrize(
    ("logged", "verdict"),
    [
        ([_SIXTEEN_ON_WING], True),
        (["15 trailing edges imported for boundary Wing"], False),
        (["116 trailing edges imported for boundary Wing"], False),
        (["16 trailing edges imported for boundary Winglet"], False),
        ([_SIXTEEN_ON_WING, "3 trailing edges imported for boundary Tail"], False),
        ([_SIXTEEN_ON_WING, _SIXTEEN_ON_WING], False),
        ([], False),
    ],
    ids=[
        "sixteen-on-wing",
        "fifteen",
        "one-hundred-and-sixteen",
        "another-boundary",
        "an-additional-import",
        "the-import-twice",
        "silence",
    ],
)
def test_the_wake_edge_import_probe_verifies_only_the_exact_import_it_wrote(
    tmp_path, logged, verdict
):
    """The probe wrote 16 points on the boundary Wing, so the one effect that
    verifies it is the solver saying exactly that, once: every import line in the
    region is read with its count and its boundary, and the whole set is compared.
    A count that merely contains 16, a boundary whose name begins with Wing, and a
    second import line are each an effect other than the one the probe wrote."""
    region = "\r\n\x00\r\n".join(logged) if logged else None
    check = HISTORICAL_PROBE_SPECS["IMPORT_WAKE_EDGES_FROM_FILE"].assert_effect
    assert check(_wake_edge_region(tmp_path, region)) is verdict


def _import_lines_recorded(detail: str) -> list[dict[str, int]] | None:
    """The import lines a probe's detail says the judge read, or None when it names none."""
    import json
    import re

    found = re.search(r"The instrument read: import lines (\[.*\])\s*$", detail)
    return None if found is None else json.loads(found.group(1))


def _verified_import_row(report_text: str) -> bool:
    """Whether a compat report's YAML carries IMPORT_WAKE_EDGES_FROM_FILE as verified.

    Read off the text, so the committed reports that do not are never parsed;
    the test of the probe's detail runs it over a report the writer wrote.
    """
    import re

    row = re.compile(r"^  IMPORT_WAKE_EDGES_FROM_FILE:\s*\n\s+outcome: verified$", re.M)
    return row.search(report_text) is not None


@pytest.mark.parametrize(
    ("logged", "read"),
    [
        ([_SIXTEEN_ON_WING], [{"Wing": 16}]),
        (["15 trailing edges imported for boundary Wing"], [{"Wing": 15}]),
        (["116 trailing edges imported for boundary Wing"], [{"Wing": 116}]),
        (["16 trailing edges imported for boundary Winglet"], [{"Winglet": 16}]),
        (
            [_SIXTEEN_ON_WING, "3 trailing edges imported for boundary Tail"],
            [{"Wing": 16}, {"Tail": 3}],
        ),
        ([_SIXTEEN_ON_WING, _SIXTEEN_ON_WING], [{"Wing": 16}, {"Wing": 16}]),
        ([], []),
    ],
    ids=[
        "sixteen-on-wing",
        "fifteen",
        "one-hundred-and-sixteen",
        "another-boundary",
        "an-additional-import",
        "the-import-twice",
        "silence",
    ],
)
def test_the_wake_edge_import_probe_s_detail_records_the_import_lines_it_read(
    tmp_path, logged, read
):
    """G02. The compat report's detail is the evidence a later reader re-judges, so
    it carries what the judge read: every import line of the target region, parsed
    as the judge parses them. The specification's note names the one import the
    probe WROTE, so a detail made of the note alone read the same whatever the
    solver printed, and a report could not show which lines met the criterion.

    Read back from the report the writer writes, as the test of the committed
    reports below reads them, so the reading survives the YAML it travels in."""
    import yaml

    from pyflightstream.qa.compat import write_compat_report
    from pyflightstream.qa.probes import DEFAULT_ERROR_PATTERNS, ProbeRun, _judge

    spec = HISTORICAL_PROBE_SPECS["IMPORT_WAKE_EDGES_FROM_FILE"]
    region = "\r\n\x00\r\n".join(logged) if logged else None
    result = _judge(spec, _wake_edge_region(tmp_path, region), DEFAULT_ERROR_PATTERNS, "sha", 60.0)
    verified = read == [{"Wing": 16}]
    assert result.outcome is (ProbeOutcome.VERIFIED if verified else ProbeOutcome.BROKEN)
    run = ProbeRun(
        version="26.124",
        solver_identity=("FlightStream version 26.1, build #8172026",),
        fs_exe_name="Flightstream_26124.exe",
        package_version="0.27.0",
        results=(result,),
    )
    written, _ = write_compat_report(run, tmp_path / "compat", date="2026-09-25")
    text = written.read_text(encoding="utf-8")
    assert _verified_import_row(text) is verified, text
    detail = yaml.safe_load(text)["commands"]["IMPORT_WAKE_EDGES_FROM_FILE"]["detail"]
    assert _import_lines_recorded(detail) == read, detail


#: The one committed report of the import written before the probe recorded the
#: lines it read; its detail is the specification's note of that day.
_REPORT_WITHOUT_THE_LINES = "CMP-26124_2026-09-24_wake-edge-import.yaml"


def test_a_verified_wake_edge_import_report_carries_lines_the_exact_judge_passes(tmp_path):
    """What a committed compat report of the import establishes, and what it cannot.

    The marking campaigns record saved edges, groups and a control in observation.
    The log probe records the import lines between sentinels. Each verified log row is
    re-judged here, from those lines, by the exact judge: exactly one import, of
    16 edges, on boundary Wing.

    CMP-26124_2026-09-24 was written before the probe recorded them. Its detail is
    the specification's note of that day, which names the import the probe wrote
    and read the same whatever the solver printed: 116 edges, 16 on Winglet, or a
    second import beside the first each gave that detail under the judge of that
    day. So what it records is a verdict, verified with effect true, by that
    judge; it cannot show that the solver printed exactly one import of 16 on Wing,
    and this test does not claim it did. The exact criterion is established by a
    re-run of the probe, whose report carries its lines. Only this historical
    log report may lack those lines.
    """
    import json

    import yaml

    folder = Path(__file__).resolve().parents[2] / "reports" / "compat"
    check = HISTORICAL_PROBE_SPECS["IMPORT_WAKE_EDGES_FROM_FILE"].assert_effect
    without_lines = []
    for report in sorted(folder.glob("CMP-*.yaml")):
        text = report.read_text(encoding="utf-8")
        if not _verified_import_row(text):
            continue
        entry = yaml.safe_load(text)["commands"]["IMPORT_WAKE_EDGES_FROM_FILE"]
        assert entry["outcome"] == "verified" and entry["signals"]["effect"] is True, entry
        if report.name in {
            "CMP-26124_2026-10-26_marking.yaml",
            "CMP-26125_2026-10-26_marking.yaml",
            "CMP-26127_2026-11-06_marking.yaml",
            "CMP-27060_2026-12-27_campaign-2.yaml",
            "CMP-27060_2026-12-28_final.yaml",
        }:
            # PFS-2170 measures saved-state accumulation, not a log-count claim.
            observation = json.loads(entry["observation"])
            measurements = [observation["primary"]]
            if "26124" in report.name:
                measurements.append(observation["without_INITIALIZE_SOLVER"])
            for measured in measurements:
                before, marked, control = measured["states"]
                assert measured["effect"] is True
                assert before == control
                assert before["edges"] == [[[2.0, 0.0, -1.0], 1]]
                assert marked["edges"] == before["edges"] + [[[2.0, 0.0, 1.0], 2]]
                assert marked["groups"] == ["Rim", "Rim"]
                assert marked["names"] == before["names"] == ["Body", "Rim"]
                assert marked["bases"] == before["bases"] == []
                assert marked["termination"] == before["termination"] == 0
            continue
        read = _import_lines_recorded(entry["detail"])
        if read is None:
            without_lines.append(report.name)
            continue
        assert read == [{"Wing": 16}], f"{report.name} records the import lines {read}"
        region = "\r\n\x00\r\n".join(
            f"{count} trailing edges imported for boundary {boundary}"
            for line in read
            for boundary, count in line.items()
        )
        assert check(_wake_edge_region(tmp_path, region)) is True, report.name
    assert without_lines == [_REPORT_WITHOUT_THE_LINES], (
        "a verified report of IMPORT_WAKE_EDGES_FROM_FILE records no import lines, so "
        f"nothing in it can be re-judged: {without_lines}"
    )


def test_the_wake_edge_import_probe_is_unprobed_where_the_route_was_not_measured(tmp_path):
    """On 26.123 the grammar has no third token, so the probe script does not
    build; the harness records that UNPROBED, never broken, because what does not
    fit is the script around the command."""
    from pyflightstream.qa.probes import generate_probe_script
    from pyflightstream.script import CommandArgumentError

    with pytest.raises(CommandArgumentError, match="at most 2 arguments"):
        generate_probe_script(
            HISTORICAL_PROBE_SPECS["IMPORT_WAKE_EDGES_FROM_FILE"], "26.123", tmp_path
        )


# --- GOAL-056 package F6-15: judges that read more than they should ----------------


def _sweep_text(rows):
    """The observed 26.123 sweeper export with its three table rows replaced."""
    path = Path(__file__).parent / "fixtures" / "sweeper_spreadsheet_26.123.txt"
    lines = path.read_text(encoding="utf-8").splitlines()
    at = next(i for i, line in enumerate(lines) if line.strip().startswith("+.0000,"))
    tail = "-.0125,+.0000,+.0000,+.0000,-.0125,+.0000,+.0000,-.0000,+.0000,"
    for offset, row in enumerate(rows):
        lines[at + offset] = f"     {row},{tail}"
    return "\n".join(lines) + "\n"


def _sweep_artifacts(tmp_path, text):
    from types import SimpleNamespace

    (tmp_path / "sweep.txt").write_text(text, encoding="utf-8")
    return SimpleNamespace(workdir=tmp_path)


def test_f6_15_the_angle_sweep_judge_reads_the_table_column_not_the_whole_file(tmp_path):
    """F-233 / X-F-0164: 4.000 printed in the preamble is not a swept angle."""
    judge = PROBE_SPECS["SWEEPER_SET_AOA_SWEEP"].assert_effect
    zero = "+.0000,+.0000,+30.0000"
    kept = _sweep_text([zero, "+2.0000,+.0000,+30.0000", "+4.0000,+.0000,+30.0000"])
    assert judge(_sweep_artifacts(tmp_path, kept)) is True
    lost = _sweep_text([zero, "+2.0000,+.0000,+30.0000", "+3.0000,+.0000,+30.0000"])
    assert "4.000" in lost, "the preamble still prints 4.000"
    assert judge(_sweep_artifacts(tmp_path, lost)) is None


def test_f6_15_the_sideslip_sweep_judge_reads_the_beta_column(tmp_path):
    """F-234: 1.500 and 3.500 in another column do not satisfy the side-slip judge."""
    judge = PROBE_SPECS["SWEEPER_SET_BETA_SWEEP"].assert_effect
    zero = "+.0000,+.0000,+30.0000"
    kept = _sweep_text([zero, "+2.0000,+1.5000,+30.0000", "+4.0000,+3.5000,+30.0000"])
    assert judge(_sweep_artifacts(tmp_path, kept)) is True
    elsewhere = _sweep_text([zero, "+2.0000,+.0000,+1.5000", "+4.0000,+.0000,+3.5000"])
    assert judge(_sweep_artifacts(tmp_path, elsewhere)) is None
    assert judge(_sweep_artifacts(tmp_path, "AOA 1.500 3.500, not a spreadsheet")) is None


def test_f6_15_the_call_log_is_cut_after_the_probe_folder_is_replaced(tmp_path):
    """F-708: a long folder path in the first log line is replaced, then the line is cut."""
    from types import SimpleNamespace

    folder = tmp_path.resolve()
    (tmp_path / "fsi_standin_calls.log").write_text(
        "x" * 150 + f" {folder} and the rest of the line\n", encoding="utf-8"
    )
    spec = PROBE_SPECS["SET_AEROELASTIC_STRUCTURAL_EXECUTION_COMMAND"]
    text = spec.observe(SimpleNamespace(workdir=tmp_path))
    assert str(folder) not in text
    assert folder.as_posix() not in text
    assert "<probe folder>" in text


@pytest.mark.parametrize("bad", ["nan", "inf", "-inf"])
def test_f6_15_a_non_finite_loads_table_is_not_a_sphere_reading(tmp_path, bad):
    """X-F-0374: abs(nan) > 10 is False, so nan passed the diverged-solution guard."""
    from types import SimpleNamespace

    from pyflightstream.qa._spec_0400_gap import declined_surface_probes

    judge = declined_surface_probes()[0].spec.assert_effect
    fixture = Path(__file__).parent / "fixtures" / "loads_steady_26.120.txt"
    text = fixture.read_text(encoding="utf-8")
    artifacts = SimpleNamespace(workdir=tmp_path)
    (tmp_path / "loads.txt").write_text(text.replace("Wing,+0.0102000", f"Sphere,{bad}"))
    assert judge(artifacts) is None
    (tmp_path / "loads.txt").write_text(text.replace("Wing,+0.0102000", "Sphere,+0.5000000"))
    assert judge(artifacts) is True


@pytest.mark.parametrize(
    "build, expected",
    [
        ("26.124", "AUTO_DETECT_TRAILING_EDGES"),
        ("26.125", "DETECT_TRAILING_EDGES_BY_SURFACE"),
    ],
)
def test_f6_15_the_prelude_detects_edges_by_what_the_grammar_offers(tmp_path, build, expected):
    """X-F-1069: the form follows the grammar of the build."""
    from pyflightstream.qa._spec_0400_gap import declined_surface_probes

    spec = declined_surface_probes()[0].spec
    lines = generate_probe_script(spec, build, tmp_path).render().splitlines()
    detected = [line for line in lines if "DETECT" in line and "TRAILING_EDGES" in line]
    assert [line.split()[0] for line in detected] == [expected]


def test_rb4_the_prelude_follows_the_grammar_not_the_build_name(tmp_path):
    """RB4-05: X-F-1069, a build whose grammar offers only the by-surface form gets it.

    Every registered build agrees with the former name rule (only 26.125 is by-surface),
    so a registry gives 26.124 the grammar of 26.125: the prelude names its one
    constructed wing boundary, where the name rule wrote the every-boundary -1.
    """
    from pyflightstream.commands import CommandRegistry
    from pyflightstream.qa._spec_0400_gap import declined_surface_probes

    commands = dict(CommandRegistry.load().commands)
    auto, by_surface = "AUTO_DETECT_TRAILING_EDGES", "DETECT_TRAILING_EDGES_BY_SURFACE"
    kept = {k: v for k, v in commands[auto].versions.items() if k != "26.124"}
    commands[auto] = commands[auto].model_copy(update={"versions": kept})
    surface = dict(commands[by_surface].versions)
    surface["26.124"] = surface["26.125"]
    commands[by_surface] = commands[by_surface].model_copy(update={"versions": surface})
    spec = declined_surface_probes()[0].spec
    script = generate_probe_script(spec, "26.124", tmp_path, registry=CommandRegistry(commands))
    lines = script.render().splitlines()
    at = next(i for i, line in enumerate(lines) if "TRAILING_EDGES" in line)
    assert lines[at : at + 3] == [by_surface, "SURFACES 1", "1"]


def test_f6_15_a_zero_byte_file_is_not_an_added_export(tmp_path):
    """F-552: the lax judge ignores the name, not the content."""
    from types import SimpleNamespace

    judge = PROBE_SPECS["EXPORT_SURFACE_SECTIONS"].assert_effect
    artifacts = SimpleNamespace(workdir=tmp_path)
    (tmp_path / "section.dat").write_bytes(b"")
    assert judge(artifacts) is None
    (tmp_path / "section.dat").write_bytes(b"data")
    assert judge(artifacts) is True


def test_f6_15_the_loft_digest_is_a_stable_function_of_the_geometry(tmp_path):
    """X-F-0379 / F-235: the printed geometry digest is a SHA-256, not Python's hash()."""
    import hashlib
    from types import SimpleNamespace

    (tmp_path / "reference.obj").write_text(
        "v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n", encoding="utf-8"
    )
    origin, x_axis, y_axis = (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0)
    text = repr(((origin, y_axis, x_axis), ((origin, x_axis, y_axis),)))
    expected = int.from_bytes(hashlib.sha256(text.encode("ascii")).digest()[:8], "big")
    read = PROBE_SPECS["SET_CCS_TE_BLEND_LENGTH"].observe(SimpleNamespace(workdir=tmp_path))
    assert f"reference 3 vertices 1 faces geometry digest {expected:016x}" in read


def test_f6_15_the_revolve_export_note_does_not_name_a_form_the_grammar_may_not_use():
    """F-1858: the note quoted into the compat report names no fixed argument count."""
    note = PROBE_SPECS["EXPORT_REVOLVE_CCS_FILE"].effect_note
    assert "six" not in note and "signature heading" not in note


def test_f6_15_signals_with_non_finite_values_are_not_nonzero_pressures(tmp_path):
    """X-F-0380: nan and inf rows are dropped; an absent file is None, not False (F-1859)."""
    from types import SimpleNamespace

    artifacts = SimpleNamespace(workdir=tmp_path)
    assert PROBE_SPECS["EXPORT_ACOUSTIC_SIGNALS"].assert_effect(artifacts) is None
    (tmp_path / "signals.txt").write_text(
        "Observer: PYFS_OBS1\n0.0 nan\n0.1 inf\n0.2 -inf\n0.3 0.0\n", encoding="utf-8"
    )
    read = PROBE_SPECS["EXPORT_ACOUSTIC_SIGNALS"].observe(artifacts)
    assert read == "1 observer blocks, rows per block [1], 0 nonzero pressure values"
    assert PROBE_SPECS["ACOUSTIC_SOURCES"].assert_effect(artifacts) is None


def test_f6_15_the_loft_digest_treats_signed_zero_as_zero(tmp_path):
    """The SHA-256 digest keeps the old hash() equality: -0.0 and 0.0 are the same coordinate."""
    from types import SimpleNamespace

    (tmp_path / "reference.obj").write_text(
        "v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n", encoding="utf-8"
    )
    (tmp_path / "variant.obj").write_text(
        "v -0.0 0 -0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n", encoding="utf-8"
    )
    read = PROBE_SPECS["SET_CCS_TE_BLEND_LENGTH"].observe(SimpleNamespace(workdir=tmp_path))
    assert "variant geometry equals reference" in read


def test_f6_0102_a_third_restored_state_is_inconclusive_not_refuted(tmp_path):
    """FR-2189: a restored state equal to neither reference nor control is None."""
    from types import SimpleNamespace

    check = PROBE_SPECS["DELETE_CCS_WING_REFINEMENT_ZONES"].assert_effect
    states = {
        "a": "v 0 0 0\nv 1 0 0\nv 0 1 0\n",
        "b": "v 0 0 0\nv 2 0 0\nv 0 1 0\n",
        "c": "v 0 0 0\nv 3 0 0\nv 0 1 0\n",
    }

    def judge(directory: Path, restored: str) -> bool | None:
        """Judge four lofts: a reference, a setting that moved it, the control, the restored."""
        directory.mkdir()
        for name, state in zip(
            ("reference", "variant", "control", "restored"), ("a", "b", "b", restored), strict=True
        ):
            (directory / f"{name}.obj").write_text(states[state] + "f 1 2 3\n", encoding="utf-8")
        return check(SimpleNamespace(workdir=directory))

    assert judge(tmp_path / "back", "a") is True
    assert judge(tmp_path / "stuck", "b") is False
    assert judge(tmp_path / "third", "c") is None


def test_p0430_f538_remove_initialization_needs_an_initialized_before_state(tmp_path):
    """F-538: an already uninitialized session must not verify REMOVE_INITIALIZATION."""
    check = PROBE_SPECS["REMOVE_INITIALIZATION"].assert_effect
    art = _state(tmp_path, None, None)
    (tmp_path / "dump_after.txt").write_text("Solver: Not initialized\n", encoding="utf-8")
    (tmp_path / "dump_before.txt").write_text("Solver: Not initialized\n", encoding="utf-8")
    assert check(art) is None
    (tmp_path / "dump_before.txt").write_text("Solver: Initialized\n", encoding="utf-8")
    assert check(art) is True
    (tmp_path / "dump_after.txt").write_text("Solver: Initialized\n", encoding="utf-8")
    assert check(art) is False


# --- F6-1718: machine paths and scope refusals in probe evidence -------------


class _PathLog(list):
    """A log whose lines carry the probe folder, as a solver that quotes paths does."""

    def __init__(self, items, where):
        super().__init__(items)
        self.where = where

    def append(self, item):
        if "unable to comply" in item:
            item = f"ERROR: unable to open {self.where}/state.fsm"
        super().append(item)


class PathQuotingFake(FakeFlightStream):
    """Quotes the probe folder in its identity line and in its error lines."""

    def run_script(self, script_path, working_dir, timeout_s=None):
        self.where = str(working_dir)
        return super().run_script(script_path, working_dir, timeout_s)

    def _process_file(self, path):
        if not isinstance(self.log, _PathLog):
            self.log = _PathLog(self.log, self.where)
            self.log[0] = f"FlightStream version 26.1 build #0000000 from {self.where}"
        return super()._process_file(path)


def test_f_707_f_711_a_path_the_solver_quotes_never_reaches_the_evidence(tmp_path):
    """F-707, F-711, X-F-1336: the committed report carries no machine path,
    in the target-region error lines nor in the identity lines."""
    fake = PathQuotingFake(error_after_message="PYFS_EFFECT_PRINT")
    results, run = run_pilot(tmp_path, fake, commands=["PRINT"])
    result = results["PRINT"]
    assert result.outcome is ProbeOutcome.BROKEN
    folder = str(tmp_path)
    assert result.log_errors and "<probe folder>" in result.log_errors[0]
    assert folder not in " ".join(result.log_errors) and folder not in result.detail
    assert run.solver_identity and "<probe folder>" in run.solver_identity[0]
    assert all(folder not in line for line in run.solver_identity)


def test_f_806_x_f_1216_a_scope_refusal_of_one_spec_leaves_the_other_evidence(tmp_path):
    """F-806, X-F-1216: a spec whose target refuses the build is UNPROBED with
    its reason, and the run still returns every other command's evidence."""
    import dataclasses

    from pyflightstream.qa.errors import QaEvidenceError

    def refuse(script, workdir):
        raise QaEvidenceError("this receipt is scoped to another build")

    refusing = dataclasses.replace(PROBE_SPECS["PRINT"], build_target=refuse)
    run = probe_version(
        "26.120",
        workroot=tmp_path / "probes",
        executor=FakeFlightStream(),
        commands=["PRINT", "STOP"],
        specs={"PRINT": refusing, "STOP": PROBE_SPECS["STOP"]},
    )
    results = {result.command: result for result in run.results}
    assert results["PRINT"].outcome is ProbeOutcome.UNPROBED
    assert "scoped to another build" in results["PRINT"].detail
    assert results["STOP"].outcome is ProbeOutcome.VERIFIED


def test_f_562_a_saved_state_change_note_claims_no_stored_value():
    """F-562: fsm_changed proves only that the saved file differs, so the note stamped into
    verified evidence must not claim a specific stored value is carried."""
    from pyflightstream.qa.specs import PROBE_SPECS

    notes = [
        spec.effect_note
        for spec in PROBE_SPECS.values()
        if getattr(spec.assert_effect, "__qualname__", "").startswith("fsm_changed")
    ]
    assert len(notes) >= 9
    claims = [note for note in notes if "carries" in note]
    assert not claims, claims
    assert sum("not read back" in note for note in notes) >= 11


def test_x_f_0167_x_f_0541_the_catalog_docstring_and_frame_assumption_are_stated():
    import pyflightstream.qa.specs as specs

    text = open(specs.__file__, encoding="utf-8").read()
    assert "Three\ncommands carry no specification" not in text
    assert "recorded unprobed in every run" in (specs.__doc__ or "")
    assert "assume the probed simulation holds no frame of its own" in text
