"""Sum the generator's native histogram tables without changing their binning."""
import os
from pathlib import Path
import tempfile
import numpy as np
from .merge import file_sha256, MergeCancelled

TABLES = {
    'array_w': 'HIST_INVARIANT_MASS', 'array_x': 'HIST_ENERGY_FRACTION_X',
    'array_t': 'HIST_MANDELSTAM_T', 'array_tvar': 'HIST_T_VAR_BIN_WIDTH',
    'array_elasticity': 'HIST_ELASTICITY', 'array_mm': 'HIST_MISSING_MASS',
    'array_theta': 'HIST_THETA', 'array_phiJT': 'HIST_PHI_OF_JT',
    'array_Egamma': 'HIST_EGAMMA',
}


def merge_histograms(directory, jobs, config, cancelled=None):
    """Verify and publish all sums, leaving source deletion to the caller.

    Most tables contain center/count/rounded-Poisson-error. array_tvar instead
    contains center/half-width/count. Recompute errors from summed counts rather
    than summing the rounded errors written by Fortran.
    """
    root = Path(directory)
    jobs = sorted(jobs, key=lambda job: job['job'])
    if not jobs or len({job['job'] for job in jobs}) != len(jobs):
        raise ValueError('Expected distinct, completed workers for histogram merging')
    if any(job['stage'] != 'Complete' for job in jobs):
        raise ValueError('Cannot merge histograms from incomplete workers')
    def check():
        if cancelled and cancelled():
            raise MergeCancelled('Histogram merge stopped; worker tables retained')
    expected = {name for name, flag in TABLES.items() if config.get(flag, False)}
    unmerged = []
    for job in jobs:
        folder = root / f"worker_{job['job']:03d}/hists"
        for path in folder.glob('array_*.txt'):
            name, _, suffix = path.stem.rpartition('_')
            if name in TABLES and suffix == str(job['job']):
                expected.add(name)
            else:
                unmerged.append(str(path.relative_to(root)))
    output = root / 'histograms'
    output.mkdir(exist_ok=True)
    report = {'tables': [], 'worker_files_removed': False,
              'unmerged_worker_files': unmerged}
    with tempfile.TemporaryDirectory(prefix='.fortran-merging-', dir=output) as temporary:
        staged = []
        for name in sorted(expected):
            check()
            destination = output / f'{name}.txt'
            if destination.exists():
                raise FileExistsError(f'Histogram output already exists: {destination}')
            variable = name == 'array_tvar'
            grid_columns = [0, 1] if variable else [0]
            count_column = 2 if variable else 1
            reference = summed = None
            inputs = []
            for job in jobs:
                check()
                path = root / f"worker_{job['job']:03d}/hists/{name}_{job['job']}.txt"
                # Fortran occasionally uses D exponents; whitespace is significant
                # only as a separator. Overflow asterisks are rejected by loadtxt.
                data = np.loadtxt(path.read_text().replace('D', 'E').replace('d', 'e').splitlines(), ndmin=2)
                if (data.shape[1] != 3 or not np.isfinite(data).all()
                        or np.any(data[:, count_column] < 0)
                        or np.any(data[:, count_column] != np.floor(data[:, count_column]))):
                    raise ValueError(f'Invalid count histogram: {path}')
                grid = data[:, grid_columns]
                if np.any(np.diff(data[:, 0]) <= 0) or (variable and np.any(data[:, 1] <= 0)):
                    raise ValueError(f'Invalid histogram bin grid: {path}')
                if reference is None:
                    reference = data.copy()
                    summed = np.zeros(len(data))
                elif data.shape != reference.shape or not np.array_equal(grid, reference[:, grid_columns]):
                    raise ValueError(f'Histogram bins differ between workers: {name}')
                summed += data[:, count_column]
                inputs.append({'path': str(path.relative_to(root)), 'job': job['job'],
                               'seed': job['seed'], 'sha256': file_sha256(path),
                               'counts': int(data[:, count_column].sum())})
            if not np.isfinite(summed).all() or np.any(summed > 2**53):
                raise ValueError(f'Histogram counts exceed exact numeric range: {name}')
            combined = reference.copy()
            combined[:, count_column] = summed
            if not variable:
                combined[:, 2] = np.sqrt(summed)
            path = Path(temporary) / destination.name
            with path.open('x') as stream:
                np.savetxt(stream, combined, fmt='%.17g')
                stream.flush()
                os.fsync(stream.fileno())
            verified = np.loadtxt(path, ndmin=2)
            if not np.array_equal(verified, combined):
                raise IOError(f'Histogram sum verification failed: {name}')
            staged.append((path, destination))
            report['tables'].append({'path': str(destination.relative_to(root)), 'bins': len(combined),
                                     'counts': int(summed.sum()), 'sha256': file_sha256(path),
                                     'columns': ['center', 'half_width', 'count'] if variable else ['center', 'count', 'sqrt_count'],
                                     'inputs': inputs})
        check()
        for path, destination in staged:
            path.replace(destination)
    return report
