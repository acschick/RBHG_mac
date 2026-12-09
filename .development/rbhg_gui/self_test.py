"""Exercise the actual packaged UI and engine without touching user preferences."""

import csv
import json
import os
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from .window import Window, apply_appearance


def run(destination):
    destination = Path(destination).resolve()
    destination.mkdir(parents=True, exist_ok=True)
    app = QtWidgets.QApplication([])
    apply_appearance(app)
    settings = QtCore.QSettings(str(destination / "ui-test.ini"), QtCore.QSettings.Format.IniFormat)
    settings.clear()
    window = Window(settings)
    window.test_mode = True
    window.fields["OUTPUT_DIR"].setText(str(destination / "runs"))
    window.fields["STUDY_NAME"].setText("packaged_test")
    window.fields["NEVENTS_TOTAL"].setValue(100)
    window.fields["SEED"].setValue(12345)
    window.worker_count.setValue(2)
    if os.environ.get("RBHG_SELF_TEST_SOURCE"):
        window.fields["FORTRAN_TEMPLATE"].setText(os.environ["RBHG_SELF_TEST_SOURCE"])
    seen_live = []
    result = {"passed": False}
    window.show()
    app.processEvents()
    window.grab().save(str(destination / "gui-configuration.png"))

    def inspect(snapshot):
        events = snapshot["histograms"]["events"]
        if events > 0:
            seen_live.append(events)

    def finish():
        try:
            metadata = json.loads((window.directory / "run.json").read_text())
            assert metadata["status"] == "complete", metadata
            assert metadata["events"] == 100
            assert len(metadata["jobs"]) == 2
            assert all(job.get("cross_section_nb", 0) > 0 for job in metadata["jobs"])
            assert all((window.directory / "histograms" / f"{key}.csv").is_file() for key in ("q2", "phi_jt", "p1"))
            assert not (window.directory / "histograms/t.csv").exists()
            native = metadata["fortran_histograms"]
            assert len(native["tables"]) == 9
            assert native["worker_files_removed"]
            assert not list(window.directory.glob("worker_*/hists/array_*.txt"))
            import numpy as np
            for table in native["tables"]:
                data = np.loadtxt(window.directory / table["path"], ndmin=2)
                count_column = table["columns"].index("count")
                assert data[:, count_column].sum() == sum(part["counts"] for part in table["inputs"])
                assert data[:, count_column].sum() == 100
            rows = list(csv.reader((window.directory / "vectors.txt").open()))
            assert len(rows) == 100 and all(len(row) == 13 for row in rows)
            assert not list(window.directory.glob("worker_*/vectors/*.txt"))
            output = metadata["ascii_output"]
            assert output["events"] == 100 and output["worker_files_removed"]
            assert [(p["first_event"], p["last_event"]) for p in output["parts"]] == [(1, 50), (51, 100)]
            assert seen_live and seen_live[-1] == 100
            assert window.pages.currentWidget() == window.monitor_page
            assert window.plot_stack.currentWidget() == window.graphics
            assert any(0 < count < 100 for count in seen_live), seen_live
            window.back_button.click()
            assert window.pages.currentWidget() == window.config_page
            assert window.history_results.isEnabled()
            window.grab().save(str(destination / "gui-history.png"))
            window.return_button.click()
            assert window.pages.currentWidget() == window.monitor_page
            reopened = Window(settings)
            reopened.test_mode = True
            reopened.history_view.click()
            assert reopened.pages.currentWidget() == reopened.monitor_page
            assert reopened.latest["histograms"]["events"] == 100
            assert reopened.directory == window.directory.resolve()
            assert reopened.thread is None
            reopened.close()
            app.processEvents()
            window.grab().save(str(destination / "gui-complete.png"))
            result.update(passed=True, reopened_without_running=True, events=100, workers=2, live_counts=seen_live, directory=str(window.directory))
        except Exception as error:
            result["error"] = repr(error)
        (destination / "self-test.json").write_text(json.dumps(result, indent=2) + "\n")
        window.close()
        app.exit(0 if result["passed"] else 1)

    def start():
        assert window.pages.currentWidget() == window.config_page
        window.start_run()
        if window.thread is None:
            result["error"] = "No worker thread started"
            (destination / "self-test.json").write_text(json.dumps(result))
            app.exit(1)
            return
        assert window.pages.currentWidget() == window.monitor_page
        window.thread.snapshot.connect(inspect)
        window.thread.finished.connect(finish)

    QtCore.QTimer.singleShot(100, start)
    return app.exec()


def check_ui(destination):
    """Check the packaged configuration and About dialog without a physics run."""
    destination = Path(destination).resolve()
    destination.mkdir(parents=True, exist_ok=True)
    app = QtWidgets.QApplication([])
    app.setQuitOnLastWindowClosed(False)
    apply_appearance(app)
    settings = QtCore.QSettings(str(destination / "ui-check.ini"), QtCore.QSettings.Format.IniFormat)
    settings.clear()
    window = Window(settings)
    result = {"passed": False}
    try:
        assert window.fields["INTERNAL_RADIATION"].currentData() == "mo_tsai"
        assert window.fields["ENERGY_FRACTION_X_MIN"].value() == 0
        assert window.fields["ENERGY_FRACTION_X_MAX"].value() == 1
        for experiment in ("CPP", "GlueX", "CPP"):
            window.fields["EXPERIMENT"].setCurrentText(experiment)
            form = window.kinematics_forms[experiment]
            theta = window.fields[experiment.upper() + "_LEPTON_THETA_MIN"].parentWidget()
            assert form.getWidgetPosition(window.x_block)[0] == form.getWidgetPosition(theta)[0] + 1
            for value in ("0", "90"):
                item = window.fields["POL_DEG"].model().item(window.fields["POL_DEG"].findData(value))
                assert item.font().strikeOut() == (experiment == "CPP")
                assert item.isEnabled() == (experiment != "CPP")
        window.show()
        app.processEvents()
        window.grab().save(str(destination / "configuration.png"))
        def inspect_about():
            dialog = app.activeModalWidget()
            browser = dialog.findChild(QtWidgets.QTextBrowser) if dialog else None
            text = browser.toPlainText() if browser else ""
            result["about_grouped_vectors"] = all(columns in text for columns in ("2, 3, 4, 5", "6, 7, 8, 9", "10, 11, 12, 13"))
            if dialog:
                dialog.grab().save(str(destination / "about.png"))
                dialog.accept()
        QtCore.QTimer.singleShot(100, inspect_about)
        window.show_about()
        assert result.get("about_grouped_vectors")
        assert window.thread is None
        result.update(passed=True, radiation_default="Mo and Tsai", x_default=[0, 1])
    except Exception as error:
        result["error"] = repr(error)
    finally:
        window.close()
    (destination / "ui-check.json").write_text(json.dumps(result, indent=2) + "\n")
    return 0 if result["passed"] else 1
