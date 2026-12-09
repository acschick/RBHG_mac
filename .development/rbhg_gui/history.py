"""Reopen saved runs using their exported histogram counts and run metadata."""
import json
from pathlib import Path
import numpy as np
from .monitor import Histograms, EventTail


def load_run(directory):
    directory = Path(directory).expanduser().resolve()
    metadata = json.loads((directory / 'run.json').read_text())
    config = metadata['config']
    hist = Histograms(config)
    missing = set(hist.counts) | {'theta'}
    for key in hist.counts:
        path = directory / 'histograms' / f'{key}.csv'
        if not path.exists():
            continue
        table = np.loadtxt(path, delimiter=',', skiprows=1, ndmin=2)
        if table.shape[1] != 3 or not np.isfinite(table).all() or np.any(table[:, 2] < 0):
            raise ValueError(f'Invalid histogram: {path.name}')
        hist.edges[key] = np.r_[table[:, 0], table[-1, 1]]
        hist.counts[key] = table[:, 2].astype(np.int64)
        missing.remove(key)
    path = directory / 'histograms/theta1_vs_theta2.csv'
    if path.exists():
        table = np.loadtxt(path, delimiter=',', skiprows=1, ndmin=2)
        edges = np.unique(np.r_[table[:, 0], table[:, 1]])
        size = len(edges)-1
        if table.shape != (size*size, 5) or not np.isfinite(table).all() or np.any(table[:, 4] < 0):
            raise ValueError('Invalid angle histogram')
        hist.theta_edges = edges
        hist.theta = table[:, 4].astype(np.int64).reshape(size, size)
        missing.remove('theta')
    events = int(metadata.get('events', 0))
    if missing and events:
        # Older releases lack the newer observables. Recover only missing plots
        # from complete ASCII records; never add to counts already loaded above.
        recovered = Histograms(config)
        merged = directory / 'vectors.txt'
        files = [merged] if merged.exists() else sorted(directory.glob('worker_*/vectors/*.txt'))
        if not files:
            raise ValueError('Some saved plots are missing and no ASCII events remain to reconstruct them.')
        for path in files:
            tail = EventTail(path)
            while tail.offset < path.stat().st_size:
                recovered.add(tail.read())
        for key in missing - {'theta'}:
            hist.edges[key], hist.counts[key] = recovered.edges[key], recovered.counts[key]
            hist.outside[key] = recovered.outside[key]
        if 'theta' in missing:
            hist.theta, hist.theta_edges = recovered.theta, recovered.theta_edges
            hist.outside['theta'] = recovered.outside['theta']
    hist.events = events
    hist.outside.update({k: int(v) for k, v in metadata.get('outside_plot_ranges', {}).items() if k in hist.outside})
    jobs = [dict(job) for job in metadata.get('jobs', [])]
    for job in jobs:
        if job.get('stage') not in ('Complete', 'Stopped', 'Failed'):
            job['stage'] = 'Stopped'
    status = metadata.get('status', 'saved')
    if status not in ('complete', 'stopped', 'failed'):
        status = 'saved'
    snapshot = dict(directory=str(directory), histograms=hist.snapshot(), jobs=jobs,
                    elapsed=metadata.get('elapsed_seconds', 0), status=status,
                    total=config['NEVENTS_TOTAL'], ascii_output=metadata.get('ascii_output'))
    return config, snapshot


def discover_runs(paths, output_directory):
    """One level below the selected output folder plus previously opened runs."""
    root = Path(output_directory).expanduser()
    candidates = set(map(str, paths))
    try:
        candidates.update(str(p.parent) for p in root.glob('*/run.json'))
    except OSError:
        pass
    runs = []
    for candidate in candidates:
        path = Path(candidate)
        try:
            data = json.loads((path / 'run.json').read_text())
            if 'config' not in data:
                continue
            runs.append((path.resolve(), data))
        except (OSError, ValueError, TypeError):
            continue
    return sorted(runs, key=lambda item: item[1].get('created', ''), reverse=True)
