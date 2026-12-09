"""Regression checks for the standalone runner's portability and failure paths."""

import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("local_rbhg", ROOT / "local_RBHG.py")
RBHG = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(RBHG)


class ConfigTests(unittest.TestCase):
    def test_shipped_config_is_complete_and_usable(self):
        config = RBHG.load_config(RBHG.DEFAULT_CONFIG)
        RBHG.validate(config)
        spectrum = RBHG.select_spectrum(config)
        self.assertEqual(len(spectrum[1]), 649)
        source = (ROOT.parent / "Fortran templates/lepton_v113.f").read_text()
        rendered = RBHG.render_template(source, RBHG.replacements(config))
        self.assertNotRegex(rendered, r"\bRBHG[A-Z_]+\b")
        self.assertIn("outputDirTop", rendered)

    def test_paths_with_spaces_and_inline_comments(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "my settings.config"
            path.write_text('OUTPUT_DIR "output/Professor\'s runs & plots" # comment\nRUN_PERIOD\n')
            config = RBHG.load_config(path)
            self.assertEqual(config["OUTPUT_DIR"], "output/Professor's runs & plots")
            self.assertEqual(config["RUN_PERIOD"], "")

    def test_typos_duplicates_and_bad_values_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.config"
            for text in ("NEVENT_TOTAL 10", "NEVENTS_TOTAL 10\nNEVENTS_TOTAL 20",
                         "INTERNAL_RADIATION yes", "NEVENTS_TOTAL 1.5",
                         "GLUEX_PHOTON_ENERGY_MIN nan"):
                with self.subTest(text=text):
                    path.write_text(text)
                    with self.assertRaises(ValueError):
                        RBHG.load_config(path)

    def test_unsafe_or_unphysical_settings_are_rejected(self):
        for updates in ({"STUDY_NAME": "../old"}, {"NEVENTS_PERFILE": 0},
                        {"ENERGY_FRACTION_X_MIN": 1.0}, {"GLUEX_PHOTON_ENERGY_MAX": 12.0},
                        {"SEED": -1}, {"HYPGEOM_RADIATION": True, "INTERNAL_RADIATION": False}):
            with self.subTest(updates=updates):
                with self.assertRaises(ValueError):
                    RBHG.validate(dict(RBHG.DEFAULTS, **updates))

    def test_amo_uses_current_production_convention(self):
        config = dict(RBHG.DEFAULTS, POL_DEG="AMO")
        RBHG.validate(config)
        self.assertEqual(config["BH_XSCTN_FORMULATION"], "Heitler")
        self.assertFalse(config["COBREMS_DISTRIBUTION"])
        self.assertIsNone(RBHG.select_spectrum(config))

    def test_cpp_spectrum_and_fixed_width_mismatch(self):
        config = dict(RBHG.DEFAULTS, EXPERIMENT="CPP", POL_DEG="135", LEPTON="mu")
        RBHG.validate(config)
        self.assertIn("101582", RBHG.select_spectrum(config)[0].name)
        with self.assertRaisesRegex(ValueError, "COBREMS_VARBIN"):
            RBHG.select_spectrum(dict(config, COBREMS_VARBIN=False))
        with self.assertRaisesRegex(ValueError, "does not match"):
            RBHG.select_spectrum(dict(config, RUN_PERIOD="1808"))

    def test_missing_spectrum_does_not_fall_back_silently(self):
        with self.assertRaisesRegex(ValueError, "not found"):
            RBHG.select_spectrum(dict(RBHG.DEFAULTS, COBREMS_FILE_GLUEX="missing-spectrum.dat"))

    def test_new_placeholder_requires_explicit_support(self):
        with self.assertRaisesRegex(ValueError, "RBHG_NEW_PHYSICS"):
            RBHG.render_template("x=RBHG_NEW_PHYSICS", RBHG.replacements(RBHG.DEFAULTS))

    def test_literal_replacement_preserves_special_characters(self):
        self.assertEqual(RBHG.render_template("LONG_TOKEN TOKEN", {"LONG_TOKEN": "a&b|c", "TOKEN": "d"}), "a&b|c d")


class ExecutionTests(unittest.TestCase):
    def test_existing_run_is_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            first = RBHG.create_run_directory(base, "run")
            (first / "keep.txt").write_text("saved")
            second = RBHG.create_run_directory(base, "run")
            self.assertEqual(second.name, "run_1")
            self.assertEqual((first / "keep.txt").read_text(), "saved")

    def test_subprocess_failure_is_reported_and_logged(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            with (path / "run.log").open("w") as log:
                with self.assertRaisesRegex(RuntimeError, "exit 7"):
                    RBHG.run_command([sys.executable, "-c", "print('diagnostic'); raise SystemExit(7)"], path, log)
            self.assertIn("diagnostic", (path / "run.log").read_text())

    def test_split_job_counts_and_failure_status(self):
        with tempfile.TemporaryDirectory(prefix="rbhg tests ") as directory:
            base = Path(directory)
            config = base / "input.config"
            config.write_text(f'OUTPUT_DIR "{base / "runs with spaces"}"\n'
                              'NEVENTS_TOTAL 5\nNEVENTS_PERFILE 3\nSEED 2147483647\n')
            version = subprocess.CompletedProcess([], 0, "test gfortran\n", "")
            # Exercise main's orchestration without the generator's long scans.
            with patch.object(RBHG, "find_compiler", return_value="test-gfortran"), \
                 patch.object(RBHG.subprocess, "run", return_value=version), \
                 patch.object(RBHG, "run_command", side_effect=[None, None, RuntimeError("generator failed")]):
                self.assertEqual(RBHG.main([str(config)]), 1)
            metadata = json.loads((base / "runs with spaces/local_run/run.json").read_text())
            self.assertEqual(metadata["status"], "failed")
            self.assertEqual(metadata["completed_jobs"], 1)
            self.assertEqual([job["events"] for job in metadata["jobs"]], [3, 2])
            self.assertEqual([job["seed"] for job in metadata["jobs"]], [2147483647, 1])


if __name__ == "__main__":
    unittest.main()
