# RBHG Local

Double-click **RBHG Local.app**. Keep it together with the two folders below.
Intel and Apple Silicon Macs are supported; macOS 15 or newer is required.

- **Fortran templates/**: editable generator versions. Start with `lepton_v113.f`.
- **data/**: photon spectra and the small run-period-to-spectrum lookup.

The unchanged shipped generator runs immediately without Python, a compiler,
JLab software, a setup script or an internet connection. Results go to the folder
chosen in the GUI, not into this distribution by default.

Successful runs produce one **vectors.txt** in the results folder. Interim worker
ASCII files are concatenated in batch order, checked, and removed automatically.
`run.json` keeps each seed and its event/byte range in the merged file. Logs are retained. Native Fortran histogram tables are summed into `histograms/array_*.txt`; verified worker tables are then removed. Failed or stopped runs keep their separate event files.

## Edit and test a generator

1. Copy `Fortran templates/lepton_v113.f` to a new name, e.g. `lepton_v114.f`.
2. Edit the new file with your Fortran editor.
3. Select it in the GUI's **Generator version** dropdown. Versions refresh
   automatically; **Open templates folder** and **Refresh versions** are also available.
4. Click **Check source compatibility**, then **Run**. The app compiles the edited
   source and shows the jobs and live histograms. Changing a file causes a fresh
   compile; an edited file never silently runs the original executable.

**Compiling edits requires gfortran installed once on this Mac.** The bundled
original needs no compiler. The person preparing the Mac should install it before
handoff if source editing will be used. With Homebrew already installed, use
`brew install gcc`. No Python packages need installing for the app.

The GUI supplies run settings. Retain the existing `RBHG...` placeholders,
seed/file/event command arguments, and 13-column ASCII event format when editing
physics routines. A new input control or event format needs an adapter update;
the GUI reports incompatible changes rather than guessing. The **Built-in original
(reference)** dropdown entry remains available for comparison.

## Return a tested version to the framework

Send the original edited file from **Fortran templates/**, e.g. `lepton_v114.f`.
Do not send the generated per-run `generator.f`: it contains the local GUI adapter.
In swif2-generator-framework, copy the edited template into
`generators/RBHG/template_RBHG/` and set `FORTRAN_TEMPLATE lepton_v114.f` in the
farm configuration. The same settings/event interface is used on both systems.

The GUI adds its runtime adapter to a generated copy and never rewrites these
editable templates. Run records include source checksums for provenance.

## First opening on another Mac

If macOS blocks this trusted private copy, try opening it, then use
**System Settings → Privacy & Security → Open Anyway**, and confirm Open.
See [Apple's instructions](https://support.apple.com/en-us/102445).

This folder is ready to be the root of its own Git repository. Publishing it
separately gives the intended `git clone` → open app workflow. Cloning the full
swif2-generator-framework repository still brings the full framework.

Maintainer source, tests and build scripts are in the hidden `.development/`
folder. See `.development/README.md` for rebuilding the app.

Select an experiment above its kinematic limits. Photon spectra can be a named
run period, 1/E bremsstrahlung, or one custom file. Forced settings are highlighted
and locked. Mouse-wheel scrolling never changes configuration values. Events
are divided evenly among the CPU workers.

The live dashboard includes invariant mass, θ₁ versus θ₂, q², φ(J_T), |p₁|, x and
photon energy. Integrated σ is enabled by default: it is evaluated at the coherent
energy before radiation, rather than averaged over the photon spectrum.

Use **Return to plots →** to return from Configuration to the current dashboard.
The **Previous runs** selector on Configuration reopens saved histograms without
running the generator. History survives app restarts; runs in the selected results
folder are discovered automatically. **Find a run…** opens a run saved elsewhere.
**Open results folder** is available on both pages. Changing the configuration
does not change the saved plots of a previous run.

Native Fortran tables are merged after all workers succeed. Their original bin
centers are retained; counts are summed and Poisson errors recalculated as
√(summed count). For `array_tvar.txt`, columns remain center, half-width, count.
Other native tables use center, count, error. The native `.txt` tables stay
separate from live-plot `.csv` exports, which can have different binning or
definitions. Missing/mismatched bins cause a merge error and preserve worker
files. Disabled tables are omitted; unfamiliar future table formats are retained
in worker folders and reported in the log. `run.json` records input checksums,
seeds, counts and final sums before worker files are removed.

**About / output format** in the app documents every `vectors.txt` column and
the radiation controls. The file stays headerless with 13 columns for all modes;
radiation-photon momenta are not exported. See
[output and radiation reference](.development/documentation/OUTPUT_FORMAT.md).

Kinematics places the sampled-x range directly below theta. First-launch
defaults are Mo and Tsai radiation and sampled x from 0 to 1; later launches
remember your settings. CPP uses the lead target
and offers only 45°, 135° and AMO polarization. Internal radiation is selected
as Off, Mo and Tsai, or Bakmaev (development). Bakmaev requires an explicitly
implementing source and cannot silently run the shipped Mo and Tsai model.
