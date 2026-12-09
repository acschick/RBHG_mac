"""Locate the small editable distribution beside the outer Mac app bundle."""

import os
from pathlib import Path
import sys


def distribution_root():
    override = os.environ.get("RBHG_DISTRIBUTION_ROOT")
    if override:
        candidate = Path(override).expanduser().resolve()
    elif getattr(sys, "frozen", False):
        # Universal bundles launch a nested architecture-specific app. Use the
        # outermost app's parent, not the nested payload or the process cwd.
        apps = [p for p in Path(sys.executable).resolve().parents if p.suffix == ".app"]
        if not apps:
            return None
        candidate = apps[-1].parent
    else:
        candidate = Path(__file__).resolve().parents[2]
    if (candidate / "data/RunPeriods.json").is_file() and (candidate / "Fortran templates").is_dir():
        return candidate
    if override:
        raise ValueError(f"Incomplete standalone distribution: {candidate}")
    return None


def templates_directory():
    import local_RBHG as core
    root = distribution_root()
    return root / "Fortran templates" if root else core.ROOT / "generators/RBHG/template_RBHG"


def template_choices():
    directory = templates_directory()
    if not directory.is_dir():
        return []
    def key(path):
        import re
        match = re.search(r"v(\d+)", path.stem, re.IGNORECASE)
        return (int(match[1]) if match else -1, path.name.lower())
    return sorted([p for p in directory.iterdir() if p.is_file() and p.suffix.lower() in (".f", ".for")], key=key)


def portable_source(path):
    root = distribution_root()
    if root:
        try:
            return str(Path(path).resolve().relative_to(root))
        except ValueError:
            pass
    if Path(path).parent.resolve() == templates_directory().resolve() and root is None:
        return Path(path).name
    return str(Path(path).resolve())


def select_spectrum(config):
    import local_RBHG as core
    root = distribution_root()
    if root:
        return core.select_spectrum(config, root / "data/RunPeriods.json", root)
    return core.select_spectrum(config)
