import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
import numpy as np
from rbhg_gui.histogram_merge import merge_histograms, TABLES
from rbhg_gui.merge import MergeCancelled
import test_rbhg_gui as helpers
LINE = helpers.LINE


class HistogramMergeTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.jobs = [dict(job=i, seed=101+i, stage='Complete') for i in range(2)]
        for job in self.jobs:
            (self.root / f"worker_{job['job']:03d}/hists").mkdir(parents=True)

    def tearDown(self):
        self.temp.cleanup()

    def table(self, name, job, text):
        path = self.root/f'worker_{job:03d}/hists/{name}_{job}.txt'
        path.write_text(text)
        return path

    def test_sums_counts_and_recomputes_errors_from_unrounded_counts(self):
        for job in range(2):
            self.table('array_w', job, '0.5 2 1.4\n1.5 3 1.7\n')
        report = merge_histograms(self.root, self.jobs, {'HIST_INVARIANT_MASS': True})
        table = np.loadtxt(self.root/'histograms/array_w.txt')
        np.testing.assert_array_equal(table[:, 1], [4, 6])
        np.testing.assert_allclose(table[:, 2], np.sqrt([4, 6]))
        self.assertEqual(report['tables'][0]['counts'], 10)
        self.assertEqual(len(report['tables'][0]['inputs']), 2)
        self.assertTrue((self.root/'worker_000/hists/array_w_0.txt').exists())

    def test_variable_bins_keep_half_widths_and_sum_third_column(self):
        for job in range(2):
            self.table('array_tvar', job, '1D-4 1D-4 2\n4D-4 2D-4 3\n')
        merge_histograms(self.root, self.jobs, {})
        table = np.loadtxt(self.root/'histograms/array_tvar.txt')
        np.testing.assert_array_equal(table[:, 1], [1e-4, 2e-4])
        np.testing.assert_array_equal(table[:, 2], [4, 6])

    def test_mismatched_grids_publish_nothing_and_preserve_sources(self):
        self.table('array_w', 0, '.5 2 1.4\n')
        self.table('array_w', 1, '.6 2 1.4\n')
        with self.assertRaisesRegex(ValueError, 'bins differ'):
            merge_histograms(self.root, self.jobs, {})
        self.assertFalse(list((self.root/'histograms').glob('array*')))
        self.assertEqual(len(list(self.root.glob('worker_*/hists/*.txt'))), 2)

    def test_missing_enabled_table_is_an_error(self):
        self.table('array_w', 0, '.5 2 1.4\n')
        with self.assertRaises(FileNotFoundError):
            merge_histograms(self.root, self.jobs, {'HIST_INVARIANT_MASS': True})

    def test_invalid_counts_and_overflow_are_rejected(self):
        for count in ('-1', 'nan', '******', '1.25'):
            for job in range(2): self.table('array_w', job, f'.5 {count} 0\n')
            with self.subTest(count=count), self.assertRaises(ValueError):
                merge_histograms(self.root, self.jobs, {})

    def test_disabled_histograms_and_unknown_tables_are_preserved(self):
        for job in range(2): self.table('array_new', job, '.5 5 2\n')
        report = merge_histograms(self.root, self.jobs, {})
        self.assertEqual(report['tables'], [])
        self.assertEqual(len(report['unmerged_worker_files']), 2)

    def test_cancel_preserves_worker_tables(self):
        with self.assertRaises(MergeCancelled):
            merge_histograms(self.root, self.jobs, {}, lambda: True)

    def test_existing_sum_is_never_overwritten(self):
        for job in range(2): self.table('array_w', job, '.5 2 1.4\n')
        merge_histograms(self.root, self.jobs, {})
        with self.assertRaises(FileExistsError): merge_histograms(self.root, self.jobs, {})


class HistogramSessionTest(unittest.TestCase):
    fake_engine = helpers.SessionTest.fake_engine
    execute = helpers.SessionTest.execute
    def test_session_merges_all_tables_and_removes_only_verified_inputs(self):
        body = ("import pathlib, sys\n"
                "n=int(sys.argv[3]); j=sys.argv[2]\n"
                f"pathlib.Path('vectors/vectors_'+j+'.txt').write_text({LINE!r} * n)\n"
                f"for name in {list(TABLES)!r}:\n"
                " text=f'.5 .1 {n}\\n' if name=='array_tvar' else f'.5 {n} 0\\n'\n"
                " pathlib.Path('hists/'+name+'_'+j+'.txt').write_text(text)\n")
        with tempfile.TemporaryDirectory() as directory:
            session = self.execute(directory, body)
            report = session.metadata['fortran_histograms']
            self.assertEqual(len(report['tables']), 9)
            self.assertTrue(report['worker_files_removed'])
            self.assertFalse(list(session.directory.glob('worker_*/hists/array_*.txt')))
            self.assertTrue(all(table['counts'] == 11 for table in report['tables']))
            self.assertTrue((session.directory/'histograms/mass.csv').exists())

    def test_histogram_failure_keeps_ascii_and_native_tables(self):
        body = ("import pathlib, sys\n"
                f"pathlib.Path('vectors/vectors_'+sys.argv[2]+'.txt').write_text({LINE!r} * int(sys.argv[3]))\n"
                "pathlib.Path('hists/array_w_'+sys.argv[2]+'.txt').write_text('.5 2 1.4\\n')\n")
        with tempfile.TemporaryDirectory() as directory:
            with patch('rbhg_gui.session.merge_histograms', side_effect=IOError('table write failed')):
                with self.assertRaisesRegex(IOError, 'table write failed'):
                    self.execute(directory, body)
            root = next(Path(directory).rglob('run.json')).parent
            self.assertEqual(len(list(root.glob('worker_*/vectors/*.txt'))), 2)
            self.assertEqual(len(list(root.glob('worker_*/hists/*.txt'))), 2)
