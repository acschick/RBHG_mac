"""Qt desktop interface for local configuration, execution and live plots."""

import json
import os
from pathlib import Path
import sys

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets as W
import pyqtgraph as pg

import local_RBHG as core
from .monitor import LABELS
from .session import RunSession
from .engine import runtime_source, is_bundled_template, BUILTIN_SOURCE, engine_manifest
from .locations import templates_directory, select_spectrum, distribution_root
from .versions import GeneratorVersions
from .controls import ComboBox, SpinBox, DoubleSpinBox


FIELD_NAMES = {
    "STUDY_NAME": "Run name", "OUTPUT_DIR": "Results folder", "NEVENTS_TOTAL": "Total events",
    "NEVENTS_PERFILE": "Maximum events per file", "SEED": "Random seed (0 = automatic)",
    "EXPERIMENT": "Experiment", "LEPTON": "Leptons", "FORM_FACTOR": "Nuclear form factor",
    "BH_XSCTN_FORMULATION": "Cross-section formulation", "POL_DEG": "Polarization angle",
    "RUN_PERIOD": "Spectrum run period", "COBREMS_DISTRIBUTION": "Experimental photon spectrum",
    "COBREMS_VARBIN": "Variable-width spectrum bins", "INTERNAL_RADIATION": "Internal radiation",
    "SINGLE_RADIATION": "Only one lepton radiates", "INTEGRAL_XSECTION": "Calculate σ at coherent-peak energy",
    "VERBOSE_OUTPUT": "Detailed generator log", "ENERGY_FRACTION_X_MIN": "Minimum energy fraction x",
    "ENERGY_FRACTION_X_MAX": "Maximum energy fraction x", "COBREMS_FILE_GLUEX": "Custom GlueX spectrum",
    "COBREMS_FILE_CPP": "Custom CPP spectrum",
    "FORTRAN_TEMPLATE": "Generator version",
}
PERIODS = {"GlueX": [("Spring 2017", "1701"), ("Spring 2018", "1801"), ("Fall 2018", "1808")],
           "CPP": [("Summer 2022 (CPP)", "2205")]}
OPTIONS = {"INTERNAL_RADIATION": [("Off", "off"), ("Mo and Tsai", "mo_tsai"), ("Bakmaev (development)", "bakmaev")], "EXPERIMENT": ["GlueX", "CPP"], "LEPTON": [("e⁺e⁻", "ee"), ("µ⁺µ⁻", "mu")],
           "FORM_FACTOR": ["FFN", "FF1"], "RUN_PERIOD": PERIODS["GlueX"] + PERIODS["CPP"],
           "BH_XSCTN_FORMULATION": ["Berlin", "Heitler", "Bakmaev"], "POL_DEG": ["0", "90", "45", "135", "AMO"]}
STYLE = """
QWidget { color: #192c42; }
QMainWindow, QWidget#root { background: #f3f5f8; color: #192c42; }
QLabel { color: #24384e; }
QLabel#brand { font-size: 24px; font-weight: 700; color: #152d46; }
QLabel#muted { color: #607389; }
QLabel#stat { font-size: 23px; font-weight: 600; color: #173854; }
QFrame#card { background: white; border: 1px solid #dce3eb; border-radius: 10px; }
QPushButton { padding: 7px 12px; border: 1px solid #cbd6e1; border-radius: 6px; background: white; color: #203b53; }
QPushButton:hover { background: #eaf0f6; }
QPushButton:disabled { color: #97a4b3; border-color: #e0e5eb; }
QPushButton#primary { background: #146b60; color: white; border-color: #146b60; font-weight: 600; }
QPushButton#primary:hover { background: #0e5b52; }
QPushButton#primary:disabled { background: #a1bbb6; border-color: #a1bbb6; }
QPushButton#stop { color: #a63f3f; }
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {
    padding: 5px; min-height: 20px; background: white; color: #192c42;
    border: 1px solid #bdcad8; border-radius: 4px;
    selection-background-color: #c3e5de; selection-color: #102e3e;
}
QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QComboBox:disabled {
    background: #edf1f5; color: #536679;
}
QComboBox QAbstractItemView { background: white; color: #192c42; selection-background-color: #d5ebe6; selection-color: #192c42; }
QScrollArea, QScrollArea > QWidget > QWidget { background: #f8fafc; }
QCheckBox, QGroupBox { color: #192c42; }
QTabBar::tab { background: #e7edf3; color: #344b61; }
QTabBar::tab:selected { background: white; color: #192c42; }
QPlainTextEdit, QTableWidget { background: white; color: #192c42; alternate-background-color: #edf2f7; }
QHeaderView::section { background: #e7edf3; color: #192c42; }
QTabWidget::pane { border: 1px solid #dce3eb; border-radius: 6px; background: white; }
QTabBar::tab { padding: 9px 12px; }
QProgressBar { border: 0; border-radius: 5px; background: #e1e8ef; height: 10px; }
QProgressBar::chunk { background: #1e8879; border-radius: 5px; }
QGroupBox { font-weight: 600; margin-top: 14px; padding-top: 14px; }
QGroupBox::title { subcontrol-origin: margin; left: 8px; }
QComboBox[forced="true"], QCheckBox[forced="true"] { background: #fff1cf; color: #795300; border: 1px solid #d8ad57; border-radius: 4px; }
"""


def apply_appearance(app):
    """Use one complete light palette, independent of the macOS appearance.

    Stylesheets alone leave native editor text, arrows and disabled states using
    the system's dark palette against our light panels.
    """
    app.setStyle("Fusion")
    palette = QtGui.QPalette()
    for role, color in {
        "Window": "#f3f5f8", "WindowText": "#192c42", "Base": "#ffffff",
        "AlternateBase": "#edf2f7", "Text": "#192c42", "Button": "#e7edf3",
        "ButtonText": "#192c42", "Highlight": "#c3e5de", "HighlightedText": "#102e3e",
        "ToolTipBase": "#ffffff", "ToolTipText": "#192c42", "PlaceholderText": "#607389",
        "Light": "#ffffff", "Midlight": "#edf2f7", "Mid": "#bdcad8",
        "Dark": "#536679", "Shadow": "#536679", "Link": "#146b60",
    }.items():
        palette.setColor(getattr(QtGui.QPalette.ColorRole, role), QtGui.QColor(color))
    for role in ("WindowText", "Text", "ButtonText"):
        palette.setColor(QtGui.QPalette.ColorGroup.Disabled,
                         getattr(QtGui.QPalette.ColorRole, role), QtGui.QColor("#536679"))
    app.setPalette(palette)
    app.setFont(QtGui.QFont("Helvetica Neue", 12))
    app.setStyleSheet(STYLE)


class RunThread(QtCore.QThread):
    snapshot = QtCore.Signal(object)
    message = QtCore.Signal(str)
    error = QtCore.Signal(str)

    def __init__(self, session, parent=None):
        super().__init__(parent)
        self.session = session
        session.update = self.snapshot.emit
        session.log = self.message.emit

    def run(self):
        try:
            self.session.run()
        except Exception as error:
            self.error.emit(str(error))


class CompactDoubleSpinBox(DoubleSpinBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setLocale(QtCore.QLocale.c())
        self.setDecimals(12)
        self.setRange(0, 100000)
        self.setSingleStep(0.1)
        self.setKeyboardTracking(False)

    def textFromValue(self, value):
        return f"{value:.12f}".rstrip("0").rstrip(".") or "0"


class Window(W.QMainWindow):
    def __init__(self, settings=None):
        super().__init__()
        self.setWindowTitle("RBHG Local")
        self.resize(1440, 960)
        self.setMinimumSize(1100, 760)
        self.settings = settings or QtCore.QSettings("RBHG", "Local")
        self.fields = {}
        self.thread = None
        self.latest = None
        self.directory = None
        self.error_text = None
        self.test_mode = False
        try:
            self.history_paths = json.loads(self.settings.value("run_history", "[]"))
            if not isinstance(self.history_paths, list): self.history_paths = []
        except (ValueError, TypeError):
            self.history_paths = []
        self._loading = True
        self._updating_rules = False
        self._forced_values = {}
        self._polarizations = {"GlueX": "0", "CPP": "45"}
        self._muon_radiation_choice = None
        self._periods = {"GlueX": "1808", "CPP": "2205"}
        self._current_experiment = "GlueX"
        self.config = core.DEFAULTS.copy()
        self.config["OUTPUT_DIR"] = str(Path.home() / "Documents/RBHG Runs")
        self.build_ui()
        self.fields["EXPERIMENT"].currentTextChanged.connect(self.select_experiment)
        for key in ("LEPTON", "POL_DEG", "BH_XSCTN_FORMULATION"):
            self.fields[key].currentIndexChanged.connect(self.update_rules)
        self.fields["INTERNAL_RADIATION"].currentIndexChanged.connect(self.update_rules)
        self.spectrum_mode.currentIndexChanged.connect(self.update_rules)
        saved = self.settings.value("preset", "")
        if saved:
            try:
                preset = json.loads(saved)
                if preset.get("ui_version", 0) < 2:
                    preset["config"]["INTEGRAL_XSECTION"] = True
                self.apply_preset(preset)
            except (ValueError, TypeError, KeyError):
                self.apply_config(self.config)
        else:
            self.apply_config(self.config)
        self.reset_plots(self.read_config(), self.mass_max.value(), self.bin_count.value())
        self.refresh_history()
        self.fields["OUTPUT_DIR"].editingFinished.connect(self.refresh_history)

    def build_ui(self):
        from .layout import build_window
        build_window(self)

    @staticmethod
    def make_decimal():
        return CompactDoubleSpinBox()

    def select_experiment(self, experiment, remember=True):
        self.kinematics.setCurrentIndex(1 if experiment == "CPP" else 0)
        if self._loading:
            return
        form = self.kinematics_forms[experiment]
        if self.x_block.parentWidget() != form.parentWidget():
            self.x_block.parentWidget().layout().takeRow(self.x_block)
            form.addRow(self.x_block)
            self.x_block.show()
        old = self.fields["RUN_PERIOD"].currentData()
        if old and remember:
            self._periods[self._current_experiment] = old
            self._polarizations[self._current_experiment] = self.fields["POL_DEG"].currentData()
        self._current_experiment = experiment
        polarization = self.fields["POL_DEG"]
        allowed = ("45", "135", "AMO") if experiment == "CPP" else ("0", "90", "45", "135", "AMO")
        for i in range(polarization.count()):
            item = polarization.model().item(i)
            available = polarization.itemData(i) in allowed
            item.setEnabled(available)
            font = item.font(); font.setStrikeOut(not available); item.setFont(font)
            item.setForeground(QtGui.QBrush(QtGui.QColor("#192c42" if available else "#995966")))
            item.setToolTip("" if available else "Unavailable for CPP")
        self.cpp_polarization_note.setVisible(experiment == "CPP")
        chosen = self._polarizations[experiment]
        if chosen not in allowed: chosen = "45"
        with QtCore.QSignalBlocker(polarization):
            self.set_widget_value(polarization, chosen)
        self.target_note.setText("Target: ²⁰⁸Pb (Z = 82)" if experiment == "CPP" else "Target: proton (Z = 1)")
        picker = self.fields["RUN_PERIOD"]
        block = QtCore.QSignalBlocker(picker)
        picker.clear()
        for label, value in PERIODS[experiment]:
            picker.addItem(label, value)
        index = picker.findData(self._periods[experiment])
        picker.setCurrentIndex(max(0, index))
        del block
        self.update_rules()

    @staticmethod
    def widget_value(widget):
        if isinstance(widget, GeneratorVersions):
            return widget.text()
        if isinstance(widget, W.QComboBox):
            return widget.currentData() if widget.currentData() is not None else widget.currentText()
        if isinstance(widget, W.QCheckBox):
            return widget.isChecked()
        if isinstance(widget, (W.QSpinBox, W.QDoubleSpinBox)):
            return widget.value()
        return widget.text().strip()

    @staticmethod
    def set_widget_value(widget, value):
        if isinstance(widget, GeneratorVersions):
            widget.setText(str(value))
        elif isinstance(widget, W.QComboBox):
            index = widget.findData(value)
            if index < 0:
                index = widget.findText(str(value))
            if index >= 0:
                widget.setCurrentIndex(index)
        elif isinstance(widget, W.QCheckBox):
            widget.setChecked(value)
        elif isinstance(widget, (W.QSpinBox, W.QDoubleSpinBox)):
            widget.setValue(value)
        else:
            widget.setText(str(value))

    def update_rules(self, *args):
        if self._loading or self._updating_rules:
            return
        self._updating_rules = True
        try:
            controls = dict(self.fields, PHOTON_SPECTRUM=self.spectrum_mode)
            messages = []
            def constrain(key, forced, value=None, reason=""):
                widget = controls[key]
                block = QtCore.QSignalBlocker(widget)
                if forced:
                    if key not in self._forced_values:
                        self._forced_values[key] = self.widget_value(widget)
                    self.set_widget_value(widget, value)
                elif key in self._forced_values:
                    self.set_widget_value(widget, self._forced_values.pop(key))
                widget.setEnabled(not forced)
                widget.setProperty("forced", forced)
                widget.setToolTip(reason if forced else "")
                widget.style().unpolish(widget); widget.style().polish(widget)
                del block
            amo = self.widget_value(self.fields["POL_DEG"]) == "AMO"
            muon = self.widget_value(self.fields["LEPTON"]) == "mu"
            constrain("BH_XSCTN_FORMULATION", amo, "Heitler", "AMO requires the unpolarized Heitler formulation.")
            constrain("PHOTON_SPECTRUM", amo, "inverse", "AMO uses the 1/E photon spectrum.")
            radiation_picker = self.fields["INTERNAL_RADIATION"]
            radiation_picker.model().item(radiation_picker.findData("mo_tsai")).setEnabled(not muon)
            if muon and radiation_picker.currentData() == "mo_tsai":
                self._muon_radiation_choice = "mo_tsai"
                with QtCore.QSignalBlocker(radiation_picker): self.set_widget_value(radiation_picker, "off")
            elif not muon and self._muon_radiation_choice:
                if radiation_picker.currentData() == "off":
                    with QtCore.QSignalBlocker(radiation_picker): self.set_widget_value(radiation_picker, self._muon_radiation_choice)
                self._muon_radiation_choice = None
            radiation = radiation_picker.currentData() != "off"
            constrain("SINGLE_RADIATION", not radiation, False, "Requires internal radiation to be enabled.")
            heitler = self.widget_value(self.fields["BH_XSCTN_FORMULATION"]) == "Heitler"
            constrain("HIST_PHI_OF_JT", heitler, False, "The Fortran φ(J_T) table is implemented only for Berlin/Bakmaev. The live GUI plot uses Berlin geometry for Heitler.")
            mode = self.spectrum_mode.currentData()
            constrain("COBREMS_VARBIN", mode == "bundled", True, "Bundled spectra use three-column variable-width bins.")
            self.fields["COBREMS_VARBIN"].setEnabled(mode == "custom")
            self.fields["RUN_PERIOD"].setEnabled(mode == "bundled" and self.fields["EXPERIMENT"].currentData() != "CPP")
            period = self.fields["RUN_PERIOD"]
            period.setProperty("forced", mode == "bundled" and self.fields["EXPERIMENT"].currentData() == "CPP")
            period.setToolTip("CPP's bundled spectrum is Summer 2022." if period.property("forced") else "")
            period.style().unpolish(period); period.style().polish(period)
            self.custom_spectrum.setEnabled(mode == "custom")
            self.custom_browse.setEnabled(mode == "custom")
            if amo: messages.append("AMO forces Heitler and a 1/E spectrum.")
            if muon: messages.append("The current Mo and Tsai implementation is disabled for muons.")
            self.update_radiation_note()
            if not radiation: messages.append("Single-lepton radiation is unavailable while internal radiation is off.")
            self.rules_note.setText(" ".join(messages) or "Amber controls are enforced by another selection; hover for the reason.")
        finally:
            self._updating_rules = False

    def choose_custom_spectrum(self):
        path, _ = W.QFileDialog.getOpenFileName(self, "Choose custom photon spectrum", str(Path.home()), "Spectrum files (*.dat *.txt);;All files (*)")
        if path:
            self.custom_spectrum.setText(path)

    def update_radiation_note(self):
        mode = self.fields["INTERNAL_RADIATION"].currentData()
        if mode == "bakmaev":
            from .radiation import supports_bakmaev
            available = supports_bakmaev(self.fields["FORTRAN_TEMPLATE"].text())
            self.radiation_note.setText("Bakmaev: selected source declares its implementation. This is a development model; validate the physics." if available else "Bakmaev is not implemented in this source. Run requires an implementing Fortran version; see About / output format.")
        elif mode == "mo_tsai":
            self.radiation_note.setText("Mo and Tsai: current light-target approximation. For CPP’s heavy lead target, Bakmaev remains to be developed.")
        else:
            self.radiation_note.setText("Internal radiation is off. Output still has the same 13 columns.")

    def show_about(self):
        from .output_format import ABOUT_HTML
        dialog = W.QDialog(self)
        dialog.setWindowTitle("About RBHG / output format")
        dialog.resize(840, 720)
        layout = W.QVBoxLayout(dialog)
        browser = W.QTextBrowser(); browser.setHtml(ABOUT_HTML)
        layout.addWidget(browser)
        buttons = W.QDialogButtonBox(W.QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(dialog.reject); layout.addWidget(buttons)
        dialog.exec()

    def source_changed(self, text):
        self.update_radiation_note()
        bundled = is_bundled_template(text)
        self.version_label.setText("Built-in reference" if text == BUILTIN_SOURCE else Path(text).name)
        self.source_status.setText("Matches the bundled executable; no compiler required." if bundled else
                                   "Edited source: check compatibility. gfortran is required; edits compile automatically on Run.")

    def check_source(self):
        try:
            if self.read_config()["FORTRAN_TEMPLATE"] == BUILTIN_SOURCE:
                self.source_status.setText("Built-in reference executable. Select a file version to edit or check its source.")
                return
            _, template, _ = runtime_source(self.read_config()["FORTRAN_TEMPLATE"])
            from .radiation import validate_radiation_source
            validate_radiation_source(self.read_config())
            self.source_status.setText(f"{template.name}: settings and 13-column ASCII interfaces recognized. Compilation is checked when Run starts.")
        except (OSError, ValueError) as error:
            self.source_status.setText(f"Incompatible source: {error}")

    @staticmethod
    def note(text):
        label = W.QLabel(text, objectName="muted")
        label.setWordWrap(True)
        label.setStyleSheet("font-size: 11px;")
        return label

    def add_field(self, tab, key, form=None, standalone=False):
        default = core.DEFAULTS[key]
        if key in OPTIONS:
            widget = ComboBox()
            for option in OPTIONS[key]:
                label, value = option if isinstance(option, tuple) else (option, option)
                widget.addItem(label, value)
        elif key == "FORTRAN_TEMPLATE":
            widget = GeneratorVersions()
        elif isinstance(default, bool):
            widget = W.QCheckBox()
        elif isinstance(default, int):
            widget = SpinBox()
            widget.setRange(0 if key == "SEED" else 1, 2147483647)
            widget.setGroupSeparatorShown(True)
        elif isinstance(default, float):
            widget = CompactDoubleSpinBox()
        else:
            widget = W.QLineEdit()
        self.fields[key] = widget
        if standalone:
            return widget
        label = FIELD_NAMES.get(key, key.replace("GLUEX_", "").replace("CPP_", "").replace("HIST_", "Histogram: ").replace("_", " ").capitalize())
        if "THETA" in key:
            label += " (deg)"
        elif key.startswith(("GLUEX_", "CPP_")) and "POLARIZATION" not in key:
            label += " (GeV)"
        if key in ("OUTPUT_DIR", "COBREMS_FILE_GLUEX", "COBREMS_FILE_CPP", "FORTRAN_TEMPLATE"):
            row = W.QWidget()
            layout = W.QHBoxLayout(row)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.addWidget(widget, 1)
            browse = W.QPushButton("…")
            browse.setMaximumWidth(32)
            browse.clicked.connect(lambda checked=False, k=key: self.browse_path(k))
            layout.addWidget(browse)
            widget = row
        (form or self.forms[tab]).addRow(label, widget)

    def browse_path(self, key):
        if key == "OUTPUT_DIR":
            path = W.QFileDialog.getExistingDirectory(self, "Choose results folder", self.fields[key].text())
        elif key == "FORTRAN_TEMPLATE":
            path, _ = W.QFileDialog.getOpenFileName(self, "Choose generator source", str(Path.home()), "Fortran source (*.f *.for);;All files (*)")
        else:
            path, _ = W.QFileDialog.getOpenFileName(self, "Choose spectrum", str(Path.home()), "Spectrum files (*.dat *.txt);;All files (*)")
        if path:
            self.fields[key].setText(path)

    def read_config(self):
        config = self.config.copy()
        for key, widget in self.fields.items():
            if key != "INTERNAL_RADIATION":
                config[key] = self.widget_value(widget)
        mode = self.spectrum_mode.currentData()
        config["COBREMS_DISTRIBUTION"] = mode != "inverse"
        custom = self.custom_spectrum.text().strip() if mode == "custom" else ""
        config["COBREMS_FILE_GLUEX"] = config["COBREMS_FILE_CPP"] = custom
        config["NEVENTS_PERFILE"] = max(1, (config["NEVENTS_TOTAL"] + self.worker_count.value() - 1) // self.worker_count.value())
        config["ASCII_VECTOR_OUTPUT"] = True
        radiation_mode = self.fields["INTERNAL_RADIATION"].currentData()
        config["INTERNAL_RADIATION"] = radiation_mode != "off"
        config["HYPGEOM_RADIATION"] = radiation_mode == "bakmaev"
        config["FORTRAN_TEMPLATE"] = config["FORTRAN_TEMPLATE"] or core.DEFAULTS["FORTRAN_TEMPLATE"]
        config["OUTPUT_DIR"] = str(Path(config["OUTPUT_DIR"]).expanduser())
        return config

    def apply_config(self, config):
        self._loading = True
        self._forced_values.clear()
        self._muon_radiation_choice = None
        self.config = dict(core.DEFAULTS, **config)
        period = str(self.config["RUN_PERIOD"])
        period = "1701" if period == "2017" else period
        experiment = self.config["EXPERIMENT"]
        self._polarizations[experiment] = self.config["POL_DEG"]
        self._periods[experiment] = period or ("2205" if experiment == "CPP" else "1808")
        output = Path(self.config["OUTPUT_DIR"]).expanduser()
        if not output.is_absolute():
            self.config["OUTPUT_DIR"] = str(Path.home() / "Documents" / output)
        for key, widget in self.fields.items():
            value = self.config[key]
            if key == "INTERNAL_RADIATION":
                value = "off" if not value else ("bakmaev" if self.config["HYPGEOM_RADIATION"] else "mo_tsai")
            self.set_widget_value(widget, value)
        custom = self.config.get("COBREMS_FILE_GLUEX") or self.config.get("COBREMS_FILE_CPP") or ""
        self.custom_spectrum.setText(custom)
        mode = "inverse" if not self.config["COBREMS_DISTRIBUTION"] else ("custom" if custom else "bundled")
        self.set_widget_value(self.spectrum_mode, mode)
        self._current_experiment = experiment
        self._loading = False
        self.select_experiment(experiment, remember=False)
        self.source_changed(self.fields["FORTRAN_TEMPLATE"].text())

    def preset(self):
        return {"format": "rbhg-local-1", "ui_version": 2, "config": self.read_config(), "workers": self.worker_count.value(),
                "mass_max": self.mass_max.value(), "bins": self.bin_count.value(), "custom_spectrum": self.custom_spectrum.text()}

    def apply_preset(self, preset):
        if preset.get("format") != "rbhg-local-1" or set(preset["config"]) - set(core.DEFAULTS):
            raise ValueError("This is not an RBHG Local preset")
        config = dict(core.DEFAULTS, **preset["config"])
        core.validate(config.copy())
        self.apply_config(config)
        self.worker_count.setValue(int(preset.get("workers", 1)))
        self.mass_max.setValue(float(preset.get("mass_max", 1)))
        self.bin_count.setValue(int(preset.get("bins", 100)))
        self.custom_spectrum.setText(preset.get("custom_spectrum", self.custom_spectrum.text()))

    def open_preset(self):
        path, _ = W.QFileDialog.getOpenFileName(self, "Open RBHG settings", str(Path.home()), "RBHG settings (*.json *.config)")
        if not path:
            return
        try:
            if path.endswith(".config"):
                config = core.load_config(Path(path))
                core.validate(config.copy())
                self.apply_config(config)
            else:
                self.apply_preset(json.loads(Path(path).read_text()))
            self.preset_name.setText(Path(path).name)
        except (OSError, ValueError, TypeError, KeyError) as error:
            W.QMessageBox.warning(self, "Could not open settings", str(error))

    def save_preset(self):
        path, _ = W.QFileDialog.getSaveFileName(self, "Save RBHG settings", str(Path.home() / "RBHG settings.rbhg.json"), "RBHG preset (*.json)")
        if path:
            try:
                core.validate(self.read_config().copy())
                Path(path).write_text(json.dumps(self.preset(), indent=2) + "\n")
                self.preset_name.setText(Path(path).name)
            except (OSError, ValueError) as error:
                W.QMessageBox.warning(self, "Could not save settings", str(error))

    def reset_plots(self, config, mass_max, bins):
        from .monitor import Histograms
        self.graphics.clear()
        self.plots = {}
        self.curves = {}
        for index, key in enumerate(("mass", "theta", "q2", "phi_jt", "p1", "x", "energy")):
            plot = self.graphics.addPlot(row=index // 3, col=index % 3, colspan=3 if key == "energy" else 1)
            plot.showGrid(x=True, y=True, alpha=0.12)
            plot.getAxis("left").setWidth(54)
            if key == "theta":
                plot.setLabel("bottom", "θ₁", units="deg")
                plot.setLabel("left", "θ₂", units="deg")
                self.image = pg.ImageItem()
                self.image.setLookupTable(pg.colormap.get("viridis").getLookupTable())
                plot.addItem(self.image)
                self.colorbar = pg.ColorBarItem(values=(0, 1), colorMap=pg.colormap.get("viridis"), label="log₁₀(1 + count)", interactive=False)
                self.colorbar.setImageItem(self.image, insert_in=plot)
            else:
                title, label, units = LABELS[key]
                plot.setLabel("bottom", label, units=units)
                plot.setLabel("left", "Events / bin")
                plot.getAxis("left").enableAutoSIPrefix(False)
                plot.setLimits(yMin=0)
                if key == "q2":
                    plot.setLogMode(x=True, y=False)
                self.curves[key] = plot.plot(pen=pg.mkPen("#168172", width=1.8), fillLevel=0,
                                             brush=pg.mkBrush(22, 129, 114, 35), stepMode="center")
            self.plots[key] = plot
        self.draw_histograms(Histograms(config, mass_max, bins).snapshot())

    def draw_histograms(self, hist):
        for key, curve in self.curves.items():
            curve.setData(hist["edges"][key], hist["counts"][key])
            self.plots[key].setYRange(0, max(1, float(hist["counts"][key].max()) * 1.15), padding=0)
            outside = hist["outside"][key]
            title = LABELS[key][0] + (f" · {outside:,} outside range" if outside else "")
            if key == "phi_jt":
                title = f"Azimuth of J_T · {hist.get('phi_definition', 'Berlin')}" + (f" · {outside:,} outside/undefined" if outside else "")
            self.plots[key].setTitle(title, color="#24384e", size="11pt")
        counts = np.log10(1 + hist["theta"].T.astype(float))
        upper = max(1, float(counts.max()))
        self.image.setImage(counts, autoLevels=False, levels=(0, upper))
        edges = hist["theta_edges"]
        self.image.setRect(QtCore.QRectF(edges[0], edges[0], edges[-1] - edges[0], edges[-1] - edges[0]))
        self.colorbar.setLevels((0, upper))
        self.plots["theta"].setTitle("Lepton angles · log color" + (f" · {hist['outside']['theta']:,} outside range" if hist["outside"]["theta"] else ""), color="#24384e", size="11pt")

    def set_running(self, running):
        self.config_scroll.setEnabled(not running)
        self.back_button.setEnabled(True)
        self.history_browse.setEnabled(not running)
        self.update_history_buttons(running=running)
        self.start_button.setEnabled(not running)
        self.stop_button.setEnabled(running)

    def start_run(self):
        try:
            config = self.read_config()
            if not Path(config["OUTPUT_DIR"]).is_absolute():
                raise ValueError("Choose a full path for the results folder")
            core.validate(config)
            select_spectrum(config)
            session = RunSession(config, self.worker_count.value(), self.mass_max.value(), self.bin_count.value())
        except (OSError, ValueError) as error:
            W.QMessageBox.warning(self, "Check run settings", str(error))
            return
        self.reset_plots(config, self.mass_max.value(), self.bin_count.value())
        self.latest = None
        self.directory = None
        self.return_button.setEnabled(False)
        self.error_text = None
        self.logs.clear()
        self.results_button.setEnabled(False)
        self.export_button.setEnabled(False)
        self.set_running(True)
        self.pages.setCurrentWidget(self.monitor_page)
        self.plot_stack.setCurrentIndex(0)
        self.table.setRowCount(0)
        self.cross_section.setText("Cross-section tests are starting. Max sampling weight is a diagnostic, not an integrated cross section.")
        self.progress.setRange(0, 0)
        self.status.setText("Initializing…")
        self.progress_text.setText("Preparing workers. Cross-section initialization can take several minutes.")
        self.thread = RunThread(session, self)
        self.thread.snapshot.connect(self.receive_snapshot)
        self.thread.message.connect(self.logs.appendPlainText)
        self.thread.error.connect(self.receive_error)
        self.thread.finished.connect(self.run_finished)
        self.settings.setValue("preset", json.dumps(self.preset()))
        self.thread.start()

    def stop_run(self):
        if self.thread and self.thread.isRunning():
            self.thread.session.cancel.set()
            self.stop_button.setEnabled(False)
            self.status.setText("Stopping…")

    def receive_snapshot(self, snapshot):
        self.latest = snapshot
        previous = self.directory
        self.directory = Path(snapshot["directory"])
        self.return_button.setEnabled(True)
        if previous != self.directory:
            self.remember_run(self.directory)
        self.results_button.setEnabled(True)
        hist = snapshot["histograms"]
        self.draw_histograms(hist)
        events = hist["events"]
        elapsed = snapshot["elapsed"]
        jobs = snapshot["jobs"]
        ready = hist["events"] > 0 or any(j["stage"] in ("Generating", "Complete") for j in jobs)
        self.plot_stack.setCurrentIndex(1 if ready else 0)
        self.export_button.setEnabled(ready)
        active = sum(j["stage"] not in ("Queued", "Complete", "Stopped", "Failed") for j in jobs)
        self.stat_labels["events"].setText(f"{events:,}")
        self.stat_labels["workers"].setText(str(active))
        minutes, seconds = divmod(int(elapsed), 60)
        self.stat_labels["elapsed"].setText(f"{minutes:02d}:{seconds:02d}")
        self.stat_labels["rate"].setText(f"{events / elapsed:,.1f}" if elapsed > 0 and events else "—")
        status = snapshot["status"]
        if events or status != "running":
            self.progress.setRange(0, 1000)
            self.progress.setValue(round(1000 * events / snapshot["total"]))
        else:
            self.progress.setRange(0, 0)
        self.status.setText({"running": "Generating" if events else "Initializing…", "complete": "Run complete",
                             "merging": "Merging ASCII files…",
                             "stopped": "Stopped · results retained", "failed": "Run failed", "saved": "Saved run · no workers active"}.get(status, status))
        summary = f"{events:,} / {snapshot['total']:,} accepted events · {sum(j['stage'] == 'Complete' for j in jobs)} / {len(jobs)} batches complete"
        if status == "complete" and snapshot.get("ascii_output"):
            summary += " · Final ASCII: vectors.txt"
        self.progress_text.setText(summary)
        self.table.setRowCount(len(jobs))
        for row, job in enumerate(jobs):
            weight = f"{job['maximum_weight']:.5g}" if job.get("maximum_weight") is not None else "—"
            integral = f"{job['cross_section_nb']:.5g}" if job.get("cross_section_nb") is not None else "—"
            for col, value in enumerate((f"{job['job'] + 1:03d}", job["stage"], f"{job['events']:,} / {job['requested']:,}",
                                         str(job.get("sampling_iteration", "—")), weight, integral)):
                self.table.setItem(row, col, W.QTableWidgetItem(value))
        estimates = [j["cross_section_nb"] for j in jobs if j.get("cross_section_nb") is not None]
        if estimates:
            self.cross_section.setText(f"σ(E_coherent), before radiation: {min(estimates):.5g}–{max(estimates):.5g} nb across workers (not summed; not flux averaged).")
        else:
            self.cross_section.setText("Max sampling weight is a rejection-sampling diagnostic. Enable integrated cross section in Configuration to calculate σ in nb.")

    def receive_error(self, message):
        self.error_text = message
        self.logs.appendPlainText("ERROR: " + message)
        self.status.setText("Run failed")
        self.progress.setRange(0, 1000)
        self.progress_text.setText((message.splitlines() or ["Run could not finish"])[0][:180] + " — see generator log for details.")

    def run_finished(self):
        self.set_running(False)
        self.refresh_history()
        if self.error_text:
            self.logs.show()
            if not self.test_mode:
                W.QMessageBox.warning(self, "Run could not finish", self.error_text)

    def return_to_plots(self):
        if self.latest is not None:
            self.pages.setCurrentWidget(self.monitor_page)

    def remember_run(self, directory):
        path = str(Path(directory).resolve())
        if path not in self.history_paths:
            self.history_paths.insert(0, path)
            self.settings.setValue("run_history", json.dumps(self.history_paths))
        self.refresh_history(select=path)

    def refresh_history(self, select=None):
        from .history import discover_runs
        previous = select or self.history_picker.currentData()
        runs = discover_runs(self.history_paths, self.fields["OUTPUT_DIR"].text())
        blocker = QtCore.QSignalBlocker(self.history_picker)
        self.history_picker.clear()
        for path, data in runs:
            created = data.get("created", "")[:16].replace("T", " ")
            self.history_picker.addItem(f"{path.name} · {created} · {data.get('status', 'saved')}", str(path))
        index = self.history_picker.findData(previous)
        self.history_picker.setCurrentIndex(max(0, index))
        del blocker
        self.update_history_buttons()

    def update_history_buttons(self, *args, running=None):
        if running is None:
            running = bool(self.thread and self.thread.isRunning())
        path = self.history_picker.currentData()
        self.history_view.setEnabled(bool(path) and not running)
        self.history_results.setEnabled(bool(path))
        self.history_picker.setToolTip(path or "Completed and interrupted runs appear here. Use Find a run for another folder.")

    def open_history_results(self):
        path = self.history_picker.currentData()
        if path:
            QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(path))

    def browse_run(self):
        directory = W.QFileDialog.getExistingDirectory(self, "Choose a run folder containing run.json", self.fields["OUTPUT_DIR"].text())
        if directory:
            self.show_saved_run(directory)

    def view_selected_run(self):
        path = self.history_picker.currentData()
        if path:
            self.show_saved_run(path)

    def show_saved_run(self, directory):
        if self.thread and self.thread.isRunning():
            return
        if self.latest is not None and Path(directory).resolve() == self.directory:
            self.return_to_plots()
            return
        from .history import load_run
        W.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            config, snapshot = load_run(directory)
            self.reset_plots(config, 1, 100)
            self.logs.clear()
            for path in sorted(Path(directory).glob("worker_*/generator.log")):
                with path.open("rb") as stream:
                    stream.seek(max(0, path.stat().st_size - 16000))
                    self.logs.appendPlainText(f"{path.parent.name}:\n" + stream.read().decode(errors="replace"))
            self.error_text = None
            self.receive_snapshot(snapshot)
            self.remember_run(directory)
            self.set_running(False)
            self.pages.setCurrentWidget(self.monitor_page)
            self.plot_stack.setCurrentWidget(self.graphics)
            self.export_button.setEnabled(True)
        except (OSError, ValueError, KeyError, TypeError) as error:
            W.QMessageBox.warning(self, "Could not reopen run", str(error))
        finally:
            W.QApplication.restoreOverrideCursor()

    def open_results(self):
        if self.directory:
            QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(self.directory)))

    def export_plots(self):
        path, _ = W.QFileDialog.getSaveFileName(self, "Export live plots", str((self.directory or Path.home()) / "live_histograms.png"), "PNG image (*.png)")
        if path and not self.graphics.grab().save(path):
            W.QMessageBox.warning(self, "Export failed", "Could not save the image to that location")

    def closeEvent(self, event):
        if self.thread and self.thread.isRunning():
            answer = W.QMessageBox.question(self, "Stop this run?", "Stop all workers and keep the events already generated?",
                                           W.QMessageBox.StandardButton.Yes | W.QMessageBox.StandardButton.No)
            if answer != W.QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self.thread.session.cancel.set()
            self.thread.wait()
        self.settings.setValue("preset", json.dumps(self.preset()))
        super().closeEvent(event)


def main():
    app = W.QApplication(sys.argv)
    app.setApplicationName("RBHG Local")
    app.setOrganizationName("RBHG")
    apply_appearance(app)
    window = Window()
    window.show()
    return app.exec()
