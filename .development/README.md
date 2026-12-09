# RBHG Local development

This folder contains the standalone GUI source and tests. The app, editable
Fortran templates and spectrum data live one directory above it. No files from
the SWIF2 framework are needed to run or build this project.

On macOS, install gfortran and Apple command-line tools, then from this folder:

```sh
python3 -m venv .venv-rbhg
.venv-rbhg/bin/python -m pip install -r requirements-rbhg-gui.txt
.venv-rbhg/bin/python -m unittest discover -s tests
.venv-rbhg/bin/python RBHG_Local.py
.venv-rbhg/bin/python build_RBHG_app.py --external-data
```

Build with separate native Python/compiler environments for each architecture;
combine the resulting apps with build_RBHG_universal.py. See
documentation/GUI_RUNNING.md for the Universal build commands and packaged
self-test. Build output, environments and archived prior builds are ignored by
Git. Recreate environments at their current location rather than relying on an
archived environment’s installation prefix.

The GUI injects a NAMELIST adapter into generated copies, preserving the original
editable Fortran interface for the farm. Tests cover source adaptation, linked
settings, observables, concurrent workers and verified ASCII merging.

For configuration-only packaged checks, use `"path/to/RBHG Local.app/Contents/MacOS/RBHG Local" --check-ui /private/tmp/rbhg-ui-check`. This verifies defaults, experiment switching and the About dialog without generating events, and saves screenshots and a JSON result.
