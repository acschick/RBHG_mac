# Running RBHG on a Mac

For configuration forms and live plots without a terminal, use the
[RBHG Local desktop application](GUI_RUNNING.md). The instructions below are
for the independent command-line launcher.

This standalone launcher compiles and runs the current v113 generator. It writes
text event four-vectors and histogram tables. It needs no JLab account or network
connection during a run, and no SWIF2, GlueX, ROOT, NumPy or HDDM installation.
Keep the framework folder together: the launcher uses the included Fortran
template, `RunPeriods.json` and `generators/CobremsDistributions/`.

## First run

Python 3.8 or newer and `gfortran` must be installed once. The person preparing
the Mac should check these before handing it over. If Homebrew is already
installed, `brew install gcc` supplies `gfortran`. The launcher also detects the
usual Apple Silicon and Intel Homebrew compiler locations.

Do **not** run `setup_framework.py`; that setup is for the JLab workflow.

Double-click **Run_RBHG.command** in the framework folder. Alternatively, open a
terminal in that folder and run:

```bash
python3 local_RBHG.py
```

The shipped settings generate 100 GlueX electron-positron events with Berlin,
the nuclear form factor enabled, polarization at 0 degrees, the bundled 1808
bremsstrahlung spectrum, and both leptons allowed to radiate. These settings use
the current generator's energy and angular defaults. The old Mac script's v111
template, machine-specific home directory and older angular/energy limits are
not used.

The generator first performs four cross-section scans of 100,000 through
100,000,000 samples. Even a 100-event run can take several minutes before event
generation starts. Progress appears in the terminal and is saved in `run.log`.
Each additional event file repeats that initialization. Keep `NEVENTS_PERFILE`
equal to `NEVENTS_TOTAL` for one file unless you need multiple files.

## Changing a run

Edit **GeneratorConfigExamples/RBHG_local.config** with a plain-text editor.
Change `NEVENTS_TOTAL`, `NEVENTS_PERFILE`, the experiment, leptons, polarization
or physics controls there; no Python edits are needed. Save, then launch again.
`INTEGRAL_XSECTION True` adds a separate integrated cross-section calculation.
`COBREMS_DISTRIBUTION False` selects the generator's 1/E photon spectrum.

`RUN_PERIOD` selects a bundled spectrum for the requested polarization. It does
not expand into farm workflows, match experimental event counts, or run multiple
polarizations. Blank selects 1808 for GlueX or 2205 for CPP. For CPP with a
bundled polarized spectrum, set `POL_DEG` to 45 or 135. `AMO` automatically uses
Heitler with a 1/E spectrum, following the current production convention.

Custom spectrum files use three columns (low energy, high energy, weight) with
`COBREMS_VARBIN True`, or two columns (energy, weight) with `False`. The bundled
automatically selected spectra use three columns. Energies are in GeV. Set the
appropriate `COBREMS_FILE_GLUEX` or `COBREMS_FILE_CPP` override to use a custom
file. Input format and energy coverage are checked before compilation.

Relative input and output paths start at the framework folder. Quote paths
containing spaces. The launcher uses short relative paths inside Fortran so
the framework itself can live in a long path or one containing spaces.

## Finding results

Results appear in **output/RBHG_local/local_run/** by default:

- `vectors/vectors_0.txt`: event four-vectors, if enabled.
- `hists/array_*.txt`: enabled histogram tables.
- `run.log`: compiler messages and generator output.
- `input.config`: a copy of the input settings.
- `run.json`: effective settings, seeds, job counts, compiler version, template
  checksum and completion status.
- `FortranFiles/`: rendered source and the locally compiled executable.
- `CobremsDistributions/spectrum.dat`: the spectrum used by this run, if enabled.

Launching again creates `local_run_1`, then `local_run_2`, and so on. Existing
results are retained. Failed or interrupted runs retain their logs and record
their status. They are not resumed; the next launch starts a new folder.

The standalone output is not a farm pipeline configuration and does not start
HDDM conversion, detector simulation or DSelector analysis.

## Checking a prepared installation

```bash
python3 local_RBHG.py --check
python3 local_RBHG.py --compile-only
```

The first command checks settings, inputs and compiler availability without
creating output. The second creates a new run directory and verifies compilation
without the lengthy cross-section scans. Run normally to generate events in a
fresh directory. Both checks should pass before giving the folder to its user.

To use a different configuration:

```bash
python3 local_RBHG.py /path/to/my.config
```
