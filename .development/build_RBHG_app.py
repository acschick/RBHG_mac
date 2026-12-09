#!/usr/bin/env python3
"""Build the native Mac application, including Python, Qt and the Fortran engine."""

import argparse
import os
from pathlib import Path
import subprocess
import shutil
import sys

import local_RBHG as core
from rbhg_gui.engine import build_engine


def make_icon(directory):
    if (directory / "RBHG.icns").exists():
        return
    existing = core.ROOT / "build/rbhg-engine/RBHG.icns"
    if existing.exists():
        shutil.copyfile(existing, directory / "RBHG.icns")
        return
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtCore, QtGui
    app = QtGui.QGuiApplication.instance() or QtGui.QGuiApplication([])
    iconset = directory / "RBHG.iconset"
    iconset.mkdir(exist_ok=True)
    for size in (16, 32, 128, 256, 512):
        for factor in (1, 2):
            width = size * factor
            image = QtGui.QImage(width, width, QtGui.QImage.Format.Format_ARGB32)
            image.fill(QtCore.Qt.GlobalColor.transparent)
            painter = QtGui.QPainter(image)
            painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
            painter.scale(width / 1024, width / 1024)
            painter.setPen(QtCore.Qt.PenStyle.NoPen)
            painter.setBrush(QtGui.QColor("#12384b"))
            painter.drawRoundedRect(QtCore.QRectF(60, 60, 904, 904), 210, 210)
            painter.setPen(QtGui.QPen(QtGui.QColor("#4dd0b4"), 22, QtCore.Qt.PenStyle.SolidLine, QtCore.Qt.PenCapStyle.RoundCap))
            painter.drawLine(190, 750, 490, 515)
            painter.drawLine(490, 515, 810, 320)
            painter.drawLine(490, 515, 810, 730)
            painter.setPen(QtGui.QColor("#ffffff"))
            painter.setFont(QtGui.QFont("Helvetica Neue", 205, QtGui.QFont.Weight.Bold))
            painter.drawText(QtCore.QRectF(130, 170, 650, 300), QtCore.Qt.AlignmentFlag.AlignCenter, "BH")
            painter.end()
            image.save(str(iconset / f"icon_{size}x{size}{'@2x' if factor == 2 else ''}.png"))
    subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(directory / "RBHG.icns")], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", default="gfortran")
    parser.add_argument("--engine-dir", type=Path, default=core.ROOT / "build/rbhg-engine")
    parser.add_argument("--distpath", default="dist")
    parser.add_argument("--workpath", default="build/pyinstaller")
    parser.add_argument("--external-data", action="store_true", help="Read templates and spectra from the minimal distribution beside the app")
    args = parser.parse_args()
    if sys.platform != "darwin":
        raise SystemExit("Build the Mac app on a Mac of the intended CPU architecture")
    print("Building the local Fortran engine…", flush=True)
    engine = build_engine(args.engine_dir.resolve() / "rbhg-engine", args.compiler)
    make_icon(engine.parent)
    log_path = args.engine_dir.resolve() / "app-build.log"
    print(f"Packaging Python, Qt, plots and generator. Build log: {log_path}", flush=True)
    with log_path.open("w") as log:
        result = subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
                                 "--workpath", args.workpath, "--distpath", args.distpath, "RBHG_Local.spec"],
                                cwd=core.ROOT, stdout=log, stderr=subprocess.STDOUT,
                                env=dict(os.environ, PYINSTALLER_CONFIG_DIR=str(args.engine_dir.resolve() / "pyinstaller-cache"),
                                         RBHG_ENGINE_DIR=str(args.engine_dir.resolve()),
                                         RBHG_EXTERNAL_DATA="1" if args.external_data else "0"))
    if result.returncode:
        print(log_path.read_text()[-8000:], file=sys.stderr)
        return result.returncode
    app = core.ROOT / args.distpath / "RBHG Local.app"
    subprocess.run(["codesign", "--verify", "--deep", "--strict", str(app)], check=True)
    print(f"Built: {app}")
    print("This build is for this Mac's architecture, macOS 15 or newer.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
