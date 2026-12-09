"""Build a runtime-configurable local engine from the unchanged v113 template."""

import hashlib
import json
import platform
import re
import os
from pathlib import Path
import subprocess
import struct
import sys

import local_RBHG as core
from .locations import distribution_root, templates_directory


BUILTIN_SOURCE = "@bundled"


def engine_manifest():
    path = (Path(getattr(sys, "_MEIPASS", core.ROOT)) / "engine.json") if getattr(sys, "frozen", False) else engine_path().parent / "engine.json"
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def is_bundled_template(value):
    if value == BUILTIN_SOURCE:
        return True
    try:
        original = resolve_template(value).read_text()
    except (OSError, ValueError):
        return False
    manifest = engine_manifest()
    if not manifest and not getattr(sys, "frozen", False) and value == core.DEFAULTS["FORTRAN_TEMPLATE"]:
        return True  # A source checkout will build the default engine on first run.
    return hashlib.sha256(original.encode()).hexdigest() == manifest.get("template_sha256")


LOGICALS = {
    "hist_w": "HIST_INVARIANT_MASS", "hist_x": "HIST_ENERGY_FRACTION_X",
    "hist_t": "HIST_MANDELSTAM_T", "hist_t_variable": "HIST_T_VAR_BIN_WIDTH",
    "hist_elasticity": "HIST_ELASTICITY", "hist_mm": "HIST_MISSING_MASS",
    "hist_theta": "HIST_THETA", "hist_phi_JT": "HIST_PHI_OF_JT",
    "hist_Egamma": "HIST_EGAMMA", "output_event": "ASCII_VECTOR_OUTPUT",
    "integral_xsctn": "INTEGRAL_XSECTION", "verbose_output": "VERBOSE_OUTPUT",
    "cobrems": "COBREMS_DISTRIBUTION", "cobrems_varbin": "COBREMS_VARBIN",
    "radiation": "INTERNAL_RADIATION", "single_radiation": "SINGLE_RADIATION",
    "hypgeom_radiation": "HYPGEOM_RADIATION",
}
VARIABLES = list(LOGICALS) + [
    "bakmaev", "heitler", "berlin", "para", "zero_ninety", "GlueX", "electron", "nuc_FF",
    "E_lo", "E_hi", "E0", "E_coherent", "pol", "theta_min", "theta_max", "ztgt",
    "x_user_min", "x_user_max",
]


def resolve_template(value=None):
    value = value or core.DEFAULTS["FORTRAN_TEMPLATE"]
    if value == BUILTIN_SOURCE:
        raise ValueError("Select an editable source file to check or modify the built-in generator")
    path = Path(value).expanduser()
    if not path.is_absolute():
        root = distribution_root()
        if root:
            candidate = root / path
            if not candidate.is_file():
                candidate = templates_directory() / path.name
            if not candidate.is_file() and value == core.DEFAULTS["FORTRAN_TEMPLATE"]:
                # Preserve existing presets after renaming the shipped editable copy.
                candidate = templates_directory() / "lepton_v113.f"
            path = candidate
        else:
            candidate = templates_directory() / path
            path = candidate if candidate.is_file() else core.framework_path(str(path))
    if not path.is_file():
        raise ValueError(f"Generator source not found: {path}")
    return path.resolve()


def runtime_source(value=None):
    template = resolve_template(value)
    original = template.read_text()
    required = ("RBHGNEVENTS", "RBHGJOBNUMBER", "RBHGHOMEDIRECTORY", "RBHGOUTPUTDIRTOP",
                "RBHGVECTORSPATH", "RBHGHISTSPATH", "RBHGCOBREMS_FILE_OVERRIDE")
    missing = [name for name in required if name not in original]
    if missing:
        raise ValueError("Missing generator interface settings: " + ", ".join(missing))
    # Include fixed-form indented statements and continuation lines.
    code = "".join(line.split("!", 1)[0] for line in original.splitlines()
                   if line and line[0] not in "cC*!")
    normalized = re.sub(r"[\s&]", "", code).lower()
    event_fields = "egamma,e1,k1(1),k1(2),k1(3),e2,k2(1),k2(2),k2(3),etgt,ktgt(1),ktgt(2),ktgt(3)"
    if not re.search(r"write\(4,[^)]+\)" + re.escape(event_fields), normalized):
        raise ValueError("The 13-column ASCII event writer changed; review the event-format adapter before using this source")
    if "get_command_argument" not in normalized:
        raise ValueError("Generator must accept seed, file number and event count as command-line arguments")
    declaration = "\tinteger :: local_io_status\n\tnamelist /rbhg_local/ " + ",\n     & ".join(
        ",".join(VARIABLES[i:i + 5]) for i in range(0, len(VARIABLES), 5)
    ) + "\n"
    declaration_anchor = re.search(r"(?im)^[\t ]*[c*!][\t ]*RBHG_LOCAL_DECLARATIONS[^\r\n]*", original)
    declaration_anchor = declaration_anchor or re.search(r"(?im)^[\t ]*data\b", original)
    if declaration_anchor is None:
        raise ValueError("No declaration insertion point; add a 'c RBHG_LOCAL_DECLARATIONS' marker before the first executable statement")
    rendered = original[:declaration_anchor.start()] + declaration + "\n" + original[declaration_anchor.start():]
    settings_anchor = re.search(r"(?im)^[\t ]*[c*!][\t ]*RBHG_LOCAL_SETTINGS[^\r\n]*", rendered)
    settings_anchor = settings_anchor or re.search(r"(?im)^[\t ]*x_user_max\s*=\s*RBHG_XMAX[^\r\n]*", rendered)
    if settings_anchor is None:
        raise ValueError("No settings insertion point; preserve x_user_max=RBHG_XMAX or add a 'c RBHG_LOCAL_SETTINGS' marker after settings assignment and before physical initialization")
    reader = """
c       Local desktop adapter: settings are read before physical initialization.
        open(unit=77,file='settings.nml',status='old',iostat=local_io_status)
        if (local_io_status.ne.0) then
           print *, 'ERROR: could not open settings.nml'
           stop 4
        endif
        read(77,nml=rbhg_local,iostat=local_io_status)
        close(77)
        if (local_io_status.ne.0) then
           print *, 'ERROR: invalid settings.nml', local_io_status
           stop 4
        endif
        muon=.not.electron
        if (muon.and..not.hypgeom_radiation) radiation=.false.
"""
    rendered = rendered[:settings_anchor.end()] + "\n" + reader + rendered[settings_anchor.end():]
    return core.render_template(rendered, core.replacements(core.DEFAULTS)), template, original


def namelist(config):
    c = config
    values = {name: c[key] for name, key in LOGICALS.items()}
    values.update({
        "bakmaev": c["BH_XSCTN_FORMULATION"] == "Bakmaev",
        "heitler": c["BH_XSCTN_FORMULATION"] == "Heitler",
        "berlin": c["BH_XSCTN_FORMULATION"] == "Berlin",
        "para": c["POL_DEG"] in ("0", "45"), "zero_ninety": c["POL_DEG"] in ("0", "90"),
        "GlueX": c["EXPERIMENT"] == "GlueX", "electron": c["LEPTON"] == "ee",
        "nuc_FF": c["FORM_FACTOR"] == "FFN", "ztgt": 1 if c["EXPERIMENT"] == "GlueX" else 82,
        "x_user_min": c["ENERGY_FRACTION_X_MIN"], "x_user_max": c["ENERGY_FRACTION_X_MAX"],
    })
    for variable, key in {
        "E_lo": "PHOTON_ENERGY_MIN", "E_hi": "PHOTON_ENERGY_MAX", "E0": "ELECTRON_BEAM_ENERGY",
        "E_coherent": "COHERENT_PEAK_EDGE", "pol": "PHOTON_POLARIZATION",
        "theta_min": "LEPTON_THETA_MIN", "theta_max": "LEPTON_THETA_MAX",
    }.items():
        values[variable] = c[f"{c['EXPERIMENT'].upper()}_{key}"]
    # The original generator suppresses internal radiation for muons.
    if c["LEPTON"] == "mu" and not c["HYPGEOM_RADIATION"]:
        values["radiation"] = False
    def literal(value):
        if isinstance(value, bool):
            return ".true." if value else ".false."
        if isinstance(value, float):
            # Production substitutes unsuffixed Fortran real literals. Those are
            # rounded to default-real precision before assignment to REAL*8.
            # Preserve that behavior when reading the equivalent runtime value.
            return repr(struct.unpack("<f", struct.pack("<f", value))[0])
        return str(value)
    return "&rbhg_local\n" + "".join(f" {key}={literal(value)},\n" for key, value in values.items()) + "/\n"


def engine_path():
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / "rbhg-engine"
    return core.ROOT / "build/rbhg-engine/rbhg-engine"


def build_engine(destination=None, compiler="gfortran", template=None):
    destination = Path(destination or engine_path())
    destination.parent.mkdir(parents=True, exist_ok=True)
    source, template, original = runtime_source(template)
    (destination.parent / "local_engine.f").write_text(source)
    command = [core.find_compiler(compiler), "-std=legacy", "-ffixed-line-length-none",
               "-fd-lines-as-code", "-mmacosx-version-min=15.0", "local_engine.f", "-o", destination.name]
    compiler_directory = str(Path(command[0]).resolve().parent)
    result = subprocess.run(command, cwd=destination.parent, capture_output=True, text=True,
                            env=dict(os.environ, PATH=compiler_directory + os.pathsep + os.environ.get("PATH", "")))
    (destination.parent / "build.log").write_text(result.stdout + result.stderr)
    if result.returncode:
        raise RuntimeError(result.stderr)
    metadata = {"template": template.name, "template_sha256": hashlib.sha256(original.encode()).hexdigest(),
                "interface_version": 1, "ascii_columns": 13,
                "adapter_sha256": hashlib.sha256(source.encode()).hexdigest(), "command": command,
                "architecture": platform.machine()}
    (destination.parent / "engine.json").write_text(json.dumps(metadata, indent=2) + "\n")
    return destination


if __name__ == "__main__":
    print(build_engine())
