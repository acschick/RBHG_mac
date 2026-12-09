"""Headless checks for system appearance and experiment-specific controls."""

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

try:
    from PySide6 import QtCore, QtGui, QtWidgets
    from rbhg_gui.window import Window, apply_appearance
except ImportError:
    QtWidgets = None


@unittest.skipIf(QtWidgets is None, "Install GUI requirements to test the desktop window")
class WindowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        # Reproduce inheriting white editor text and dark controls from macOS.
        dark = QtGui.QPalette()
        dark.setColor(QtGui.QPalette.ColorRole.Window, QtGui.QColor("#222222"))
        dark.setColor(QtGui.QPalette.ColorRole.Base, QtGui.QColor("#111111"))
        dark.setColor(QtGui.QPalette.ColorRole.Text, QtGui.QColor("#ffffff"))
        dark.setColor(QtGui.QPalette.ColorRole.ButtonText, QtGui.QColor("#ffffff"))
        self.app.setPalette(dark)
        apply_appearance(self.app)
        settings = QtCore.QSettings(str(Path(self.temp.name) / "settings.ini"), QtCore.QSettings.Format.IniFormat)
        self.window = Window(settings)
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.window.close()
        self.temp.cleanup()

    def test_editors_remain_legible_after_dark_system_palette(self):
        for key in ("STUDY_NAME", "NEVENTS_TOTAL", "EXPERIMENT", "GLUEX_PHOTON_ENERGY_MIN"):
            with self.subTest(key=key):
                palette = self.window.fields[key].palette()
                self.assertEqual(palette.color(QtGui.QPalette.ColorRole.Text).name(), "#192c42")
                self.assertEqual(palette.color(QtGui.QPalette.ColorRole.Base).name(), "#ffffff")

    def test_only_selected_kinematics_are_visible_and_values_survive_switching(self):
        self.app.processEvents()
        self.assertFalse(self.window.kinematics.widget(0).isHidden())
        self.assertTrue(self.window.kinematics.widget(1).isHidden())
        self.window.fields["GLUEX_PHOTON_ENERGY_MIN"].setValue(7.2)
        self.window.fields["EXPERIMENT"].setCurrentText("CPP")
        self.app.processEvents()
        self.assertTrue(self.window.kinematics.widget(0).isHidden())
        self.assertFalse(self.window.kinematics.widget(1).isHidden())
        self.window.fields["CPP_PHOTON_ENERGY_MIN"].setValue(4.7)
        self.window.fields["EXPERIMENT"].setCurrentText("GlueX")
        config = self.window.read_config()
        self.assertEqual(config["GLUEX_PHOTON_ENERGY_MIN"], 7.2)
        self.assertEqual(config["CPP_PHOTON_ENERGY_MIN"], 4.7)

    def test_loading_cpp_preset_selects_cpp_kinematics(self):
        preset = self.window.preset()
        preset["config"]["EXPERIMENT"] = "CPP"
        preset["config"]["POL_DEG"] = "135"
        self.window.apply_preset(preset)
        self.assertEqual(self.window.kinematics.currentIndex(), 1)

    def test_removed_subtitle_is_absent(self):
        self.assertFalse(any("Watch the physics" in label.text() for label in self.window.findChildren(QtWidgets.QLabel)))

    def test_single_configuration_page_and_compact_decimal_values(self):
        self.assertEqual(self.window.pages.currentWidget(), self.window.config_page)
        self.assertEqual(self.window.findChildren(QtWidgets.QTabWidget), [])
        editor = self.window.fields["GLUEX_PHOTON_ENERGY_MIN"]
        for value, text in ((7, "7"), (7.35, "7.35"), (.000001, "0.000001"), (.75, "0.75")):
            editor.setValue(value)
            self.assertEqual(editor.text(), text)

    def test_monitor_waits_for_cross_section_tests_then_reveals_plots(self):
        from rbhg_gui.monitor import Histograms
        job = {"job": 0, "stage": "Initializing 2/4", "events": 0, "requested": 100,
               "maximum_weight": 1234.5, "sampling_iteration": 2}
        snapshot = {"directory": self.temp.name, "histograms": Histograms(self.window.read_config()).snapshot(),
                    "jobs": [job], "elapsed": 1, "status": "running", "total": 100}
        self.window.pages.setCurrentWidget(self.window.monitor_page)
        self.window.receive_snapshot(snapshot)
        self.assertEqual(self.window.plot_stack.currentIndex(), 0)
        self.assertEqual(self.window.table.item(0, 4).text(), "1234.5")
        job["stage"] = "Generating"
        self.window.receive_snapshot(snapshot)
        self.assertEqual(self.window.plot_stack.currentIndex(), 1)

    def test_long_compiler_errors_do_not_expand_the_monitor_header(self):
        message = "Compiler failed: " + "long diagnostic " * 1000
        self.window.receive_error(message)
        self.assertLess(len(self.window.progress_text.text()), 230)
        self.assertIn(message, self.window.logs.toPlainText())

    def test_version_dropdown_discovers_new_files_and_keeps_portable_selection(self):
        from prepare_RBHG_distribution import prepare_data
        from rbhg_gui.versions import GeneratorVersions
        root = prepare_data(Path(self.temp.name) / "standalone")
        with patch.dict(os.environ, RBHG_DISTRIBUTION_ROOT=str(root)):
            picker = GeneratorVersions()
            self.assertEqual(picker.text(), "Fortran templates/lepton_v113.f")
            source = root / "Fortran templates/lepton_v114.f"
            source.write_text((root / "Fortran templates/lepton_v113.f").read_text() + "\nc New version\n")
            # The filesystem watcher invokes the same refresh on file creation.
            picker.refresh()
            self.assertGreaterEqual(picker.findText("lepton_v114.f"), 0)
            picker.setCurrentIndex(picker.findText("lepton_v114.f"))
            self.assertEqual(picker.text(), "Fortran templates/lepton_v114.f")
            self.assertIn(str(source), picker.watcher.files())
            picker.deleteLater()
            self.app.processEvents()


if __name__ == "__main__":
    unittest.main()
