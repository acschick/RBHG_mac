"""Explicit choices, enforced physics rules, and protection against mouse wheels."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from pathlib import Path
import tempfile
import unittest
from PySide6 import QtCore, QtGui, QtWidgets
from rbhg_gui.window import Window, apply_appearance


class RulesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        apply_appearance(cls.app)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.window = Window(QtCore.QSettings(str(Path(self.temp.name)/"settings.ini"), QtCore.QSettings.Format.IniFormat))

    def tearDown(self):
        self.window.close(); self.temp.cleanup()

    def test_wheel_does_not_change_spinboxes_or_comboboxes(self):
        for widget in (self.window.fields["NEVENTS_TOTAL"], self.window.worker_count,
                       self.window.mass_max, self.window.fields["LEPTON"], self.window.spectrum_mode):
            before = self.window.widget_value(widget)
            widget.setFocus()
            event = QtGui.QWheelEvent(QtCore.QPointF(5, 5), QtCore.QPointF(5, 5), QtCore.QPoint(),
                                     QtCore.QPoint(0, 120), QtCore.Qt.MouseButton.NoButton,
                                     QtCore.Qt.KeyboardModifier.NoModifier, QtCore.Qt.ScrollPhase.NoScrollPhase, False)
            self.app.sendEvent(widget, event)
            self.assertEqual(self.window.widget_value(widget), before)

    def test_amo_updates_and_locks_then_restores_choices(self):
        self.window.fields["POL_DEG"].setCurrentText("AMO")
        self.assertEqual(self.window.fields["BH_XSCTN_FORMULATION"].currentText(), "Heitler")
        self.assertEqual(self.window.spectrum_mode.currentData(), "inverse")
        self.assertFalse(self.window.spectrum_mode.isEnabled())
        self.assertTrue(self.window.spectrum_mode.property("forced"))
        self.assertFalse(self.window.read_config()["COBREMS_DISTRIBUTION"])
        self.window.fields["POL_DEG"].setCurrentText("90")
        self.assertTrue(self.window.spectrum_mode.isEnabled())
        self.assertEqual(self.window.spectrum_mode.currentData(), "bundled")
        self.assertEqual(self.window.fields["BH_XSCTN_FORMULATION"].currentText(), "Berlin")

    def test_muon_radiation_and_superscript_labels(self):
        picker = self.window.fields["LEPTON"]
        self.assertEqual([picker.itemText(i) for i in range(2)], ["e⁺e⁻", "µ⁺µ⁻"])
        picker.setCurrentIndex(picker.findData("mu"))
        radiation = self.window.fields["INTERNAL_RADIATION"]
        self.assertEqual(radiation.currentData(), "off")
        self.assertTrue(radiation.isEnabled())
        self.assertFalse(radiation.model().item(radiation.findData("mo_tsai")).isEnabled())
        self.assertFalse(self.window.read_config()["INTERNAL_RADIATION"])
        picker.setCurrentIndex(picker.findData("ee"))
        self.assertTrue(radiation.isEnabled())
        self.assertEqual(radiation.currentData(), "mo_tsai")

    def test_one_custom_path_and_worker_derived_split(self):
        self.assertNotIn("NEVENTS_PERFILE", self.window.fields)
        self.assertNotIn("COBREMS_FILE_GLUEX", self.window.fields)
        self.window.spectrum_mode.setCurrentIndex(self.window.spectrum_mode.findData("custom"))
        self.window.custom_spectrum.setText("/tmp/my spectrum.dat")
        config = self.window.read_config()
        self.assertEqual(config["COBREMS_FILE_GLUEX"], "/tmp/my spectrum.dat")
        self.assertEqual(config["COBREMS_FILE_GLUEX"], config["COBREMS_FILE_CPP"])
        self.assertTrue(self.window.fields["INTEGRAL_XSECTION"].isChecked())

    def test_live_plots_and_spectrum_seasons(self):
        self.assertNotIn("t", self.window.plots)
        self.assertTrue({"phi_jt", "p1", "q2"}.issubset(self.window.plots))
        picker = self.window.fields["RUN_PERIOD"]
        self.assertEqual([picker.itemText(i) for i in range(picker.count())], ["Spring 2017", "Spring 2018", "Fall 2018"])
        self.window.fields["EXPERIMENT"].setCurrentText("CPP")
        self.assertEqual(picker.currentText(), "Summer 2022 (CPP)")


if __name__ == "__main__":
    unittest.main()
