"""Physical conventions of post columns outside the family tables (FR-3779)."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import replace
from typing import Any

from pyflightstream.post._family_columns import ColumnSpec
from pyflightstream.post._manifest_schema import cp_export_specs

_PAGE = "docs/pproc/products-json.md#column-conventions"
_SCALAR = "scalar"
_KEY = "identifier or category"
_SIGNS = {
    "x": "positive along +x",
    "y": "positive along +y",
    "z": "positive along +z",
}
_UNITS = {
    "s": "time_s TIME_S TIME Time Observer_time_s TIME_START_S TIME_END_S",
    "Hz": "FREQ_HZ FREQUENCY_HZ BIN_HZ SAMPLE_RATE_HZ BPF_HZ SAMPLING_HZ SAMPLING_RATE_HZ",
    "Pa": "PRESSURE_PA AMPLITUDE_PA RMS_PA GUTIN_RMS_PA REFERENCE_RMS_PA",
    "dB": "LEVEL_DB OASPL_DB SPL_DB DELTA_DB",
    "m": (
        "STATION_R_M station_radius_m deflection_m prescribed_median_m prescribed_p95_m "
        "import_median_m import_p95_m STATION_M RADIUS_M R_M X_M Y_M Z_M"
    ),
    "deg": (
        "AZIMUTH_DEG azimuth_deg AZIMUTH AZIMUTH_MIN AZIMUTH_MAX CLOCKING PHASE_DEG "
        "H1_PHASE_DEG H2_PHASE_DEG CHI_DEG ALPHA_LOW ALPHA_HIGH twist_deg "
        "prescribed_azimuth_deg ANGLE_DEG THETA_DEG"
    ),
    "%": (
        "SPAN_PCT_K_GT_0_05 SPAN_PCT_K_GT_0_1 THRUST_PCT_K_GT_0_1 TORQUE_PCT_K_GT_0_1 "
        "GCI_FINE DRIFT_PCT"
    ),
    "m/s": "VX VY VZ VTOT VELOCITY",
    "-": (
        "FLUID ROTOR ROTOR_ID ROTOR_NAME FAMILY FAMILY_ID GROUP GROUP_ID POINT_ID RUN_ID "
        "REDUCTION QUANTITY blade STEP PLANE PROBE FRAME FRAME_ID RUN STEP_ID INDEX "
        "SOURCE TIME_STEP Time-step SAMPLE SAMPLES OBSERVER NAME LABEL FAMILY_INDEX "
        "SAMPLE_ID STEPS_USED ORDER HARMONIC BPF_ORDER CODE RANGE BIN CODEBOOK_VERSION "
        "codebook_version run_index CASE SETTING ENTRY SECTION BLADE FREQUENCY_INDEX "
        "WINDOW REVOLUTIONS REVOLUTION STATIONS R_OVER_R CYCLE POSITION POSITIONS "
        "AZIMUTHS DISTINCT_AZIMUTHS HARMONICS MESH_FACES "
        "section_points misplaced not_judged SECTION_ID VALID CODE KEPT REASON "
        "NOTE POL REFERENCE METHOD TARGET VARIANT POLAR_ID COEFFICIENT REDUCTION_ID "
        "CORRECTION_ROUTE CALIBRATION_SHA256 RATIO REVOLUTION_ID VERSION "
        "Transition MACH_LOCAL CP_REF CP CP0 CF TRANSITION Mach_Total MACH1 "
        "K_1P K_1P_MIN K_1P_MAX K_1P_MEAN K_1P_SOURCE "
        "CT_ROTOR CT_PROPELLER MU_ROTOR LAMBDA_C LAMBDA_I CN_LOW CN_HIGH "
        "F1 F2 F3 ORDER EXTRAPOLATED U_NUM SAFETY_FACTOR"
    ),
}
_UNIT = {name: unit for unit, names in _UNITS.items() for name in names.split()}
_VECTORS = {
    "F": ("N", "force"),
    "M": ("N m", "moment"),
    "C": ("-", "force coefficient"),
    "CM": ("-", "moment coefficient"),
}
_EXPORT = {spec.name: spec for spec in cp_export_specs()}


def run_convention(name: str) -> tuple[str | None, str]:
    """Return the orientation and positive sense of a run parameter."""
    if name in {"XMOM", "YMOM", "ZMOM"}:
        return "mesh", _SIGNS[name[0].lower()]
    if name in {"ALPHA", "BETA"}:
        return "B", "positive incidence" if name == "ALPHA" else "positive sideslip"
    if name == "RPM_CLOCK" or re.fullmatch(r"RPM\d+", name):
        return "declared shaft", "positive right-hand about the declared axis"
    if named := re.fullmatch(r"(PITCH|TOE)(\d+)", name):
        axis = "y" if named[1] == "PITCH" else "z"
        return "B", f"positive right-hand about {axis} in the shaft rotation"
    if name == "THRUST":
        return "actuator disc", "positive thrust"
    return None, "as declared" if name == "J" else "unsigned or as written"


def complete_column(column: dict[str, Any]) -> None:
    """Complete conventions common to a published ColumnSpec and a block entry."""
    name = column["name"]
    if "source" in column:
        frame, sign = run_convention(name)
        column.update(frame=frame, sign=sign, quantity=column["source"])
    if not column.get("sign"):
        column["sign"] = _sense(name, column.get("frame"))


def _sense(name: str, frame: str | None) -> str:
    if name in {"FLUID", "FAMILY", "GROUP", "ROTOR", "POINT", "POL"} or name.endswith("_ID"):
        return _KEY
    if name in {"ETA", "ETAW", "ETAS", "ETAB", "P", "CP"} or name.startswith("ETAR"):
        return "signed by the shaft power"
    if name.startswith(("CQ", "CM", "Cl", "Cm", "Cn")) and frame:
        return "right-hand about the stated axis"
    if name.startswith("CT") and frame:
        return "positive forward"
    if name.lower() in {"x", "y", "z", "vx", "vy", "vz", "nx", "ny", "nz"}:
        return _SIGNS[name[-1].lower()]
    if name in {"Fx", "Fz", "Fx_int", "Fz_int", "X_QC", "Z_QC"}:
        return _SIGNS[name[1 if name.startswith("F") else 0].lower()]
    if name.startswith(("FX_", "FY_", "FZ_")):
        return _SIGNS[name[1].lower()]
    if name.startswith(("MX_", "MY_", "MZ_")):
        return f"right-hand about {name[1].lower()}"
    return "as stated" if frame else _SCALAR


def _spec(
    name: str, unit: str, frame: str | None, quantity: str, sign: str = _SCALAR
) -> ColumnSpec:
    return ColumnSpec(name, unit, frame, quantity, _PAGE, sign)


def _owner_frame(owner: str) -> str:
    """Return the frame of a plotted name: MRP_<group>, <rotor>_SMRP or <rotor>_RMRP."""
    if owner.endswith(("_SMRP", "_RMRP")):
        return owner
    return "MRP" if owner == "MRP" or owner.startswith("MRP_") else "as recorded"


def _load(name: str) -> ColumnSpec | None:
    """Resolve a history load, preserving case-sensitive force and moment names."""
    match = re.fullmatch(r"(CM|M|F|C)([XYZxyz])_(.+)", name)
    if match:
        token, axis, owner = match.groups()
        unit, quantity = _VECTORS[token]
        frame = _owner_frame(owner)
        direction = axis.lower()
        sign = f"right-hand about {direction}" if token.endswith("M") else _SIGNS[direction]
        return _spec(name, unit, frame, quantity, sign)
    if name.startswith(("THRUST_", "TORQUE_")):
        torque = name.startswith("TORQUE_")
        return _spec(
            name,
            "N m" if torque else "N",
            "shaft",
            "shaft torque" if torque else "shaft thrust",
            "right-hand about the shaft" if torque else "positive forward",
        )
    return None


def _temporal_column(name: str) -> ColumnSpec | None:
    """Expand quantity and group in a time history or in a stamped step series."""
    if frame_load := re.fullmatch(r"(CL|CD0|CDI|CD|CY|Cl|Cm|Cn)_(.+?)_(.+)", name):
        label, first, rest = frame_load.groups()
        frame = _owner_frame(f"{first}_{rest}")
        owner = rest if frame == "MRP" else first if rest in {"SMRP", "RMRP"} else f"{first}_{rest}"
        sense = {
            "CL": "positive up",
            "CY": "positive right",
            "CD": "positive aft",
            "CD0": "positive aft",
            "CDI": "positive aft",
        }.get(label, "right-hand about the plotted axis")
        return _spec(name, "-", frame, f"{label} of {owner}", sense)
    if forces := re.fullmatch(r"(.+)_(C[xyz]|CL|CDi|CDo|CM[xyz])", name):
        family, component = forces.groups()
        sign = {"CL": "positive up", "CDi": "positive aft", "CDo": "positive aft"}.get(component)
        if not sign:
            sign = (
                _SIGNS[component[-1]]
                if component[1] != "M"
                else "right-hand about " + component[-1]
            )
        return _spec(name, "-", "export", f"{component} of {family}", sign)
    return None


def _clock_and_speed_spec(name: str) -> ColumnSpec | None:
    if name in {"TIME_START_S", "TIME_END_S", "time_s", "TIME_S"}:
        return _spec(
            name, "s", None, "time at the observer or sample", "positive with elapsed time"
        )
    if name == "BIN_HZ":
        return _spec(name, "Hz", None, "spectrum bin frequency", "non-negative frequency")
    if name == "BIN_OFFSET_BINS":
        return _spec(name, "-", None, "offset in frequency bins", "signed relative to the tone")
    if name in {"RPM", "SHAFT_RPM"}:
        return _spec(name, "rev/min", "shaft", "shaft speed", "right-hand about shaft")
    return None


def _structural_and_noise_spec(name: str, folder: str) -> ColumnSpec | None:
    if folder == "structure":
        if name in {"deflection_m", "twist_deg"}:
            return _spec(
                name,
                "deg" if name == "twist_deg" else "m",
                "blade",
                name,
                "positive nose up" if name == "twist_deg" else "positive along local +Y",
            )
        if name.endswith("_m"):
            return _spec(name, "m", None, name, "positive distance")
        if name in {"step", "blade", "misplaced", "cut_points", "not_judged"}:
            return _spec(name, "-", None, name, _KEY)
    if folder == "noise":
        if name.endswith("_pa"):
            return _spec(name, "Pa", None, name, "positive compression")
        if name in {"HARMONIC", "BPF_ORDER", "RATIO"}:
            return _spec(name, "-", None, name)
    if name.endswith("_HZ"):
        return _spec(name, "Hz", None, name, "positive frequency")
    if name.endswith("_PA"):
        return _spec(name, "Pa", None, name, "nonnegative amplitude")
    return None


def _observation_spec(name: str, folder: str, installed: bool) -> ColumnSpec | None:
    if name in {"X", "Y", "Z"} and folder == "probes":
        return _spec(
            name,
            "model length",
            "installed" if installed else "FRAME",
            "probe position",
            _SIGNS[name.lower()],
        )
    if folder == "acoustics":
        if name in {"X_M", "Y_M", "Z_M"}:
            return _spec(
                name, "m", "observer coordinates", "observer location", _SIGNS[name[0].lower()]
            )
        if name in {"OASPL_DB", "LEVEL_DB"}:
            return _spec(name, "dB", None, "sound pressure level", "positive above reference level")
        if name == "PRESSURE_PA":
            return _spec(name, "Pa", None, "overall pressure", "positive compression")
    return None


def _field_spec(name: str, folder: str, installed: bool) -> ColumnSpec | None:
    if folder in {"fields", "surfaces", "streamlines"}:
        if name in {"X", "Y", "Z"} or name.startswith("Velocity_"):
            return _spec(
                name,
                "m" if len(name) == 1 else "m/s",
                "installed" if installed else "reference",
                name,
                _SIGNS[name[-1].lower()],
            )
        if name in _EXPORT:
            return _EXPORT[name]
    if folder in {"fields", "streamlines"} and name in {"Velocity", "velocity", "V"}:
        return _spec(
            name,
            "m/s",
            "reference",
            "velocity vector",
            "positive along the respective coordinate axis",
        )
    return None


def _simulation_spec(name: str, folder: str) -> ColumnSpec | None:
    if name in {"FREQUENCY", "SAMPLE_RATE_HZ"}:
        return _spec(name, "Hz", None, "sampling clock", "positive frequency")
    if name in {"VTOT", "MACH_LOCAL"}:
        return _spec(
            name,
            "m/s" if name == "VTOT" else "-",
            None,
            "speed" if name == "VTOT" else "local Mach number",
            "magnitude",
        )
    if name in {"RPM", "RPM_CLOCK"}:
        return _spec(name, "rev/min", "shaft", "rotation rate", "declared shaft sense")
    if folder == "structure" and name.startswith("tip_"):
        return _spec(name, "m" if name.startswith("tip_deflection") else "deg", "blade", name)
    if name in {"H1", "H2", "H3"}:
        return _spec(name, "study length", None, "level spacing", "positive spacing")
    return None


def _harmonic_spec(name: str, folder: str) -> ColumnSpec | None:
    if (
        name.startswith("H")
        and folder == "reductions"
        and re.fullmatch(r"H\d+_(AMP|PHASE_DEG)", name)
    ):
        phase = name.endswith("_DEG")
        return _spec(
            name,
            "deg" if phase else "unit of QUANTITY",
            "rotor",
            name,
            "positive lag" if phase else "non-negative magnitude",
        )
    return None


def _sample_spec(name: str, folder: str) -> ColumnSpec | None:
    if name in {"VELOCITY", "Velocity", "velocity"}:
        return _spec(
            name, "m/s", "reference", "sample velocity", "positive component along each axis"
        )
    if name in {"PRESSURE_PA", "AMPLITUDE_PA", "FREQUENCY_HZ"}:
        return _spec(name, "Hz" if name.endswith("_HZ") else "Pa", None, name)
    if name in {"Y", "Z", "X"} and folder == "sections":
        return _spec(name, "model length", "reference", name, _SIGNS[name.lower()])
    if name in {"vx", "vy", "vz"}:
        return _spec(
            name,
            "m/s",
            "FRAME" if folder == "probes" else "reference",
            "sample velocity",
            _SIGNS[name[-1]],
        )
    if name.startswith(("Cx_", "Cy_", "Cz_")):
        return _spec(name, "-", "export", name, _SIGNS[name[1]])
    if name in {"s_len", "momentum_thickness", "disp_thick", "thickness"}:
        return _spec(name, "model length", None, name.replace("_", " "))
    return None


def _reduction_spec(name: str, folder: str) -> ColumnSpec | None:
    if (
        name.startswith(("H0", "H1_", "H2_", "RESIDUAL_RMS", "VALUE"))
        and folder == "reductions"
        and not name.endswith("_DEG")
    ):
        return _spec(
            name, "unit of QUANTITY", "section", "harmonic or disc value", "sense of QUANTITY"
        )
    return None


def _setting_spec(name: str, folder: str) -> ColumnSpec | None:
    if name == "Transition":
        return _spec(name, "-", None, "transition flag", _KEY)
    if folder == "settings":
        if match := re.fullmatch(r"f(\d+)_(value|kind|prov)", name):
            code = match[2]
            return _spec(
                name,
                "codebook" if code == "value" else "-",
                None,
                f"settings flag {match[1]} {code}",
                "as coded in the settings codebook",
            )
    if name.endswith("_DRIFT_PCT"):
        return _spec(name, "%", None, "change from preceding revolution", "positive increase")
    if name.endswith("_DEG") or name.endswith("_deg"):
        return _spec(name, "deg", None, name, "as defined by the angle")
    return None


def _export_spec(name: str, folder: str) -> ColumnSpec | None:
    if folder in {"series", "sections", "probes", "tables"} and name in _EXPORT:
        return _EXPORT[name]
    if load := _load(name):
        return load
    if name.startswith(("CL_", "CD_", "CDI_", "CY_", "Cm_", "Cn_", "Cl_")):
        return _spec(
            name, "-", name.split("_")[1], "plotted coefficient", "positive along plotted direction"
        )
    if name.startswith(("MACH", "CP_FREE", "STATIC_PRESSURE_RATIO", "CC", "CP_REF", "CF_")):
        return _spec(name, "-", None, name)
    if name.startswith("VELOCITY"):
        return _spec(name, "m/s", None, "probe speed", "magnitude")
    if name.startswith(("tip_twist_deg_blade", "tip_deflection_m_blade")):
        twist = name.startswith("tip_twist")
        return _spec(
            name,
            "deg" if twist else "m",
            "blade",
            name,
            "positive nose up" if twist else "positive along local +Y",
        )
    return None


def _fallback_spec(name: str) -> ColumnSpec:
    if name in _UNIT:
        return _spec(
            name,
            _UNIT[name],
            None,
            name.replace("_", " "),
            _KEY
            if name
            in {"FAMILY", "STEP", "ROTOR", "POINT_ID", "ORDER", "RUN_ID", "POSITION", "Time-step"}
            else _SCALAR,
        )
    return _spec(name, "as exported", "as recorded", name, "as recorded")


def product_column(
    name: str, folder: str, known: Mapping[str, ColumnSpec], *, installed: bool = False
) -> ColumnSpec:
    """Describe a column by its writer's vocabulary, including the expanded load names."""
    if name == "FLUID":
        return _spec(name, "-", None, "fluid preset from the run record", _KEY)
    if name == "CN_SLOPE_PER_DEG":
        return _spec(name, "1/deg", "rotor", "secant slope of CFZ against ALPHA", "positive up")
    if far := re.fullmatch(r"(.+?)_FF_([A-Z]+)_(.+)", name):
        near = known.get(far[1])
        quantity = f"{far[1]} of {far[3]} from the far field, method {far[2]}"
        if near is None:
            return _spec(name, "-", "as recorded", quantity, _sense(far[1], None))
        return replace(near, name=name, quantity=quantity)
    # Writer-specific meanings take precedence over the common column catalogue.
    writer = (
        _clock_and_speed_spec(name)
        or _structural_and_noise_spec(name, folder)
        or _observation_spec(name, folder, installed)
        or _field_spec(name, folder, installed)
    )
    if writer is not None:
        return writer
    if name in known:
        return known[name]
    return _derived_column(name, folder)


def _derived_column(name: str, folder: str) -> ColumnSpec:
    """Resolve a column without a writer definition or an entry in the catalogue."""
    return (
        _simulation_spec(name, folder)
        or _harmonic_spec(name, folder)
        or _sample_spec(name, folder)
        or _reduction_spec(name, folder)
        or _temporal_column(name)
        or _setting_spec(name, folder)
        or _export_spec(name, folder)
        or _fallback_spec(name)
    )
