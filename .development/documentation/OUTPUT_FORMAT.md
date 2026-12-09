# ASCII vectors and radiation controls

`vectors.txt` has one accepted event per line: **13 comma-separated numbers,
without a header**, for every radiation setting. Energies are in GeV and momenta
in GeV/c, with the incident photon along laboratory +z (c = 1).

| Columns | Quantity |
| --- | --- |
| 1 | Incident photon energy Eγ |
| 2 | Output lepton 1 energy E₁ |
| 3–5 | Output lepton 1 momentum px, py, pz |
| 6 | Output lepton 2 energy E₂ |
| 7–9 | Output lepton 2 momentum px, py, pz |
| 10 | Recoil target energy, including rest mass |
| 11–13 | Recoil target momentum px, py, pz |

The farm's `epem` / `mupmum` conversion assigns lepton 1 to the positive lepton
and lepton 2 to the negative lepton. ASCII events contain no particle-ID/charge
columns. Lepton vectors are after internal radiation; recoil vectors come from
the primary interaction. Radiation-photon momenta (`Ebrem1` / `Ebrem2`) are
computed internally but **not written**. With radiation off there are no extra
zero photon columns; the same 13 fields remain. With radiation on, photons carry
unrecorded energy and momentum, so the exported particles alone need not sum to
the initial four-momentum. Event/seed ranges are recorded separately in run.json.

## x limits and lepton ordering

The input x limits apply to sampled E₁/Eγ **before** the random swap of lepton
indices in `xsctn` and before radiation. They are not guaranteed cuts on the
exported positive lepton's x. The live x plot is the exported E₁/Eγ after swapping
and radiation. Theta limits apply to both leptons; the current radiation routine
changes energies without changing directions. These GUI changes do not alter
the generator's sampling or output semantics.

## Targets and polarization

GlueX selects hydrogen (proton, Z=1). CPP selects ²⁰⁸Pb (Z=82), which selects the
target mass and corresponding nuclear/atomic charge-form-factor parameters.
The nuclear form-factor selector still controls whether the nuclear factor is
evaluated or set to one. CPP polarization options are 45°, 135° and AMO.

## Radiation dropdown

- **Off**: INTERNAL_RADIATION=False, HYPGEOM_RADIATION=False.
- **Mo and Tsai**: INTERNAL_RADIATION=True, HYPGEOM_RADIATION=False. This is the
  existing light-target approximation, not a good approximation for CPP's heavy
  target. The shipped implementation is disabled for muons.
- **Bakmaev (development)**: both flags True. This is distinct from the
  cross-section formulation named Bakmaev. The shipped generator has no such
  radiation implementation; Run reports this instead of silently using Mo and Tsai.

An author implementing Bakmaev in a new Fortran source should branch on the
existing logical `hypgeom_radiation` inside the radiation calculation, and then
add this fixed-form comment on its own line:

```fortran
c RBHG_LOCAL_BAKMAEV_RADIATION
```

The GUI requires this explicit declaration plus an executable IF branch on the
flag before allowing Run. The declaration claims source support; it does not
validate the physics. The author must test that the implementation handles the
selected target/lepton and replaces the old radiation calculation appropriately.
For this declared mode, the local adapter permits muon radiation instead of
applying the default muon suppression. No GUI edit is needed to opt in a new
source that retains this interface. Preserve the existing 13-column output and
return the editable source to the farm, not the injected per-run generator.f.
