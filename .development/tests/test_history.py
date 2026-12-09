import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
from PySide6 import QtCore, QtWidgets
import local_RBHG as core
from rbhg_gui.window import Window, apply_appearance
from rbhg_gui.monitor import Histograms
from rbhg_gui.history import load_run


class HistoryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        apply_appearance(cls.app)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name).resolve()
        self.settings = QtCore.QSettings(str(self.root/'prefs.ini'), QtCore.QSettings.Format.IniFormat)
        self.window = Window(self.settings)
        self.run = self.root/'run one'
        self.run.mkdir()
        config = core.DEFAULTS.copy()
        self.hist = Histograms(config, .7, 40)
        self.hist.add([[8, 4, .1, 0, 3.99, 3.9, -.1, .03, 3.88, .938, 0, 0, 0]])
        self.hist.export(self.run/'histograms')
        self.metadata = dict(config=config, events=1, status='complete', created='2026-12-09T12:00:00',
                             elapsed_seconds=3, jobs=[dict(job=0, stage='Complete', events=1, requested=1)],
                             outside_plot_ranges=self.hist.outside)
        (self.run/'run.json').write_text(json.dumps(self.metadata))

    def tearDown(self):
        self.window.close()
        self.temp.cleanup()

    def test_reopens_exact_saved_histograms_without_ascii_or_generator(self):
        with patch('rbhg_gui.window.RunSession', side_effect=AssertionError('must not run')):
            self.window.show_saved_run(self.run)
        self.assertEqual(self.window.pages.currentWidget(), self.window.monitor_page)
        self.assertEqual(self.window.latest['histograms']['events'], 1)
        for key in self.hist.counts:
            np.testing.assert_array_equal(self.window.latest['histograms']['counts'][key], self.hist.counts[key])
            np.testing.assert_allclose(self.window.latest['histograms']['edges'][key], self.hist.edges[key])
        self.assertEqual(self.window.stat_labels['workers'].text(), '0')

    def test_configuration_has_return_and_large_results_button(self):
        self.window.show_saved_run(self.run)
        latest = self.window.latest
        self.window.back_button.click()
        self.assertEqual(self.window.pages.currentWidget(), self.window.config_page)
        self.assertTrue(self.window.return_button.isEnabled())
        self.assertTrue(self.window.history_results.isEnabled())
        with patch('rbhg_gui.window.QtGui.QDesktopServices.openUrl') as opened:
            self.window.history_results.click()
            self.assertEqual(opened.call_args.args[0].toLocalFile(), str(self.run))
        self.window.return_button.click()
        self.assertEqual(self.window.pages.currentWidget(), self.window.monitor_page)
        self.assertIs(self.window.latest, latest)

    def test_history_survives_restart_and_keeps_configuration_edits(self):
        self.window.show_saved_run(self.run)
        self.window.close()
        self.window = Window(self.settings)
        self.assertEqual(self.window.history_picker.currentData(), str(self.run))
        self.window.fields['GLUEX_PHOTON_ENERGY_MIN'].setValue(7.35)
        self.window.history_view.click()
        self.assertEqual(self.window.directory, self.run)
        self.assertEqual(self.window.fields['GLUEX_PHOTON_ENERGY_MIN'].value(), 7.35)

    def test_discovers_existing_runs_in_output_folder(self):
        self.window.fields['OUTPUT_DIR'].setText(str(self.root))
        self.window.refresh_history()
        self.assertEqual(self.window.history_picker.currentData(), str(self.run))

    def test_abandoned_running_metadata_does_not_show_active_workers(self):
        self.metadata['status'] = 'running'
        self.metadata['jobs'][0]['stage'] = 'Generating'
        (self.run/'run.json').write_text(json.dumps(self.metadata))
        self.window.show_saved_run(self.run)
        self.assertEqual(self.window.stat_labels['workers'].text(), '0')
        self.assertIn('no workers active', self.window.status.text())

    def test_old_run_recovers_missing_new_plot_without_double_counting(self):
        (self.run/'histograms/phi_jt.csv').unlink()
        (self.run/'vectors.txt').write_text('8,4,.1,0,3.99,3.9,-.1,.03,3.88,.938,0,0,0\n')
        _, snapshot = load_run(self.run)
        self.assertEqual(snapshot['histograms']['counts']['phi_jt'].sum(), 1)
        np.testing.assert_array_equal(snapshot['histograms']['counts']['mass'], self.hist.counts['mass'])
