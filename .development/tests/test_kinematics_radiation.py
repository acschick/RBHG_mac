import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from pathlib import Path
import tempfile
import unittest
from PySide6 import QtCore, QtWidgets
import local_RBHG as core
from rbhg_gui.window import Window, apply_appearance
from rbhg_gui.radiation import supports_bakmaev, validate_radiation_source
from rbhg_gui.engine import resolve_template, runtime_source, namelist
from rbhg_gui.session import RunSession
from rbhg_gui.output_format import ABOUT_HTML


class KinematicsRadiationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        apply_appearance(cls.app)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.window = Window(QtCore.QSettings(str(Path(self.temp.name)/'prefs.ini'), QtCore.QSettings.Format.IniFormat))

    def tearDown(self):
        self.window.close(); self.temp.cleanup()

    def test_cpp_disables_0_and_90_and_restores_experiment_choices(self):
        pol = self.window.fields['POL_DEG']
        pol.setCurrentText('90')
        self.window.fields['EXPERIMENT'].setCurrentText('CPP')
        self.assertEqual(pol.currentText(), '45')
        for value in ('0', '90'):
            self.assertFalse(pol.model().item(pol.findData(value)).isEnabled())
        for value in ('45', '135', 'AMO'):
            self.assertTrue(pol.model().item(pol.findData(value)).isEnabled())
        pol.setCurrentText('135')
        self.assertIn('²⁰⁸Pb', self.window.target_note.text())
        self.assertIn('ztgt=82', namelist(self.window.read_config()))
        self.window.fields['EXPERIMENT'].setCurrentText('GlueX')
        self.assertEqual(pol.currentText(), '90')
        self.assertTrue(pol.model().item(pol.findData('0')).isEnabled())
        self.window.fields['EXPERIMENT'].setCurrentText('CPP')
        self.assertEqual(pol.currentText(), '135')

    def test_x_and_both_theta_bounds_are_in_kinematics(self):
        for key in ('ENERGY_FRACTION_X_MIN', 'ENERGY_FRACTION_X_MAX'):
            self.assertEqual(self.window.fields[key].parentWidget(), self.window.x_range)
        for exp in ('GLUEX', 'CPP'):
            low = self.window.fields[f'{exp}_LEPTON_THETA_MIN']
            high = self.window.fields[f'{exp}_LEPTON_THETA_MAX']
            self.assertIs(low.parentWidget(), high.parentWidget())
            self.assertTrue(self.window.kinematics.isAncestorOf(low))

    def test_first_launch_defaults_and_remembered_user_choices(self):
        self.assertEqual(self.window.fields['INTERNAL_RADIATION'].currentData(), 'mo_tsai')
        config = self.window.read_config()
        self.assertEqual((config['ENERGY_FRACTION_X_MIN'], config['ENERGY_FRACTION_X_MAX']), (0, 1))
        self.window.fields['ENERGY_FRACTION_X_MAX'].setValue(.6)
        self.window.fields['INTERNAL_RADIATION'].setCurrentIndex(0)
        settings = self.window.settings
        self.window.close()
        self.window = Window(settings)
        self.assertEqual(self.window.fields['ENERGY_FRACTION_X_MAX'].value(), .6)
        self.assertEqual(self.window.fields['INTERNAL_RADIATION'].currentData(), 'off')

    def test_x_range_follows_theta_without_losing_edits_between_experiments(self):
        self.window.fields['ENERGY_FRACTION_X_MAX'].setValue(.83)
        for experiment in ('CPP', 'GlueX', 'CPP'):
            self.window.fields['EXPERIMENT'].setCurrentText(experiment)
            form = self.window.kinematics_forms[experiment]
            theta = self.window.fields[experiment.upper()+'_LEPTON_THETA_MIN'].parentWidget()
            theta_row = form.getWidgetPosition(theta)[0]
            self.assertEqual(form.getWidgetPosition(self.window.x_block)[0], theta_row+1)
            self.assertEqual(self.window.read_config()['ENERGY_FRACTION_X_MAX'], .83)

    def test_bundled_spectrum_changes_with_polarization(self):
        from rbhg_gui.locations import select_spectrum
        picker = self.window.fields['POL_DEG']
        picker.setCurrentText('0')
        zero = select_spectrum(self.window.read_config())[0]
        picker.setCurrentText('90')
        ninety = select_spectrum(self.window.read_config())[0]
        self.assertNotEqual(zero, ninety)
        self.assertIn('0deg', zero.name)
        self.assertIn('90deg', ninety.name)

    def test_radiation_round_trips_old_presets_and_new_modes(self):
        picker = self.window.fields['INTERNAL_RADIATION']
        for mode, radiation, bakmaev in [('off', False, False), ('mo_tsai', True, False), ('bakmaev', True, True)]:
            picker.setCurrentIndex(picker.findData(mode))
            preset = self.window.preset()
            self.assertEqual(preset['config']['INTERNAL_RADIATION'], radiation)
            self.assertEqual(preset['config']['HYPGEOM_RADIATION'], bakmaev)
            self.window.apply_preset(preset)
            self.assertEqual(picker.currentData(), mode)

    def test_bakmaev_cannot_silently_run_bundled_mo_tsai(self):
        self.window.fields['INTERNAL_RADIATION'].setCurrentIndex(2)
        self.assertIn('not implemented', self.window.radiation_note.text())
        config = self.window.read_config()
        with self.assertRaisesRegex(ValueError, 'not implemented'):
            RunSession(config, 1)

    def test_capability_requires_marker_and_a_real_branch(self):
        original = resolve_template().read_text()
        path = Path(self.temp.name)/'lepton_v114.f'
        path.write_text(original+'\nc RBHG_LOCAL_BAKMAEV_RADIATION\n')
        self.assertFalse(supports_bakmaev(str(path)))
        branch = '      if (hypgeom_radiation) then\n      continue\n      endif\n'
        # This fixture verifies interface plumbing, not a radiation model.
        path.write_text(original.replace('\t\tif (radiation) then',branch+'\t\tif (radiation) then')+'\nc RBHG_LOCAL_BAKMAEV_RADIATION\n')
        self.assertTrue(supports_bakmaev(str(path)))
        config = dict(core.DEFAULTS, FORTRAN_TEMPLATE=str(path), LEPTON='mu', HYPGEOM_RADIATION=True)
        core.validate(config)
        validate_radiation_source(config)
        self.assertTrue(config['INTERNAL_RADIATION'])
        self.assertIn('hypgeom_radiation=.true.', namelist(config))
        self.assertIn('radiation=.true.', namelist(config))
        source, _, _ = runtime_source(str(path))
        self.assertIn('if (muon.and..not.hypgeom_radiation) radiation=.false.', source)

    def test_cpp_invalid_polarization_is_rejected_by_backend(self):
        with self.assertRaisesRegex(ValueError, 'CPP polarization'):
            core.validate(dict(core.DEFAULTS, EXPERIMENT='CPP', POL_DEG='0'))

    def test_output_reference_does_not_invent_photon_columns_or_charge_cuts(self):
        self.assertIn('always 13', ABOUT_HTML)
        self.assertIn('never writes them', ABOUT_HTML)
        self.assertIn('random swap', ABOUT_HTML)
        self.assertIn('not guaranteed bounds', ABOUT_HTML)
