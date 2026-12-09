#!/usr/bin/env python3
"""Run the current RBHG Fortran generator without any JLab software.

Only Python's standard library and gfortran are required. This module deliberately
does not import the SWIF2 launcher, which executes its workflow at import time.
"""

import argparse
from datetime import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import re
import secrets
import shlex
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parent
DEFAULT_CONFIG = ROOT / "legacy/RBHG_local.config"
DEFAULTS = {
    "FORTRAN_TEMPLATE": "temp_lepton_event_v113.f",
    "FORTRAN_COMPILER": "gfortran",
    "OUTPUT_DIR": "output/RBHG_local",
    "STUDY_NAME": "local_run",
    "NEVENTS_TOTAL": 100,
    "NEVENTS_PERFILE": 100,
    "SEED": 0,
    "EXPERIMENT": "GlueX",
    "LEPTON": "ee",
    "FORM_FACTOR": "FFN",
    "BH_XSCTN_FORMULATION": "Berlin",
    "POL_DEG": "0",
    "RUN_PERIOD": "",
    "COBREMS_DISTRIBUTION": True,
    "COBREMS_VARBIN": True,
    "COBREMS_FILE_GLUEX": "",
    "COBREMS_FILE_CPP": "",
    "INTERNAL_RADIATION": True,
    "SINGLE_RADIATION": False,
    "HYPGEOM_RADIATION": False,
    "ENERGY_FRACTION_X_MIN": 0.0,
    "ENERGY_FRACTION_X_MAX": 1.0,
    "ASCII_VECTOR_OUTPUT": True,
    "INTEGRAL_XSECTION": True,
    "VERBOSE_OUTPUT": True,
    "HIST_INVARIANT_MASS": True,
    "HIST_ENERGY_FRACTION_X": True,
    "HIST_MANDELSTAM_T": True,
    "HIST_T_VAR_BIN_WIDTH": True,
    "HIST_ELASTICITY": True,
    "HIST_MISSING_MASS": True,
    "HIST_THETA": True,
    "HIST_PHI_OF_JT": True,
    "HIST_EGAMMA": True,
}
for _experiment, _values in {
    "GLUEX": (7.0, 11.4, 11.4, 8.8, 1.0, 0.75, 14.0),
    "CPP": (4.5, 6.0, 11.0, 5.7, 1.0, 0.3, 7.0),
}.items():
    for _name, _value in zip(
        ("PHOTON_ENERGY_MIN", "PHOTON_ENERGY_MAX", "ELECTRON_BEAM_ENERGY",
         "COHERENT_PEAK_EDGE", "PHOTON_POLARIZATION", "LEPTON_THETA_MIN", "LEPTON_THETA_MAX"),
        _values,
    ):
        DEFAULTS[f"{_experiment}_{_name}"] = _value


def load_config(path):
    """Parse typed settings, including quoted paths and inline comments."""
    config = DEFAULTS.copy()
    seen = set()
    for number, line in enumerate(path.read_text().splitlines(), 1):
        fields = shlex.split(line, comments=True)
        if not fields:
            continue
        key = fields[0]
        if key not in DEFAULTS:
            raise ValueError(f"{path}:{number}: unknown setting {key}")
        if key in seen:
            raise ValueError(f"{path}:{number}: duplicate setting {key}")
        seen.add(key)
        if len(fields) > 2:
            raise ValueError(f"{path}:{number}: quote values containing spaces")
        value = fields[1] if len(fields) == 2 else ""
        default = DEFAULTS[key]
        try:
            if isinstance(default, bool):
                if value.lower() not in ("true", "false"):
                    raise ValueError("expected True or False")
                value = value.lower() == "true"
            elif isinstance(default, int):
                value = int(value)
            elif isinstance(default, float):
                value = float(value)
                if not math.isfinite(value):
                    raise ValueError("expected a finite number")
        except ValueError as error:
            raise ValueError(f"{path}:{number}: invalid {key}: {error}") from error
        config[key] = value
    return config


def validate(config):
    for key, choices in {
        "EXPERIMENT": ("GlueX", "CPP"), "LEPTON": ("ee", "mu"),
        "FORM_FACTOR": ("FFN", "FF1"),
        "BH_XSCTN_FORMULATION": ("Berlin", "Heitler", "Bakmaev"),
        "POL_DEG": ("0", "90", "45", "135", "AMO"),
    }.items():
        if config[key] not in choices:
            raise ValueError(f"{key} must be one of: {', '.join(choices)}")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", config["STUDY_NAME"]):
        raise ValueError("STUDY_NAME must start with a letter or digit and use letters, digits, _, - or .")
    for key in ("NEVENTS_TOTAL", "NEVENTS_PERFILE"):
        if not 0 < config[key] <= 2147483647:
            raise ValueError(f"{key} must be an integer between 1 and 2147483647")
    if not 0 <= config["SEED"] <= 2147483647:
        raise ValueError("SEED must be 0 (automatic) or a positive 32-bit integer")
    if not 0 <= config["ENERGY_FRACTION_X_MIN"] < config["ENERGY_FRACTION_X_MAX"] <= 1:
        raise ValueError("Energy fractions must satisfy 0 <= MIN < MAX <= 1")
    if config["EXPERIMENT"] == "CPP" and config["POL_DEG"] not in ("45", "135", "AMO"):
        raise ValueError("CPP polarization must be 45, 135 or AMO")
    if config["HYPGEOM_RADIATION"] and not config["INTERNAL_RADIATION"]:
        raise ValueError("Bakmaev radiation requires INTERNAL_RADIATION True")
    for exp in ("GLUEX", "CPP"):
        lo, hi, beam, edge, pol, theta_lo, theta_hi = (
            config[f"{exp}_{name}"] for name in
            ("PHOTON_ENERGY_MIN", "PHOTON_ENERGY_MAX", "ELECTRON_BEAM_ENERGY",
             "COHERENT_PEAK_EDGE", "PHOTON_POLARIZATION", "LEPTON_THETA_MIN", "LEPTON_THETA_MAX")
        )
        if not 0 < lo < hi <= beam or not lo <= edge <= hi:
            raise ValueError(f"{exp}: require 0 < photon MIN < MAX <= beam energy, with coherent edge in the interval")
        if not 0 <= pol <= 1 or not 0 < theta_lo < theta_hi < 180:
            raise ValueError(f"{exp}: polarization must be in [0,1] and 0 < theta MIN < MAX < 180")
    exp = config["EXPERIMENT"].upper()
    mass = 0.00051099 if config["LEPTON"] == "ee" else 0.105658
    lo = config[f"{exp}_PHOTON_ENERGY_MIN"]
    if max(config["ENERGY_FRACTION_X_MIN"], mass / lo) >= min(config["ENERGY_FRACTION_X_MAX"], 1 - mass / lo):
        raise ValueError("Energy-fraction interval has no physical overlap at the minimum photon energy")
    if config["POL_DEG"] == "AMO":
        config["BH_XSCTN_FORMULATION"] = "Heitler"
        config["COBREMS_DISTRIBUTION"] = False
    if config["LEPTON"] == "mu" and not config["HYPGEOM_RADIATION"]:
        config["INTERNAL_RADIATION"] = False
        config["SINGLE_RADIATION"] = False
    if config["BH_XSCTN_FORMULATION"] == "Heitler":
        config["HIST_PHI_OF_JT"] = False


def framework_path(value):
    path = Path(value.replace("{FRAMEWORK_HOME}", str(ROOT))).expanduser()
    return path if path.is_absolute() else ROOT / path


def find_compiler(value):
    compiler = shutil.which(value)
    if compiler:
        return compiler
    if value == "gfortran":
        for candidate in ("/opt/homebrew/bin/gfortran", "/usr/local/bin/gfortran"):
            if Path(candidate).is_file() and os.access(candidate, os.X_OK):
                return candidate
    raise ValueError(
        f"Fortran compiler '{value}' was not found. Install gfortran once before running RBHG. "
        "If Homebrew is already installed, run: brew install gcc. "
        "Alternatively set FORTRAN_COMPILER to the full path of an installed gfortran."
    )


def select_spectrum(config, metadata_file=None, path_root=None):
    if path_root is None and (ROOT.parent / "data/RunPeriods.json").is_file():
        path_root = ROOT.parent
        metadata_file = metadata_file or ROOT.parent / "data/RunPeriods.json"
    path_root = Path(path_root or ROOT)
    def input_path(value):
        path = Path(value.replace("{FRAMEWORK_HOME}", str(path_root))).expanduser()
        return path if path.is_absolute() else path_root / path
    if not config["COBREMS_DISTRIBUTION"]:
        return None
    exp = config["EXPERIMENT"]
    override = config[f"COBREMS_FILE_{exp.upper()}"]
    if override:
        path = input_path(override)
    else:
        period = config["RUN_PERIOD"] or ("1808" if exp == "GlueX" else "2205")
        data = json.loads(Path(metadata_file or ROOT / "RunPeriods.json").read_text())
        if period == "2017" and "1701" in data:
            period = "1701"
        try:
            entry = data[period]
            if (exp == "CPP") != entry.get("experiment", "").upper().startswith("CPP"):
                raise ValueError(f"RUN_PERIOD {period} does not match EXPERIMENT {exp}")
            path = input_path(entry["Polarizations"][config["POL_DEG"] + "DEG"]["cobrems_distribution"])
        except KeyError as error:
            raise ValueError(f"No bundled spectrum for {exp}/{period}/{config['POL_DEG']} degrees; set a COBREMS_FILE override") from error
    if not path.is_file():
        raise ValueError(f"Bremsstrahlung spectrum not found: {path}")
    # Stage numeric rows only: the legacy fixed-width reader cannot skip headers.
    rows = []
    for line in path.read_text().splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            rows.append([float(item) for item in line.split()])
    columns, limit = (3, 1000) if config["COBREMS_VARBIN"] else (2, 500)
    if not rows or len(rows) > limit or any(len(row) != columns for row in rows):
        raise ValueError(f"{path}: expected 1-{limit} rows with {columns} columns; check COBREMS_VARBIN")
    if any(not math.isfinite(v) for row in rows for v in row) or any(row[-1] < 0 for row in rows) or not any(row[-1] > 0 for row in rows):
        raise ValueError(f"{path}: spectrum must have finite values and nonnegative, nonzero weights")
    if any(row[0] <= 0 for row in rows) or any(b[0] <= a[0] for a, b in zip(rows, rows[1:])):
        raise ValueError(f"{path}: spectrum energies must be positive and increasing")
    if columns == 3 and (any(row[1] <= row[0] for row in rows) or any(b[0] < a[1] - 1e-8 for a, b in zip(rows, rows[1:]))):
        raise ValueError(f"{path}: variable bins must have positive widths and must not overlap")
    lo, hi = (config[f"{exp.upper()}_PHOTON_ENERGY_{suffix}"] for suffix in ("MIN", "MAX"))
    if lo < rows[0][0] or hi > rows[-1][1 if columns == 3 else 0]:
        raise ValueError(f"{path}: spectrum does not cover the requested photon-energy interval")
    return path, rows


def replacements(config):
    truth = lambda value: ".true." if value else ".false."
    histogram_keys = {
        "W": "INVARIANT_MASS", "X": "ENERGY_FRACTION_X", "T": "MANDELSTAM_T",
        "T_VARIABLE": "T_VAR_BIN_WIDTH", "ELASTICITY": "ELASTICITY",
        "MM": "MISSING_MASS", "THETA": "THETA", "PHI_JT": "PHI_OF_JT", "EGAMMA": "EGAMMA",
    }
    values = {f"RBHGHIST_{token}": truth(config[f"HIST_{key}"]) for token, key in histogram_keys.items()}
    for token, key in {
        "OUTPUT_EVENT": "ASCII_VECTOR_OUTPUT", "INTEGRAL_XSCTN": "INTEGRAL_XSECTION",
        "VERBOSE_OUTPUT": "VERBOSE_OUTPUT", "COBREMS": "COBREMS_DISTRIBUTION",
        "COBREMS_VARBIN": "COBREMS_VARBIN", "RADIATION": "INTERNAL_RADIATION",
        "SINGLE_RAD": "SINGLE_RADIATION", "HYPGEOM": "HYPGEOM_RADIATION",
    }.items():
        values[f"RBHG{token}"] = truth(config[key])
    for name in ("Bakmaev", "Heitler", "Berlin"):
        values[f"RBHG{name.upper()}"] = truth(config["BH_XSCTN_FORMULATION"] == name)
    # Match the current production launcher's polarization convention.
    values.update({
        "RBHGPARA": truth(config["POL_DEG"] in ("0", "45")),
        "RBHGZERO_NINETY": truth(config["POL_DEG"] in ("0", "90")),
        "RBHGGLUEX": truth(config["EXPERIMENT"] == "GlueX"),
        "RBHGELECTRON": truth(config["LEPTON"] == "ee"),
        "RBHGNUC_FF": truth(config["FORM_FACTOR"] == "FFN"),
        "RBHG_XMIN": str(config["ENERGY_FRACTION_X_MIN"]),
        "RBHG_XMAX": str(config["ENERGY_FRACTION_X_MAX"]),
        # Short paths relative to the run directory avoid Fortran's 200-character
        # path buffers and quoting problems in users' installation paths.
        "RBHGHOMEDIRECTORY": ".", "RBHGOUTPUTDIRTOP": ".",
        "RBHGVECTORSPATH": "/vectors", "RBHGHISTSPATH": "/hists",
        "RBHGCOBREMS_FILE_OVERRIDE": "spectrum.dat" if config["COBREMS_DISTRIBUTION"] else "",
        "RBHGJOBNUMBER": "0", "RBHGSEEDVALUE": "1",
        "RBHGNEVENTS": str(min(config["NEVENTS_TOTAL"], config["NEVENTS_PERFILE"])),
    })
    for exp in ("GLUEX", "CPP"):
        for token, key in {
            "ELO": "PHOTON_ENERGY_MIN", "EHI": "PHOTON_ENERGY_MAX",
            "E0": "ELECTRON_BEAM_ENERGY", "ECOHERENT": "COHERENT_PEAK_EDGE",
            "POL": "PHOTON_POLARIZATION", "THETAMIN": "LEPTON_THETA_MIN", "THETAMAX": "LEPTON_THETA_MAX",
        }.items():
            values[f"RBHG_{token}_{exp}"] = str(config[f"{exp}_{key}"])
        values[f"RBHG_ZTGT_{exp}"] = "1" if exp == "GLUEX" else "82"
    return values


def render_template(text, values):
    # One literal-token pass prevents inserted values from being substituted again.
    pattern = "|".join(re.escape(key) for key in sorted(values, key=len, reverse=True))
    result = re.sub(pattern, lambda match: values[match.group()], text)
    validation_text = re.sub(r"(?im)^[c*!]\s*RBHG_LOCAL_(?:DECLARATIONS|SETTINGS|BAKMAEV_RADIATION)\s*$", "", result)
    remaining = sorted(set(re.findall(r"\bRBHG[A-Z_]+\b", validation_text)))
    if remaining:
        raise ValueError("Unresolved Fortran settings: " + ", ".join(remaining))
    return result


def create_run_directory(base, name):
    base.mkdir(parents=True, exist_ok=True)
    number = 0
    while True:
        path = base / (name if number == 0 else f"{name}_{number}")
        try:
            path.mkdir()
            return path
        except FileExistsError:
            number += 1


def run_command(command, directory, log):
    """Stream compiler/generator output to both the terminal and the saved log."""
    print("Running: " + shlex.join(command), flush=True)
    log.write("Running: " + shlex.join(command) + "\n")
    log.flush()
    env = dict(os.environ, GFORTRAN_UNBUFFERED_ALL="y")
    with subprocess.Popen(command, cwd=directory, env=env, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, errors="replace") as process:
        try:
            for line in process.stdout:
                print(line, end="", flush=True)
                log.write(line)
                log.flush()
            code = process.wait()
        except BaseException:
            if process.poll() is None:
                process.terminate()
                process.wait()
            raise
    if code:
        raise RuntimeError(f"{Path(command[0]).name} failed (exit {code}); see {log.name}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", nargs="?", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--check", action="store_true", help="Check settings, compiler and inputs without generating files")
    parser.add_argument("--compile-only", action="store_true", help="Prepare a run directory and compile without generating events")
    args = parser.parse_args(argv)
    run_dir = None
    metadata = None
    try:
        config_path = args.config.expanduser().resolve()
        config = load_config(config_path)
        validate(config)
        from rbhg_gui.radiation import validate_radiation_source
        validate_radiation_source(config)
        compiler = find_compiler(config["FORTRAN_COMPILER"])
        from rbhg_gui.engine import resolve_template
        template = resolve_template(config["FORTRAN_TEMPLATE"])
        source_text = template.read_text()
        rendered = render_template(source_text, replacements(config))
        spectrum = select_spectrum(config)
        version = subprocess.run([compiler, "--version"], capture_output=True, text=True, check=True).stdout.splitlines()[0]
        print(f"RBHG standalone: {template.name}\nCompiler: {version}")
        print(f"{config['EXPERIMENT']}, {config['LEPTON']}, {config['BH_XSCTN_FORMULATION']}, polarization {config['POL_DEG']}")
        print(f"Events: {config['NEVENTS_TOTAL']}; at most {config['NEVENTS_PERFILE']} per file")
        if config["POL_DEG"] == "AMO":
            print("AMO uses Heitler and a 1/E photon spectrum.")
        if spectrum:
            print(f"Bremsstrahlung spectrum: {spectrum[0]}")
        if args.check:
            print("Checks passed. No output files created.")
            return 0
        run_dir = create_run_directory(framework_path(config["OUTPUT_DIR"]), config["STUDY_NAME"])
        for name in ("vectors", "hists", "FortranFiles"):
            (run_dir / name).mkdir()
        if spectrum:
            (run_dir / "CobremsDistributions").mkdir()
            (run_dir / "CobremsDistributions/spectrum.dat").write_text(
                "".join(" ".join(str(value) for value in row) + "\n" for row in spectrum[1])
            )
        shutil.copyfile(config_path, run_dir / "input.config")
        source = run_dir / "FortranFiles/lepton_event.f"
        source.write_text(rendered)
        jobs = []
        remaining = config["NEVENTS_TOTAL"]
        base_seed = config["SEED"] or secrets.randbelow(2147483647) + 1
        while remaining:
            count = min(remaining, config["NEVENTS_PERFILE"])
            jobs.append({"job": len(jobs), "seed": (base_seed - 1 + len(jobs)) % 2147483647 + 1,
                         "events": count})
            remaining -= count
        metadata = {"status": "preparing", "created": datetime.now().astimezone().isoformat(),
                    "config": config, "template": str(template),
                    "template_sha256": hashlib.sha256(source_text.encode()).hexdigest(),
                    "compiler": version, "spectrum": str(spectrum[0]) if spectrum else None,
                    "jobs": jobs, "completed_jobs": 0}
        def save_status(status):
            metadata["status"] = status
            (run_dir / "run.json").write_text(json.dumps(metadata, indent=2) + "\n")
        save_status("compiling")
        print(f"Results: {run_dir}", flush=True)
        with (run_dir / "run.log").open("w") as log:
            run_command([compiler, "-std=legacy", "-ffixed-line-length-none", "-fd-lines-as-code",
                         "FortranFiles/lepton_event.f", "-o", "FortranFiles/lepton_event.exe"], run_dir, log)
            save_status("compiled")
            if args.compile_only:
                print("Compilation complete. To generate events, run local_RBHG.py again without --compile-only.")
                return 0
            save_status("running")
            print("The generator first scans the cross section, even for a small event count.\n"
                  "This can take several minutes per file; progress is also saved in run.log.", flush=True)
            for job in jobs:
                run_command(["./FortranFiles/lepton_event.exe", str(job["seed"]), str(job["job"]), str(job["events"])], run_dir, log)
                metadata["completed_jobs"] += 1
                save_status("running")
        save_status("complete")
        print(f"Finished. Results: {run_dir}\nText vectors: vectors/; histogram tables: hists/; saved settings: run.json")
        return 0
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError, KeyboardInterrupt) as error:
        if run_dir is not None and metadata is not None:
            metadata.update(status="interrupted" if isinstance(error, KeyboardInterrupt) else "failed", error=str(error))
            (run_dir / "run.json").write_text(json.dumps(metadata, indent=2) + "\n")
        print(f"\nRBHG: {'Run interrupted.' if isinstance(error, KeyboardInterrupt) else error}", file=sys.stderr)
        if run_dir:
            print(f"Run files retained at: {run_dir}", file=sys.stderr)
        return 130 if isinstance(error, KeyboardInterrupt) else 1


if __name__ == "__main__":
    sys.exit(main())
