"""Retained runtime, privacy and link checks, with shared test support."""

from __future__ import annotations

import ast
import importlib
import inspect
import re
import warnings
from pathlib import Path

import pytest
from pydantic import BaseModel

import pyflightstream
from pyflightstream.overview import _BASE_LAYERS, _CORE_LAYERS
from pyflightstream.reference import CONVENTIONS, conventions_markdown, render_html
from tests.tier1_offline.test_public_api import PUBLIC_MODULES


def test_help_html_carries_the_conventions_section():
    page = render_html()
    assert "<h2>Naming conventions</h2>" in page
    for title, _ in CONVENTIONS:
        assert title in page


def test_conventions_markdown_mirrors_the_same_home():
    text = conventions_markdown()
    assert text.startswith("## Naming conventions")
    for title, _ in CONVENTIONS:
        assert f"### {title}" in text


_UNIT_SUFFIX = re.compile(
    r"_(m|m2|m3|mm|um|deg|rad|s|hz|k|n|pa|kg|kg_m|kg_per_m|n_m2|per_m"
    # m_per_s2 since 0.30.0: an acceleration, the fixed wing's gravity (FSI-G).
    r"|rad_per_s|m_per_s|m_per_s2|millions)$"
)


_DIMENSIONLESS_OR_DEBT = {
    "vector_wrt_global",  # Rotor axis: a dimensionless direction, normalized at consumption.
    # D0/D2: distances divided by BREF and the power station x/R are ratios.
    "distance_bref",
    "half_width_bref",
    "half_height_bref",
    "spacing_bref",
    "station",
    # Normalized airfoil coordinates and chord fraction are dimensionless.
    "airfoil",
    # ComponentRecord (schema 0.2.0): the generic field names the record contract fixes
    # (coordinate, x_range, LE, t, upper, lower) are exempt per model in
    # _MODEL_DIMENSIONLESS_OR_DEBT below, so a float field of such a name on any other
    # model still needs a unit suffix.
    "local_fraction",  # fraction of the local chord or diameter in the deviation limit
    "interval_floor_fraction",  # fraction of the component length that floors station insertion
    "max_local_limit_ratio",  # measured distance over the local limit, a ratio
    "pitch_axis_chord_fraction",
    # (a) dimensionless by physics or by construction
    "cp",  # BaseRegionOperation: pressure coefficient, (p - p_ref) / dynamic pressure
    "growth_rate",  # RadialBoundaryMesh: ratio between successive cell sizes
    "reference_mach",  # SolverSettings: reference speed / speed of sound
    "calibration",  # FsiSetupSpec: property multipliers, each dimensionless
    # 0.25.0 F04: advanced solver factors the command database states with no unit
    # (a blending factor, a relaxation factor) or in jet wake diameters.
    "rotor_induced_velocity_blending",  # SolverSettings, ROTOR_INDUCED_VELOCITY_BLENDING
    "wake_numerical_relaxation",  # SolverSettings, SET_WAKE_NUMERICAL_RELAXATION
    "jet_wake_decay_normalized_length",  # SolverSettings, in jet wake diameters
    "end",  # ProbeLine.end (start is below): in the unit ProbesSpec.scale names (PFS-2029.07)
    # NL-TRST-7: RefinementStudySpec. The spacings are a cell size or a time step, in
    # whatever unit the study states (only their ratios enter the estimate); the
    # safety factor of the grid convergence index is a pure number.
    "spacings",
    "safety_factor",
    # FR-79, and the same reason as ProbeLine.end above: a probe shape is
    # stated in the unit its entry's `scale` names, metres OR rotor radii, so
    # a `_m` suffix would be a LIE on the rotor-radius path. The unit rides
    # the entry rather than the field, which is what makes one table serve
    # rotors of unlike size.
    "center",  # ProbeCircle.center
    "radius",  # ProbeCircle.radius
    "along_u",  # ProbeRectangle.along_u, a corner like origin below
    "along_v",  # ProbeRectangle.along_v
    # A DIRECTION AND NOT A LENGTH: the axis the disk is perpendicular to,
    # normalised on use, so its magnitude carries no meaning at all.
    "normal",  # ProbeCircle.normal
    # A survey lattice states its radii in tip
    # radii r/R, the convention of probes.build_lattice whose parameters they are.
    "r_inner",  # LatticeShape.r_inner, r/R
    "r_outer",  # LatticeShape.r_outer, r/R
    "hub_width",  # LatticeShape.hub_width, r/R
    "tip_width",  # LatticeShape.tip_width, r/R
    # v0.23.0 item 19. A DIRECTION, not a length: the shaft the rotor turns
    # about, normalised on use, so its magnitude carries no meaning. It is
    # also a str on the letter path, where a unit suffix would be nonsense.
    "axis",  # RotorBlock.axis
    # v0.23.0 item 9. REVOLUTIONS are a dimensionless count of turns, and the
    # spelling is the owner's own: "escreve last_revolutions_avg". A `_rev`
    # suffix would rename a field she named.
    "min_revolutions",  # PhaseLockedSpec.min_revolutions
    "last_revolutions_avg",  # PhaseLockedSpec.last_revolutions_avg
    # 0.25.0 F02: the same count of turns, for the surface time average.
    "last_revs",  # SurfaceTimeAveragingSpec.last_revs
    # 0.31.0 (G2). A PERCENTAGE, a dimensionless ratio of two means of one
    # quantity, so no SI unit suffix exists for it; `_pct` is the spelling the
    # per-revolution product's own drift columns use (`<col>_DRIFT_PCT`).
    "drift_limit_pct",  # PerRevolutionSpec.drift_limit_pct
    # 0.27.0 G03, an import operation of a raw mesh. `factors` are scale
    # factors, a ratio per axis. `vector` is a translation stated in the unit
    # the sidecar's [import] table names (the file's own unit), so a `_m`
    # suffix would be a LIE for a mesh written in millimetres: the unit rides
    # the table, as ProbeLine.end's rides its entry's `scale`.
    "factors",  # MeshOperation.factors
    "vector",  # MeshOperation.vector
    # 0.27.0 G06: a FRACTION, 0 to 1, of the swirl velocity an actuator disc
    # keeps downstream (SET_PROP_ACTUATOR_SWIRL), so there is no unit to carry.
    "swirl",  # ActuatorBlock.swirl
    # Unit DIRECTIONS in the reference frame, not lengths (FR-100).
    "axes",  # FramePlacement.axes
    "reference",  # RunRecord: the block by column name, SREF m2 and CREF/BREF/XMOM..ZMOM m
    "stiffness_scale_factor",  # multiplier on EI/GJ
    "chord_fraction",  # induction location divided by local chord, dimensionless
    "node_offset_chord_fraction",  # fraction of local chord
    "wake_development_revolutions",  # revolutions are counts
    "coupling_relaxation",  # relaxation factor in (0, 1]
    "thrust_tolerance_fraction",  # relative change of integrated force, N/N
    "averaging_window_revolutions",  # revolutions are counts
    "recording_revolutions",  # revolutions are counts
    "ratio",  # geometric spacing ratio (AxisSpec)
    # 0.28.0 G41, the provenance of a blade generated from its sections.
    "poisson_ratio",  # MaterialProvenance: Poisson's ratio, dimensionless by definition
    "thin_section_torsion_ratio",  # thin-section estimate over computed J, m^4 / m^4
    "reynolds",  # dimensionless by definition
    "mach",  # dimensionless by definition
    "heat_capacity_ratio",  # a ratio of two specific heats, dimensionless
    "convergence",  # solver residual target, dimensionless
    "variables",  # free per-case table, values untyped
    # The KEYS carry the units, which is the whole point of their
    # spelling: ALTFT is feet, dISA is Celsius, REmi is millions. A
    # suffix on the CONTAINER would be a claim about the container that
    # is not true of any one entry (PFS-2027.01).
    "flight_condition",
    # Same table, same keys, and therefore the same reason: it holds the
    # pins a setup artifact supplied for a row that did not state them
    # (PFS-2030.08), so MUPas is Pa s and ASMPS is m/s inside one dict.
    "flight_condition_defaults",
    "point",  # sweep point: axis name to value
    "values",  # sweep values along a declared axis
    "held",  # coordinates held along the same declared axes as `values`
    "default",  # command-schema default, type per command
    "residual",  # RunRecord: solver residual, dimensionless
    # RunRecord: the unsteady export window keyed by the ROW KEY that
    # stated it, and each key names its own count (EXPORT_UNSTEADY_AFTER_REV
    # in revolutions, EXPORT_UNSTEADY_AFTER_ITER in iterations), so the
    # unit rides the key inside the mapping rather than the field name
    # (PFS-2012.04; PFS-2031.18 fills it).
    "export_window",
    # 0.34.0 WAKE-LENGTH (FR-321). A LENGTH OVER THE ROTOR RADIUS, L / R: a
    # ratio of two lengths, so it carries no unit, and a `_m` suffix would be
    # a LIE (the metres are the rotor's, read from its block at conversion).
    "wake_termination_length",  # SolverSettings: the wake length in rotor radii
    # FR-323: a count of turns that bounds the steps a length converts to,
    # dimensionless as every revolution key above is.
    "wake_termination_revolutions_cap",  # SolverSettings: revolutions are counts
    # (b) naming debt pinned by released formats or frames
    "area",  # campaign.toml key (ReferenceData), m2 in docs
    "length",  # campaign.toml key (ReferenceData), m in docs
    "velocity",  # campaign.toml key, m/s in docs
    # Same model, same reason as its three neighbours: a campaign.toml
    # key carrying simulation length units, stated in the docstring. It
    # is spelled without a suffix so the four reference quantities read
    # as one set rather than three of one kind and one of another.
    "rotor_diameter",  # campaign.toml key (ReferenceData), m in docs
    # SolverSettings, the preset-mapping block. Cp is dimensionless by
    # definition, the stabilization strength is a dimensionless solver
    # factor, and a wake termination in revolutions is a count of turns.
    # Free memory in gigabytes a concurrent run needs: bytes have no SI suffix
    # in the list above, and the owner's decision states the floor in GB.
    "ram_floor_gb",  # RuntimeSettings, GB stated in the name and the docstring
    "minimum_cp",  # pressure coefficient floor, dimensionless
    "solver_stabilization",  # stabilization strength, dimensionless
    "wake_termination_revolutions",  # revolutions are counts
    "start",  # AxisSpec, frame units (m) stated in docstring
    "stop",  # AxisSpec, frame units (m) stated in docstring
    "spacing",  # AxisSpec, frame units (m) stated in docstring
    "origin",  # FrameDefinition, m stated in docstring
    "x_axis",  # FrameDefinition, unit vector
    "y_axis",  # FrameDefinition, unit vector
    "band_distance",  # GeometryGateReport, m stated in docstring
    "standoff",  # GeometryGateReport, m stated in docstring
    "distance",  # RefinementBand, m stated in docstring
    "diameter",  # BulkSeparation, m stated in docstring
    "tip_radius",  # ProbeLattice, m stated in docstring
    "stations",  # ProbeLattice, fractions of tip radius
    "ring_edges",  # ProbeLattice, fractions of tip radius
    "lateral_radius",  # ProbeLattice, m stated in docstring
    "lateral_stations",  # ProbeLattice, fractions
    "previous_displacements",  # FsiState, m per the FSIDisp contract
    # WakeEdgeImport: the solver's own argument name, and its unit is the
    # SIMULATION's length unit rather than a fixed SI one, which is what
    # `wake_edges.tolerance_unit()` reports out of the command database.
    # A `_m` suffix here would be a claim the command does not make.
    "tolerance",
    # 0.37.0 (item S10), two 26.125 setup values. A coupling convergence
    # threshold, dimensionless as `convergence` is: the manual (FSM-26.125
    # p.390) states it with no unit, default 1E-3.
    "aeroelastic_convergence_threshold",  # SolverSettings
    # The same coupling threshold, stated by an external FSI input.
    "convergence_threshold",  # ExternalStructure
    # A spring axis is a direction, a unit vector of no unit.
    "axis_body",  # SixDofSpringForce
    # A PERCENTAGE of the cross-section curve's length, a ratio, so no SI
    # suffix exists; `_pct` as in drift_limit_pct (FSM-26.125 p.298).
    "te_blend_length_pct",  # CcsImportOptions
}


#: Fields exempt on ONE model only (PFS-2210): ComponentRecord (schema 0.2.0) declares units
#: "mm" once, so its millimetre fields keep the contract's names; the rest are normalized
#: curve parameters in [0, 1]. Keyed by the model's dotted name so the exemption stays local.
_MODEL_DIMENSIONLESS_OR_DEBT: dict[str, dict[str, str]] = {
    "pyflightstream.script.solver_setup.StratfordBulkSeparation": {
        "pressure_coefficient": "dimensionless separated pressure coefficient (FSM-27.060 p.356)",
    },
    "pyflightstream.geometry.component.Station": {
        "coordinate": "station coordinate along the station axis, mm by the record's units field",
    },
    "pyflightstream.geometry.component.Region": {
        "x_range": "hybrid region interval along x, mm by the record's units field",
    },
    "pyflightstream.geometry.component.LiftingSplits": {
        "LE": "normalized curve parameter of the leading-edge split, in [0, 1]",
    },
    "pyflightstream.geometry.component.AzimuthSector": {
        "t": "normalized curve parameter, in [0, 1]",
    },
    "pyflightstream.geometry.component.Sides": {
        "upper": "normalized curve parameter of the upper split, in [0, 1]",
        "lower": "normalized curve parameter of the lower split, in [0, 1]",
    },
}


_REGISTERED_UNIT_DEBT = {
    "surface_roughness": "nm (SET_SURFACE_ROUGHNESS)",
    "crossflow_separation_diameter": "simulation length unit (SET_CROSSFLOW_SEPARATION_DIAMETER)",
    "crossflow_separation_mean_diameter": "simulation length unit (SET_CROSSFLOW_SEPARATION_CP)",
}


def test_registered_unit_debt_is_closed_and_names_its_unit():
    import inspect

    from pyflightstream.cases import SolverSettings
    from pyflightstream.script.helpers import solver_settings

    assert set(_REGISTERED_UNIT_DEBT) == {
        "surface_roughness",
        "crossflow_separation_diameter",
        "crossflow_separation_mean_diameter",
    }, "the registered unit debt is closed; suffix a new field instead"
    assert not set(_REGISTERED_UNIT_DEBT) & _DIMENSIONLESS_OR_DEBT, (
        "a unit-carrying field is not dimensionless and not released-format debt"
    )
    released = inspect.signature(solver_settings).parameters
    for name, unit in _REGISTERED_UNIT_DEBT.items():
        assert unit.strip(), name
        assert name in released, f"{name} no longer mirrors a released helper keyword"
        assert name in SolverSettings.model_fields, f"{name} is no longer a setup field"


def _model_float_fields() -> list[tuple[str, str]]:
    """Every (model, field) pair with float content in public modules."""
    pairs: list[tuple[str, str]] = []
    seen: set[type] = set()
    for name in PUBLIC_MODULES:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", DeprecationWarning)
                module = importlib.import_module(name)
        except ImportError:
            continue
        for _, cls in inspect.getmembers(module, inspect.isclass):
            if (
                issubclass(cls, BaseModel)
                and cls is not BaseModel
                and cls.__module__.startswith("pyflightstream")
                and cls not in seen
            ):
                seen.add(cls)
                for field_name, field in cls.model_fields.items():
                    if "float" in str(field.annotation):
                        pairs.append((f"{cls.__module__}.{cls.__name__}", field_name))
    return pairs


def _unit_violations(pairs: list[tuple[str, str]]) -> list[str]:
    """The (model, field) pairs with no unit suffix and no exemption, bare or for that model."""
    return [
        f"{model}.{field}"
        for model, field in pairs
        if not _UNIT_SUFFIX.search(field)
        and field not in _DIMENSIONLESS_OR_DEBT
        and field not in _REGISTERED_UNIT_DEBT
        and field not in _MODEL_DIMENSIONLESS_OR_DEBT.get(model, {})
    ]


def test_pfs2210_a_generic_field_name_is_exempt_on_its_own_model_only():
    """PFS-2210: `t` or `upper` on the record's model passes; the same name elsewhere is flagged."""
    exempt = [
        (model, field) for model, fields in _MODEL_DIMENSIONLESS_OR_DEBT.items() for field in fields
    ]
    assert exempt and not _unit_violations(exempt)
    planted = [("pyflightstream.somewhere.Other", field) for _, field in exempt]
    assert _unit_violations(planted) == [f"{model}.{field}" for model, field in planted]
    assert _unit_violations([("pyflightstream.geometry.component.Station", "t")]) != []


def test_pfs2210_every_per_model_exemption_names_a_live_float_field():
    """PFS-2210: an exemption whose model or field is gone is removed, not left to hide one."""
    live = set(_model_float_fields())
    for model, fields in _MODEL_DIMENSIONLESS_OR_DEBT.items():
        for field, reason in fields.items():
            assert (model, field) in live, f"{model}.{field} is not a float field of a public model"
            assert reason.strip()


def test_float_model_fields_carry_units_or_a_stated_reason():
    violations = _unit_violations(_model_float_fields())
    assert not violations, (
        f"float fields {violations} have neither an SI unit suffix nor an "
        "entry in the dimensionless/debt whitelist; units ride the names "
        "(house convention). Suffix the field, or whitelist it with a "
        "stated reason."
    )


def _imported_module_names(source: str, package: str) -> set[str]:
    """Every module ``source`` imports, as absolute dotted names.

    Normalised rather than collected raw, which is the difference between
    a guard and a guard-shaped thing. ``from X import y`` may import the
    NAME y from module X or the MODULE X.y, and the source alone cannot
    tell which, so both readings are recorded; a false positive here
    would only over-refuse an import direction, while the false negative
    the raw version had let the reversal through.

    Parameters
    ----------
    source : str
        Python source text.
    package : str
        Dotted package the source lives in, used to resolve the leading
        dots of a relative import.

    Returns
    -------
    set of str
        Absolute dotted module names, plus ``module.name`` for every
        name a ``from`` import binds.
    """
    found: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                parts = package.split(".")
                base = ".".join(parts[: len(parts) - node.level + 1])
                base = f"{base}.{node.module}" if node.module else base
            else:
                base = node.module or ""
            if not base:
                continue
            found.add(base)
            found.update(f"{base}.{alias.name}" for alias in node.names)
    return found


#: Public functions the design of 0.57.0 item 3 names ``check_...`` that measure and return the
#: measurement (the deviation record of a rebuilt surface). The name is the design's; the owner
#: decides whether it is kept or renamed, and this row is deleted with that decision.
_MEASURING_CHECKS = frozenset({"pyflightstream.workspace._geometry_check.check_against_original"})


def test_check_prefixed_functions_return_nothing():
    """The check_ prefix promises a refusal, not a measurement.

    Half of the diagnostics-versus-validators convention is mechanical:
    a function named check_ exists to raise, so it must not also hand
    back a value that a caller could mistake for the measurement. The
    noun half (a measurement is named for what it returns) is not
    mechanically decidable and stays prose.
    """
    offenders = []
    inspected = set()
    for name in PUBLIC_MODULES:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", DeprecationWarning)
                module = importlib.import_module(name)
        except ImportError:
            continue
        # Methods too, not only module-level functions: inspect.isfunction
        # over a MODULE does not return them, and half of this package's
        # check_ callables are methods (Entities.check_index,
        # Entities.check_boundary_count). A QA pass measured the earlier
        # version staying green while check_index was given a return
        # annotation.
        candidates = list(inspect.getmembers(module, inspect.isfunction))
        for _, cls in inspect.getmembers(module, inspect.isclass):
            if getattr(cls, "__module__", "").startswith("pyflightstream"):
                candidates.extend(inspect.getmembers(cls, inspect.isfunction))
        for attr, obj in candidates:
            if not attr.startswith("check_") or not obj.__module__.startswith("pyflightstream"):
                continue
            inspected.add(f"{obj.__module__}.{obj.__qualname__}")
            annotation = inspect.signature(obj).return_annotation
            if f"{obj.__module__}.{obj.__qualname__}" in _MEASURING_CHECKS:
                continue
            if annotation not in (None, "None", inspect.Signature.empty):
                offenders.append(f"{obj.__module__}.{obj.__qualname__} -> {annotation}")
    # Non-vacuity: the walk swallows ImportError per module, so a scan that
    # found nothing would report green. Four check_ callables are known to
    # exist; fewer means the scan stopped seeing them, not that they left.
    assert inspected
    assert not offenders, (
        f"check_ functions {offenders} return a value; a check_ function refuses "
        "and returns nothing (house convention). Name a function that MEASURES "
        "for the quantity it returns instead."
    )


def test_the_fsi_state_module_does_not_import_its_config_module():
    """The layering constraint the validator convention must not break.

    check_state_matches_config takes two integer counts rather than the
    FsiConfig that holds them, so fsi.state keeps its import surface to
    pydantic. A convention saying "pass the object, not its fields"
    would quietly undo that, so the direction is pinned here rather than
    trusted to prose.

    NOT the reason, stated because an earlier wording of the convention
    claimed it and a review pass measured it false: this does NOT keep
    pyflightstream.exceptions importable without the [fsi] extra. The
    catalog imports fsi.loads and fsi.state, which executes the fsi
    package __init__, which imports fsi.config regardless. Verified by
    importing the catalog and reading sys.modules.
    """
    module_name = "pyflightstream.fsi.state"
    package = module_name.rsplit(".", 1)[0]
    source = Path(inspect.getfile(importlib.import_module(module_name)))
    imported = _imported_module_names(source.read_text(encoding="utf-8"), package)
    assert "pyflightstream.fsi.config" not in imported, (
        "pyflightstream.fsi.state imports pyflightstream.fsi.config; that "
        "reverses the dependency direction and drags the config model into "
        "every import of the exception catalog. Pass the fields, not the object."
    )


def test_the_import_scan_sees_the_spelling_this_package_actually_uses():
    """Mutation proof for the scan above, on the form that defeated it.

    The first version collected `node.module` alone, so it caught
    `from pyflightstream.fsi.config import FsiConfig` and MISSED
    `from pyflightstream.fsi import config`. That miss is not exotic: it
    is this package's own idiom, written exactly that way in
    fsi/centrifugal.py and fsi/driver.py. A QA pass added the missed
    spelling to state.py and the guard stayed green, which makes it a
    guard that could not fail against the import a reader would write.

    Every spelling below must be seen, so the scan is proved against the
    forms rather than against one of them.
    """
    package = "pyflightstream.fsi"
    target = "pyflightstream.fsi.config"
    for source in (
        "from pyflightstream.fsi.config import FsiConfig",
        "import pyflightstream.fsi.config",
        "from pyflightstream.fsi import config",
        "from .config import FsiConfig",
        "from . import config",
        "from pyflightstream.fsi import beam, config",
    ):
        assert target in _imported_module_names(source, package), (
            f"the scan does not see {source!r} as importing {target}"
        )
    # And it must not fire on an import that is genuinely something else,
    # or it would refuse the module's real dependencies.
    for source in (
        "from pyflightstream.fsi import beam",
        "from pydantic import BaseModel",
        "from . import nodes",
    ):
        assert target not in _imported_module_names(source, package), (
            f"the scan wrongly reads {source!r} as importing {target}"
        )


_SRC = Path(pyflightstream.__file__).parent


_UNDRAWN_FLOOR_MODULES: tuple[str, ...] = (
    "_identifier_columns",
    "_matrix_identifiers",
    "_expressions",
    "_lengths",
    "_textio",
    "_tokens",
)


_ROOT_UNIT_ROWS: dict[str, float] = {
    **dict.fromkeys(
        (
            "_console",
            "_decimal",
            "_digest",
            "_fsi_calibration",
            "_fsm",
            "_fsm_fresh",
            "_maturity",
            "_mesh",
            "_retired_names",
            "_retired_tables",
            "_signature",
            "_yamlflow",
            "extras",
            "options",
            "testing",
        ),
        float(len(_CORE_LAYERS)),
    ),
    **dict.fromkeys(("_deprecations", "_progress", "overview"), len(_CORE_LAYERS) - 0.5),
    "_cli": len(_CORE_LAYERS) - 0.75,
    **dict.fromkeys(("utils", "reference"), 4.5),
    **dict.fromkeys(("probes", "fsi", "support"), 3.5),
    "farfield": 3.25,
    "geometry": 3.25,
    "exceptions": 0.0,
}


_NAMED_UNRANKED_ROOT_UNITS: dict[str, str] = {
    "__init__": "the package root imports post and run.records and is imported back by "
    "post, qa, results, run and workspace (a cycle)"
}


_LAYER_ROW: dict[str, float] = (
    {name: row for row, (names, _) in enumerate(_CORE_LAYERS) for name in names}
    | {name: len(_CORE_LAYERS) for names, _ in _BASE_LAYERS for name in names}
    | {name: len(_CORE_LAYERS) for name in _UNDRAWN_FLOOR_MODULES}
    | _ROOT_UNIT_ROWS
)


def _root_units(package: Path) -> list[str]:
    """Names of the units of the package root: every module and every package."""
    units = [p.stem for p in package.glob("*.py") if p.name != "__init__.py"]
    units += [d.name for d in package.iterdir() if (d / "__init__.py").is_file()]
    return sorted(units)


def _unranked_root_units(package: Path, rows: dict[str, float] | None = None) -> list[str]:
    """Root units of ``package`` that carry no layer row (the guard of PFS-2083.002)."""
    table = _LAYER_ROW if rows is None else rows
    return [name for name in _root_units(package) if name not in table]


def test_every_root_module_has_a_layer_row_and_the_named_exceptions_do_not_grow():
    """PFS-2083.002: no root unit is left without a row, and the exception list is counted."""
    assert _unranked_root_units(_SRC) == [], (
        "root units with no layer row (rank them in _ROOT_UNIT_ROWS from the imports "
        "they have; a unit with no row is not examined and can be a conduit)"
    )
    # No row names a unit that does not exist (a row nothing reads).
    stale = sorted(set(_ROOT_UNIT_ROWS) - set(_root_units(_SRC)))
    assert not stale, f"rows for units that do not exist: {stale}"
    assert (_SRC / "__init__.py").is_file()
    assert set(_NAMED_UNRANKED_ROOT_UNITS) == {"__init__"}


def test_the_undrawn_floor_modules_exist_and_have_the_floors_row():
    """A name in that tuple that matches no file would be a row nothing reads."""
    package = Path(__file__).parents[2] / "src" / "pyflightstream"
    for name in _UNDRAWN_FLOOR_MODULES:
        assert (package / f"{name}.py").is_file(), name
        assert _layer_row(f"pyflightstream.{name}") == len(_CORE_LAYERS)


def _layer_row(dotted: str) -> float | None:
    """Row of the module ``dotted`` names, or None when it has no layer."""
    parts = dotted.split(".")
    if len(parts) < 2 or parts[0] != "pyflightstream":
        return None
    return _LAYER_ROW.get(parts[1])


def _function_body_imports(source: str, package: str) -> list[tuple[str, int, set[str]]]:
    """Every import written inside a function body, with where it sits.

    ``ast.walk`` alone records no enclosing scope, so this descends from
    each :class:`ast.FunctionDef` and :class:`ast.AsyncFunctionDef`
    instead and collects the import nodes underneath it. A module-level
    ``if TYPE_CHECKING`` block is not a function body and is therefore
    never reached, which is what keeps annotation-only imports out of
    this scan without an exception for them.

    Parameters
    ----------
    source : str
        Python source text.
    package : str
        Dotted package the source lives in, used to resolve the leading
        dots of a relative import.

    Returns
    -------
    list of (str, int, set of str)
        One entry per import statement inside a function: the function
        name, the statement's line number, and the absolute dotted
        module names it may name (both readings of a ``from`` import,
        as in :func:`_imported_module_names`).
    """
    found: list[tuple[str, int, set[str]]] = []
    for outer in ast.walk(ast.parse(source)):
        if not isinstance(outer, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for node in ast.walk(outer):
            if isinstance(node, ast.Import):
                found.append((outer.name, node.lineno, {alias.name for alias in node.names}))
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    parts = package.split(".")
                    base = ".".join(parts[: len(parts) - node.level + 1])
                    base = f"{base}.{node.module}" if node.module else base
                else:
                    base = node.module or ""
                if not base:
                    continue
                names = {base}
                names.update(f"{base}.{alias.name}" for alias in node.names)
                found.append((outer.name, node.lineno, names))
    return found


def _upward_function_body_imports(path: Path) -> list[str]:
    """Report every function-body import of ``path`` that points upward."""
    dotted = "pyflightstream." + path.relative_to(_SRC).with_suffix("").as_posix().replace("/", ".")
    dotted = dotted.removesuffix(".__init__")
    own = _layer_row(dotted)
    if own is None:
        return []
    package = dotted.rsplit(".", 1)[0] if path.name != "__init__.py" else dotted
    offenders = []
    for function, lineno, targets in _function_body_imports(
        path.read_text(encoding="utf-8"), package
    ):
        rows = {row for row in (_layer_row(target) for target in targets) if row is not None}
        higher = [row for row in rows if row < own]
        if higher:
            names = sorted(
                target
                for target in targets
                if ((row := _layer_row(target)) is not None and row < own)
            )
            offenders.append(
                f"{path.relative_to(_SRC).as_posix()}:{lineno} in {function}() imports "
                f"{', '.join(names)}"
            )
    return offenders


@pytest.mark.requirement("NFR-23")
def test_no_function_body_import_reaches_a_higher_layer():
    """The layer rule, with an EMPTY permitted set (OPS-2007.02.03).

    Dependencies flow downward (CONTRIBUTING.md, "Layout"), and a function-body
    import does not make an upward one legal: deferring the import to
    call time hides the direction from every module-level reader without
    changing it. This guard therefore carries no allowlist, no per-module
    skip and no permitted set, because a guard carrying a list is a guard
    whose list grows.

    What it deliberately does NOT fire on, each because the layer rule
    says nothing about it rather than because it was excused: an import
    of a module with no core-stack row (a side branch such as
    `pyflightstream.fsi`, or `pyflightstream.extras`), an import inside
    the SAME row (`qa` reaching `qa`, `script` reaching `script`), and a
    third-party or standard-library import.
    """
    offenders: list[str] = []
    walked = 0
    for module in sorted(_SRC.rglob("*.py")):
        walked += 1
        offenders.extend(_upward_function_body_imports(module))
    # Non-vacuity: a walk that found no file would report green.
    assert walked
    assert not offenders, (
        "these function-body imports point at a HIGHER layer:\n  "
        + "\n  ".join(offenders)
        + "\nDeferring an import to call time does not change its direction. "
        "Move the code to the layer that owns the dependency, or move the "
        "shared name below both. There is no permitted set to add it to."
    )


def test_the_function_body_scanner_reports_a_restored_deferral():
    """Mutation proof for the guard above, on the deferrals it replaced.

    The success condition here is the scanner FIRING: one of the five
    call-time imports the matrix reader used to carry is restored as a
    fixture and must be reported. Without this, a scanner that silently
    stopped descending into function bodies would leave the guard above
    green with every original defect back in place.
    """
    restored = (
        "def plan_matrix(path):\n"
        "    from pyflightstream.run import plan_campaign\n"
        "    return plan_campaign(path)\n"
    )
    found = _function_body_imports(restored, "pyflightstream.cases")
    assert [(name, sorted(targets)) for name, _, targets in found] == [
        ("plan_matrix", ["pyflightstream.run", "pyflightstream.run.plan_campaign"])
    ]
    # NESTED, and this half was added because the adversarial pass got the
    # scanner past the fixture above: replacing its `ast.walk(outer)` with
    # `outer.body` reports a deferral written at the top of a function and
    # MISSES every one written inside a branch, a loop, a `try` or an inner
    # function. That is not an exotic shape: `_sectional_loads_type` in
    # results/tables.py writes its import inside a `try`, so the very
    # module this guard was built against uses it. Each spelling below must
    # be seen, or the guard has a hole with no exception list to name it.
    for source in (
        "def f(x):\n"
        "    if x:\n"
        "        from pyflightstream.run import plan_campaign\n"
        "    return x\n",
        "def f(x):\n"
        "    try:\n"
        "        from pyflightstream.run import plan_campaign\n"
        "    except ImportError:\n"
        "        return None\n",
        "def f(x):\n    for _ in range(x):\n        from pyflightstream.run import plan_campaign\n",
        "def f(x):\n"
        "    def inner():\n"
        "        from pyflightstream.run import plan_campaign\n"
        "    return inner\n",
        "class C:\n    def method(self):\n        from pyflightstream.run import plan_campaign\n",
        "def f(x):\n    import pyflightstream.run\n",
    ):
        targets = {name for _, _, names in _function_body_imports(source, "x") for name in names}
        assert "pyflightstream.run" in targets, (
            f"the scanner does not see the deferral in:\n{source}"
        )

    # RELATIVE spellings, which are how the same upward import is written
    # from inside the package and which resolve to nothing unless the
    # leading dots are counted against the importing package. `from ..run
    # import plan_campaign` inside cases/matrix.py is the exact deferral
    # this lane deleted, written the other way.
    #
    # Checked by LAYER ROW rather than by the exact dotted name, because
    # `from ..run.matrix import run_matrix` resolves to
    # `pyflightstream.run.matrix` and never to `pyflightstream.run`, and
    # what the guard reads is the row a name sits in. An assertion on the
    # spelling would fail on a scanner that is right.
    # Since 0.33.0 (AD-09, P0330-WP1) `run` and `workspace` are two rows,
    # so each spelling carries the layer whose row it must resolve to.
    for source, package, layer in (
        ("def f(x):\n    from ..run import plan_campaign\n", "pyflightstream.cases", "run"),
        ("def f(x):\n    from .. import run\n", "pyflightstream.cases", "run"),
        ("def f(x):\n    from ..run.matrix import run_matrix\n", "pyflightstream.cases", "run"),
        ("def f(x):\n    from .run import plan_campaign\n", "pyflightstream", "run"),
        (
            "def f(x):\n    from ..workspace.inputs import resolve_setup\n",
            "pyflightstream.cases",
            "workspace",
        ),
    ):
        targets = {
            name for _, _, names in _function_body_imports(source, package) for name in names
        }
        expected_row = _layer_row(f"pyflightstream.{layer}")
        assert expected_row in {_layer_row(name) for name in targets}, (
            f"the scanner does not resolve the relative deferral in:\n{source}"
            f"(package {package}); it saw {sorted(targets)}"
        )
    assert _layer_row("pyflightstream.run") < _layer_row("pyflightstream.cases"), (
        "the layer rows say `run` is not above `cases`, so the guard could "
        "not refuse the deferral this package spent three releases carrying"
    )
    # And the same statement at MODULE level is not this guard's business:
    # it is the direction guard's, and a scanner that reported it here
    # would fire on every legal import in the package.
    assert _function_body_imports("from pyflightstream.run import plan_campaign", "x") == []


def test_the_function_body_scanner_leaves_the_legitimate_shapes_alone():
    """The four shapes that must NOT fire, proved one by one.

    A guard with no exception list is only honest if it never needed one,
    so each shape the package legitimately writes is measured here rather
    than asserted in prose. A scanner that over-refused would otherwise
    be repaired by adding the permitted set this item exists to refuse.
    """
    same_layer = (
        "def probe_version(v):\n    from pyflightstream.qa import specs\n    return specs\n"
    )
    assert _function_body_imports(same_layer, "pyflightstream.qa")
    assert _layer_row("pyflightstream.qa") == _layer_row("pyflightstream.post")
    # Since 0.40.0 (PFS-2083.002) a side branch has a row too: it sits between the
    # rows its imports and its importers fix, so it can point up and be refused.
    assert _layer_row("pyflightstream.fsi") == 3.5
    assert _layer_row("pyflightstream.extras") == len(_CORE_LAYERS)
    assert _layer_row("pyflightstream.utils") == 4.5
    # And the base-exception module is BELOW the stack rather than
    # outside it, which is a different thing and used to be conflated.
    # A floor gets the row after the last core row, so every package
    # import it makes is upward and the walk examines it instead of
    # discarding the file.
    assert _layer_row("pyflightstream._errors") == len(_CORE_LAYERS)
    assert _layer_row("pyflightstream._atmosphere") == len(_CORE_LAYERS)
    # `_digest` is a floor by behaviour and, since 0.40.0, has the floor's row
    # in _ROOT_UNIT_ROWS (it is still not a declared base layer of the
    # overview table, which is a design call registered rather than taken).
    assert _layer_row("pyflightstream._digest") == len(_CORE_LAYERS)
    # Third party and standard library resolve to no row either.
    assert _layer_row("trimesh") is None
    assert _layer_row("pathlib") is None


def test_an_exception_more_than_one_layer_names_is_defined_below_them_all():
    """OPS-2007.02.01: a shared refusal is vocabulary, not an upward reach.

    `InputArtifactError` was defined in `pyflightstream.workspace.inputs`,
    which is the layer that RAISES it, while the layers that bind a run
    matrix to the input library CATCH it and re-raise with the row and
    the file they were resolving. Reaching up for the type alone is what
    three of the five call-time imports in `cases/matrix.py` were, and
    the hoist removed those three by moving the code rather than by
    fixing the reason, so the reason is fixed here: the class lives in
    `pyflightstream._errors`, which sits below every layer and imports
    nothing from this package.

    Asserted as a PROPERTY rather than as a path, so the rule survives
    the class moving again: whatever module defines it must carry no
    core-stack layer row at all, which is what "below every layer" means
    in the terms this file already uses.

    Nothing a user writes changes. The name is re-exported by
    `pyflightstream.workspace` and by the catalog, both bases are kept,
    and the three attributes are kept; all four are asserted here rather
    than left to the docstring, because "the public names are unchanged"
    is half of this item's acceptance.
    """
    import pyflightstream.exceptions as catalog
    import pyflightstream.workspace as workspace_package
    import pyflightstream.workspace.inputs as inputs_module

    catalogued = catalog.InputArtifactError
    assert catalogued is workspace_package.InputArtifactError is inputs_module.InputArtifactError, (
        "the three public spellings of InputArtifactError no longer name one "
        "class, so which one a caller caught decides whether they catch it"
    )
    # "Below all of them" used to be spelled `is None`, which conflated
    # below-the-stack with outside-it: a side branch also has no row. A
    # declared floor now carries a row BELOW every core row, so the
    # property is stated as the comparison it always meant.
    row = _layer_row(catalogued.__module__)
    assert row is None or row >= len(_CORE_LAYERS), (
        f"InputArtifactError is defined in {catalogued.__module__}, which sits "
        f"in layer row {row} of the core stack. "
        "An exception type that more than one layer names has to live BELOW "
        "all of them, or the lower one reaches upward for the name and pays "
        "for it with an import deferred to call time."
    )
    assert catalogued.__module__.rsplit(".", 1)[-1].startswith("_"), (
        f"{catalogued.__module__} is a public module; the shared-refusal home "
        "is private, and the class is reached through the catalog or through "
        "the layer that owns what it describes"
    )
    # The bases a caller already writes `except` against, and the three
    # attributes the message promises are readable without parsing it.
    assert issubclass(catalogued, RuntimeError)
    assert issubclass(catalogued, catalog.PyflightstreamError)
    error = catalogued("x", kind="reference", artifact_id="9001", available=("a",))
    assert (error.kind, error.artifact_id, error.available) == ("reference", "9001", ("a",))


@pytest.mark.requirement("NFR-23")
def test_the_matrix_reader_imports_nothing_above_the_cases_layer():
    """OPS-2007.02.02: the reader stops reaching into run and workspace.

    `cases/matrix.py` used to carry seven indented imports of the two
    layers above it, five at call time and two under `TYPE_CHECKING`, and
    the count going to zero is this item's acceptance. Asserted at ANY
    level rather than at call time only, because the annotation-only pair
    recorded the same upward dependency in the type checker's view; the
    binding half of the module moved to `pyflightstream.workspace.matrix`
    and the execution half to `pyflightstream.run.matrix`, where each
    import is ordinary and points down or sideways.
    """
    module = _SRC / "cases" / "matrix.py"
    imported = _imported_module_names(module.read_text(encoding="utf-8"), "pyflightstream.cases")
    upward = sorted(
        name
        for name in imported
        if name == "pyflightstream.run"
        or name == "pyflightstream.workspace"
        or name.startswith(("pyflightstream.run.", "pyflightstream.workspace."))
    )
    assert not upward, (
        f"pyflightstream.cases.matrix imports {upward}; the run and workspace "
        "layers sit ABOVE cases, and an import under TYPE_CHECKING or inside a "
        "function body records the same dependency. The binding half belongs to "
        "pyflightstream.workspace.matrix and the execution half to "
        "pyflightstream.run.matrix."
    )


def _runtime_imported_module_names(
    source: str, package: str, *, module_level_only: bool
) -> set[str]:
    """Every module ``source`` imports AT RUNTIME, as absolute dotted names.

    The difference from :func:`_imported_module_names` is what it does
    NOT see. That helper walks the whole tree with ``ast.walk`` and knows
    nothing of nesting, so an annotation-only import inside
    ``if TYPE_CHECKING:`` is indistinguishable from one the interpreter
    executes. A guard about what a module DEPENDS ON at import time has
    to tell those apart, or it can neither go green on a module that
    keeps only the annotation nor refuse one that does not.

    Both readings of a ``from`` import are recorded, exactly as
    :func:`_imported_module_names` documents and for the same reason.

    Parameters
    ----------
    source : str
        Python source text.
    package : str
        Dotted package the source lives in, used to resolve the leading
        dots of a relative import.
    module_level_only : bool
        With True only top-level statements are read, which is the
        condition a deferred convenience import is judged against. With
        False every runtime import in the file is read, function bodies
        included. Keyword-only, so neither reading can hide in a call.

    Returns
    -------
    set of str
        Absolute dotted module names, plus ``module.name`` for every
        name a ``from`` import binds.
    """
    found: set[str] = set()

    def record(node: ast.Import | ast.ImportFrom) -> None:
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
            return
        if node.level:
            parts = package.split(".")
            base = ".".join(parts[: len(parts) - node.level + 1])
            base = f"{base}.{node.module}" if node.module else base
        else:
            base = node.module or ""
        if not base:
            return
        found.add(base)
        found.update(f"{base}.{alias.name}" for alias in node.names)

    def is_type_checking_guard(node: ast.stmt) -> bool:
        if not isinstance(node, ast.If):
            return False
        test = node.test
        if isinstance(test, ast.Name):
            return test.id == "TYPE_CHECKING"
        return isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING"

    def visit(body: list[ast.stmt], *, top_level: bool) -> None:
        for node in body:
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                record(node)
            elif is_type_checking_guard(node):
                # Never descended into: the interpreter does not run it.
                continue
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if not module_level_only:
                    visit(node.body, top_level=False)
            elif isinstance(node, ast.ClassDef):
                visit(node.body, top_level=top_level)
            elif hasattr(node, "body"):
                nested = getattr(node, "body", [])
                visit(list(nested), top_level=top_level)
                for attribute in ("orelse", "finalbody"):
                    visit(list(getattr(node, attribute, [])), top_level=top_level)
                for handler in getattr(node, "handlers", []):
                    visit(list(handler.body), top_level=top_level)

    visit(ast.parse(source).body, top_level=True)
    return found


def test_the_runtime_import_scan_separates_deferred_from_annotation_only():
    """Mutation proof for the runtime scan, on the three cases that decide it.

    Written before the guard it serves, because the guard's whole value
    is the distinction: an annotation-only import must read ABSENT in
    both readings, a deferred one must read absent at module level and
    PRESENT whole-file, and a plain module-level one must read present in
    both. A scan that collapsed any pair would make the guard below
    unable to fail.
    """
    target = "pyflightstream.workspace"
    package = "pyflightstream.results"

    annotation_only = (
        "from typing import TYPE_CHECKING\n"
        "if TYPE_CHECKING:\n"
        "    from pyflightstream.workspace import CampaignWorkspace\n"
    )
    assert target not in _runtime_imported_module_names(
        annotation_only, package, module_level_only=True
    )
    assert target not in _runtime_imported_module_names(
        annotation_only, package, module_level_only=False
    )

    deferred = (
        "def _as_workspace(root):\n"
        "    from pyflightstream.workspace import CampaignWorkspace\n"
        "    return CampaignWorkspace(root)\n"
    )
    assert target not in _runtime_imported_module_names(deferred, package, module_level_only=True)
    assert target in _runtime_imported_module_names(deferred, package, module_level_only=False)

    plain = "from pyflightstream.workspace import CampaignWorkspace\n"
    assert target in _runtime_imported_module_names(plain, package, module_level_only=True)
    assert target in _runtime_imported_module_names(plain, package, module_level_only=False)

    # The dotted-attribute spelling of the guard, which this package also
    # writes, must be recognised as the same thing.
    dotted_guard = (
        "import typing\n"
        "if typing.TYPE_CHECKING:\n"
        "    from pyflightstream.workspace import CampaignWorkspace\n"
    )
    assert target not in _runtime_imported_module_names(
        dotted_guard, package, module_level_only=False
    )


@pytest.mark.requirement("NFR-23")
def test_the_results_tables_module_imports_the_workspace_layer_nowhere_at_runtime():
    """OPS-2009.02.05, taken on the DELETE branch rather than blessed.

    `results/tables.py` carried a convenience import of the execution
    layer inside `_as_workspace`, deferred to call time so that
    `parse_run_loads` and `sweep_table` could take a bare root path. That
    is the results layer reaching UPWARD into run/workspace, and the two
    readings of AD-01 were to bless it as a stated exception or to
    delete it. It is deleted: both entry points require a constructed
    `CampaignWorkspace`, which is what makes the empty permitted set of
    `test_no_function_body_import_reaches_a_higher_layer` able to go
    green at all.

    Whole-file absence, not module-level absence: the blessing rested on
    the import staying deferred, and there is no blessing left to rest
    on. Since 0.29.0 (GEO-060 B1) the annotation-only import under
    `TYPE_CHECKING` is gone too, replaced by two structural protocols
    defined in the module, so the scan reads EVERY import at any level,
    as the matrix reader's guard above does: an annotation-only import
    records the same upward dependency in the type checker's view.
    """
    module = _SRC / "results" / "tables.py"
    imported = _imported_module_names(module.read_text(encoding="utf-8"), "pyflightstream.results")
    reaching = sorted(
        name
        for name in imported
        if name == "pyflightstream.workspace" or name.startswith("pyflightstream.workspace.")
    )
    assert not reaching, (
        f"pyflightstream.results.tables imports {reaching}; the results layer "
        "sits BELOW run/workspace, and deferring the import to call time or "
        "hiding it under TYPE_CHECKING does not change that. Annotate with "
        "the module's own _ManifestRecord / _ManifestWorkspace protocols. "
        "Both public entry points take a "
        "constructed CampaignWorkspace, so the coercion helper has no reason "
        "to exist."
    )


def test_every_collect_outputs_call_names_its_datapoint():
    """FR-92: the one caller outside tests was missed, and green said nothing.

    `collect_outputs` gained a required keyword at 0.16.0 and twenty-one call
    sites in `tests/` were swept. `docs/examples/_sources/steady_polar.py` was not, and the
    suite stayed green: the example IS executed as a subprocess and its exit
    code IS asserted, but the call sits inside the branch that needs a solver
    executable and the test passes none, so the whole half of the example that
    uses the workspace API is never entered. Three lenses found it by reading
    and no test could.

    THIS IS THE STATIC CHECK THE QUALITY LENS ASKED FOR, and it is about the
    CLASS rather than about that one line: any call to this method that does
    not name a datapoint would land the files in a folder the assessor never
    reads, or raise after the solver has run and cost a licensed seat per
    point.

    Scoped to the surfaces a USER copies from -- the package and the examples.
    Tests are excluded deliberately: a test may construct the refusal itself.
    """
    # ANCHORED ON THIS TEST FILE AND NOT ON THE INSTALLED PACKAGE, which is
    # what the first version did and what the release job caught: against the
    # WHEEL, `pyflightstream.__file__` is in site-packages and there is no
    # `examples/` beside it, so the guard refused a tree it was never looking
    # at. It asks a question about the REPOSITORY -- are the call sites a user
    # copies from correct -- and the repository is this file's own ancestor in
    # both runs, because CI checks the repo out and runs its tests against the
    # installed distribution.
    repo = Path(__file__).resolve().parents[2]
    roots = [repo / "src", repo / "examples", repo / "docs/examples/_sources"]
    missing = [str(p) for p in roots if not p.is_dir()]
    assert not missing, (
        f"{', '.join(missing)} is not there, so this check would pass by looking at "
        "nothing. It reads the repository the tests were checked out from, whatever "
        "distribution they are exercising."
    )
    # THE ARGUMENT LIST IS READ BY BALANCING PARENTHESES, not by a non-greedy
    # match to the first `)`. The first writing used `\((.*?)\)`, which stops
    # at the first closing bracket in the text: a call whose argument list
    # contains a nested call, `[sim_dir / str(name) for name in owned]`, was
    # truncated at `str(name)` and its `datapoint=` two lines later was
    # invisible. That produced a false finding against a correct call, and it
    # is the WORSE half that matters: the same truncation would have hidden a
    # genuine offender written with any nested call, so the guard had a hole
    # exactly where a real call site is most likely to be complicated.
    # Measured 2026-09-14 on `run/collect.py`.
    offenders = []
    marker = ".collect_outputs"
    for root in roots:
        for path in sorted(root.rglob("*.py")):
            text = path.read_text(encoding="utf-8")
            start = text.find(marker)
            while start != -1:
                open_at = text.find("(", start)
                if open_at == -1:
                    break
                depth, index = 0, open_at
                while index < len(text):
                    if text[index] == "(":
                        depth += 1
                    elif text[index] == ")":
                        depth -= 1
                        if depth == 0:
                            break
                    index += 1
                arguments = text[open_at + 1 : index]
                if "datapoint" not in arguments:
                    line = text[:start].count("\n") + 1
                    offenders.append(f"{path.parent.name}/{path.name}:{line}")
                start = text.find(marker, index)
    assert not offenders, (
        "collect_outputs is called without naming its datapoint at "
        f"{', '.join(offenders)}. The keyword is required since 0.16.0 (FR-92): "
        "without it the call raises after the solver has run, which costs a "
        "licensed seat per point, and that is how the shipped example broke "
        "while the suite stayed green"
    )
