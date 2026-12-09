"""The minimal distribution must be relocatable and retain editable sources."""

import ast
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import local_RBHG as core
from prepare_RBHG_distribution import prepare_data
from rbhg_gui.engine import is_bundled_template, resolve_template
from rbhg_gui.locations import distribution_root, select_spectrum, template_choices


class DistributionTest(unittest.TestCase):
    def test_only_required_data_is_copied_and_paths_are_relative(self):
        with tempfile.TemporaryDirectory() as directory:
            root = prepare_data(Path(directory) / "professor checkout")
            self.assertEqual({p.name for p in root.iterdir()}, {"Fortran templates", "data", "README.md", ".gitignore", ".gitattributes"})
            lookup = json.loads((root / "data/RunPeriods.json").read_text())
            referenced = set()
            for entry in lookup.values():
                self.assertEqual(set(entry), {"experiment", "Polarizations"})
                for pol in entry["Polarizations"].values():
                    self.assertEqual(set(pol), {"cobrems_distribution"})
                    path = Path(pol["cobrems_distribution"])
                    self.assertFalse(path.is_absolute())
                    self.assertTrue((root / path).is_file())
                    referenced.add(path.name)
            self.assertEqual({p.name for p in (root / "data/Cobrems distributions").iterdir()}, referenced)

    def test_relocated_copy_resolves_templates_and_spectra(self):
        with tempfile.TemporaryDirectory() as directory:
            root = prepare_data(Path(directory) / "checkout with spaces")
            with patch.dict(os.environ, RBHG_DISTRIBUTION_ROOT=str(root)):
                self.assertEqual(resolve_template().name, "lepton_v113.f")
                self.assertEqual(select_spectrum(core.DEFAULTS)[0].parent, root / "data/Cobrems distributions")
                self.assertEqual([p.name for p in template_choices()], ["lepton_v113.f"])

    def test_nested_universal_app_uses_outer_bundle_parent(self):
        with tempfile.TemporaryDirectory() as directory:
            root = prepare_data(Path(directory) / "clone")
            executable = root / "RBHG Local.app/Contents/Helpers/RBHG-arm64.app/Contents/MacOS/RBHG Local"
            with patch.dict(os.environ, {}, clear=False), patch.object(sys, "frozen", True, create=True), \
                 patch.object(sys, "executable", str(executable)):
                os.environ.pop("RBHG_DISTRIBUTION_ROOT", None)
                self.assertEqual(distribution_root(), root)

    def test_edit_in_place_invalidates_bundled_executable_match(self):
        with tempfile.TemporaryDirectory() as directory:
            root = prepare_data(Path(directory))
            source = root / "Fortran templates/lepton_v113.f"
            original = source.read_text()
            manifest = {"template_sha256": hashlib.sha256(original.encode()).hexdigest()}
            with patch.dict(os.environ, RBHG_DISTRIBUTION_ROOT=str(root)), patch("rbhg_gui.engine.engine_manifest", return_value=manifest):
                self.assertTrue(is_bundled_template("Fortran templates/lepton_v113.f"))
                source.write_text(original + "\nc A professor edit\n")
                self.assertFalse(is_bundled_template("Fortran templates/lepton_v113.f"))
                prepare_data(root)
                self.assertEqual(source.read_text(), original + "\nc A professor edit\n")



if __name__ == "__main__":
    unittest.main()
