# Build with: .venv-rbhg/bin/python build_RBHG_app.py
from pathlib import Path
import platform
import os

root = Path(SPECPATH)
assets = Path(os.environ.get("RBHG_ENGINE_DIR", str(root / "build/rbhg-engine")))
external_data = os.environ.get("RBHG_EXTERNAL_DATA") == "1"
resources = []
a = Analysis(
    [str(root / "RBHG_Local.py")], pathex=[str(root)],
    binaries=[(str(assets / "rbhg-engine"), ".")],
    datas=resources + [(str(assets / "engine.json"), "."),
           (str(root / "documentation/GUI_RUNNING.md"), "."),
           (str(root / "THIRD_PARTY_NOTICES.txt"), ".")],
    hiddenimports=[], hookspath=[], hooksconfig={}, runtime_hooks=[],
    excludes=["matplotlib", "scipy", "IPython", "jupyter", "tkinter"], noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="RBHG Local",
          debug=False, strip=False, upx=False, console=False,
          target_arch=platform.machine(), codesign_identity=None, entitlements_file=None)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="RBHG Local")
app = BUNDLE(coll, name="RBHG Local.app", icon=str(assets / "RBHG.icns"),
             bundle_identifier="org.rbhg.local", info_plist={
                 "CFBundleShortVersionString": "1.4.1", "CFBundleVersion": "10",
                 "NSHighResolutionCapable": True, "LSMinimumSystemVersion": "15.0",
                 "NSHumanReadableCopyright": "RBHG local physics generator",
             })
