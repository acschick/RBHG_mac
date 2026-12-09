"""Automatically discover editable generator versions beside the application."""

from pathlib import Path

from PySide6 import QtCore, QtWidgets as W

import local_RBHG as core
from .engine import BUILTIN_SOURCE, resolve_template
from .locations import template_choices, templates_directory, portable_source
from .controls import ComboBox


class GeneratorVersions(ComboBox):
    textChanged = QtCore.Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.watcher = QtCore.QFileSystemWatcher(self)
        self.watcher.directoryChanged.connect(lambda _: self.refresh())
        self.watcher.fileChanged.connect(lambda _: self.refresh())
        self.currentIndexChanged.connect(lambda _: self.textChanged.emit(self.text()))
        self.refresh()

    def text(self):
        return self.currentData() or core.DEFAULTS["FORTRAN_TEMPLATE"]

    def setText(self, value):
        if value != BUILTIN_SOURCE:
            try:
                value = portable_source(resolve_template(value))
            except (OSError, ValueError):
                # A preset can survive moving/cloning the standalone directory.
                path = Path(value)
                if path.parent.name == "Fortran templates":
                    replacement = templates_directory() / path.name
                    if replacement.is_file():
                        value = portable_source(replacement)
        index = self.findData(value)
        if index < 0:
            self.addItem(Path(value).name, value)
            index = self.count() - 1
        self.setCurrentIndex(index)

    def refresh(self):
        previous = self.currentData() or core.DEFAULTS["FORTRAN_TEMPLATE"]
        blocked = self.blockSignals(True)
        try:
            self.clear()
            files = template_choices()
            for path in files:
                self.addItem(path.name, portable_source(path))
            self.addItem("Built-in original (reference)", BUILTIN_SOURCE)
            self.setText(previous)
            old_paths = self.watcher.directories() + self.watcher.files()
            if old_paths:
                self.watcher.removePaths(old_paths)
            paths = [str(path) for path in files]
            if templates_directory().is_dir():
                paths.append(str(templates_directory()))
            if paths:
                self.watcher.addPaths(paths)
        finally:
            self.blockSignals(blocked)
        self.textChanged.emit(self.text())
