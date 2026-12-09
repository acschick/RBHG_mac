#!/usr/bin/env python3
"""Combine two self-contained native payloads behind one Universal Mac launcher.

Keeping the Python runtimes separate avoids mixing architecture-specific NumPy,
Qt or Fortran runtime libraries. Users see and open one normal .app.
"""

import argparse
from pathlib import Path
import plistlib
import shutil
import subprocess


ROOT = Path(__file__).resolve().parent


def architectures(path):
    return subprocess.check_output(["lipo", "-archs", str(path)], text=True).strip().split()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arm-app", type=Path, default=ROOT / "dist/RBHG Local.app")
    parser.add_argument("--intel-app", type=Path, default=ROOT / "dist/intel/RBHG Local.app")
    parser.add_argument("--output", type=Path, default=ROOT / "dist/universal/RBHG Local.app")
    args = parser.parse_args()
    for app, architecture in ((args.arm_app, "arm64"), (args.intel_app, "x86_64")):
        if architecture not in architectures(app / "Contents/MacOS/RBHG Local"):
            raise SystemExit(f"{app} does not contain a {architecture} executable")
        if architecture not in architectures(app / "Contents/Frameworks/rbhg-engine"):
            raise SystemExit(f"{app} does not contain a {architecture} generator")
        subprocess.run(["codesign", "--verify", "--deep", "--strict", str(app)], check=True)
    output = args.output.resolve()
    if output.exists():
        raise SystemExit(f"Output already exists: {output}; choose a fresh --output path")
    contents = output / "Contents"
    for name in ("MacOS", "Helpers", "Resources"):
        (contents / name).mkdir(parents=True, exist_ok=True)
    for app, architecture in ((args.arm_app, "arm64"), (args.intel_app, "x86_64")):
        shutil.copytree(app, contents / "Helpers" / f"RBHG-{architecture}.app", symlinks=True)
    info = plistlib.loads((args.arm_app / "Contents/Info.plist").read_bytes())
    info.update(CFBundleIdentifier="org.rbhg.local.universal", LSArchitecturePriority=["arm64", "x86_64"])
    (contents / "Info.plist").write_bytes(plistlib.dumps(info))
    icon = info.get("CFBundleIconFile", "RBHG.icns")
    shutil.copyfile(args.arm_app / "Contents/Resources" / icon, contents / "Resources" / icon)
    shutil.copyfile(ROOT / "documentation/GUI_RUNNING.md", contents / "Resources/GUI_RUNNING.md")
    subprocess.run(["clang", "-arch", "arm64", "-arch", "x86_64", "-mmacosx-version-min=15.0",
                    "-framework", "CoreFoundation", str(ROOT / "rbhg_gui/mac_launcher.c"),
                    "-o", str(contents / "MacOS/RBHG Local")], check=True)
    subprocess.run(["codesign", "--force", "--deep", "--sign", "-", str(output)], check=True)
    subprocess.run(["codesign", "--verify", "--deep", "--strict", str(output)], check=True)
    print(f"Built Universal app: {output}")
    print("Launcher architectures:", architectures(contents / "MacOS/RBHG Local"))


if __name__ == "__main__":
    main()
