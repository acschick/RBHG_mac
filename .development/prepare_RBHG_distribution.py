#!/usr/bin/env python3
"""Assemble the professor-facing folder; build tooling lives in .development."""

import argparse
import json
from pathlib import Path
import shutil


ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parent
README = (PROJECT / "README.md").read_text()
GITIGNORE = (PROJECT / ".gitignore").read_text()


def prepare_data(destination):
    destination = Path(destination).resolve()
    templates = destination / "Fortran templates"
    spectra = destination / "data/Cobrems distributions"
    templates.mkdir(parents=True, exist_ok=True)
    spectra.mkdir(parents=True, exist_ok=True)
    template = templates / "lepton_v113.f"
    if not template.exists():
        shutil.copyfile(PROJECT / "Fortran templates/lepton_v113.f", template)
    original = json.loads((PROJECT / "data/RunPeriods.json").read_text())
    lookup = {}
    for period, data in original.items():
        if not isinstance(data, dict) or "Polarizations" not in data:
            continue
        polarizations = {}
        for angle, settings in data["Polarizations"].items():
            source_value = settings.get("cobrems_distribution")
            if not source_value:
                continue
            filename = Path(source_value).name
            source = PROJECT / "data/Cobrems distributions" / filename
            if not source.is_file():
                raise FileNotFoundError(f"Missing spectrum: {source}")
            shutil.copyfile(source, spectra / filename)
            polarizations[angle] = {"cobrems_distribution": f"data/Cobrems distributions/{filename}"}
        lookup["1701" if period == "2017" else period] = {"experiment": data["experiment"], "Polarizations": polarizations}
    (destination / "data/RunPeriods.json").write_text(json.dumps(lookup, indent=2) + "\n")
    (destination / "README.md").write_text(README)
    (destination / ".gitignore").write_text(GITIGNORE)
    (destination / ".gitattributes").write_text('# Preserve signed bundle bytes on every checkout.\n"RBHG Local.app/**" -text\n')
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist/RBHG-Local")
    parser.add_argument("--app", type=Path)
    parser.add_argument("--data-only", action="store_true")
    args = parser.parse_args()
    destination = prepare_data(args.output.resolve())
    if not args.data_only:
        if args.app is None:
            parser.error("--app must name the Universal external-data app build")
        target = destination / "RBHG Local.app"
        if target.exists():
            raise SystemExit(f"App already exists: {target}; use a fresh output folder")
        shutil.copytree(args.app, target, symlinks=True)
    print(f"Prepared standalone folder: {destination}")
    print("The maintainer's build scripts and framework files are not included.")


if __name__ == "__main__":
    main()
