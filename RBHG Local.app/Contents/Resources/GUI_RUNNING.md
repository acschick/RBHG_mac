# RBHG Local desktop app

Double-click **RBHG Local.app**. It includes Python, the graphical interface,
plotting libraries and a compiled copy of the current Fortran generator. The
recipient does not need a terminal, compiler, Python installation, JLab account
or network connection to run it.

The Universal build runs on **Apple Silicon and Intel, macOS 15 or newer**. It
selects its native runtime automatically. The build is signed locally (ad hoc), not
notarized with an Apple Developer account; test the transferred app on the
recipient's Mac before delivery. Do not modify the contents of the app bundle.

The minimal [RBHG-Local distribution](../../RBHG-Local/README.md) keeps the app
beside **Fortran templates/** and **data/**. Keep those three items together.
Its version dropdown discovers added `.f` files automatically. An untouched file
matching the bundled source checksum uses the bundled executable; editing even
the original `lepton_v113.f` switches to compilation so edits cannot silently run
the original physics. **Built-in original (reference)** explicitly selects the
unaltered engine for comparison. Saved distribution source paths are relative,
so they survive moving or cloning the folder.

For a trusted private copy, notarization is optional: try opening the app, then
go to **System Settings → Privacy & Security → Open Anyway**, and confirm Open.
macOS saves an exception so later launches use the normal double-click workflow.
See [Apple's instructions](https://support.apple.com/en-us/102445).

Notarization is a developer-side distribution step: sign with a Developer ID
certificate and the hardened runtime, submit the signed package to Apple's
notary service, then attach (staple) its accepted ticket to the app. It does not
require an App Store listing. See
[Apple's notarization documentation](https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution).

## Configure and run

1. Choose a run name and results folder on the **Configuration** page.
2. Set the **total** number of events, the maximum per file, experiment, leptons,
   polarization and CPU workers. The total is divided across workers. The worker
   count is a limit on simultaneous generator processes, not a promise that all
   hardware cores have equal speed.
3. Adjust radiation, form factors and energy/angle bounds on the same page if
   needed. Only the selected experiment's kinematics appear; switching retains
   each experiment's values. The default CPP spectrum requires 45° or 135° polarization.
4. Click **Run**. The app switches to the running-jobs page, showing worker states
   and cross-section diagnostics. Histograms appear when event generation starts.
   After completion or Stop, **Configuration** returns to the settings page.

Every generator process runs the original four maximum-cross-section scans
before generating events. These scans are intentionally unchanged and can take
several minutes. Choosing more workers repeats the scans in parallel. Small
runs may spend most of their time initializing. Using fewer, larger files
avoids repeating initialization unnecessarily.

The shipped Mo and Tsai radiation implementation is disabled for muons. AMO selects Heitler and a
1/E spectrum. Forced choices are highlighted and locked until the controlling
choice changes. A single custom spectrum populates both experiment inputs.
The experiment selector above the kinematics shows only that experiment’s limits.
Mouse wheels scroll the page without changing settings. CPU workers determine
the number of balanced batches; there is no events-per-file input.

Integrated cross sections are enabled by default. This is the generator’s angular
and energy-fraction integral at E_coherent, before radiation, not an average over
the photon spectrum. Its extra sampling passes increase initialization time.

**Open settings** loads an existing standalone `.config` or a GUI `.json` preset.
**Save settings** saves a JSON preset including worker count and plot settings.
The app remembers the last configuration on this Mac. Relative output paths in
imported configurations are placed under Documents. Custom spectra should use
full paths; the file-picker supplies them.

The app uses a consistent light palette even when macOS uses Dark Mode.

## Live plots

The display reads complete new ASCII event records and adds their counts once,
across all workers. It does not repeatedly load the entire dataset into memory.
The plots show the output dileptons after radiation:

- Invariant mass of the two leptons.
- θ₁ versus θ₂, in degrees, with logarithmic color intensity.
- Spatial momentum transfer squared, q² = |kγ − p₁ − p₂|².
- Energy fraction x = E₁/Eγ.
- Azimuth φ(J_T), using the selected Berlin/Bakmaev definition. Heitler uses Berlin geometry for this live observable.
- Magnitude of lepton 1 momentum, |p₁|.
- Incident photon energy.

q² has a logarithmic horizontal axis. Counts are accepted-event counts,
not normalized cross sections. Plot titles report events outside their displayed
ranges. The mass range and bin count can be changed in **Live plots** before
starting a run. These plot calculations do not apply cuts to generator output.

The rate includes initialization time. Hover or drag on plots to inspect them;
horizontal zoom/pan is supported, while count axes rescale as events arrive.
Use **Export plots** for a PNG of the dashboard.

## Output and stopping

Each run gets a new folder; existing results are never overwritten. Inside it:

- `run.json`: effective configuration, seeds, worker states, engine checksum,
  counts, elapsed time and completion status. Successful runs also record each
  seed's event/byte range and checksum in the merged ASCII file.
- `vectors.txt`: all accepted ASCII events concatenated in numeric batch order
  after successful completion. Byte formatting and event records are unchanged.
- `worker_000/`, `worker_001/`, etc.: each contains its ASCII vectors, original
  generator histogram tables, settings, spectrum and full `generator.log`.
- `histograms/`: combined live histogram tables in CSV form, including the
  two-dimensional angle histogram. Saved on completion, failure or Stop.

Worker ASCII vector files exist during generation. After all batches complete,
the app writes a temporary merged file, checks line counts and its checksum,
publishes `vectors.txt`, saves seed/range provenance, and removes the interim
worker ASCII files. Worker logs remain. Native tables are summed into `histograms/array_*.txt`, verified, and removed from worker folders only after recording their provenance. Merge failures
or cancellation retain the separate event files; incomplete runs are not
presented as a successful merged dataset.

**Stop** ends all active generator processes, retains complete events and exports
the partial histogram counts. An interrupted final line is excluded. Closing the
window during a run asks whether to stop and retain results. These runs do not
resume; a new Run creates a fresh run. The worker table shows scan progress,
maximum sampling weights, and the latest integrated cross section in nb when
enabled. Sampling weights are diagnostics, not physical cross sections; the
independent integration estimates are not summed. **Show generator log** displays
detailed progress and errors. **Open results** opens the folder in Finder.

## Using a newer Fortran generator

The **Generator version** dropdown defaults to the shipped generator. Select a new
fixed-form `.f` file, such as `lepton_v114.f`, and click **Check source
compatibility**. File names and version numbers are not used to decide whether
the code is compatible. Harmless case and whitespace changes are supported.
The source must retain the RBHG settings and event interfaces below.

Custom source compilation requires a local `gfortran` installation. The app
compiles a compatible source on Run and caches it by generated-source checksum
and architecture. Editing the source causes a new compile. The default bundled
engine still needs no compiler. Custom runs save the compiled source as
`generator.f` and record source/adapter checksums in `run.json`.

The compatibility check recognizes the existing settings placeholders, the
seed/file-number/event-count command arguments, and the 13-column CSV writer:

```text
Egamma,E1,k1x,k1y,k1z,E2,k2x,k2y,k2z,Etgt,ktgtx,ktgty,ktgtz
```

The source must retain the corresponding variable names and the existing
`vectors/vectors_<file number>.txt` output convention. New physics routines
inside that interface do not require GUI edits. A new input knob or reordered
event columns requires an explicit adapter update; the app reports incompatibility
instead of silently interpreting new data as the old format. Compilation and
runtime checks remain necessary even after the structural check passes.

For future versions, the author can preserve the `x_user_max=RBHG_XMAX` assignment
as an insertion point, or add stable fixed-form comments:

```fortran
c RBHG_LOCAL_DECLARATIONS
c RBHG_LOCAL_SETTINGS
```

Place the first after variable declarations and before DATA/executable statements;
place the second after all configuration assignments (including experiment
kinematics and x bounds) and before physical initialization or validation.
The adapter inserts its declarations and settings reader at these markers.
For the existing template, it recognizes the legacy insertion points automatically.

Send the editable template back to the framework, not the generated `generator.f`.
The farm launcher accepts plain names such as `lepton_v114.f` as well as its
historical `temp_...f` names. Copy the source into
`generators/RBHG/template_RBHG/` and select it using `FORTRAN_TEMPLATE` in the farm
configuration. GUI-only changes are inserted into generated copies, so no local
NAMELIST reader needs removing from the original file.

## Building from source

The command-line runner remains independent and needs no GUI dependencies.
To build the desktop application, the developer needs Python 3.12, `gfortran`,
Apple command-line developer tools and the dependencies in
`requirements-rbhg-gui.txt`:

```bash
cd .development
python3 -m venv .venv-rbhg
.venv-rbhg/bin/python -m pip install -r requirements-rbhg-gui.txt
.venv-rbhg/bin/python build_RBHG_app.py
```

The result is `dist/RBHG Local.app` for the build interpreter's architecture.
Build logs are in `build/rbhg-engine/app-build.log`.
For source development, run `.venv-rbhg/bin/python RBHG_Local.py`.

For the minimal distribution, build both payloads with `--external-data` and
separate output directories. Then combine and assemble them, for example:

```bash
.venv-rbhg/bin/python build_RBHG_app.py --external-data \
  --distpath dist/minimal-arm64 --workpath build/minimal-arm64
# Build the Intel payload similarly using its Python/compiler environment,
# with --external-data --distpath dist/minimal-intel --workpath build/minimal-intel.
.venv-rbhg/bin/python build_RBHG_universal.py \
  --arm-app "dist/minimal-arm64/RBHG Local.app" \
  --intel-app "dist/minimal-intel/RBHG Local.app" \
  --output "dist/minimal-universal/RBHG Local.app"
python3 prepare_RBHG_distribution.py --app "dist/minimal-universal/RBHG Local.app"
```

This creates **RBHG-Local/**. Python source and maintainer build tooling are in the hidden
`.development/` folder of the standalone repository; the app contains its runtime. Only referenced photon spectra and
experiment/polarization spectrum mappings are copied to data. Existing edited
templates are preserved when regenerating data. The folder includes Git ignore
and attributes rules to preserve signed app resources, executable modes and
runtime libraries when used as its own repository. No remote repository is
created or published by these commands.

To produce an Intel payload on an Apple Silicon build machine with Rosetta, use
an isolated Intel Python environment and Intel `gfortran` toolchain. Install the
same requirements, then run its Python with:

```bash
path/to/intel/python build_RBHG_app.py \
  --compiler /full/path/to/intel/gfortran \
  --engine-dir build/rbhg-engine-intel \
  --distpath dist/intel --workpath build/pyinstaller-intel
.venv-rbhg/bin/python build_RBHG_universal.py
```

The final result is **dist/universal/RBHG Local.app**. A small Universal native
launcher selects one of two complete payloads kept inside the app. Keeping each
runtime separate avoids mixing Intel and ARM Python or scientific libraries.
The builder verifies both architecture slices and the app signatures. It refuses
to overwrite an existing Universal output; use a fresh `--output` for a rebuild.
Recipients only see and launch the outer application.

The packaging uses [Qt for Python](https://doc.qt.io/qtforpython-6/deployment/index.html)
and [PyInstaller's macOS application bundles](https://www.pyinstaller.org/en/stable/usage.html).
The macOS 15 minimum also covers the bundled native Fortran runtime libraries.

To exercise the packaged UI and generator without modifying user preferences:

```bash
"dist/universal/RBHG Local.app/Contents/MacOS/RBHG Local" \
  --self-test /private/tmp/rbhg-app-check
```

This runs 100 real events across two workers and writes a JSON verification
report and a screenshot. On Apple Silicon, prefix the command with
`arch -x86_64` to exercise the Intel payload under Rosetta as well.

The engine adapter inserts a local NAMELIST reader into a generated copy of v113
and recompiles it. The repository Fortran template and SWIF2 launcher are not
modified. The settings are read before physical initialization. Live output is
unbuffered, and every worker has a separate working directory and seed. The
runtime Fortran and GUI settings are saved together for reproducibility.

## Revisit results

Configuration has a **Return to plots →** button for the current dashboard and a
**Previous runs** selector for older runs. Select one and use **View plots** or
**Open results folder**. History persists between launches and the selected output
folder is searched for existing runs. **Find a run…** opens a folder elsewhere
containing run.json. Saved CSV histograms restore their exact binning and counts;
older runs can reconstruct missing new observables from their ASCII events.
Reopening results never starts the generator or changes configuration inputs.

Native Fortran tables are merged after all workers succeed. Their original bin
centers are retained; counts are summed and Poisson errors recalculated as
√(summed count). For `array_tvar.txt`, columns remain center, half-width, count.
Other native tables use center, count, error. The native `.txt` tables stay
separate from live-plot `.csv` exports, which can have different binning or
definitions. Missing/mismatched bins cause a merge error and preserve worker
files. Disabled tables are omitted; unfamiliar future table formats are retained
in worker folders and reported in the log. `run.json` records input checksums,
seeds, counts and final sums before worker files are removed.

See [OUTPUT_FORMAT.md](OUTPUT_FORMAT.md) for the 13 event columns, sampled-x semantics and the opt-in interface for a future Bakmaev radiation source.
