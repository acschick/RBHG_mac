"""Physics calculations, incremental reads and worker lifecycle regressions."""

import json
from pathlib import Path
import struct
import sys
import os
import tempfile
import unittest
from unittest.mock import patch

try:
    import numpy as np
except ImportError:
    np = None

import local_RBHG as core
from rbhg_gui.engine import namelist, runtime_source

if np is not None:
    from rbhg_gui.monitor import EventTail, Histograms, observables
    from rbhg_gui.session import RunSession, job_plan


ROW = [4, 2, .3, 0, 1.8, 1.5, -.1, 0, 1.2, 1, 0, 0, 0]
LINE = ",".join(str(value) for value in ROW) + "\n"


class EngineTest(unittest.TestCase):
    def test_adapter_preserves_template_and_initialization_order(self):
        rendered, template, original = runtime_source()
        self.assertEqual(template.read_text(), original)
        self.assertLess(rendered.index("read(77,nml=rbhg_local"), rendered.index("mtgt=Atgt"))
        self.assertIn("muon=.not.electron", rendered)

    def test_runtime_values_preserve_fortran_literal_precision(self):
        text = namelist(core.DEFAULTS)
        expected = struct.unpack("<f", struct.pack("<f", 11.4))[0]
        self.assertIn(f" E_hi={expected!r},", text)
        self.assertIn(" ztgt=1,", text)
        self.assertIn(" radiation=.false.,", namelist(dict(core.DEFAULTS, LEPTON="mu")))

    def test_new_version_name_and_whitespace_do_not_break_adapter(self):
        _, _, original = runtime_source()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "lepton_v114.f"
            path.write_text(original.replace("\tdata itest", "      DATA   itest")
                            .replace("\tx_user_max=RBHG_XMAX", "      X_USER_MAX = RBHG_XMAX"))
            source, selected, _ = runtime_source(path)
            self.assertEqual(selected.name, "lepton_v114.f")
            self.assertIn("read(77,nml=rbhg_local", source)

    def test_changed_event_interface_and_unknown_controls_are_rejected(self):
        _, _, original = runtime_source()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "lepton_v114.f"
            path.write_text(original.replace("Egamma,E1,k1(1)", "E1,Egamma,k1(1)"))
            with self.assertRaisesRegex(ValueError, "event writer changed"):
                runtime_source(path)
            path.write_text(original + "\nc RBHG_NEW_PHYSICS_CONTROL\n")
            with self.assertRaisesRegex(ValueError, "Unresolved Fortran"):
                runtime_source(path)


@unittest.skipIf(np is None, "GUI monitoring needs NumPy")
class MonitorTest(unittest.TestCase):
    def test_observable_definitions(self):
        values = observables([ROW])
        self.assertAlmostEqual(values["mass"][0], 3.21 ** .5)
        self.assertAlmostEqual(values["q2"][0], 1.04)
        self.assertAlmostEqual(values["t"][0], .79)
        self.assertAlmostEqual(values["x"][0], .5)
        self.assertAlmostEqual(values["theta1"][0], np.degrees(np.arctan2(.3, 1.8)))
        self.assertAlmostEqual(values["theta2"][0], np.degrees(np.arctan2(.1, 1.2)))

    def test_tailing_partial_records_never_double_counts(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "vectors.txt"
            tail = EventTail(path)
            self.assertEqual(tail.read(), [])
            path.write_text(LINE + LINE[:20])
            self.assertEqual(tail.read(), [ROW])
            self.assertEqual(tail.read(), [])
            with path.open("a") as stream:
                stream.write(LINE[20:])
            self.assertEqual(tail.read(), [ROW])
            self.assertEqual(tail.events, 2)
            self.assertEqual(tail.pending, b"")

    def test_combined_counts_and_outside_ranges_are_conserved(self):
        hist = Histograms(core.DEFAULTS, mass_max=1)
        hist.add([ROW] * 3)
        hist.add([ROW] * 2)
        snapshot = hist.snapshot()
        self.assertEqual(snapshot["events"], 5)
        for key, counts in snapshot["counts"].items():
            self.assertEqual(counts.sum() + snapshot["outside"][key], 5)
        self.assertEqual(snapshot["outside"]["mass"], 5)
        self.assertEqual(snapshot["theta"].sum(), 5)
        hist.add([ROW])
        self.assertEqual(snapshot["theta"].sum(), 5)
        with tempfile.TemporaryDirectory() as directory:
            hist.export(directory)
            counts = np.loadtxt(Path(directory) / "q2.csv", delimiter=",", skiprows=1)
            self.assertEqual(counts[:, 2].sum(), 6)

    def test_invalid_rows_fail_explicitly(self):
        with self.assertRaises(ValueError):
            observables([[0] * 13])

    def test_jt_azimuth_and_lepton_momentum(self):
        values = observables([ROW])
        self.assertAlmostEqual(values["phi_jt"][0], 0)
        self.assertAlmostEqual(values["p1"][0], (.3**2 + 1.8**2)**.5)
        rotated = ROW.copy()
        rotated[2:4] = [0, .3]
        rotated[6:8] = [0, -.1]
        self.assertAlmostEqual(observables([rotated])["phi_jt"][0], 90)
        self.assertTrue(np.isfinite(observables([rotated], "Heitler")["phi_jt"][0]))


@unittest.skipIf(np is None, "GUI monitoring needs NumPy")
class SessionTest(unittest.TestCase):
    def test_total_events_and_seeds_are_divided_once(self):
        jobs = job_plan(101, 4, 2147483647)
        self.assertEqual([j["requested"] for j in jobs], [26, 25, 25, 25])
        self.assertEqual([j["seed"] for j in jobs], [2147483647, 1, 2, 3])

    def test_cross_section_diagnostics_are_kept_separate_from_integral(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / "generator.log").write_text("Starting sampling iteration 4 with 100000000 test events\n"
                                                  "test events 100000000 maximum xsctn*Brem 4.3D+08\n"
                                                  "test events 100000000 total cross section nb 123.45 percent change 1\n")
            worker = {"folder": folder, "job": {"events": 0, "job": 0}, "log_offset": 0,
                      "log_pending": b"", "tail": EventTail(folder / "vectors.txt")}
            RunSession(core.DEFAULTS, 1).poll_worker(worker)
            self.assertEqual(worker["job"]["maximum_weight"], 4.3e8)
            self.assertEqual(worker["job"]["cross_section_nb"], 123.45)
            self.assertEqual(worker["job"]["sampling_iteration"], 4)

    def fake_engine(self, directory, body):
        path = Path(directory) / "test-engine"
        path.write_text(f"#!{sys.executable}\n" + body)
        path.chmod(0o755)
        return path

    def execute(self, directory, body, update=None):
        engine = self.fake_engine(directory, body)
        config = dict(core.DEFAULTS, OUTPUT_DIR=str(Path(directory) / "results"),
                      NEVENTS_TOTAL=11, NEVENTS_PERFILE=4)
        config.update({key: False for key in config if key.startswith("HIST_")})
        session = RunSession(config, 2, update=update)
        with patch.dict(os.environ, RBHG_DISTRIBUTION_ROOT=str(core.ROOT.parent)), patch("rbhg_gui.session.engine_path", return_value=engine), patch.object(sys, "frozen", True, create=True):
            session.run()
        return session

    def test_parallel_worker_lifecycle_and_combined_output(self):
        body = ("import pathlib, sys\n"
                "p=pathlib.Path('vectors') / ('vectors_' + sys.argv[2] + '.txt')\n"
                f"p.write_text({LINE!r} * int(sys.argv[3]))\n")
        with tempfile.TemporaryDirectory() as directory:
            session = self.execute(directory, body)
            data = json.loads((session.directory / "run.json").read_text())
            self.assertEqual(data["status"], "complete")
            self.assertEqual(data["events"], 11)
            self.assertTrue(all(j["stage"] == "Complete" for j in data["jobs"]))
            self.assertEqual((session.directory / "vectors.txt").read_text(), LINE * 11)
            self.assertEqual(list(session.directory.glob("worker_*/vectors/*.txt")), [])
            self.assertTrue(data["ascii_output"]["worker_files_removed"])
            self.assertEqual([(p["first_event"], p["last_event"]) for p in data["ascii_output"]["parts"]], [(1, 6), (7, 11)])

    def test_merge_failure_keeps_worker_files_and_marks_run_failed(self):
        body = ("import pathlib, sys\n"
                "p=pathlib.Path('vectors') / ('vectors_' + sys.argv[2] + '.txt')\n"
                f"p.write_text({LINE!r} * int(sys.argv[3]))\n")
        with tempfile.TemporaryDirectory() as directory:
            with patch("rbhg_gui.session.merge_vectors", side_effect=IOError("merge disk error")):
                with self.assertRaisesRegex(IOError, "merge disk error"):
                    self.execute(directory, body)
            metadata = next(Path(directory).rglob("run.json"))
            data = json.loads(metadata.read_text())
            self.assertEqual(data["status"], "failed")
            self.assertEqual(len(list(metadata.parent.glob("worker_*/vectors/*.txt"))), 2)

    def test_nonzero_worker_exit_marks_run_failed(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(RuntimeError):
                self.execute(directory, "raise SystemExit(7)\n")
            metadata = next(Path(directory).rglob("run.json"))
            self.assertEqual(json.loads(metadata.read_text())["status"], "failed")

    def test_stop_terminates_workers_and_retains_partial_counts(self):
        with tempfile.TemporaryDirectory() as directory:
            engine = self.fake_engine(directory, "import time\ntime.sleep(30)\n")
            session = RunSession(dict(core.DEFAULTS, OUTPUT_DIR=str(Path(directory) / "results")), 2)
            session.update = lambda snapshot: session.cancel.set()
            with patch.dict(os.environ, RBHG_DISTRIBUTION_ROOT=str(core.ROOT.parent)), patch("rbhg_gui.session.engine_path", return_value=engine), patch.object(sys, "frozen", True, create=True):
                session.run()
            data = json.loads((session.directory / "run.json").read_text())
            self.assertEqual(data["status"], "stopped")
            self.assertNotIn("ascii_output", data)
            self.assertTrue(all(j["returncode"] is not None for j in data["jobs"]))
            self.assertTrue((session.directory / "histograms/mass.csv").is_file())


if __name__ == "__main__":
    unittest.main()
