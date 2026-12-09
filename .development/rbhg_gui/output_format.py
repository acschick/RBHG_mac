"""In-app reference for the unchanged ASCII contract and development controls."""
ABOUT_HTML = '''
<h2>RBHG Local — output and settings</h2>
<p><b>vectors.txt has one event per line and always 13 comma-separated numbers.</b>
There is no header, event ID or particle-ID column. The format is identical with
internal radiation on or off. Energies are in GeV and momenta in GeV/c (c = 1).
The incident photon travels along +z in the laboratory frame.</p>
<table border="1" cellspacing="0" cellpadding="6">
<tr><th>Columns</th><th>Four-momentum / quantity</th></tr>
<tr><td>1</td><td>Eγ: incident photon energy</td></tr>
<tr><td>2, 3, 4, 5</td><td>Lepton 1: (p<sub>E1</sub>, p<sub>x1</sub>, p<sub>y1</sub>, p<sub>z1</sub>)</td></tr>
<tr><td>6, 7, 8, 9</td><td>Lepton 2: (p<sub>E2</sub>, p<sub>x2</sub>, p<sub>y2</sub>, p<sub>z2</sub>)</td></tr>
<tr><td>10, 11, 12, 13</td><td>Recoil target: (p<sub>E,target</sub>, p<sub>x,target</sub>, p<sub>y,target</sub>, p<sub>z,target</sub>)</td></tr>
</table>
<p>Energy components include particle rest masses.</p>
<p>The farm's epem / mupmum conversion convention assigns lepton 1 to ℓ⁺ and
lepton 2 to ℓ⁻. The ASCII records themselves have no charge tags.</p>
<h3>Internal radiation and missing photons</h3>
<p>Lepton vectors are written <b>after</b> internal radiation. Recoil vectors are
from the primary interaction. The Fortran computes radiation-photon momenta
Ebrem1/Ebrem2 internally, but <b>never writes them into these columns</b>.
Turning radiation off does not add zero photon columns or remove columns.
With radiation on, unrecorded photons carry energy and momentum, so summing only
the exported leptons and recoil need not reproduce the initial four-momentum.</p>
<h3>What the x limits mean</h3>
<p>The kinematic controls bound sampled x = E₁/Eγ <b>before</b> the random swap of
lepton indices in xsctn and before radiation. They are not guaranteed bounds on
the exported positive lepton's energy fraction. The live x plot is the output
E₁/Eγ after swapping and radiation. Theta limits apply to both leptons; the
current radiation routine changes their energies but preserves their directions.</p>
<h3>Experiment and target</h3>
<p>GlueX selects hydrogen (proton, Z = 1). CPP selects ²⁰⁸Pb (Z = 82). FF1/FFN remains a separate user choice. CPP polarization choices are 45°, 135° and AMO.</p>
<h3>Radiation models</h3>
<p><b>Off:</b> no internal radiation.
<b>Mo and Tsai:</b> the existing light-target approximation, disabled for muons
in the shipped generator. It is not a good heavy-target approximation for CPP.
<b>Bakmaev:</b> a development selection, separate from the cross-section
formulation. It is not implemented in the shipped generator.</p>
<p>For an author-supplied implementation, branch on the existing logical
<b>hypgeom_radiation</b> (true for Bakmaev, false for Mo and Tsai) inside the
radiation code. Once implemented, add this fixed-form comment on its own line:<br>
<code>c RBHG_LOCAL_BAKMAEV_RADIATION</code><br>
The GUI checks that both the declaration comment and an executable IF branch on
hypgeom_radiation exist before allowing Run. This declaration opts the source
into the interface; the author must validate the physics. The local adapter
then permits radiation for muons in this declared Bakmaev implementation.
Preserve the 13-column output interface when returning the source to the farm.</p>
<h3>Run files</h3>
<p><b>run.json</b> records settings, seeds and merged event ranges.
<b>histograms/*.csv</b> holds live-plot counts;
<b>histograms/array_*.txt</b> holds summed native Fortran tables with their original
binning. Logs and settings remain in the worker folders. Successful runs verify
merged files before removing their interim worker copies.</p>
'''
