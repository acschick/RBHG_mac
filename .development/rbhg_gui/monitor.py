"""Incremental ASCII ingestion and bounded-memory, additive live histograms."""

from pathlib import Path

import numpy as np


LABELS = {
    "mass": ("Dilepton invariant mass", "M(ℓℓ)", "GeV"),
    "q2": ("Three-momentum transfer", "q² (from dileptons)", "GeV²"),
    "phi_jt": ("Azimuth of J_T", "φ(J_T)", "deg"),
    "p1": ("Lepton 1 momentum magnitude", "|p₁|", "GeV/c"),
    "x": ("Lepton 1 energy fraction", "E₁ / Eγ", ""),
    "energy": ("Incident photon energy", "Eγ", "GeV"),
}


def observables(rows, formulation="Berlin", lepton="ee"):
    a = np.asarray(rows, dtype=np.float64)
    if a.ndim != 2 or a.shape[1] != 13:
        raise ValueError("Expected 13 columns in each v113 ASCII event")
    beam, e1, e2 = a[:, 0], a[:, 1], a[:, 5]
    p1, p2 = a[:, 2:5], a[:, 6:9]
    total_p = p1 + p2
    mass2 = (e1 + e2) ** 2 - np.sum(total_p ** 2, axis=1)
    valid = np.isfinite(a).all(axis=1) & (beam > 0) & (e1 > 0) & (e2 > 0) & (mass2 >= -1e-8)
    if not valid.all():
        raise ValueError(f"Found {np.count_nonzero(~valid)} invalid event records")
    transfer = -total_p.copy()
    transfer[:, 2] += beam
    q2 = np.sum(transfer ** 2, axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        if formulation == "Bakmaev":
            mass = .105658 if lepton == "mu" else .00051099
            jt = p1[:, :2] / (np.sum(p1[:, :2] ** 2, axis=1) + mass ** 2)[:, None]
            jt += p2[:, :2] / (np.sum(p2[:, :2] ** 2, axis=1) + mass ** 2)[:, None]
        else:
            # Berlin's geometrical observable remains well-defined for Heitler
            # events, even though Heitler has no polarized J_T cross-section term.
            jt = (2 * e2 / (e1 - p1[:, 2]))[:, None] * p1[:, :2]
            jt += (2 * e1 / (e2 - p2[:, 2]))[:, None] * p2[:, :2]
    defined = np.isfinite(jt).all(axis=1) & (np.linalg.norm(jt, axis=1) > 0)
    phi = np.full(len(a), np.nan)
    phi[defined] = np.mod(np.degrees(np.arctan2(jt[defined, 1], jt[defined, 0])), 360)
    return {"mass": np.sqrt(np.maximum(mass2, 0)), "q2": q2,
            "phi_jt": phi, "p1": np.linalg.norm(p1, axis=1),
            "t": q2 - (beam - e1 - e2) ** 2, "x": e1 / beam, "energy": beam,
            "theta1": np.degrees(np.arctan2(np.hypot(p1[:, 0], p1[:, 1]), p1[:, 2])),
            "theta2": np.degrees(np.arctan2(np.hypot(p2[:, 0], p2[:, 1]), p2[:, 2]))}


class EventTail:
    """Keep incomplete records for the next poll, with a bounded read per tick."""

    def __init__(self, path):
        self.path = Path(path)
        self.offset = 0
        self.pending = b""
        self.events = 0

    def read(self, limit=2 * 1024 * 1024):
        if not self.path.exists():
            return []
        with self.path.open("rb") as stream:
            stream.seek(self.offset)
            chunk = stream.read(limit)
            self.offset = stream.tell()
        lines = (self.pending + chunk).split(b"\n")
        self.pending = lines.pop()
        if len(self.pending) > 4096:
            raise ValueError(f"Overlong or unterminated event record in {self.path}")
        rows = []
        for line in lines:
            if line.strip():
                try:
                    row = [float(item.replace(b"D", b"E")) for item in line.split(b",")]
                except ValueError as error:
                    raise ValueError(f"Malformed ASCII event in {self.path}") from error
                if len(row) != 13:
                    raise ValueError(f"Expected 13 columns in {self.path}, got {len(row)}")
                rows.append(row)
        self.events += len(rows)
        return rows


class Histograms:
    def __init__(self, config, mass_max=1.0, bins=100):
        exp = config["EXPERIMENT"].upper()
        self.formulation, self.lepton = config["BH_XSCTN_FORMULATION"], config["LEPTON"]
        self.phi_definition = "Bakmaev" if self.formulation == "Bakmaev" else "Berlin"
        self.edges = {
            "mass": np.linspace(0, mass_max, bins + 1),
            "x": np.linspace(0, 1, bins + 1),
            "q2": np.geomspace(1e-8, 100, bins + 1),
            "phi_jt": np.linspace(0, 360, bins + 1),
            "p1": np.linspace(0, config[f"{exp}_PHOTON_ENERGY_MAX"], bins + 1),
            "energy": np.linspace(config[f"{exp}_PHOTON_ENERGY_MIN"], config[f"{exp}_PHOTON_ENERGY_MAX"], bins + 1),
        }
        self.theta_edges = np.linspace(0, config[f"{exp}_LEPTON_THETA_MAX"], bins + 1)
        self.counts = {key: np.zeros(bins, dtype=np.int64) for key in self.edges}
        self.theta = np.zeros((bins, bins), dtype=np.int64)
        self.outside = {key: 0 for key in self.edges}
        self.outside["theta"] = 0
        self.events = 0

    def add(self, rows):
        if not len(rows):
            return
        values = observables(rows, self.formulation, self.lepton)
        for key, edges in self.edges.items():
            counts, _ = np.histogram(values[key], bins=edges)
            self.counts[key] += counts
            self.outside[key] += len(rows) - int(counts.sum())
        counts, _, _ = np.histogram2d(values["theta1"], values["theta2"], bins=(self.theta_edges, self.theta_edges))
        self.theta += counts.astype(np.int64)
        self.outside["theta"] += len(rows) - int(counts.sum())
        self.events += len(rows)

    def snapshot(self):
        return {"events": self.events, "edges": self.edges,
                "counts": {key: value.copy() for key, value in self.counts.items()},
                "theta": self.theta.copy(), "theta_edges": self.theta_edges,
                "outside": self.outside.copy(), "phi_definition": self.phi_definition}

    def export(self, directory):
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        for key, edges in self.edges.items():
            np.savetxt(directory / f"{key}.csv", np.column_stack((edges[:-1], edges[1:], self.counts[key])),
                       delimiter=",", header="bin_low,bin_high,count", comments="", fmt=("%.12g", "%.12g", "%d"))
        edges = self.theta_edges
        i, j = np.indices(self.theta.shape)
        np.savetxt(directory / "theta1_vs_theta2.csv",
                   np.column_stack((edges[i.ravel()], edges[i.ravel() + 1], edges[j.ravel()], edges[j.ravel() + 1], self.theta.ravel())),
                   delimiter=",", header="theta1_low_deg,theta1_high_deg,theta2_low_deg,theta2_high_deg,count",
                   comments="", fmt=("%.12g", "%.12g", "%.12g", "%.12g", "%d"))
