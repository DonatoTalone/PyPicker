import importlib  # noqa: EXE002
import importlib.util
import logging
import os
import re
import sys
from itertools import zip_longest
from pathlib import Path

# Ensure script and plugin directories are in sys.path for local module resolution
_app_dir = str(Path(__file__).resolve().parent)
if _app_dir not in sys.path:
    sys.path.insert(0, _app_dir)
_config_plugins_dir = str(Path(__file__).resolve().parent / "config" / "plugins")
if _config_plugins_dir not in sys.path:
    sys.path.insert(0, _config_plugins_dir)
_plugins_dir = str(Path(__file__).resolve().parent / "plugins")
if _plugins_dir not in sys.path:
    sys.path.insert(0, _plugins_dir)

# Prevent ObsPy from attempting to run git describe on host repo in frozen PyInstaller builds
# and ensure inspect.getfile correctly resolves to sys._MEIPASS for obspy colormaps (viridis fix)
if getattr(sys, "frozen", False):
    import inspect
    import os
    import subprocess
    import warnings
    warnings.filterwarnings("ignore", message=".*ObsPy could not determine its version number.*")
    _orig_check_output = getattr(subprocess, "check_output", None)
    if _orig_check_output:
        def _safe_check_output(cmd, *args, **kwargs):
            if isinstance(cmd, (list, tuple)) and len(cmd) > 0 and cmd[0] == "git":
                raise subprocess.CalledProcessError(1, cmd)
            return _orig_check_output(cmd, *args, **kwargs)  # ty: ignore[call-non-callable]
        subprocess.check_output = _safe_check_output  # ty: ignore[invalid-assignment]

    if not getattr(inspect.getfile, "_is_obspy_patched", False):
        _orig_getfile = inspect.getfile

        def _safe_getfile(obj):
            filename = _orig_getfile(obj)
            meipass = getattr(sys, "_MEIPASS", None)
            if meipass and isinstance(filename, str) and not os.path.exists(filename):
                idx = filename.find("obspy")
                if idx != -1:
                    cand = os.path.join(meipass, filename[idx:])
                    if os.path.exists(cand) or os.path.exists(os.path.dirname(cand)):
                        return cand
            return filename

        _safe_getfile._is_obspy_patched = True  # ty: ignore[unresolved-attribute]
        inspect.getfile = _safe_getfile  # ty: ignore[invalid-assignment]

    try:
        import pkg_resources

        _orig_ep_load = pkg_resources.EntryPoint.load

        def _safe_ep_load(self, *args, **kwargs):
            try:
                return self.resolve()
            except Exception:  # noqa: BLE001
                return _orig_ep_load(self, *args, **kwargs)

        pkg_resources.EntryPoint.load = _safe_ep_load

        _orig_load_ep = getattr(pkg_resources, "load_entry_point", None)

        def _safe_load_entry_point(dist, group, name):
            try:
                ep = pkg_resources.get_entry_info(dist, group, name)
                if ep is not None:
                    return ep.resolve()
            except Exception:  # noqa: BLE001, S110
                pass
            if _orig_load_ep:
                return _orig_load_ep(dist, group, name)
            raise ImportError(f"Cannot load entry point {group}:{name} from {dist}")

        pkg_resources.load_entry_point = _safe_load_entry_point  # ty: ignore[invalid-assignment]
    except Exception:  # noqa: BLE001, S110
        pass

    try:
        import ctypes
        import importlib

        import obspy.core.util.libnames as obspy_libnames

        _orig_load_cdll = obspy_libnames._load_cdll

        def _frozen_load_cdll(name):
            meipass = getattr(sys, "_MEIPASS", None)
            search_dirs = []
            if meipass:
                search_dirs.append(Path(meipass) / "obspy" / "lib")
                search_dirs.append(Path(meipass))
            orig_libdir = Path(obspy_libnames.__file__).resolve().parent.parent.parent / "lib"
            search_dirs.append(orig_libdir)

            exts = list(importlib.machinery.EXTENSION_SUFFIXES)  # ty: ignore[possibly-missing-submodule]
            for extra in (".so", ".pyd", ".dll", ".dylib"):
                if extra not in exts:
                    exts.append(extra)

            for sdir in search_dirs:
                if not sdir.exists():
                    continue
                for ext in exts:
                    libpath = sdir / (name + ext)
                    if libpath.exists():
                        try:
                            return ctypes.CDLL(str(libpath))
                        except Exception:  # noqa: BLE001, S110
                            pass

            return _orig_load_cdll(name)

        obspy_libnames._load_cdll = _frozen_load_cdll  # ty: ignore[invalid-assignment]
    except Exception:  # noqa: BLE001, S110
        pass

    try:
        import obspy.core.util.base as obspy_base
        import obspy.core.util.misc as obspy_misc

        obspy_base.load_entry_point = _safe_load_entry_point  # ty: ignore[unresolved-attribute]
        obspy_misc.load_entry_point = _safe_load_entry_point  # ty: ignore[invalid-assignment]

        if not obspy_base.ENTRY_POINTS.get("waveform"):
            obspy_base.ENTRY_POINTS["waveform"] = obspy_base._get_ordered_entry_points(
                "obspy.plugin.waveform", "readFormat", obspy_base.WAVEFORM_PREFERRED_ORDER
            )
            obspy_base.ENTRY_POINTS["waveform_write"] = obspy_base._get_ordered_entry_points(
                "obspy.plugin.waveform", "writeFormat", obspy_base.WAVEFORM_PREFERRED_ORDER
            )
            obspy_base.ENTRY_POINTS["event"] = obspy_base._get_ordered_entry_points(
                "obspy.plugin.event", "readFormat", obspy_base.EVENT_PREFERRED_ORDER
            )
            obspy_base.ENTRY_POINTS["event_write"] = obspy_base._get_entry_points(
                "obspy.plugin.event", "writeFormat"
            )
    except Exception:  # noqa: BLE001, S110
        pass

# Ensure obspy.imaging.cm has viridis colormaps registered
try:
    import obspy.imaging.cm as obspy_cm
    if "viridis" not in obspy_cm.__dict__:
        from matplotlib import colormaps
        obspy_cm.__dict__["viridis"] = colormaps["viridis"]
        obspy_cm.__dict__["viridis_r"] = colormaps["viridis"].reversed()
        obspy_cm.__dict__["obspy_sequential"] = colormaps["viridis"]
        obspy_cm.__dict__["obspy_sequential_r"] = colormaps["viridis"].reversed()
        if "pqlx" not in obspy_cm.__dict__ and "gist_rainbow" in colormaps:
            obspy_cm.__dict__["pqlx"] = colormaps["gist_rainbow"]
except Exception:  # noqa: BLE001, S110
    pass

logger = logging.getLogger(__name__)

__version__ = "3.1.2"


import numpy as np
import pyqtgraph as pg

# Prevent PyQtGraph AttributeError in PlotDataItem when getViewBox falls back to GraphicsView / GraphicsLayoutWidget
if not hasattr(pg.GraphicsView, "autoRangeEnabled"):
    pg.GraphicsView.autoRangeEnabled = lambda self: [False, False]  # ty: ignore[attr-defined]  # ty: ignore[unresolved-attribute, ignore-comment-unknown-rule]
if not hasattr(pg.GraphicsLayoutWidget, "autoRangeEnabled"):
    pg.GraphicsLayoutWidget.autoRangeEnabled = lambda self: [False, False]  # ty: ignore[attr-defined]  # ty: ignore[unresolved-attribute, ignore-comment-unknown-rule]
from obspy import Stream, UTCDateTime, read

# ObsPy's UTCDateTime.__hash__ returns None, which in Python 3.12+ raises
# "TypeError: __hash__ method should return an integer". Make it return a valid integer hash.
UTCDateTime.__hash__ = lambda self: hash(getattr(self, "ns", int(self.timestamp * 1e9)))
from PyQt6.QtCore import QEvent, QRectF, Qt, QTimer, QUrl
from PyQt6.QtGui import (
    QColor,
    QDesktopServices,
    QFont,
    QKeySequence,
    QPalette,
    QPixmap,
    QShortcut,
    QTextCursor,
    QTextDocument,
)
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

import picker_utils_qt as utils


def _import_hypo71_plugin(required_attr="compute_theoretical_arrivals"):
    """
    Import the HYPO71 plugin module providing `required_attr`.

    The user copy (~/.config/PyPicker/plugins) has precedence; if it is an
    older version lacking `required_attr`, the plugin bundled with the
    application is loaded instead.
    """
    last_exc = None
    for name in ("hypo71_plugin", "config.plugins.hypo71_plugin", "plugins.hypo71_plugin"):
        try:
            mod = importlib.import_module(name)
        except ImportError as exc:
            last_exc = exc
            continue
        if hasattr(mod, required_attr):
            return mod
        last_exc = ImportError(f"{mod.__file__} has no '{required_attr}' (outdated user copy?)")

    bundled = utils.get_default_plugins_dir() / "hypo71_plugin.py"
    if bundled.is_file():
        spec = importlib.util.spec_from_file_location("_pypicker_bundled_hypo71_plugin", bundled)
        if spec and spec.loader:
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            if hasattr(mod, required_attr):
                logger.info(f"Using bundled HYPO71 plugin {bundled} (user copy is outdated)")
                return mod
    raise ImportError(f"Could not import hypo71_plugin: {last_exc}")

P_COLOR_PALETTE = [
    "#2ecc71",
    "#a0ffb4",
    "#19eeaa",
    "#16ba63",
    "#237c61",
    "#0b5409",
]

S_COLOR_PALETTE = [
    "#e056fd",
    "#f1a9e8",
    "#fb86af",
    "#ff6b81",
    "#a02bbb",
    "#460b5d",
]

CUSTOM_COLOR_PALETTE = [
    "#948a3b",
    "#9b6f2e",
    "#846c2a",
    "#5e490e",
    "#394508",
]


class PickDetailsDialog(QDialog):
    def __init__(self, parent=None, default_phase="P", custom_phase=""):
        super().__init__(parent)
        self.setWindowTitle("Pick Details")
        self.setModal(True)

        layout = QFormLayout(self)

        self.phase_cb = QComboBox()
        self.phase_cb.addItems(["P", "S", "Custom"])
        self.phase_cb.setCurrentText(default_phase if default_phase in ["P", "S"] else "Custom")
        
        self.custom_phase_le = QLineEdit()
        self.custom_phase_le.setText(custom_phase)
        self.custom_phase_le.setPlaceholderText("Custom phase name (defaults to Custom)")
        self.custom_phase_le.setVisible(self.phase_cb.currentText() == "Custom")
        self.phase_cb.currentTextChanged.connect(
            lambda t: self.custom_phase_le.setVisible(t == "Custom")
        )

        self.polarity_cb = QComboBox()
        self.polarity_cb.addItems(["undecidable", "positive", "negative"])
        self.polarity_cb.setCurrentText("undecidable")

        self.onset_cb = QComboBox()
        self.onset_cb.addItems(["Unknown", "Emergent", "Impulsive"])
        self.onset_cb.setCurrentText("Unknown")

        layout.addRow("Phase:", self.phase_cb)
        layout.addRow("Custom Phase:", self.custom_phase_le)
        layout.addRow("Polarity:", self.polarity_cb)
        layout.addRow("Onset:", self.onset_cb)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            Qt.Orientation.Horizontal, self
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def get_data(self):
        phase = self.phase_cb.currentText()
        if phase == "Custom":
            txt = self.custom_phase_le.text().strip()
            phase = txt if txt else "Custom"
        return {
            "phase": phase,
            "polarity": self.polarity_cb.currentText(),
            "onset": self.onset_cb.currentText()
        }


class Hypo71Dialog(QDialog):
    """
    Dedicated dialog for earthquake location using the hypo71py plugin.
    Displays pick summary, allows setting trial depth and velocity model,
    runs location, shows quality statistics and residuals, and allows
    saving relocated SAC files to h71_localized/ and applying in memory.
    """
    def __init__(self, parent=None):
        super().__init__(parent)
        self.parent = parent  # ty: ignore[invalid-assignment]
        self.setWindowTitle("Hypo71 Earthquake Location")
        theme_mode = getattr(parent, "current_theme_mode", None) or (parent.theme_sel.currentText() if parent and hasattr(parent, "theme_sel") else "System")
        self.setWindowIcon(utils.get_app_icon(theme_mode))
        self.resize(920, 800)
        self.results = None
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)

        # 1. Picks & Stations Summary Box
        picks_group = QGroupBox("Available Picks & Station Coordinates")
        picks_layout = QVBoxLayout(picks_group)

        self.summary_label = QLabel("Loading picks...")
        self.summary_label.setStyleSheet("font-weight: bold; color: #2746ae;")
        picks_layout.addWidget(self.summary_label)

        self.picks_table = QTableWidget(0, 7)
        self.picks_table.setHorizontalHeaderLabels([
            "Station", "Phase", "Pick Time (UTC)", "Uncertainty (s)", "St. Lat (°)", "St. Lon (°)", "St. Elev (m)"
        ])
        self.picks_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)  # ty: ignore[unresolved-attribute]
        self.picks_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.picks_table.setMaximumHeight(160)
        picks_layout.addWidget(self.picks_table)
        layout.addWidget(picks_group)

        # 2. Solver Parameters Box
        param_group = QGroupBox("Location Parameters")
        param_layout = QHBoxLayout(param_group)

        param_layout.addWidget(QLabel("Trial Depth (ZTR km):"))
        self.ztr_spin = QDoubleSpinBox()
        self.ztr_spin.setRange(0.0, 200.0)
        self.ztr_spin.setValue(5.0)
        self.ztr_spin.setSingleStep(0.5)
        self.ztr_spin.setToolTip(
            "Initial starting hypocentral depth (ZTR) in km for the iterative Geiger inversion algorithm.\n"
            "This is the starting depth for the solver, not a displacement step."
        )
        param_layout.addWidget(self.ztr_spin)

        param_layout.addSpacing(15)
        self.model_info_label = QLabel("Velocity Model:")
        param_layout.addWidget(self.model_info_label)

        self.btn_edit_model = QPushButton("Edit Model")
        self.btn_edit_model.clicked.connect(self.on_edit_model)
        param_layout.addWidget(self.btn_edit_model)

        self.btn_reload_model = QPushButton("Reload")
        self.btn_reload_model.clicked.connect(self.on_reload_model)
        param_layout.addWidget(self.btn_reload_model)

        param_layout.addStretch()

        self.btn_run_loc = QPushButton("Run Location")
        self.btn_run_loc.setStyleSheet(
            "font-weight: bold; font-size: 13px; background-color: #27ae60; color: white; padding: 6px 14px;"
        )
        self.btn_run_loc.clicked.connect(self.run_location)
        param_layout.addWidget(self.btn_run_loc)

        layout.addWidget(param_group)

        # 3. Status Label
        self.status_label = QLabel("")
        self.status_label.setStyleSheet("font-weight: bold; padding: 2px;")
        layout.addWidget(self.status_label)

        # 4. Results Box
        results_group = QGroupBox("Hypocenter Solution & Quality")
        results_layout = QVBoxLayout(results_group)

        self.grid_results = QHBoxLayout()

        col1 = QVBoxLayout()
        self.lbl_lat = QLabel("Latitude: --")
        self.lbl_lon = QLabel("Longitude: --")
        self.lbl_depth = QLabel("Depth: --")
        self.lbl_time = QLabel("Origin Time: --")
        for lbl in (self.lbl_lat, self.lbl_lon, self.lbl_depth, self.lbl_time):
            lbl.setStyleSheet("font-size: 13px;")
            col1.addWidget(lbl)

        col2 = QVBoxLayout()
        self.lbl_rms = QLabel("RMS: --")
        self.lbl_erh = QLabel("ERH: --")
        self.lbl_erz = QLabel("ERZ: --")
        self.lbl_quality = QLabel("Quality (QSD): --")
        for lbl in (self.lbl_rms, self.lbl_erh, self.lbl_erz, self.lbl_quality):
            lbl.setStyleSheet("font-size: 13px;")
            col2.addWidget(lbl)

        self.grid_results.addLayout(col1)
        self.grid_results.addSpacing(30)
        self.grid_results.addLayout(col2)
        self.grid_results.addStretch()
        results_layout.addLayout(self.grid_results)

        layout.addWidget(results_group)

        # 5. Residuals Table
        res_group = QGroupBox("Phase Residuals")
        res_layout = QVBoxLayout(res_group)

        self.res_table = QTableWidget(0, 8)
        self.res_table.setHorizontalHeaderLabels([
            "Station", "Phase", "Obs Time", "Calc Time", "Res (s)", "Dist (km)", "Azimuth (°)", "Weight"
        ])
        self.res_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)  # ty: ignore[unresolved-attribute]
        self.res_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        res_layout.addWidget(self.res_table)

        # 5b. Residual Statistics Table (Active Velocity Model)
        self.stats_group = QGroupBox("Residual Statistics (Active Velocity Model)")
        stats_layout = QVBoxLayout(self.stats_group)
        self.res_stats_table = QTableWidget(3, 9)
        self.res_stats_table.setHorizontalHeaderLabels([
            "Phase", "N", "Mean (s)", "Median (s)", "RMS (s)", "MAE (s)", "Std Dev (s)", "Min (s)", "Max (s)"
        ])
        self.res_stats_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)  # ty: ignore[unresolved-attribute]
        self.res_stats_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.res_stats_table.setMaximumHeight(115)
        self._init_empty_stats_table()
        stats_layout.addWidget(self.res_stats_table)
        res_layout.addWidget(self.stats_group)

        layout.addWidget(res_group)

        # 6. Bottom Actions
        act_layout = QHBoxLayout()

        self.btn_save_localized = QPushButton("Save in h71_localized/")
        self.btn_save_localized.setStyleSheet("font-weight: bold; background-color: #2746ae; color: white;")
        self.btn_save_localized.setEnabled(False)
        self.btn_save_localized.clicked.connect(self.save_localized_files)
        act_layout.addWidget(self.btn_save_localized)

        self.btn_res_plots = QPushButton("Residual Plots")
        self.btn_res_plots.setStyleSheet("font-weight: bold; background-color: #8e44ad; color: white;")
        self.btn_res_plots.setEnabled(False)
        self.btn_res_plots.setToolTip("Open interactive residual diagnostic plots (Pick index, Distance, Azimuth)")
        self.btn_res_plots.clicked.connect(self.open_residual_diagnostics)
        act_layout.addWidget(self.btn_res_plots)

        self.btn_export_res = QPushButton("Export Residuals...")
        self.btn_export_res.setStyleSheet("font-weight: bold; background-color: #2980b9; color: white;")
        self.btn_export_res.setEnabled(False)
        self.btn_export_res.setToolTip("Export residuals CSV and summary statistics text file")
        self.btn_export_res.clicked.connect(self.export_residuals_dialog)
        act_layout.addWidget(self.btn_export_res)

        self.btn_export_loc = QPushButton("Export Location...")
        self.btn_export_loc.setStyleSheet("font-weight: bold; background-color: #d35400; color: white;")
        self.btn_export_loc.setEnabled(False)
        self.btn_export_loc.setToolTip(
            "Save the location (hypocenter, errors, network geometry, velocity model,\n"
            "phase residuals and statistics) as a text file"
        )
        self.btn_export_loc.clicked.connect(self.export_location_dialog)
        act_layout.addWidget(self.btn_export_loc)

        self.btn_focmec = QPushButton("Focal Mechanism (FOCMEC)")
        self.btn_focmec.setStyleSheet("font-weight: bold; background-color: #16a085; color: white;")
        self.btn_focmec.setEnabled(False)
        self.btn_focmec.clicked.connect(self.open_focmec_from_loc)
        act_layout.addWidget(self.btn_focmec)

        act_layout.addStretch()

        self.btn_close = QPushButton("Close")
        self.btn_close.clicked.connect(self.close)
        act_layout.addWidget(self.btn_close)

        layout.addLayout(act_layout)

        self.on_reload_model()

    def _init_empty_stats_table(self):
        """Initialize stats table with empty placeholders."""
        self.res_stats_table.setRowCount(3)
        categories = ["P Phases", "S Phases", "Total"]
        for row, cat in enumerate(categories):
            self.res_stats_table.setItem(row, 0, QTableWidgetItem(cat))
            for col in range(1, 9):
                self.res_stats_table.setItem(row, col, QTableWidgetItem("--"))

    def _populate_stats_table(self, stats):
        """Populate stats table with calculated residual metrics."""
        self._init_empty_stats_table()
        if not stats:
            return

        cat_keys = [("P Phases", "P"), ("S Phases", "S"), ("Total", "Total")]
        for row, (label, key) in enumerate(cat_keys):
            s = stats.get(key, {})
            n = s.get("count", 0)
            item_lbl = QTableWidgetItem(label)
            item_lbl.setFont(QFont("sans-serif", 9, QFont.Weight.Bold))
            self.res_stats_table.setItem(row, 0, item_lbl)
            if n == 0:
                self.res_stats_table.setItem(row, 1, QTableWidgetItem("0"))
                continue

            def _fmt_s(val, plus=True):
                if val is None:
                    return "--"
                return f"{val:+.3f}" if plus else f"{val:.3f}"

            self.res_stats_table.setItem(row, 1, QTableWidgetItem(str(n)))
            self.res_stats_table.setItem(row, 2, QTableWidgetItem(_fmt_s(s.get("mean"), True)))
            self.res_stats_table.setItem(row, 3, QTableWidgetItem(_fmt_s(s.get("median"), True)))
            self.res_stats_table.setItem(row, 4, QTableWidgetItem(_fmt_s(s.get("rms"), False)))
            self.res_stats_table.setItem(row, 5, QTableWidgetItem(_fmt_s(s.get("mae"), False)))
            self.res_stats_table.setItem(row, 6, QTableWidgetItem(_fmt_s(s.get("std"), False)))
            self.res_stats_table.setItem(row, 7, QTableWidgetItem(_fmt_s(s.get("min"), True)))
            self.res_stats_table.setItem(row, 8, QTableWidgetItem(_fmt_s(s.get("max"), True)))

    def open_residual_diagnostics(self):
        """Open interactive residual diagnostic plots dialog."""
        if not self.results:
            return
        residuals = self.results.get("residuals", [])
        if not residuals:
            QMessageBox.information(self, "No Residuals", "No phase residuals available to plot.")
            return

        try:
            try:
                from residuals_plugin import ResidualDiagnosticsDialog
            except ImportError:
                from config.plugins.residuals_plugin import ResidualDiagnosticsDialog
        except ImportError as exc:
            QMessageBox.critical(self, "Plugin Error", f"Could not load Residual Diagnostics plugin:\n\n{exc}")
            return

        diag = ResidualDiagnosticsDialog(
            residuals=residuals,
            hypocenter=self.results,
            model_name=self.results.get("velocity_model_name"),
            stats=self.results.get("residuals_stats"),
            parent=self.parent or self,
        )
        diag.exec()

    def export_residuals_dialog(self):
        """Export residuals CSV and summary TXT files to selected destination."""
        if not self.results:
            return
        residuals = self.results.get("residuals", [])
        if not residuals:
            QMessageBox.information(self, "No Residuals", "No residuals to export.")
            return

        save_dir = QFileDialog.getExistingDirectory(
            self,
            "Select Directory to Export Residuals",
            str(Path.home()),
        )
        if not save_dir:
            return

        target_dir = Path(save_dir)
        try:
            model_name = self.results.get("velocity_model_name", "1D Model")
            stats = self.results.get("residuals_stats")
            csv_path = target_dir / "residuals.csv"
            txt_path = target_dir / "residuals_summary.txt"

            utils.export_residuals_to_csv(residuals, csv_path, hypocenter=self.results, model_name=model_name)
            utils.export_residuals_summary(stats or residuals, txt_path, model_name=model_name, hypocenter=self.results)

            QMessageBox.information(
                self,
                "Export Complete",
                f"Successfully exported residuals to:\n• {csv_path}\n• {txt_path}"
            )
        except Exception as e:
            QMessageBox.critical(self, "Export Error", f"Failed to export residuals:\n\n{e}")


    LOCATION_REPORT_NAME = "hypo71_location.txt"

    def _write_location_report(self, path):
        """Write the text report of the current location to `path`."""
        return utils.export_location_report(
            path,
            self.results,
            stream=getattr(self.parent, "original_stream", None),
            picks=getattr(self.parent, "picks", None),
            event_id=getattr(self.parent, "current_event_id", None),
            ztr_km=self.results.get("ztr_km"),
        )

    def export_location_dialog(self):
        """Save the location report as a text file chosen by the user."""
        if not self.results:
            return
        start_dir = Path.home()
        for tr in getattr(self.parent, "original_stream", None) or []:
            fn = getattr(tr.stats, "filename", None)
            if fn:
                start_dir = Path(fn).parent
                break
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Export Location Report",
            str(start_dir / self.LOCATION_REPORT_NAME),
            "Text files (*.txt);;All files (*)",
        )
        if not path:
            return
        try:
            out = self._write_location_report(path)
            QMessageBox.information(self, "Export Complete", f"Location report saved to:\n{out}")
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "Export Error", f"Failed to export location report:\n\n{e}")

    def open_focmec_from_loc(self):
        """Open FOCMEC dialog passing the resolved hypocenter."""
        if self.parent and hasattr(self.parent, "open_focmec_dialog"):
            self.parent.open_focmec_dialog(hypocenter=self.results)  # ty: ignore[call-non-callable]

    def on_edit_model(self):
        if self.parent:
            self.parent.open_velocity_model_file()  # ty: ignore[unresolved-attribute]

    def on_reload_model(self):
        utils.clear_taup_model_cache()
        if self.parent:
            self.parent._theo_cache = None  # ty: ignore[invalid-assignment]
            if hasattr(self.parent, "update_pick_overlays"):
                self.parent.update_pick_overlays()  # ty: ignore[call-non-callable]
        try:
            vmod = utils.load_velocity_model()
            name = vmod.get("name", "1D Model")
            n_layers = len(vmod.get("layers", []))
            self.model_info_label.setText(f"<b>Model:</b> {name} ({n_layers} layers)")
        except Exception as e:  # noqa: BLE001
            self.model_info_label.setText(f"<b>Model:</b> Error ({e})")

    def refresh_picks(self):
        """Populate the picks table with current picks from parent."""
        if not self.parent:
            return

        stream = self.parent.original_stream  # ty: ignore[unresolved-attribute]
        picks = self.parent.picks  # ty: ignore[unresolved-attribute]

        coords = {}
        for tr in stream:
            sta = tr.stats.station
            if sta not in coords:
                sac = getattr(tr.stats, "sac", {})
                stla = sac.get("stla")
                stlo = sac.get("stlo")
                stel = sac.get("stel", 0.0)
                if stel == -12345.0 or stel is None:
                    stel = 0.0
                if stla is not None and stlo is not None and stla != -12345.0 and stlo != -12345.0:
                    coords[sta] = (float(stla), float(stlo), float(stel))

        p_count = sum(1 for p in picks if p.get("phase", "").upper() == "P")
        s_count = sum(1 for p in picks if p.get("phase", "").upper() == "S")
        sta_with_picks = {p.get("sta") for p in picks if p.get("phase", "").upper() in ("P", "S")}
        valid_sta = [s for s in sta_with_picks if s in coords]

        self.summary_label.setText(
            f"Picks: {len(picks)} (P: {p_count}, S: {s_count}) across {len(sta_with_picks)} stations. "
            f"Stations with coordinates: {len(valid_sta)}/{len(sta_with_picks)}."
        )

        self.picks_table.setRowCount(0)
        sorted_picks = sorted(picks, key=lambda x: (x.get("sta", ""), x.get("phase", ""), x.get("abs_t", "")))
        for p in sorted_picks:
            row = self.picks_table.rowCount()
            self.picks_table.insertRow(row)

            sta = p.get("sta", "")
            ph = p.get("phase", "")
            abs_t = str(p.get("abs_t", ""))
            unc = f"{float(p.get('uncertainty', 0.0)):.3f}"

            st_coord = coords.get(sta)
            stla_str = f"{st_coord[0]:.4f}" if st_coord else "Missing"
            stlo_str = f"{st_coord[1]:.4f}" if st_coord else "Missing"
            stel_str = f"{st_coord[2]:.1f}" if st_coord else "Missing"

            self.picks_table.setItem(row, 0, QTableWidgetItem(sta))
            self.picks_table.setItem(row, 1, QTableWidgetItem(ph))
            self.picks_table.setItem(row, 2, QTableWidgetItem(abs_t))
            self.picks_table.setItem(row, 3, QTableWidgetItem(unc))
            self.picks_table.setItem(row, 4, QTableWidgetItem(stla_str))
            self.picks_table.setItem(row, 5, QTableWidgetItem(stlo_str))
            self.picks_table.setItem(row, 6, QTableWidgetItem(stel_str))

    def run_location(self):
        """Execute hypo71 location solver."""
        if not self.parent:
            return

        try:
            from hypo71_plugin import run_hypo71_localization  # ty: ignore[import-not-found]
        except ImportError:
            try:
                from config.plugins.hypo71_plugin import run_hypo71_localization
            except ImportError:
                try:
                    from plugins.hypo71_plugin import run_hypo71_localization  # ty: ignore[import-not-found]
                except ImportError as e:
                    QMessageBox.critical(self, "Plugin Error", f"Could not import hypo71_plugin: {e}")
                    return

        ztr = self.ztr_spin.value()
        try:
            self.status_label.setText("Calculating hypocenter...")
            self.status_label.setStyleSheet("color: #2746ae; font-weight: bold;")
            QApplication.processEvents()

            res = run_hypo71_localization(
                self.parent.original_stream,  # ty: ignore[unresolved-attribute]
                self.parent.picks,  # ty: ignore[unresolved-attribute]
                ztr=ztr,
            )
            res["ztr_km"] = float(ztr)
            self.results = res

            lat = res["latitude"]
            lon = res["longitude"]
            depth = res["depth_km"]
            ot = res["origin_time"]
            rms = res["rms"]
            erh = res["erh"]
            erz = res["erz"]
            qsd = res["quality"]
            ni = res["iterations"]

            self.lbl_lat.setText(f"<b>Latitude:</b> {lat:.4f} °")
            self.lbl_lon.setText(f"<b>Longitude:</b> {lon:.4f} °")
            self.lbl_depth.setText(f"<b>Depth:</b> {depth:.2f} km (ERZ: ±{erz:.2f} km)")
            self.lbl_time.setText(f"<b>Origin Time:</b> {ot.strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]} UTC")

            self.lbl_rms.setText(f"<b>RMS:</b> {rms:.3f} s")
            self.lbl_erh.setText(f"<b>ERH:</b> ±{erh:.2f} km")
            self.lbl_erz.setText(f"<b>ERZ:</b> ±{erz:.2f} km")
            self.lbl_quality.setText(f"<b>Quality (QSD):</b> {qsd} ({ni} iterations, {res['phases_used']} phases)")

            self.res_table.setRowCount(0)
            for r in res.get("residuals", []):
                row = self.res_table.rowCount()
                self.res_table.insertRow(row)

                sta = r.get("station", "")
                ph = r.get("phase", "")
                obs = r.get("observed_time")
                calc = r.get("calculated_time")
                res_sec = r.get("residual_sec")
                dist = r.get("distance_km", 0.0)
                az = r.get("azimuth_deg", 0.0)
                wt = r.get("weight", 0.0)

                obs_str = obs.strftime("%H:%M:%S.%f")[:-3] if obs else "--"
                calc_str = calc.strftime("%H:%M:%S.%f")[:-3] if calc else "--"
                res_str = f"{res_sec:+.3f}" if res_sec is not None else "--"
                dist_str = f"{dist:.2f}"
                az_str = f"{az:.1f}"
                wt_str = f"{wt:.2f}"

                self.res_table.setItem(row, 0, QTableWidgetItem(sta))
                self.res_table.setItem(row, 1, QTableWidgetItem(ph))
                self.res_table.setItem(row, 2, QTableWidgetItem(obs_str))
                self.res_table.setItem(row, 3, QTableWidgetItem(calc_str))

                res_item = QTableWidgetItem(res_str)
                if res_sec is not None and abs(res_sec) > 0.5:
                    res_item.setForeground(pg.mkColor("#e74c3c"))
                self.res_table.setItem(row, 4, res_item)

                self.res_table.setItem(row, 5, QTableWidgetItem(dist_str))
                self.res_table.setItem(row, 6, QTableWidgetItem(az_str))
                self.res_table.setItem(row, 7, QTableWidgetItem(wt_str))

            # Populate Residual Statistics Table
            residuals = res.get("residuals", [])
            stats = res.get("residuals_stats")
            if not stats and utils:
                stats = utils.calculate_residual_statistics(residuals)
                res["residuals_stats"] = stats
            self._populate_stats_table(stats)

            self.status_label.setText(
                f"Location completed successfully in {ni} iterations! RMS = {rms:.3f} s."
            )
            self.status_label.setStyleSheet("color: #27ae60; font-weight: bold;")
            self.btn_save_localized.setEnabled(True)
            self.btn_focmec.setEnabled(True)
            self.btn_res_plots.setEnabled(bool(residuals))
            self.btn_export_res.setEnabled(bool(residuals))
            self.btn_export_loc.setEnabled(True)

            # Update SAC headers (coordinates, depth, origin time, distance) and auto-sort waveforms by distance
            if self.parent and hasattr(self.parent, "original_stream") and self.parent.original_stream:
                streams_to_update = [self.parent.original_stream]
                if hasattr(self.parent, "base_stream") and self.parent.base_stream:
                    streams_to_update.append(self.parent.base_stream)

                for st_target in streams_to_update:
                    for tr in st_target:  # ty: ignore[not-iterable]
                        if not hasattr(tr.stats, "sac"):
                            tr.stats.sac = {}
                        sac = tr.stats.sac
                        sac["evla"] = float(lat)
                        sac["evlo"] = float(lon)
                        sac["evdp"] = float(depth)
                        b = float(sac.get("b", 0.0))
                        if b == -12345.0 or b is None:
                            b = 0.0
                        ref_start = tr.stats.starttime - b
                        sac["o"] = float(ot - ref_start)

                        stla = sac.get("stla")
                        stlo = sac.get("stlo")
                        if stla is not None and stlo is not None and stla != -12345.0 and stlo != -12345.0:
                            dist_m, az, baz = utils.gps2dist_azimuth(float(lat), float(lon), float(stla), float(stlo))
                            sac["dist"] = float(dist_m / 1000.0)
                            sac["az"] = float(az)
                            sac["baz"] = float(baz)
                            sac["gcarc"] = float(utils.locations2degrees(float(lat), float(lon), float(stla), float(stlo)))

                self.parent.original_stream = utils.reorder_stream_by_distance(self.parent.original_stream)  # ty: ignore[invalid-assignment]
                if hasattr(self.parent, "sort_sel"):
                    self.parent.sort_sel.blockSignals(True)  # ty: ignore[unresolved-attribute]
                    self.parent.sort_sel.setCurrentText("By Distance")  # ty: ignore[unresolved-attribute]
                    self.parent.sort_sel.blockSignals(False)  # ty: ignore[unresolved-attribute]

                # Theoretical arrivals of these traces are computed with the HYPO71
                # forward model (pick - theoretical == HYPO71 residual)
                self.parent._hypo71_location = res  # ty: ignore[invalid-assignment]
                utils.clear_taup_model_cache()

                if hasattr(self.parent, "show_theo") and not self.parent.show_theo.isChecked():  # ty: ignore[unresolved-attribute]
                    self.parent.show_theo.setChecked(True)  # ty: ignore[unresolved-attribute]

                self.parent._setup_after_load()  # ty: ignore[unresolved-attribute]

            if hasattr(self.parent, "_map_dialog") and self.parent._map_dialog:
                try:
                    self.parent._map_dialog.update_event_location(lat, lon, depth, ot)  # ty: ignore[unresolved-attribute]
                except Exception as e:  # noqa: BLE001
                    logger.debug(f"Could not update map event location: {e}")

            # Update GIS Seismic Catalog (.txt)
            try:
                cfg = getattr(self.parent, "config", {}) if self.parent else {}
                cat_path = utils.get_default_catalog_path(cfg)
                ev_id = getattr(self.parent, "current_event_id", None)
                if not ev_id:
                    ev_id = utils.get_or_create_event_id(
                        getattr(self.parent, "original_stream", None),
                        picks=getattr(self.parent, "picks", None),
                        hypocenter=res,
                    )
                    if self.parent:
                        self.parent.current_event_id = ev_id  # ty: ignore[invalid-assignment]

                vmod_name = utils.load_velocity_model().get("name", "1D Model")

                cat_event = {
                    "Event_ID": ev_id,
                    "Origin_Time_UTC": ot,
                    "Latitude": lat,
                    "Longitude": lon,
                    "Depth_km": depth,
                    "RMS_sec": rms,
                    "ERH_km": erh,
                    "ERZ_km": erz,
                    "Quality_Loc": qsd,
                    "Phases_Used": res.get("phases_used", 0),
                    "Stations_Used": len({r.get("station") for r in res.get("residuals", []) if r.get("station")}),
                    "Velocity_Model": vmod_name,
                }
                actual_cat_path = utils.update_seismic_catalog(cat_path, cat_event)
                self.status_label.setText(
                    f"Location completed ({qsd}, RMS={rms:.3f}s)! Catalog updated: {actual_cat_path.name}"
                )
            except Exception as e:  # noqa: BLE001
                logger.warning(f"Could not update seismic catalog: {e}")

        except Exception as exc:  # noqa: BLE001
            self.status_label.setText(f"Error: {exc}")
            self.status_label.setStyleSheet("color: #c0392b; font-weight: bold;")
            QMessageBox.critical(self, "Location Error", f"Failed to compute earthquake location:\n\n{exc}")

    def save_localized_files(self):
        """Save SAC files with relocated hypocenter into h71_localized/ directory."""
        if not self.results or not self.parent:
            return

        try:
            saved = utils.update_sac_headers_with_location(
                self.parent.original_stream,  # ty: ignore[unresolved-attribute]
                evla=self.results["latitude"],
                evlo=self.results["longitude"],
                depth_km=self.results["depth_km"],
                origin_time=self.results["origin_time"],
                suffix="_hypo71",
                picks=getattr(self.parent, "picks", None),
            )
            if saved:
                save_dir = saved[0].parent
                # Export residuals CSV and summary TXT into h71_localized/
                residuals = self.results.get("residuals", [])
                if residuals and utils:
                    model_name = self.results.get("velocity_model_name", "1D Model")
                    stats = self.results.get("residuals_stats")
                    try:
                        utils.export_residuals_to_csv(residuals, save_dir / "residuals.csv", hypocenter=self.results, model_name=model_name)
                        utils.export_residuals_summary(stats or residuals, save_dir / "residuals_summary.txt", model_name=model_name, hypocenter=self.results)
                    except Exception as exc:
                        logger.warning(f"Could not auto-save residuals files in {save_dir}: {exc}")
                report_note = f"Location report saved as {self.LOCATION_REPORT_NAME}."
                try:
                    self._write_location_report(save_dir / self.LOCATION_REPORT_NAME)
                except Exception as exc:  # noqa: BLE001
                    logger.warning(f"Could not auto-save location report in {save_dir}: {exc}")
                    report_note = f"WARNING: location report not saved ({exc})."

                QMessageBox.information(
                    self,
                    "Files Saved",
                    f"Successfully saved {len(saved)} relocated SAC files in:\n{save_dir}\n\n"
                    f"Also saved residuals.csv and residuals_summary.txt.\n{report_note}\n"
                    f"Original files were NOT modified."
                )
            else:
                QMessageBox.warning(
                    self,
                    "No Files Saved",
                    "No file paths associated with current stream traces."
                )
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "Save Error", f"Error saving relocated files:\n\n{e}")

    def apply_to_memory(self):
        """Apply relocated hypocenter to in-memory traces and refresh theoretical arrival lines."""
        if not self.results or not self.parent:
            return

        try:
            evla = self.results["latitude"]
            evlo = self.results["longitude"]
            depth_km = self.results["depth_km"]
            origin_time = self.results["origin_time"]

            for st in (self.parent.original_stream, getattr(self.parent, "base_stream", None), getattr(self.parent, "stream", None)):  # ty: ignore[unresolved-attribute]
                if not st:
                    continue
                for tr in st:
                    if not hasattr(tr.stats, "sac"):
                        tr.stats.sac = {}
                    sac = tr.stats.sac
                    sac["evla"] = float(evla)
                    sac["evlo"] = float(evlo)
                    sac["evdp"] = float(depth_km)

                    b = float(sac.get("b", 0.0))
                    if b == -12345.0:
                        b = 0.0
                    ref_start = tr.stats.starttime - b
                    sac["o"] = float(origin_time - ref_start)

                    stla = sac.get("stla")
                    stlo = sac.get("stlo")
                    if (
                        stla is not None
                        and stlo is not None
                        and stla != -12345.0
                        and stlo != -12345.0
                    ):
                        dist_m, az, baz = utils.gps2dist_azimuth(float(evla), float(evlo), float(stla), float(stlo))
                        sac["dist"] = float(dist_m / 1000.0)
                        sac["az"] = float(az)
                        sac["baz"] = float(baz)
                        sac["gcarc"] = float(utils.locations2degrees(float(evla), float(evlo), float(stla), float(stlo)))

            # Theoretical arrivals of these traces are computed with the HYPO71
            # forward model (pick - theoretical == HYPO71 residual)
            self.parent._hypo71_location = self.results  # ty: ignore[invalid-assignment]
            utils.clear_taup_model_cache()

            if hasattr(self.parent, "show_theo") and not self.parent.show_theo.isChecked():  # ty: ignore[unresolved-attribute]
                self.parent.show_theo.setChecked(True)  # ty: ignore[unresolved-attribute]

            if hasattr(self.parent, "_map_dialog") and self.parent._map_dialog:
                try:
                    self.parent._map_dialog.update_event_location(evla, evlo, depth_km, origin_time)  # ty: ignore[unresolved-attribute]
                except Exception as e:  # noqa: BLE001
                    logger.debug(f"Could not update map event location: {e}")

            # Automatically sort waveforms by distance
            self.parent.original_stream = utils.reorder_stream_by_distance(self.parent.original_stream)  # ty: ignore[invalid-assignment, unresolved-attribute]
            if hasattr(self.parent, "sort_sel"):
                self.parent.sort_sel.blockSignals(True)  # ty: ignore[unresolved-attribute]
                self.parent.sort_sel.setCurrentText("By Distance")  # ty: ignore[unresolved-attribute]
                self.parent.sort_sel.blockSignals(False)  # ty: ignore[unresolved-attribute]
            self.parent._setup_after_load()  # ty: ignore[unresolved-attribute]

            self.parent.update_plots()  # ty: ignore[unresolved-attribute]
            QMessageBox.information(
                self,
                "Applied to Memory",
                "Relocated hypocenter applied to in-memory traces.\n"
                "Traces have been sorted by epicentral distance and theoretical arrivals are displayed."
            )
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "Apply Error", f"Error applying hypocenter to memory:\n\n{e}")


class DocumentationViewerDialog(QDialog):
    """
    In-app markdown documentation viewer allowing users to browse, navigate,
    and search through all PyPicker documentation files directly inside the application.
    """
    def __init__(self, parent=None, initial_doc="README.md"):
        super().__init__(parent)
        self.setWindowTitle("PyPicker - Documentation Viewer")
        theme_mode = getattr(parent, "current_theme_mode", None) or (parent.theme_sel.currentText() if parent and hasattr(parent, "theme_sel") else "System")
        self.setWindowIcon(utils.get_app_icon(theme_mode))
        self.resize(1020, 740)
        self.doc_dir = utils.get_doc_dir()
        self.history = []
        self.history_idx = -1
        self._navigating_history = False

        self.docs_map = [
            ("1. Overview", "README.md"),
            ("2. Installation Guide", "installation.md"),
            ("3. Configuration & Preferences", "configuration.md"),
            ("4. Waveform Analysis", "waveform_analysis.md"),
            ("5. Arrival Picking Guide", "picking_guide.md"),
            ("6. Plugin Architecture", "plugin_system.md"),
            ("7. Hypocentral Location (Hypo71)", "hypo71_localization.md"),
            ("8. Focal Mechanism (FOCMEC)", "focmec_focal_mechanism.md"),
            ("9. Geographic Map & Stations", "geographic_map.md"),
            ("10. SAC Header", "sac_header.md"),
            ("11. Wadati Analysis", "wadati_analysis.md"),
            ("12. Window Spectrum", "window_spectrum.md"),
            ("13. Building & Releases", "building_and_release.md"),
        ]

        self.init_ui()

        # Configure search paths so relative image paths resolve properly
        paths = [str(self.doc_dir.resolve()), str(self.doc_dir.parent.resolve())]
        icon_dir = utils.get_icon_dir()
        if icon_dir.exists():
            paths.append(str(icon_dir.resolve()))
        self.browser.setSearchPaths(paths)

        self.load_doc(initial_doc)

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(8, 8, 8, 8)
        main_layout.setSpacing(6)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Left Panel: Document Index
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(4)

        lbl_index = QLabel("<b>Documentation Index</b>")
        left_layout.addWidget(lbl_index)

        self.doc_list = QListWidget()
        for title, filename in self.docs_map:
            item = QListWidgetItem(title)
            item.setData(Qt.ItemDataRole.UserRole, filename)
            self.doc_list.addItem(item)

        self.doc_list.currentItemChanged.connect(self._on_item_changed)
        left_layout.addWidget(self.doc_list)
        left_widget.setMaximumWidth(280)
        left_widget.setMinimumWidth(200)

        # Right Panel: Viewer & Controls
        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(6)

        # Top Control Bar
        bar = QHBoxLayout()
        bar.setSpacing(6)

        self.btn_back = QPushButton("◀ Back")
        self.btn_back.setEnabled(False)
        self.btn_back.clicked.connect(self.navigate_back)
        bar.addWidget(self.btn_back)

        self.btn_forward = QPushButton("Forward ▶")
        self.btn_forward.setEnabled(False)
        self.btn_forward.clicked.connect(self.navigate_forward)
        bar.addWidget(self.btn_forward)

        bar.addSpacing(10)
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Find in document...")
        self.search_input.returnPressed.connect(self.search_text)
        bar.addWidget(self.search_input)

        self.btn_search = QPushButton("Find")
        self.btn_search.clicked.connect(self.search_text)
        bar.addWidget(self.btn_search)

        bar.addSpacing(10)
        self.btn_zoom_in = QPushButton("A+")
        self.btn_zoom_in.setToolTip("Increase font size")
        self.btn_zoom_in.clicked.connect(lambda: self.browser.zoomIn(1))
        bar.addWidget(self.btn_zoom_in)

        self.btn_zoom_out = QPushButton("A-")
        self.btn_zoom_out.setToolTip("Decrease font size")
        self.btn_zoom_out.clicked.connect(lambda: self.browser.zoomOut(1))
        bar.addWidget(self.btn_zoom_out)

        self.btn_external = QPushButton("Open locally")
        self.btn_external.setToolTip("Open currently displayed document in local default software")
        self.btn_external.clicked.connect(self.open_in_browser)
        bar.addWidget(self.btn_external)

        right_layout.addLayout(bar)

        # Markdown Browser
        self.browser = QTextBrowser()
        self.browser.setOpenLinks(False)
        self.browser.anchorClicked.connect(self._on_anchor_clicked)
        self.browser.setStyleSheet("""
            QTextBrowser {
                padding: 12px;
                selection-background-color: #2746ae;
                selection-color: white;
            }
        """)
        right_layout.addWidget(self.browser, stretch=1)

        splitter.addWidget(left_widget)
        splitter.addWidget(right_widget)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)

        main_layout.addWidget(splitter)

    def load_doc(self, filename):
        file_path = self.doc_dir / filename
        if not file_path.exists():
            file_path = Path("doc") / filename
        if not file_path.exists():
            self.browser.setHtml(f"<h3>Document not found</h3><p>{file_path}</p>")
            return

        try:
            content = file_path.read_text(encoding="utf-8")
            self.current_filename = filename
            self.current_path = file_path

            # Clean and normalize Markdown for Qt's QTextBrowser renderer:
            # 1. Convert <picture> tags to markdown images
            content = re.sub(
                r'<picture>[\s\S]*?<img\s+src=[\"\']([^\"\']+)[\"\'][^>]*>[\s\S]*?</picture>',
                r'![\1](\1)',
                content
            )
            # 2. Convert raw <img src="..."> tags to standard markdown ![]()
            def _repl_img(match):
                tag = match.group(0)
                src_m = re.search(r'src=[\"\']([^\"\']+)[\"\']', tag)
                alt_m = re.search(r'alt=[\"\']([^\"\']+)[\"\']', tag)
                src = src_m.group(1) if src_m else ''
                alt = alt_m.group(1) if alt_m else ''
                return f'![{alt}]({src})'
            content = re.sub(r'<img\s+[^>]*>', _repl_img, content)

            # 3. Strip HTML layout tags that break Qt markdown parsing
            content = re.sub(r'</?(?:p|div|span|center|picture|source)[^>]*>', '', content)
            # 4. Remove standalone unrendered <a href=...><img ...></a>
            content = re.sub(r'<a\s+href=[\"\'][^\"\']*[\"\']>\s*(!\[[^\]]*\]\([^\)]+\))\s*</a>', r'\1', content)

            self.browser.setMarkdown(content)
            self._scale_document_images()

            # Update selected item in doc_list without triggering signal recursion
            self.doc_list.blockSignals(True)
            for i in range(self.doc_list.count()):
                item = self.doc_list.item(i)
                if item.data(Qt.ItemDataRole.UserRole) == filename:  # ty: ignore[unresolved-attribute]
                    self.doc_list.setCurrentItem(item)
                    break
            self.doc_list.blockSignals(False)

            if not self._navigating_history:
                if self.history_idx < len(self.history) - 1:
                    self.history = self.history[:self.history_idx + 1]
                self.history.append(filename)
                self.history_idx = len(self.history) - 1

            self._update_history_buttons()

        except Exception as e:  # noqa: BLE001
            self.browser.setHtml(f"<h3>Error loading document</h3><p>{e}</p>")

    def _scale_document_images(self, max_width=720):
        """Fit oversized embedded images within the readable viewing area of the text browser."""
        doc = self.browser.document()
        cursor = QTextCursor(doc)
        while not cursor.atEnd():
            cursor.movePosition(QTextCursor.MoveOperation.NextCharacter, QTextCursor.MoveMode.KeepAnchor)
            fmt = cursor.charFormat()
            if fmt.isImageFormat():
                img_fmt = fmt.toImageFormat()
                name = img_fmt.name()
                img_var = doc.resource(QTextDocument.ResourceType.ImageResource, QUrl(name))  # ty: ignore[unresolved-attribute]
                if img_var is not None and not img_var.isNull():
                    orig_w = img_var.width()
                    orig_h = img_var.height()
                    target_max = 240 if "logo" in name.lower() else max_width
                    if orig_w > target_max:
                        ratio = target_max / float(orig_w)
                        img_fmt.setWidth(target_max)
                        img_fmt.setHeight(orig_h * ratio)
                        cursor.setCharFormat(img_fmt)
            cursor.clearSelection()

    def _on_item_changed(self, current, previous):
        if current:
            filename = current.data(Qt.ItemDataRole.UserRole)
            if filename:
                self.load_doc(filename)

    def _on_anchor_clicked(self, url):
        url_str = url.toString()
        if url.scheme() in ("http", "https"):
            QDesktopServices.openUrl(url)
            return

        # Handle local links
        clean = url_str.lstrip("./")
        anchor = None
        if "#" in clean:
            parts = clean.split("#", 1)
            clean, anchor = parts[0], parts[1]

        # Check if link points to a media/video file or file in filesystem
        local_cand = (self.doc_dir / clean) if (self.doc_dir / clean).exists() else (Path(clean) if Path(clean).exists() else None)
        if local_cand and local_cand.suffix.lower() in (".mp4", ".mkv", ".avi", ".mov", ".gif", ".png", ".jpg", ".pdf"):
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(local_cand.resolve())))
            return

        target_file = clean if clean.endswith(".md") else f"{clean}.md" if clean else self.current_filename
        if target_file and (self.doc_dir / target_file).exists():
            self.load_doc(target_file)
            if anchor:
                self.browser.scrollToAnchor(anchor)
        elif anchor:
            self.browser.scrollToAnchor(anchor)
        else:
            QDesktopServices.openUrl(url)

    def navigate_back(self):
        if self.history_idx > 0:
            self.history_idx -= 1
            self._navigating_history = True
            self.load_doc(self.history[self.history_idx])
            self._navigating_history = False
            self._update_history_buttons()

    def navigate_forward(self):
        if self.history_idx < len(self.history) - 1:
            self.history_idx += 1
            self._navigating_history = True
            self.load_doc(self.history[self.history_idx])
            self._navigating_history = False
            self._update_history_buttons()

    def _update_history_buttons(self):
        self.btn_back.setEnabled(self.history_idx > 0)
        self.btn_forward.setEnabled(self.history_idx < len(self.history) - 1)

    def search_text(self):
        query = self.search_input.text().strip()
        if not query:
            return
        found = self.browser.find(query)
        if not found:
            # Wrap around to start of document
            cursor = self.browser.textCursor()
            cursor.movePosition(cursor.MoveOperation.Start)
            self.browser.setTextCursor(cursor)
            self.browser.find(query)

    def open_in_browser(self):
        if hasattr(self, "current_path") and self.current_path.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.current_path)))


class SeismicPickerQT(QMainWindow):
    def __init__(self, stream=None):
        super().__init__()
        self.config = utils.load_config()
        self.setWindowTitle("PyPicker - Seismic Waveform Analyzer")
        self.current_theme_mode = "dark" if utils.detect_system_dark_mode() is not False else "light"
        self.setWindowIcon(utils.get_app_icon(self.current_theme_mode))
        self.setMinimumSize(800, 500)
        screen = QApplication.primaryScreen()
        if screen:
            geom = screen.availableGeometry()
            self.resize(min(1200, geom.width() - 50), min(850, geom.height() - 50))
        else:
            self.resize(1200, 800)

        # Data initialization
        if stream:
            self.base_stream = stream.copy()
            self.original_stream = utils.reorder_stream_by_name(stream)
        else:
            self.original_stream = Stream()
            self.base_stream = Stream()
        self.picks = []
        self.plots = []
        self._spec_sel = None  # window selection for the window-spectrum plugin
        self._spectrum_dialog = None
        self.stations = []
        self.current_event_id = None
        self._scalo_cache = {}
        self._x_refs = {}  # panel time zero per trace when "Align traces" is on (_time_refs)
        self._proc_cache = {}
        self._theo_cache = None
        self._hypo71_location = None
        self._station_event_cache = {}
        self._station_order_cache = {}
        self._trace_event_key_lookup = {}
        self._picks_by_event_key = {}
        self._preferred_channel_group = None
        self._preferred_event_key = None

        self._filter_timer = QTimer(self)
        self._filter_timer.setSingleShot(True)
        self._filter_timer.setInterval(250)
        self._filter_timer.timeout.connect(self._on_filter_timer_timeout)

        # Picking state
        self.active_pick_items = None  # The visual LinearRegionItem
        self._active_pick_target_plot = None
        self._active_pick_abs_time = None
        self.pick_start_point = None  # Mouse coordinate (px)
        self.current_picking_data = None
        self.last_mouse_pos = None    # Last mouse scene position

        self.init_ui()
        self._install_drop_filters()
        self.setup_shortcuts()
        self.update_shortcuts_reminder()
        self.apply_theme(self.theme_sel.currentText())

        if self.original_stream:
            self._setup_after_load()

    def init_ui(self):
        """Initialize the layout, sidebars, and main plotting area."""
        # --- MENU BAR ---
        menubar = self.menuBar()

        # File Menu
        file_menu = menubar.addMenu("&File")  # ty: ignore[unresolved-attribute]
        act_open = file_menu.addAction("&Open Waveforms...")  # ty: ignore[unresolved-attribute]
        act_open.triggered.connect(self.open_files)  # ty: ignore[unresolved-attribute]
        act_save_sac = file_menu.addAction("&Save SAC...")  # ty: ignore[unresolved-attribute]
        act_save_sac.triggered.connect(self.save_to_sac)  # ty: ignore[unresolved-attribute]
        act_import_picks = file_menu.addAction("&Import Picks...")  # ty: ignore[unresolved-attribute]
        act_import_picks.triggered.connect(self.import_picks)  # ty: ignore[unresolved-attribute]
        act_export_picks = file_menu.addAction("&Export Picks...")  # ty: ignore[unresolved-attribute]
        act_export_picks.triggered.connect(self.export_picks)  # ty: ignore[unresolved-attribute]
        file_menu.addSeparator()  # ty: ignore[unresolved-attribute]
        act_exit = file_menu.addAction("E&xit")  # ty: ignore[unresolved-attribute]
        act_exit.triggered.connect(self.close)  # ty: ignore[unresolved-attribute]

        # Plugins Menu
        plugins_menu = menubar.addMenu("&Plugins")  # ty: ignore[unresolved-attribute]
        loc_key = self.config.get("shortcuts", {}).get("localize", "L")
        act_loc = plugins_menu.addAction(f"&Localize with Hypo71 ({loc_key})")  # ty: ignore[unresolved-attribute]
        act_loc.triggered.connect(self.open_hypo71_dialog)  # ty: ignore[unresolved-attribute]

        focmec_key = self.config.get("shortcuts", {}).get("focmec", "K")
        act_focmec = plugins_menu.addAction(f"&Focal Mechanism (FOCMEC) ({focmec_key})")  # ty: ignore[unresolved-attribute]
        act_focmec.triggered.connect(self.open_focmec_dialog)  # ty: ignore[unresolved-attribute]

        map_key = self.config.get("shortcuts", {}).get("open_map", "M")
        act_map = plugins_menu.addAction(f"&Geographic Map ({map_key})")  # ty: ignore[unresolved-attribute]
        act_map.triggered.connect(self.open_map_window)  # ty: ignore[unresolved-attribute]

        sac_key = self.config.get("shortcuts", {}).get("open_header", "H")
        act_sac = plugins_menu.addAction(f"&SAC Header Viewer ({sac_key})")  # ty: ignore[unresolved-attribute]
        act_sac.triggered.connect(self.open_sac_header_dialog)  # ty: ignore[unresolved-attribute]

        wadati_key = self.config.get("shortcuts", {}).get("open_wadati", "W")
        act_wadati = plugins_menu.addAction(f"&Wadati Analysis ({wadati_key})")  # ty: ignore[unresolved-attribute]
        act_wadati.triggered.connect(self.open_wadati_dialog)  # ty: ignore[unresolved-attribute]

        spec_key = self.config.get("shortcuts", {}).get("spectrum_window", "S")
        act_spec = plugins_menu.addAction(f"Window &Spectrum ({spec_key})")  # ty: ignore[unresolved-attribute]
        act_spec.triggered.connect(self.start_spectrum_window_selection)  # ty: ignore[unresolved-attribute]

        act_residuals = plugins_menu.addAction("&Residual Diagnostics...")  # ty: ignore[unresolved-attribute]
        act_residuals.triggered.connect(self.open_residuals_window)  # ty: ignore[unresolved-attribute]

        plugins_menu.addSeparator()  # ty: ignore[unresolved-attribute]
        act_open_plugins = plugins_menu.addAction("Open &Plugins Folder")  # ty: ignore[unresolved-attribute]
        act_open_plugins.triggered.connect(self.open_plugins_folder)  # ty: ignore[unresolved-attribute]
        act_open_config = plugins_menu.addAction("Open &Configuration Folder")  # ty: ignore[unresolved-attribute]
        act_open_config.triggered.connect(self.open_config_folder)  # ty: ignore[unresolved-attribute]

        act_edit_model = plugins_menu.addAction("&Edit Velocity Model")  # ty: ignore[unresolved-attribute]
        act_edit_model.triggered.connect(self.open_velocity_model_file)  # ty: ignore[unresolved-attribute]

        plugins_menu.addSeparator()  # ty: ignore[unresolved-attribute]
        act_open_cat = plugins_menu.addAction("Open Seismic &Catalog (.txt)")  # ty: ignore[unresolved-attribute]
        act_open_cat.triggered.connect(self.open_seismic_catalog)  # ty: ignore[unresolved-attribute]

        # Help Menu
        help_menu = menubar.addMenu("&Help")  # ty: ignore[unresolved-attribute]
        doc_key = self.config.get("shortcuts", {}).get("help_doc", "F1")
        act_doc = help_menu.addAction(f"&Documentation ({doc_key})")  # ty: ignore[unresolved-attribute]
        act_doc.triggered.connect(lambda: self.open_documentation_viewer("README.md"))  # ty: ignore[unresolved-attribute]
        help_menu.addSeparator()  # ty: ignore[unresolved-attribute]
        act_about = help_menu.addAction("&About PyPicker...")  # ty: ignore[unresolved-attribute]
        act_about.triggered.connect(self.show_about_dialog)  # ty: ignore[unresolved-attribute]

        main_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.setCentralWidget(main_splitter)

        # --- LEFT SIDEBAR: Navigation & Display ---
        left_group = QGroupBox()
        left_group.setMinimumWidth(240)
        left_sidebar = QVBoxLayout()

        self.btn_open = QPushButton("Open Waveforms")
        self.btn_open.clicked.connect(self.open_files)
        self.btn_open.setStyleSheet(
            "font-weight: bold; background-color: #2746ae; color: white;"
        )

        self.btn_clear = QPushButton("Clear All Data")
        self.btn_clear.clicked.connect(self.clear_all_data)
        self.btn_clear.setStyleSheet(
            "font-weight: bold; background-color: #2746ae; color: white;"
        )

        left_sidebar.addWidget(self.btn_open)
        left_sidebar.addWidget(self.btn_clear)
        left_sidebar.addWidget(QLabel("<b>View Mode:</b>"))

        self.view_mode = QComboBox()
        self.view_mode.addItems(["Single Station", "All Stations", "Focus Mode"])
        left_sidebar.addWidget(self.view_mode)

        # Station selection controls
        left_sidebar.addWidget(QLabel("<b>Station:</b>"))
        sta_layout = QHBoxLayout()
        self.sta_sel = QComboBox()
        self.group_sel = QComboBox()
        self.group_sel.setToolTip("Select channel group or event for current station")
        self.group_sel.setVisible(False)
        self.comp_sel = QComboBox()
        self.comp_sel.setToolTip("Component shown in All Stations and Focus Mode")
        self.comp_sel.setVisible(False)
        self.sta_count_label = QLabel("0/0")
        self.sta_count_label.setStyleSheet("font-weight: bold; color: #2746ae;")

        self.btn_remove_sta = QPushButton("Del")
        self.btn_remove_sta.setFixedWidth(30)
        self.btn_remove_sta.setStyleSheet("background-color: #a2292b; color: white;")
        self.btn_remove_sta.clicked.connect(self.remove_current_station)

        sta_layout.addWidget(self.sta_sel, 1)
        sta_layout.addWidget(self.group_sel, 1)
        sta_layout.addWidget(self.comp_sel, 1)
        sta_layout.addWidget(self.sta_count_label)
        sta_layout.addWidget(self.btn_remove_sta)
        left_sidebar.addLayout(sta_layout)

        nav_layout = QHBoxLayout()
        self.btn_prev = QPushButton(" < ")
        self.btn_next = QPushButton(" > ")
        self.btn_prev.clicked.connect(self.prev_station)
        self.btn_next.clicked.connect(self.next_station)
        nav_layout.addWidget(self.btn_prev)
        nav_layout.addWidget(self.btn_next)
        left_sidebar.addLayout(nav_layout)

        # Plot settings
        self.view_wave = QRadioButton("Waveform")
        self.view_spec = QRadioButton("Spectrum")
        self.view_wave.setChecked(True)
        left_sidebar.addWidget(self.view_wave)
        left_sidebar.addWidget(self.view_spec)

        left_sidebar.addWidget(QLabel("<b>Spectrum Scale:</b>"))
        self.spec_scale = QComboBox()
        self.spec_scale.addItems(["Lin-Lin", "Log-Lin", "Lin-Log", "Log-Log"])
        left_sidebar.addWidget(self.spec_scale)

        left_sidebar.addWidget(QLabel("<b>Scalogram duration:</b>"))
        self.scalo_duration = QDoubleSpinBox()
        self.scalo_duration.setRange(0.1, 10.0)
        self.scalo_duration.setDecimals(1)
        self.scalo_duration.setSingleStep(0.1)
        self.scalo_duration.setValue(self.config.get("defaults", {}).get("scalogram_duration", 1.0))
        self.scalo_duration.setKeyboardTracking(False)
        self.scalo_duration.setEnabled(False)
        left_sidebar.addWidget(self.scalo_duration)

        left_sidebar.addWidget(QLabel("<b>Color Mode:</b>"))
        self.color_mode = QComboBox()
        self.color_mode.addItems(["Channel-based", "Uniform"])
        left_sidebar.addWidget(self.color_mode)

        left_sidebar.addWidget(QLabel("<b>Theme:</b>"))
        self.theme_sel = QComboBox()
        self.theme_sel.addItems(["System", "Dark", "Light"])
        left_sidebar.addWidget(self.theme_sel)

        self.btn_reset = QPushButton("Reset Zoom")
        self.btn_reset.clicked.connect(self.reset_view)
        self.btn_reset.setStyleSheet(
            "font-weight: bold; background-color: #2746ae; color: white;"
        )
        left_sidebar.addWidget(self.btn_reset)

        # Phase Time Differences Panel
        diff_group = QGroupBox("Phase Differences (Δt)")
        diff_layout = QVBoxLayout()
        diff_layout.setContentsMargins(4, 6, 4, 6)
        diff_layout.setSpacing(4)

        self.diff_mode_sel = QComboBox()
        self.diff_mode_sel.addItems([
            "By Station (S - P)",
            "Network Summary",
            "All Pairs (Network)",
        ])
        self.diff_mode_sel.currentIndexChanged.connect(self.update_phase_differences)
        diff_layout.addWidget(self.diff_mode_sel)

        self.phase_diff_text = QTextBrowser()
        self.phase_diff_text.setReadOnly(True)
        self.phase_diff_text.setMinimumHeight(130)
        self.phase_diff_text.setPlaceholderText("No picks available.")
        diff_layout.addWidget(self.phase_diff_text)

        diff_group.setLayout(diff_layout)
        left_sidebar.addWidget(diff_group)

        left_sidebar.addStretch()

        left_sidebar.addWidget(QLabel("<b>Sort Stations:</b>"))
        self.sort_sel = QComboBox()
        self.sort_sel.addItems(["Original", "Alphabetical", "By Distance", "By Arrival"])
        self.sort_sel.setCurrentText("Alphabetical")
        self.sort_sel.currentIndexChanged.connect(self.sort_stations)
        left_sidebar.addWidget(self.sort_sel)

        self.btn_import_picks = QPushButton("Import Picks")
        self.btn_import_picks.clicked.connect(self.import_picks)
        self.btn_import_picks.setStyleSheet(
            "font-weight: bold; background-color: #2746ae; color: white;"
        )
        
        self.btn_export_picks = QPushButton("Export Picks")
        self.btn_export_picks.clicked.connect(self.export_picks)
        self.btn_export_picks.setStyleSheet(
            "font-weight: bold; background-color: #2746ae; color: white;"
        )

        left_sidebar.addWidget(self.btn_import_picks)
        left_sidebar.addWidget(self.btn_export_picks)

        self.btn_save_sac = QPushButton("Save as SAC")
        self.btn_save_sac.clicked.connect(self.save_to_sac)
        self.btn_save_sac.setStyleSheet(
            "font-weight: bold; background-color: #2746ae; color: white;"
        )
        
        left_sidebar.addWidget(self.btn_save_sac)
        left_group.setLayout(left_sidebar)

        # --- RIGHT SIDEBAR: Processing & Picking ---
        right_group = QGroupBox()
        right_group.setMinimumWidth(200)
        right_sidebar = QVBoxLayout()

        right_sidebar.addWidget(QLabel("<b>Correction:</b>"))
        self.rmmean = QCheckBox("Remove mean")
        self.detrend = QCheckBox("Remove trend")
        self.normalize = QCheckBox("Normalize waveform")
        right_sidebar.addWidget(self.rmmean)
        right_sidebar.addWidget(self.detrend)
        right_sidebar.addWidget(self.normalize)
        self.align_traces = QCheckBox("Align traces")
        self.align_traces.setToolTip(
            "Common time axis: traces starting at different times are shifted to their absolute time"
        )
        self.align_traces.setChecked(self.config.get("defaults", {}).get("align_traces", False))
        right_sidebar.addWidget(self.align_traces)

        right_sidebar.addWidget(QLabel("<b>Filter:</b>"))
        self.filt_sel = QComboBox()
        self.filt_sel.addItems(
            ["None", "HighPass (f1)", "LowPass (f2)", "BandPass (f1/f2)"]
        )
        right_sidebar.addWidget(self.filt_sel)

        right_sidebar.addWidget(QLabel("<b>Freqs (Hz):</b>"))
        self.f_low = QDoubleSpinBox()
        self.f_low.setRange(0.01, 200)
        self.f_low.setValue(1.0)
        self.f_low.setKeyboardTracking(False)
        self.f_high = QDoubleSpinBox()
        self.f_high.setRange(0.01, 200)
        self.f_high.setValue(20.0)
        self.f_high.setKeyboardTracking(False)
        right_sidebar.addWidget(self.f_low)
        right_sidebar.addWidget(self.f_high)

        right_sidebar.addWidget(QLabel("<b>Phase:</b>"))
        self.ph_sel = QComboBox()
        self.ph_sel.addItems(["P", "S", "Custom"])
        self.ph_custom = QLineEdit()
        self.ph_custom.setPlaceholderText("Enter custom phase...")
        right_sidebar.addWidget(self.ph_sel)
        right_sidebar.addWidget(self.ph_custom)

        right_sidebar.addWidget(QLabel("<b>Polarity:</b>"))
        self.polarity_sel = QComboBox()
        self.polarity_sel.addItems(["undecidable", "positive", "negative"])
        right_sidebar.addWidget(self.polarity_sel)

        right_sidebar.addWidget(QLabel("<b>Onset:</b>"))
        self.onset_sel = QComboBox()
        self.onset_sel.addItems(["Unknown", "Emergent", "Impulsive"])
        right_sidebar.addWidget(self.onset_sel)

        right_sidebar.addWidget(QLabel("<b>Picking Mode:</b>"))
        self.picking_mode_sel = QComboBox()
        self.picking_mode_sel.addItems(["Sidebar", "Popup"])
        default_mode = self.config.get("defaults", {}).get("picking_mode", "Popup")
        self.picking_mode_sel.setCurrentText(default_mode)
        right_sidebar.addWidget(self.picking_mode_sel)

        right_sidebar.addWidget(QLabel("<b>Display:</b>"))
        self.show_picks = QCheckBox("Show Picks")
        default_show_picks = self.config.get("defaults", {}).get("show_picks", True)
        self.show_picks.setChecked(default_show_picks)
        self.show_picks.stateChanged.connect(self.update_pick_overlays)
        right_sidebar.addWidget(self.show_picks)
        self.show_theo = QCheckBox("Show Arrivals")
        default_theo = self.config.get("defaults", {}).get("show_theoretical_arrivals", False)
        self.show_theo.setChecked(default_theo)
        right_sidebar.addWidget(self.show_theo)

        right_sidebar.addStretch()

        # Configuration button
        self.btn_open_config = QPushButton("Open Configuration")
        self.btn_open_config.clicked.connect(self.open_config_folder)
        self.btn_open_config.setStyleSheet(
            "font-weight: bold; background-color: #2746ae; color: white;"
        )

        right_sidebar.addWidget(self.btn_open_config)
        # Shortcuts reminder card
        sc_group = QGroupBox("Shortcuts")
        sc_layout = QVBoxLayout()
        self.shortcuts_label = QLabel()
        self.shortcuts_label.setWordWrap(True)
        self.shortcuts_label.setTextFormat(Qt.TextFormat.RichText)
        sc_layout.addWidget(self.shortcuts_label)
        sc_group.setLayout(sc_layout)

        right_sidebar.addWidget(sc_group)
        right_group.setLayout(right_sidebar)

        # --- MAIN AREA: Graphics & Table (Vertical Splitter) ---
        center_splitter = QSplitter(Qt.Orientation.Vertical)
        center_splitter.setChildrenCollapsible(False)

        self.scroll = QScrollArea()  # ty: ignore[invalid-assignment]
        self.scroll.setWidgetResizable(True)
        self.scroll.setMinimumHeight(180)
        self.win = pg.GraphicsLayoutWidget()
        self.scroll.setWidget(self.win)
        center_splitter.addWidget(self.scroll)

        self.table = QTableWidget(0, 9)
        self.table.setMinimumHeight(80)
        self.table.setHorizontalHeaderLabels(
            ["Sta", "Cha", "Phase", "Date", "Time", "Unc (s)", "Polarity", "Onset", "Action"]
        )
        self.table.setSortingEnabled(True)
        self.table.horizontalHeader().setSectionResizeMode(  # ty: ignore[unresolved-attribute]
            QHeaderView.ResizeMode.Stretch
        )
        center_splitter.addWidget(self.table)
        center_splitter.setStretchFactor(0, 4)
        center_splitter.setStretchFactor(1, 1)
        center_splitter.setSizes([600, 180])

        # Wrap sidebars in QScrollArea so vertical minimum size hint doesn't lock window height on GNOME
        left_scroll = QScrollArea()
        left_scroll.setWidgetResizable(True)
        left_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        left_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        left_scroll.setWidget(left_group)
        left_scroll.setMinimumWidth(220)

        right_scroll = QScrollArea()
        right_scroll.setWidgetResizable(True)
        right_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        right_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        right_scroll.setWidget(right_group)
        right_scroll.setMinimumWidth(220)

        main_splitter.addWidget(left_scroll)
        main_splitter.addWidget(center_splitter)
        main_splitter.addWidget(right_scroll)
        main_splitter.setCollapsible(0, False)  # left_scroll
        main_splitter.setCollapsible(1, False)  # center_splitter
        main_splitter.setCollapsible(2, False)  # right_scroll
        main_splitter.setSizes([250, 800, 250])

        # Signal connections
        self._connect_signals()

    def open_config_folder(self):
        utils.sync_configuration()
        folder = utils.get_config_dir()
        if not utils.open_path_in_system(folder):
            QMessageBox.warning(
                self,
                "Configuration Folder",
                f"Unable to open the configuration folder automatically:\n{folder}",
            )

    def _connect_signals(self):
        """Register events and UI updates."""
        self.view_mode.currentIndexChanged.connect(self._on_view_mode_changed)
        self.sta_sel.currentIndexChanged.connect(self._on_station_changed)
        self.group_sel.currentIndexChanged.connect(self._on_group_changed)
        self.comp_sel.currentIndexChanged.connect(
            lambda: self.update_plots(reset_zoom=True)
        )
        self.view_wave.toggled.connect(lambda: self.update_plots(reset_zoom=True))
        self.spec_scale.currentIndexChanged.connect(self.update_plots)
        self.color_mode.currentIndexChanged.connect(self.update_plots)
        self.rmmean.stateChanged.connect(self._on_filter_changed)
        self.detrend.stateChanged.connect(self._on_filter_changed)
        self.normalize.stateChanged.connect(self._on_filter_changed)
        self.align_traces.stateChanged.connect(lambda: self.update_plots(reset_zoom=True))
        self.filt_sel.currentIndexChanged.connect(self._on_filter_changed)
        self.f_low.valueChanged.connect(self._on_freq_changed)
        self.f_high.valueChanged.connect(self._on_freq_changed)
        self.show_theo.stateChanged.connect(self._on_theo_changed)
        self.theme_sel.currentTextChanged.connect(self.apply_theme)
        try:
            hints = QApplication.styleHints()
            hints.colorSchemeChanged.connect(  # ty: ignore[unresolved-attribute]
                lambda _: self.apply_theme("System") if self.theme_sel.currentText() == "System" else None
            )
        except Exception:  # noqa: BLE001, S110
            pass

        self.win.scene().sigMouseMoved.connect(self.on_mouse_move)  # ty: ignore[unresolved-attribute]
        self.win.scene().sigMouseClicked.connect(self.on_mouse_click_release)  # ty: ignore[unresolved-attribute]
        self.table.cellChanged.connect(self.on_table_cell_changed)
        self.table.cellDoubleClicked.connect(self.on_table_row_double_clicked)

        self._scalo_timer = QTimer(self)
        self._scalo_timer.setSingleShot(True)
        self._scalo_timer.setInterval(300)
        self._scalo_timer.timeout.connect(self.update_plots)
        self.scalo_duration.valueChanged.connect(lambda _: self._scalo_timer.start())

    def _on_filter_changed(self):
        self._proc_cache.clear()
        self.update_plots()

    def _on_freq_changed(self):
        self._filter_timer.start()

    def _on_filter_timer_timeout(self):
        self._proc_cache.clear()
        self.update_plots()

    def _on_theo_changed(self):
        self.update_pick_overlays()

    @staticmethod
    def _trace_matches_location(tr, loc, tol_deg=1e-4, tol_km=0.01, tol_s=0.005):
        """True if the SAC headers of `tr` carry the hypocenter `loc` (HYPO71 result)."""
        sac = getattr(tr.stats, "sac", None)
        if not sac:
            return False
        try:
            vals = [sac.get(k) for k in ("evla", "evlo", "evdp", "o")]
            if any(v is None or v == -12345.0 for v in vals):
                return False
            b = sac.get("b", 0.0)
            b = 0.0 if b is None or b == -12345.0 else float(b)
            origin = tr.stats.starttime - b + float(sac["o"])
            evdp = float(sac["evdp"])
            if evdp > 800.0:
                evdp /= 1000.0
            return (
                abs(float(sac["evla"]) - float(loc["latitude"])) <= tol_deg
                and abs(float(sac["evlo"]) - float(loc["longitude"])) <= tol_deg
                and abs(evdp - float(loc["depth_km"])) <= tol_km
                and abs(origin - UTCDateTime(loc["origin_time"])) <= tol_s
            )
        except (KeyError, TypeError, ValueError):
            return False

    def _get_theoretical_arrivals(self):
        """
        Get theoretical arrivals for current stream, using cache when possible.

        Stations whose SAC headers carry the HYPO71 location applied in this
        session use the HYPO71 forward model, so that pick - theoretical arrival
        equals the HYPO71 residual. The other stations, or all of them when
        HYPO71 was not run or fails, fall back to TauP with the location
        written in the SAC headers.
        """
        if not self.show_theo.isChecked() or not self.original_stream:
            return {}
        if self._theo_cache is not None:
            return self._theo_cache

        arrivals = {}
        loc = self._hypo71_location
        if loc:
            stations = {tr.stats.station for tr in self.original_stream if self._trace_matches_location(tr, loc)}
            if stations:
                try:
                    plugin = _import_hypo71_plugin()
                    arrivals = plugin.compute_theoretical_arrivals(self.original_stream, loc, stations=stations)
                except Exception as e:  # noqa: BLE001
                    logger.warning(f"HYPO71 theoretical arrivals failed, falling back to TauP: {e}")
                    arrivals = {}

        model_name = self.config.get("defaults", {}).get("velocity_model", "")
        remaining = Stream([tr for tr in self.original_stream if tr.stats.station not in arrivals])
        if model_name and remaining:
            try:
                taup_arrs = utils.calculate_theoretical_arrivals(remaining, model_name=model_name)
                for sta, sta_arrs in taup_arrs.items():
                    arrivals.setdefault(sta, sta_arrs)
            except Exception as e:  # noqa: BLE001
                logger.debug(f"Error calculating theoretical arrivals: {e}")

        self._theo_cache = arrivals
        return self._theo_cache

    def _get_preprocessed_stream(self, raw_st, params):
        """Get preprocessed stream for given raw traces, using cache when possible."""
        p_key = (
            params.get("demean"),
            params.get("detrend"),
            params.get("normalize"),
            params.get("filter_type"),
            round(params.get("low_f", 1.0), 3),
            round(params.get("high_f", 20.0), 3),
        )
        if not raw_st:
            return Stream()

        normalize = params.get("normalize", False)

        if normalize:
            # When normalizing, all traces of the same station and channel group
            # must be processed together so they share the exact same normalization factor.
            def _group_key(tr):
                sta = (getattr(tr.stats, "station", "") or "").strip()
                loc = (getattr(tr.stats, "location", "") or "").strip()
                cha = (getattr(tr.stats, "channel", "") or "").strip().upper()
                if len(cha) >= 2 and cha[-1] in "ZNE123RT":
                    prefix = cha[:-1]
                elif len(cha) == 1 and cha in "ZNE123RT":
                    prefix = ""
                else:
                    prefix = cha[:2] if len(cha) >= 2 else cha
                return (sta, loc, prefix)

            groups = {}
            for tr in raw_st:
                gk = _group_key(tr)
                groups.setdefault(gk, []).append(tr)

            proc_traces = []
            to_process = Stream()
            for gk, tr_list in groups.items():
                if all((self._trace_key(tr), p_key) in self._proc_cache for tr in tr_list):
                    for tr in tr_list:
                        proc_traces.append(self._proc_cache[(self._trace_key(tr), p_key)])
                else:
                    for tr in tr_list:
                        to_process.append(tr)

            if to_process:
                new_proc = utils.apply_preprocessing(to_process, params)
                for tr_raw, tr_proc in zip(to_process, new_proc):
                    t_key = (self._trace_key(tr_raw), p_key)
                    self._proc_cache[t_key] = tr_proc
                    proc_traces.append(tr_proc)

            proc_map = {self._trace_key(tr): tr for tr in proc_traces}
            ordered = [proc_map[self._trace_key(tr)] for tr in raw_st if self._trace_key(tr) in proc_map]
            return Stream(ordered)

        proc_traces = []
        to_process = Stream()
        for tr in raw_st:
            t_key = (self._trace_key(tr), p_key)
            if t_key in self._proc_cache:
                proc_traces.append(self._proc_cache[t_key])
            else:
                to_process.append(tr)

        if to_process:
            new_proc = utils.apply_preprocessing(to_process, params)
            for tr_raw, tr_proc in zip(to_process, new_proc):
                t_key = (self._trace_key(tr_raw), p_key)
                self._proc_cache[t_key] = tr_proc
                proc_traces.append(tr_proc)

        proc_map = {self._trace_key(tr): tr for tr in proc_traces}
        ordered = [proc_map[self._trace_key(tr)] for tr in raw_st if self._trace_key(tr) in proc_map]
        return Stream(ordered)

    def _on_view_mode_changed(self):
        self._sync_view_widgets()
        if self.view_mode.currentText() == "Focus Mode":
            idx = self.filt_sel.findText("BandPass", Qt.MatchFlag.MatchStartsWith)
            if idx >= 0 and self.filt_sel.currentIndex() != idx:
                self.filt_sel.blockSignals(True)  # a single redraw, below
                self.filt_sel.setCurrentIndex(idx)
                self.filt_sel.blockSignals(False)
        else:
            idx = self.filt_sel.findText("None",
            Qt.MatchFlag.MatchStartsWith)
            if idx >= 0 and self.filt_sel.currentIndex() != idx:
                self.filt_sel.blockSignals(True)
                self.filt_sel.setCurrentIndex(idx)
                self.filt_sel.blockSignals(False)
        self.update_plots(reset_zoom=True)

    def _sync_view_widgets(self):
        """Enable only the controls used by the current view mode."""
        detail = self.view_mode.currentText() == "Focus Mode"
        all_stations = self.view_mode.currentText() == "All Stations"
        self.scalo_duration.setEnabled(detail)
        for w in (self.view_wave, self.view_spec, self.spec_scale):
            w.setEnabled(not detail)  # not used in Focus Mode
        self.group_sel.setEnabled(not all_stations)
        # In All Stations mode the component selector replaces the group selector;
        # in Focus Mode it sits next to it
        self.comp_sel.setVisible((all_stations or detail) and self.comp_sel.count() > 0)
        if all_stations:
            self.group_sel.setVisible(False)
        else:
            self.group_sel.setVisible(self.group_sel.count() > 1)

    @staticmethod
    def _component_of(tr):
        """Component code of a trace: last character of its channel."""
        cha = (getattr(tr.stats, "channel", "") or "").strip().upper()
        return cha[-1] if cha else "?"

    def _update_component_selector(self):
        """Fill the component combo (All Stations, Focus Mode) from the loaded data."""
        prev = self.comp_sel.currentData()
        comps = {self._component_of(tr) for tr in self.original_stream}
        order = {c: i for i, c in enumerate("ZNE123RT")}
        comps = sorted(comps, key=lambda c: (order.get(c, len(order)), c))

        self.comp_sel.blockSignals(True)
        self.comp_sel.clear()
        for c in comps:
            self.comp_sel.addItem(f"Comp. {c}", c)
        idx = self.comp_sel.findData(prev) if prev is not None else -1
        self.comp_sel.setCurrentIndex(idx if idx >= 0 else (0 if comps else -1))
        self.comp_sel.blockSignals(False)
        self._sync_view_widgets()

    def setup_shortcuts(self):
        """Map keyboard shortcuts based on config.json."""
        sc_config = self.config.get("shortcuts", {})
        self.action_map = {
            "next_station": self.next_station,
            "prev_station": self.prev_station,
            "phase_p": lambda: self.ph_sel.setCurrentText("P"),
            "phase_custom": lambda: self.ph_sel.setCurrentText("Custom"),
            "phase_rotate": self.rotate_phase,
            "reset_view": self.reset_view,
            "save_sac": self.save_to_sac,
            "export_csv": self.export_picks,
            "export_picks": self.export_picks,
            "import_picks": self.import_picks,
            "toggle_filter": self.toggle_filter,
            "toggle_picks": lambda: self.show_picks.setChecked(not self.show_picks.isChecked()),
            "pick_p": lambda: self.start_pick_from_shortcut("P"),
            "pick_s": lambda: self.start_pick_from_shortcut("S"),
            "localize": self.open_hypo71_dialog,
            "focmec": self.open_focmec_dialog,
            "open_map": self.open_map_window,
            "open_header": self.open_sac_header_dialog,
            "open_wadati": self.open_wadati_dialog,
            "spectrum_window": self.start_spectrum_window_selection,
            "help_doc": lambda: self.open_documentation_viewer("README.md"),
        }

        for action, key in sc_config.items():
            if action in self.action_map:
                shortcut = QShortcut(QKeySequence(key), self)
                shortcut.activated.connect(self.action_map[action])

        # Esc cancels a window selection in progress (window-spectrum plugin)
        esc = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        esc.activated.connect(self.cancel_spectrum_window_selection)

    def toggle_filter(self):
        idx = self.filt_sel.currentIndex()
        self.filt_sel.setCurrentIndex(3 if idx == 0 else 0)

    def _is_light_bg(self, color_val):
        qcol = pg.mkColor(color_val)
        lum = 0.299 * qcol.red() + 0.587 * qcol.green() + 0.114 * qcol.blue()
        return lum > 128

    def apply_theme(self, mode="System"):
        """Adjust pyqtgraph theme and application palette colors without modifying layout metrics or borders."""
        app = QApplication.instance()
        
        if mode == "Dark":
            bg_color = "#1e1e1e"
            fg_color = "#ffffff"
            input_bg = "#2b2b2b"
            
            palette = QPalette()
            palette.setColor(QPalette.ColorRole.Window, pg.mkColor(bg_color))
            palette.setColor(QPalette.ColorRole.WindowText, pg.mkColor(fg_color))
            palette.setColor(QPalette.ColorRole.Base, pg.mkColor(input_bg))
            palette.setColor(QPalette.ColorRole.AlternateBase, pg.mkColor("#333333"))
            palette.setColor(QPalette.ColorRole.ToolTipBase, pg.mkColor(fg_color))
            palette.setColor(QPalette.ColorRole.ToolTipText, pg.mkColor(fg_color))
            palette.setColor(QPalette.ColorRole.Text, pg.mkColor(fg_color))
            palette.setColor(QPalette.ColorRole.Button, pg.mkColor(input_bg))
            palette.setColor(QPalette.ColorRole.ButtonText, pg.mkColor(fg_color))
            palette.setColor(QPalette.ColorRole.BrightText, pg.mkColor("#ff0000"))
            palette.setColor(QPalette.ColorRole.Highlight, pg.mkColor("#2746ae"))
            palette.setColor(QPalette.ColorRole.HighlightedText, pg.mkColor("#ffffff"))
            if app:
                app.setPalette(palette)  # ty: ignore[unresolved-attribute]
            self.setPalette(palette)
            self.setStyleSheet("") # Clear custom stylesheet to preserve native widget dimensions/icons
            
        elif mode == "Light":
            bg_color = "#ffffff"
            fg_color = "#000000"
            input_bg = "#f9f9f9"
            
            palette = QPalette()
            palette.setColor(QPalette.ColorRole.Window, pg.mkColor("#f4f4f4"))
            palette.setColor(QPalette.ColorRole.WindowText, pg.mkColor(fg_color))
            palette.setColor(QPalette.ColorRole.Base, pg.mkColor(input_bg))
            palette.setColor(QPalette.ColorRole.AlternateBase, pg.mkColor("#e9e9e9"))
            palette.setColor(QPalette.ColorRole.ToolTipBase, pg.mkColor(fg_color))
            palette.setColor(QPalette.ColorRole.ToolTipText, pg.mkColor(fg_color))
            palette.setColor(QPalette.ColorRole.Text, pg.mkColor(fg_color))
            palette.setColor(QPalette.ColorRole.Button, pg.mkColor("#e8e8e8"))
            palette.setColor(QPalette.ColorRole.ButtonText, pg.mkColor(fg_color))
            palette.setColor(QPalette.ColorRole.Highlight, pg.mkColor("#2746ae"))
            palette.setColor(QPalette.ColorRole.HighlightedText, pg.mkColor("#ffffff"))
            if app:
                app.setPalette(palette)  # ty: ignore[unresolved-attribute]
            self.setPalette(palette)
            self.setStyleSheet("")

        else: # System
            # Detect system dark/light appearance reliably
            is_dark = utils.detect_system_dark_mode()

            # 1. Fallback to Qt6 styleHints colorScheme if available and undetermined
            if is_dark is None:
                try:
                    hints = QApplication.styleHints()
                    if hasattr(Qt, "ColorScheme"):
                        cs = hints.colorScheme()  # ty: ignore[unresolved-attribute]
                        if cs == Qt.ColorScheme.Dark:
                            is_dark = True
                        elif cs == Qt.ColorScheme.Light:
                            is_dark = False
                except Exception:  # noqa: BLE001, S110
                    pass

            # 2. Fallback to standardPalette luminance
            if is_dark is None:
                std_pal = app.style().standardPalette() if app else self.style().standardPalette()  # ty: ignore[unresolved-attribute]
                win_col = std_pal.color(QPalette.ColorRole.Window)
                lum = 0.299 * win_col.red() + 0.587 * win_col.green() + 0.114 * win_col.blue()
                is_dark = lum < 128

            if is_dark:
                bg_color = "#1e1e1e"
                fg_color = "#ffffff"
                input_bg = "#2b2b2b"
                palette = QPalette()
                palette.setColor(QPalette.ColorRole.Window, pg.mkColor(bg_color))
                palette.setColor(QPalette.ColorRole.WindowText, pg.mkColor(fg_color))
                palette.setColor(QPalette.ColorRole.Base, pg.mkColor(input_bg))
                palette.setColor(QPalette.ColorRole.AlternateBase, pg.mkColor("#333333"))
                palette.setColor(QPalette.ColorRole.ToolTipBase, pg.mkColor(fg_color))
                palette.setColor(QPalette.ColorRole.ToolTipText, pg.mkColor(fg_color))
                palette.setColor(QPalette.ColorRole.Text, pg.mkColor(fg_color))
                palette.setColor(QPalette.ColorRole.Button, pg.mkColor(input_bg))
                palette.setColor(QPalette.ColorRole.ButtonText, pg.mkColor(fg_color))
                palette.setColor(QPalette.ColorRole.BrightText, pg.mkColor("#ff0000"))
                palette.setColor(QPalette.ColorRole.Highlight, pg.mkColor("#2746ae"))
                palette.setColor(QPalette.ColorRole.HighlightedText, pg.mkColor("#ffffff"))
                if app:
                    app.setPalette(palette)  # ty: ignore[unresolved-attribute]
                self.setPalette(palette)
                self.setStyleSheet("")
            else:
                bg_color = "#ffffff"
                fg_color = "#000000"
                input_bg = "#f9f9f9"
                palette = QPalette()
                palette.setColor(QPalette.ColorRole.Window, pg.mkColor("#f4f4f4"))
                palette.setColor(QPalette.ColorRole.WindowText, pg.mkColor(fg_color))
                palette.setColor(QPalette.ColorRole.Base, pg.mkColor(input_bg))
                palette.setColor(QPalette.ColorRole.AlternateBase, pg.mkColor("#e9e9e9"))
                palette.setColor(QPalette.ColorRole.ToolTipBase, pg.mkColor(fg_color))
                palette.setColor(QPalette.ColorRole.ToolTipText, pg.mkColor(fg_color))
                palette.setColor(QPalette.ColorRole.Text, pg.mkColor(fg_color))
                palette.setColor(QPalette.ColorRole.Button, pg.mkColor("#e8e8e8"))
                palette.setColor(QPalette.ColorRole.ButtonText, pg.mkColor(fg_color))
                palette.setColor(QPalette.ColorRole.Highlight, pg.mkColor("#2746ae"))
                palette.setColor(QPalette.ColorRole.HighlightedText, pg.mkColor("#ffffff"))
                if app:
                    app.setPalette(palette)  # ty: ignore[unresolved-attribute]
                self.setPalette(palette)
                self.setStyleSheet("")

        self.current_bg = bg_color
        self.fg_color = fg_color
        self.current_theme_mode = "light" if self._is_light_bg(bg_color) else "dark"

        theme_icon = utils.get_app_icon(self.current_theme_mode)
        self.setWindowIcon(theme_icon)
        if app:
            app.setWindowIcon(theme_icon)  # ty: ignore[unresolved-attribute]
        for dlg_attr in ("_hypo71_dialog", "_doc_dialog", "_focmec_dialog", "_map_dialog"):
            dlg = getattr(self, dlg_attr, None)
            if dlg is not None:
                try:
                    dlg.setWindowIcon(theme_icon)
                except Exception:  # noqa: BLE001, S110
                    pass

        pg.setConfigOption("background", bg_color)
        pg.setConfigOption("foreground", fg_color)

        if hasattr(self, "win"):
            self.win.setBackground(bg_color)

        if hasattr(self, "plots") and self.plots:
            self.update_plots()

        if hasattr(self, "phase_diff_text"):
            self.update_phase_differences()

    def update_shortcuts_reminder(self):
        """Update shortcuts reminder box dynamically based on config.json."""
        sc_config = self.config.get("shortcuts", {})
        descriptions = {
            "prev_station": "Prev Station",
            "next_station": "Next Station",
            "pick_p": "Quick Pick P",
            "pick_s": "Quick Pick S",
            "phase_p": "Select P",
            "phase_rotate": "Toggle P/S",
            "toggle_filter": "Toggle Filter",
            "toggle_picks": "Toggle Picks",
            "reset_view": "Reset Zoom",
            "save_sac": "Save SAC",
            "export_csv": "Export Picks",
            "export_picks": "Export Picks",
            "import_picks": "Import Picks",
            "localize": "Hypo71 Location",
            "focmec": "Focal Mechanism (FOCMEC)",
            "open_map": "Geographic Map",
            "open_header": "SAC Header",
            "open_wadati": "Wadati Analysis",
            "spectrum_window": "Window Spectrum",
            "help_doc": "Documentation",
        }
        items = []
        for key, desc in descriptions.items():
            if key in sc_config:
                val = sc_config[key]
                items.append(f"<b>{val}</b>: {desc}")
        
        if items:
            mid = (len(items) + 1) // 2
            left_column = items[:mid]
            right_column = items[mid:]

            rows = []
            for left, right in zip_longest(
                left_column, right_column, fillvalue=""):
                rows.append(
                    f"<tr>"
                    f"<td width='50%' valign='top'>{left}</td>"
                    f"<td width='50%' valign='top'>{right}</td>"
                    f"</tr>"
                )

            text = (
                "<table width='100%' cellspacing='6' cellpadding='2'>"
                + "".join(rows)
                + "</table>"
            )
        else:
            text = "<i>No shortcuts configured</i>"

        self.shortcuts_label.setWordWrap(True)
        self.shortcuts_label.setText(text)

    def _trace_key(self, tr):
        """Identify a trace: same id, start time and length = same data."""
        return (tr.id, tr.stats.starttime.ns, tr.stats.npts)

    def _invalidate_stream_analysis_caches(self):
            """Discard derived group indexes after the loaded stream changes."""
            self._station_event_cache.clear()
            self._station_order_cache.clear()
            self._trace_event_key_lookup.clear()
            self._picks_by_event_key.clear()

    def _get_station_event_clusters(self, sta, traces=None):
        """Return cached event clusters, remapped to the supplied Trace objects.

        The cache stores trace keys rather than Trace references so it can be reused
        for both original and preprocessed copies of the same waveforms.
        """
        traces_list = list(traces) if traces is not None else [
            tr for tr in self.original_stream if tr.stats.station == sta
        ]
        if not traces_list:
            return []
        if len(traces_list) == 1:
            return [traces_list]

        signature = tuple(sorted(self._trace_key(tr) for tr in traces_list))
        cache_key = (sta, signature)
        cached_clusters = self._station_event_cache.get(cache_key)

        if cached_clusters is None:
            clusters = utils.cluster_station_traces(traces_list)
            if not clusters:
                clusters = [traces_list]
            cached_clusters = tuple(
                tuple(self._trace_key(tr) for tr in cluster)
                for cluster in clusters
            )
            self._station_event_cache[cache_key] = cached_clusters

        trace_by_key = {self._trace_key(tr): tr for tr in traces_list}
        return [
            [trace_by_key[key] for key in cluster_keys if key in trace_by_key]
            for cluster_keys in cached_clusters
        ]

    def _prepare_pick_render_index(self):
        """Index traces and picks by event once before drawing or refreshing overlays."""
        self._trace_event_key_lookup = {}
        self._picks_by_event_key = {}
        if not self.original_stream:
            return

        traces_by_station = {}
        for tr in self.original_stream:
            traces_by_station.setdefault(tr.stats.station, []).append(tr)

        event_records = []
        for sta, station_traces in traces_by_station.items():
            clusters = self._get_station_event_clusters(sta, station_traces)
            for cluster in clusters:
                if not cluster:
                    continue
                cluster_keys = tuple(sorted(self._trace_key(tr) for tr in cluster))
                event_key = (sta, cluster_keys)
                event_start = min(tr.stats.starttime for tr in cluster)
                event_end = max(tr.stats.endtime for tr in cluster)
                event_records.append((sta, event_key, event_start, event_end))
                for tr in cluster:
                    self._trace_event_key_lookup[self._trace_key(tr)] = event_key
                    # Fallback for preprocessing operations that alter npts but keep
                    # the same trace ID and absolute start time.
                    self._trace_event_key_lookup[(tr.id, tr.stats.starttime.ns)] = event_key

        picks_by_station = {}
        for pk in self.picks:
            sta = pk.get("sta")
            if not sta:
                continue
            try:
                pick_time = UTCDateTime(pk.get("abs_t"))
            except (TypeError, ValueError, AttributeError):
                continue
            picks_by_station.setdefault(sta, []).append((pk, pick_time))

        picks_by_event = {}
        events_by_station = {}
        for record in event_records:
            events_by_station.setdefault(record[0], []).append(record)

        # Assign each pick to the closest event window that contains its timestamp.
        # This also keeps the same phase-color sequence on every component of an event.
        for sta, station_picks in picks_by_station.items():
            station_events = events_by_station.get(sta, ())
            for pk, pick_time in station_picks:
                candidates = [
                    event for event in station_events
                    if event[2] <= pick_time <= event[3]
                ]
                if not candidates:
                    continue
                chosen = min(candidates, key=lambda event: abs(float(pick_time - event[2])))
                picks_by_event.setdefault(chosen[1], []).append((pk, pick_time))

        for event_key, event_picks in picks_by_event.items():
            event_picks.sort(key=lambda item: item[1])
            p_picks = [
                item for item in event_picks
                if (item[0].get("phase") or "").strip().upper().startswith("P")
            ]
            s_picks = [
                item for item in event_picks
                if (item[0].get("phase") or "").strip().upper().startswith("S")
            ]
            other_picks = [
                item for item in event_picks
                if not (item[0].get("phase") or "").strip().upper().startswith(("P", "S"))
            ]

            colors_by_pick = {}
            for i, (pk, _) in enumerate(p_picks):
                colors_by_pick[id(pk)] = P_COLOR_PALETTE[i % len(P_COLOR_PALETTE)]
            for i, (pk, _) in enumerate(s_picks):
                colors_by_pick[id(pk)] = S_COLOR_PALETTE[i % len(S_COLOR_PALETTE)]
            for i, (pk, _) in enumerate(other_picks):
                colors_by_pick[id(pk)] = CUSTOM_COLOR_PALETTE[i % len(CUSTOM_COLOR_PALETTE)]

            self._picks_by_event_key[event_key] = [
                (pk, pick_time, colors_by_pick.get(id(pk)))
                for pk, pick_time in event_picks
            ]

    def _ask_load_mode(self, n_new):
        """Ask whether to add new traces to the session or replace it.
        Returns "append", "overwrite" or None (cancelled)."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle("Open Waveforms")
        box.setText(f"A session with {len(self.original_stream)} traces is already open.")
        box.setInformativeText(
            f"Add the {n_new} new traces to it, or replace the current session?"
        )
        btn_add = box.addButton("Add to session", QMessageBox.ButtonRole.AcceptRole)
        btn_over = box.addButton("Overwrite", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(btn_add)
        box.exec()

        clicked = box.clickedButton()
        if clicked is btn_add:
            return "append"
        if clicked is btn_over:
            return "overwrite"
        return None

    def open_files(self):
        "Load seismic data from disk"
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Select Waveforms",
            "",
            "Waveforms (*.sac *.mseed *.miniseed *.dat);;All Files (*)",)
        if files:
            self.load_files(files)

    # --- Drag & drop of waveform files on the main window ---
    @staticmethod
    def _dropped_paths(mime):
        """Local files carried by a drag (folders give their non-hidden files)."""
        if mime is None or not mime.hasUrls():
            return []
        paths = []
        for url in mime.urls():
            if not url.isLocalFile():
                continue
            p = Path(url.toLocalFile())
            if p.is_dir():
                paths.extend(str(c) for c in sorted(p.iterdir())
                             if c.is_file() and not c.name.startswith("."))
            elif p.is_file():
                paths.append(str(p))
        return paths

    def _install_drop_filters(self):
        """Let file drops reach the window from any child widget: widgets that accept
        drops themselves (plot views, line edits, spin boxes, ...) would otherwise
        take them. Text drags are left to the widgets."""
        self.setAcceptDrops(True)
        for w in self.findChildren(QWidget):
            if w.acceptDrops():
                w.installEventFilter(self)

    def _handle_drop_event(self, event):
        """Handle a drag/drop event; return True if it carried local files."""
        etype = event.type()
        mime = event.mimeData()
        if mime is None or not mime.hasUrls() or not any(u.isLocalFile() for u in mime.urls()):
            return False
        if etype in (QEvent.Type.DragEnter, QEvent.Type.DragMove):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            return True
        if etype == QEvent.Type.Drop:
            files = self._dropped_paths(mime)
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            self.activateWindow()
            self.raise_()
            # Leave the drag & drop loop before opening dialogs
            QTimer.singleShot(0, lambda: self._load_dropped_files(files))
            return True
        return False

    def _load_dropped_files(self, files):
        if not files or not self.load_files(files):
            QMessageBox.warning(self, "Open Waveforms",
                                "No readable waveforms in the dropped files.")

    def dragEnterEvent(self, event):
        if not self._handle_drop_event(event):
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if not self._handle_drop_event(event):
            super().dragMoveEvent(event)

    def dropEvent(self, event):
        if not self._handle_drop_event(event):
            super().dropEvent(event)

    def eventFilter(self, obj, event):
        if event.type() in (QEvent.Type.DragEnter, QEvent.Type.DragMove, QEvent.Type.Drop):
            if self._handle_drop_event(event):
                return True
        return super().eventFilter(obj, event)

    def load_files(self, files):
        """Read waveform files and add them to (or replace) the session.
        Returns False if no file could be read."""
        if files:
            new_st = Stream()
            for f in files:
                try:
                    st_file = read(f)
                    for tr in st_file:
                        tr.stats.filename = f
                        new_st += tr
                except Exception as e:  # noqa: BLE001
                    print(f"Error while loading waveforms: {e}")
                    continue

            if not new_st:
                return False
            mode = "overwrite"
            if self.original_stream:
                mode = self._ask_load_mode(len(new_st))
                if mode is None:
                    return True
            if mode == "overwrite":
                self._proc_cache.clear()
                self._theo_cache = None
                self._hypo71_location = None
                self._scalo_cache.clear()
                dedup_st = Stream()
                seen_keys = set()
                for tr in new_st:
                    k = self._trace_key(tr)
                    if k not in seen_keys:
                        seen_keys.add(k)
                        dedup_st.append(tr)
                self.base_stream = dedup_st.copy()
                self.original_stream = utils.reorder_stream_by_name(dedup_st)
                self.picks = utils.extract_existing_picks(self.original_stream)
                self.current_event_id = utils.get_or_create_event_id(self.original_stream, picks=self.picks)
                if hasattr(self, "sort_sel"):
                    self.sort_sel.blockSignals(True)
                    self.sort_sel.setCurrentText("Alphabetical")
                    self.sort_sel.blockSignals(False)
                self._setup_after_load()
                return True
            known = {self._trace_key(tr) for tr in self.original_stream}
            to_add = Stream()
            for tr in new_st:
                k = self._trace_key(tr)
                if k not in known:
                    known.add(k)
                    to_add.append(tr)
            n_skipped = len(new_st) - len(to_add)
            if not to_add:
                QMessageBox.information(
                    self, "Open Waveforms", 
                    "All selected traces are already in the session.")
                return True
            
            base = getattr(self, "base_stream", None)
            if not base:
                base = self.original_stream.copy()
            base_keys = {self._trace_key(tr) for tr in base}
            base.extend([tr.copy() for tr in to_add if self._trace_key(tr) not in base_keys])
            self.base_stream = base
            self.original_stream.extend(to_add.traces)
            self._proc_cache.clear()
            self._theo_cache = None
            self._scalo_cache.clear()
            # Picks already in the session (e.g. other components of the same
            # station) are not added twice
            utils.merge_picks(self.picks, utils.extract_existing_picks(to_add))
            if hasattr(self, "sort_sel"):
                if self.sort_sel.currentText() == "Alphabetical":
                    self.original_stream = utils.reorder_stream_by_name(self.original_stream)
                elif self.sort_sel.currentText() == "By Distance":
                    self.original_stream = utils.reorder_stream_by_distance(self.original_stream)
            self._setup_after_load(target_idx=self.sta_sel.currentIndex())
            if n_skipped:
                QMessageBox.information(
                    self, "Open Waveforms", 
                    f"{n_skipped} duplicate traces were skipped.")
        return True

    def clear_all_data(self):
        if not self.original_stream:
            return
        msg = "Are you sure you want to clear all data?"
        reply = QMessageBox.question(
            self,
            "Clear",
            msg,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.original_stream = Stream()
            self.base_stream = Stream()
            self.picks = []
            self.stations = []
            self.current_event_id = None
            self._proc_cache.clear()
            self._theo_cache = None
            self._hypo71_location = None
            self._scalo_cache.clear()
            self._invalidate_stream_analysis_caches()
            self.sta_sel.clear()
            self.group_sel.blockSignals(True)
            self.group_sel.clear()
            self.group_sel.setVisible(False)
            self.group_sel.blockSignals(False)
            self._preferred_channel_group = None
            self._preferred_event_key = None
            self.comp_sel.blockSignals(True)
            self.comp_sel.clear()
            self.comp_sel.setVisible(False)
            self.comp_sel.blockSignals(False)
            self.table.setRowCount(0)
            if hasattr(self, "phase_diff_text"):
                self.update_phase_differences()
            self.win.clear()  # ty: ignore[unresolved-attribute]
            self.plots = []
            self.update_plots(reset_zoom=True)
            if hasattr(self, "_sac_header_dialog") and self._sac_header_dialog:
                try:
                    self._sac_header_dialog.update_stream(
                        self.original_stream
                    )
                except Exception as e:  # noqa: BLE001
                    logger.debug(
                        f"Could not update SAC header viewer: {e}"
                    )

    def _setup_after_load(self, target_idx=0):
        "Populate the station list after data loading"
        self._invalidate_stream_analysis_caches()
        seen = set()
        self.sta_sel.blockSignals(True)
        self.sta_sel.clear()
        self.stations = []
        for tr in self.original_stream:
            s_id = f"{tr.stats.network}.{tr.stats.station}"
            if s_id not in seen:
                self.stations.append({"id": s_id, "sta": tr.stats.station})
                self.sta_sel.addItem(s_id)
                seen.add(s_id)
        
        if self.sta_sel.count() > 0:
            target_idx = min(max(0, target_idx), self.sta_sel.count() - 1)
            self.sta_sel.setCurrentIndex(target_idx)
            
        self.sta_sel.blockSignals(False)
        self._update_group_selector()
        self._update_component_selector()

        # Auto-fill missing station coordinates from configured FDSN client
        if self.original_stream:
            client_name = self.config.get("defaults", {}).get("station_client", "INGV")
            utils.autofill_missing_station_coordinates(self.original_stream, client_name=client_name)
            if hasattr(self, "base_stream") and self.base_stream:
                utils.autofill_missing_station_coordinates(self.base_stream, client_name=client_name)
            self._theo_cache = None

        if hasattr(self, "_map_dialog") and self._map_dialog:
            try:
                self._map_dialog.update_stream(self.original_stream)
            except Exception as e:  # noqa: BLE001
                logger.debug(f"Could not update map stream: {e}")

        self.update_plots(reset_zoom=True)
        self.update_table()

        if hasattr(self, "_sac_header_dialog") and self._sac_header_dialog:
            try:
                self._sac_header_dialog.update_stream(
                    self.original_stream
                )
            except Exception as e:  # noqa: BLE001
                logger.debug(
                    f"Could not update SAC header viewer: {e}"
                )

    def _on_station_changed(self):
        """Handle station change from the combo box."""
        self._update_group_selector()
        self.update_plots(reset_zoom=True)
        if hasattr(self, "phase_diff_text"):
            self.update_phase_differences()

    def _on_group_changed(self):
        """Handle group/event selection change."""
        data = self.group_sel.currentData()
        if data and isinstance(data, dict):
            key = data.get("key")
            if key and key != "all":
                if str(key).startswith("ev_"):
                    self._preferred_event_key = key
                else:
                    self._preferred_channel_group = key
        self.update_plots(reset_zoom=True)

    def _analyze_station_groups(self, sta):
        """Analyze traces for a station and return candidate selection groups.

        Groups can be by instrumentation (channel prefixes, e.g. HH vs HN),
        by events/recordings (different start times), or combined.
        Returns a list of tuples: (display_label, data_dict).
        """
        traces = [tr for tr in self.original_stream if tr.stats.station == sta]
        if not traces:
            return []

        if len(traces) <= 1:
            return [("All (1 ch)", {"type": "all", "traces": traces, "key": "all"})]

        # 1. Cluster traces into time windows / events using robust clustering
        time_clusters = self._get_station_event_clusters(sta, traces)

        # 2. Analyze instrument / channel groups across traces
        def _get_inst_key(tr):
            loc = (getattr(tr.stats, "location", "") or "").strip()
            cha = getattr(tr.stats, "channel", "")
            prefix = cha[:2] if len(cha) >= 2 else cha
            return f"{loc}.{prefix}" if loc else prefix

        def _get_friendly_desc(inst_key):
            core = inst_key.split(".")[-1].upper()
            mapping = {
                "HH": "Broadband",
                "BH": "Broadband",
                "LH": "Long Period",
                "HN": "Strong Motion",
                "EN": "Strong Motion",
                "EH": "Short Period",
                "SH": "Short Period",
                "DP": "High Frequency",
            }
            return mapping.get(core, "")

        def _get_event_name_tag(ev_traces):
            for tr in ev_traces:
                sac = getattr(tr.stats, "sac", {})
                if hasattr(sac, "get"):
                    k = str(sac.get("kevnm", "")).strip()
                    if k and k not in ("-12345", "-12345.0", "None", ""):
                        sta_name = tr.stats.station
                        core_name = k.split("_")[0] if ("_" in k and sta_name in k) else k
                        if not core_name.startswith("EV_20"):
                            return f" [{core_name}]"
            return ""

        items = []
        total_ch = len(traces)
        multi_events = len(time_clusters) > 1
        all_inst_keys = {_get_inst_key(tr) for tr in traces}
        multi_inst = len(all_inst_keys) > 1

        # If only 1 event and 1 instrument group and <= 3 traces:
        if not multi_events and not multi_inst and total_ch <= 3:
            return [("All", {"type": "all", "traces": traces, "key": "all"})]

        # First option: All
        if multi_events:
            items.append((f"All Events ({total_ch} ch)", {"type": "all", "traces": traces, "key": "all"}))
        else:
            items.append((f"All Channels ({total_ch} ch)", {"type": "all", "traces": traces, "key": "all"}))

        if multi_events and multi_inst:
            for i, ev_traces in enumerate(time_clusters):
                ev_time_str = ev_traces[0].stats.starttime.strftime("%Y-%m-%d %H:%M:%S")
                ev_tag = _get_event_name_tag(ev_traces)
                ev_insts = {}
                for tr in ev_traces:
                    k = _get_inst_key(tr)
                    ev_insts.setdefault(k, []).append(tr)

                if len(ev_insts) > 1:
                    items.append((
                        f"Ev {i + 1}{ev_tag}: {ev_time_str} (All {len(ev_traces)} ch)",
                        {"type": "event", "traces": ev_traces, "key": f"ev_{i + 1}"}
                    ))
                    for k in sorted(ev_insts.keys()):
                        desc = _get_friendly_desc(k)
                        lbl = f"  └ {k} ({desc}, {len(ev_insts[k])} ch)" if desc else f"  └ {k} ({len(ev_insts[k])} ch)"
                        items.append((lbl, {"type": "inst_event", "traces": ev_insts[k], "key": k}))
                else:
                    items.append((
                        f"Ev {i + 1}{ev_tag}: {ev_time_str} ({len(ev_traces)} ch)",
                        {"type": "event", "traces": ev_traces, "key": f"ev_{i + 1}"}
                    ))
        elif multi_events:
            for i, ev_traces in enumerate(time_clusters):
                ev_time_str = ev_traces[0].stats.starttime.strftime("%Y-%m-%d %H:%M:%S")
                ev_tag = _get_event_name_tag(ev_traces)
                items.append((
                    f"Ev {i + 1}{ev_tag}: {ev_time_str} ({len(ev_traces)} ch)",
                    {"type": "event", "traces": ev_traces, "key": f"ev_{i + 1}"}
                ))
        elif multi_inst:
            inst_dict = {}
            for tr in traces:
                k = _get_inst_key(tr)
                inst_dict.setdefault(k, []).append(tr)
            for k in sorted(inst_dict.keys()):
                desc = _get_friendly_desc(k)
                lbl = f"{k} ({desc}, {len(inst_dict[k])} ch)" if desc else f"{k} ({len(inst_dict[k])} ch)"
                items.append((lbl, {"type": "inst", "traces": inst_dict[k], "key": k}))
        else:
            by_file = {}
            for tr in traces:
                fn = getattr(tr.stats, "filename", None) or tr.id
                by_file.setdefault(fn, []).append(tr)
            if len(by_file) > 1:
                for idx, (fn, f_traces) in enumerate(by_file.items()):
                    fname = Path(fn).name if fn else f"Group {idx + 1}"
                    items.append((f"{fname} ({len(f_traces)} ch)", {"type": "file", "traces": f_traces, "key": f"file_{idx}"}))

        return items

    def _update_group_selector(self):
        """Refresh the group/event selector for the current station."""
        sta_idx = self.sta_sel.currentIndex()
        if sta_idx < 0 or sta_idx >= len(self.stations):
            self.group_sel.blockSignals(True)
            self.group_sel.clear()
            self.group_sel.setVisible(False)
            self.group_sel.blockSignals(False)
            return

        sta = self.stations[sta_idx]["sta"]
        items = self._analyze_station_groups(sta)

        self.group_sel.blockSignals(True)
        self.group_sel.clear()

        if len(items) > 1:
            for lbl, data in items:
                self.group_sel.addItem(lbl, data)

            all_stations = self.view_mode.currentText() == "All Stations"
            self.group_sel.setVisible(not all_stations)
            self.group_sel.setEnabled(not all_stations)

            target_idx = 1
            matched = False
            if self._preferred_channel_group:
                for idx in range(1, self.group_sel.count()):
                    d = self.group_sel.itemData(idx)
                    if d and isinstance(d, dict) and d.get("key") == self._preferred_channel_group:
                        target_idx = idx
                        matched = True
                        break
            if not matched and getattr(self, "_preferred_event_key", None):
                for idx in range(1, self.group_sel.count()):
                    d = self.group_sel.itemData(idx)
                    if d and isinstance(d, dict) and d.get("key") == self._preferred_event_key:
                        target_idx = idx
                        break
            self.group_sel.setCurrentIndex(target_idx)
        else:
            if items:
                self.group_sel.addItem(items[0][0], items[0][1])
            self.group_sel.setVisible(False)

        self.group_sel.blockSignals(False)

    def _get_selected_station_stream(self, sta):
        """Return the Stream of traces for `sta` respecting the active group_sel filter."""
        all_traces = [tr for tr in self.original_stream if tr.stats.station == sta]
        if not all_traces:
            return Stream()

        data = self.group_sel.currentData()
        if data and isinstance(data, dict) and "traces" in data:
            sel_traces = [tr for tr in data["traces"] if tr.stats.station == sta]
            if sel_traces:
                return Stream(sel_traces)

        return Stream(all_traces)

    def prev_station(self):
        cur = self.sta_sel.currentIndex()
        if cur > 0:
            self.sta_sel.setCurrentIndex(cur - 1)

    def next_station(self):
        cur = self.sta_sel.currentIndex()
        if cur < self.sta_sel.count() - 1:
            self.sta_sel.setCurrentIndex(cur + 1)

    def remove_current_station(self):
        """Remove currently selected station from the stream."""
        if self.sta_sel.currentIndex() < 0:
            return
        idx = self.sta_sel.currentIndex()
        sta = self.stations[idx]["sta"]

        reply = QMessageBox.question(
            self,
            "Remove",
            f"Remove station {sta}?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.original_stream = Stream(
                [tr for tr in self.original_stream if tr.stats.station != sta]
            )
            self.base_stream = Stream(
                [tr for tr in self.base_stream if tr.stats.station != sta]
            )
            self.picks = [p for p in self.picks if p["sta"] != sta]
            self._setup_after_load(target_idx=idx)

    def _sort_station_traces_grouped(self, sta_traces):
        """Sort traces by event, instrument priority, then component (Z, E, N).

        The ordered trace-key sequence is cached, so filter/view changes do not
        repeat temporal clustering and instrument grouping for unchanged data.
        """
        traces_list = list(sta_traces)
        if len(traces_list) <= 1:
            return traces_list

        sta = traces_list[0].stats.station
        signature = tuple(sorted(self._trace_key(tr) for tr in traces_list))
        cache_key = (sta, signature)
        cached_order = self._station_order_cache.get(cache_key)
        trace_by_key = {self._trace_key(tr): tr for tr in traces_list}
        if cached_order is not None and all(key in trace_by_key for key in cached_order):
            return [trace_by_key[key] for key in cached_order]

        inst_priority = {
            "HH": 10, "BH": 11, "LH": 12,
            "SH": 20, "EH": 21, "DP": 22,
            "HN": 30, "EN": 31, "HG": 32,
        }
        component_order = {
            "Z": 0, "E": 1, "N": 2,
            "3": 0, "2": 1, "1": 2,
            "R": 1, "T": 2,
        }

        def _inst_key(tr):
            loc = (getattr(tr.stats, "location", "") or "").strip()
            cha = (getattr(tr.stats, "channel", "") or "").strip()
            prefix = cha[:2] if len(cha) >= 2 else cha
            return f"{loc}.{prefix}" if loc else prefix

        def _inst_sort_key(inst_key):
            core = inst_key.split(".")[-1].upper()
            priority = next(
                (value for prefix, value in inst_priority.items() if core.startswith(prefix)),
                50,
            )
            return priority, inst_key

        def _component_sort_key(tr):
            cha = getattr(tr.stats, "channel", "") or ""
            comp = cha[-1].upper() if cha else ""
            return component_order.get(comp, 9)

        result = []
        for cluster in self._get_station_event_clusters(sta, traces_list):
            inst_dict = {}
            for tr in cluster:
                inst_dict.setdefault(_inst_key(tr), []).append(tr)

            for inst_key in sorted(inst_dict, key=_inst_sort_key):
                result.extend(sorted(inst_dict[inst_key], key=_component_sort_key))

        ordered_keys = tuple(self._trace_key(tr) for tr in result)
        self._station_order_cache[cache_key] = ordered_keys
        return result

    def rotate_phase(self):
        "Cycle between P-S phases"
        if self.ph_sel.currentText() == "S":
            self.ph_sel.setCurrentText("P")
        elif self.ph_sel.currentText() == "P":
            self.ph_sel.setCurrentText("S")
        else:
            self.ph_sel.setCurrentText("P")

    def update_plots(self, *args, reset_zoom=False):
        """Rebuild plots while suppressing intermediate widget repaints."""
        was_updates_enabled = self.win.updatesEnabled()
        self.win.setUpdatesEnabled(False)
        try:
            self._update_plots_impl(*args, reset_zoom=reset_zoom)
        finally:
            self.win.setUpdatesEnabled(was_updates_enabled)
            if was_updates_enabled:
                self.win.update()

    def _update_plots_impl(self, *args, reset_zoom=False):
        "Redraw all plots based on current filters and view mode"
        old_view_range = None
        if not reset_zoom and self.plots and self.view_wave.isChecked() and hasattr(self.plots[0], 'viewRange'):
            old_view_range = self.plots[0].viewRange()
        self.cancel_spectrum_window_selection()
        self._spec_window_marks = []  # the plots holding them are about to be destroyed
        self._x_refs = {}
        self.win.clear()  # ty: ignore[unresolved-attribute]
        self.plots = []
        if not self.original_stream or not self.stations:
            self.sta_count_label.setText("0/0")
            return

        params = {
            "demean": self.rmmean.isChecked(),
            "detrend": self.detrend.isChecked(),
            "normalize": self.normalize.isChecked(),
            "filter_type": self.filt_sel.currentText(),
            "low_f": self.f_low.value(),
            "high_f": self.f_high.value(),
        }

        mode = self.view_mode.currentText()
        theo_arrs = self._get_theoretical_arrivals()
        self._prepare_pick_render_index()

        if mode == "Focus Mode":
            self._plot_detail(params, old_view_range)
            return

        spectrum_processing_key = (
            params.get("demean"),
            params.get("detrend"),
            params.get("normalize"),
            params.get("filter_type"),
            round(params.get("low_f", 1.0), 3),  # ty: ignore[no-matching-overload]
            round(params.get("high_f", 20.0), 3),  # ty: ignore[no-matching-overload]
        )

        if mode == "Single Station":
            sta_idx = self.sta_sel.currentIndex()
            target_sta = [self.stations[sta_idx]["sta"]] if sta_idx >= 0 else []
            self.sta_count_label.setText(f"{sta_idx + 1}/{self.sta_sel.count()}")
            total_h = 300
            raw_target_st = self._get_selected_station_stream(target_sta[0]) if target_sta else Stream()
            try:
                proc_st = self._get_preprocessed_stream(raw_target_st, params)
            except Exception as exc:
                logger.exception("Error in pre-processing signals")
                QMessageBox.critical(
                    self,
                    "Error in pre-processing signals",
                    f"{type(exc).__name__}: {exc}",
                )
                return
        else:
            comp = self.comp_sel.currentData()
            filter_comp = comp is not None

            def _keep(st):
                return Stream([t for t in st if self._component_of(t) == comp])

            # With normalize, traces of a station/instrument share one factor:
            # preprocess the whole stream (cached) and filter afterwards.
            if filter_comp and not params.get("normalize"):
                raw_st = _keep(self.original_stream)
            else:
                raw_st = self.original_stream
            try:
                proc_st = self._get_preprocessed_stream(raw_st, params)
                if filter_comp and params.get("normalize"):
                    proc_st = _keep(proc_st)
            except Exception as exc:
                logger.exception("Error in pre-processing signals")
                QMessageBox.critical(
                    self,
                    "Error in pre-processing signals",
                    f"{type(exc).__name__}: {exc}",
                )
                return

            self.sta_count_label.setText("All")
            n_sta = len({t.stats.station for t in proc_st})
            total_h = (len(proc_st) * 150) + (n_sta * 40)

        traces_by_station = {}
        for trace in proc_st:
            traces_by_station.setdefault(trace.stats.station, []).append(trace)

        if mode == "Single Station":
            target_sta = [
                sta_name for sta_name in target_sta
                if sta_name in traces_by_station
            ]
        else:
            target_sta = []
            seen_sta = set()
            for station_info in self.stations:
                sta_name = station_info["sta"]
                if sta_name in traces_by_station and sta_name not in seen_sta:
                    target_sta.append(sta_name)
                    seen_sta.add(sta_name)
            for sta_name in traces_by_station:
                if sta_name not in seen_sta:
                    target_sta.append(sta_name)
                    seen_sta.add(sta_name)

        self.win.setMinimumHeight(max(total_h, 300))
        # Reference on every component (raw traces, same keys): changing the component
        # selector keeps the time zero
        self._x_refs = self._time_refs(raw_target_st if mode == "Single Station" else self.original_stream)
        first_p = None
        current_row = 0

        for station in target_sta:
            traces = self._sort_station_traces_grouped(traces_by_station.get(station, ()))
            self.win.addItem(
                pg.LabelItem(f"<b>STATION: {station}</b>", size="12pt", color=self.fg_color),
                row=current_row,  # ty: ignore[unknown-argument]
                col=0,  # ty: ignore[unknown-argument]
            )
            current_row += 1

            for tr in traces:
                p = self.win.addPlot(row=current_row, col=0)  # ty: ignore[unresolved-attribute]
                current_row += 1
                if first_p is None:
                    first_p = p

                # Color logic
                color = self._trace_color(tr.stats.channel)

                if self.view_wave.isChecked():
                    self._plot_waveform(
                        p, tr, color, theo_arrs, old_view_range,
                        normalized=self.normalize.isChecked(),
                    )
                    p.meta["proc_params"] = params
                else:
                    # Spectrum view
                    spectrum_token = (id(tr.data), spectrum_processing_key)
                    cached_spectrum = getattr(tr, "_cached_spectrum", None)
                    if cached_spectrum is None or cached_spectrum[0] != spectrum_token:
                        spectrum = utils.get_spectrum(tr)
                        tr._cached_spectrum = (spectrum_token, spectrum)
                    else:
                        spectrum = cached_spectrum[1]
                    f, s = spectrum
                    if len(f) == 0 or len(s) == 0:
                        continue
                    scale = self.spec_scale.currentText()
                    log_x = "Log" in scale.split("-")[0]
                    log_y = "Log" in scale.split("-")[1]
                    p.setLogMode(x=log_x, y=log_y)
                    if log_x:
                        valid_x = f > 0
                        f_plot = f[valid_x]
                        s_plot = s[valid_x]
                    else:
                        f_plot, s_plot = f, s
                    if log_y and len(s_plot) > 0:
                        valid_y = s_plot > 0
                        f_plot = f_plot[valid_y]
                        s_plot = s_plot[valid_y]
                    if len(f_plot) == 0 or len(s_plot) == 0:
                        continue

                    f_min, f_max = np.min(f_plot), np.max(f_plot)
                    s_min, s_max = np.min(s_plot), np.max(s_plot)
                    p.plot(
                        f_plot,
                        s_plot,
                        pen=pg.mkPen(color),
                        autoDownsample=True,
                        downsampleMethod='peak',
                        clipToView=True,
                    )

                    if log_x:
                        p.setXRange(np.log10(f_min), np.log10(f_max), padding=0.05)
                        p.setLimits(xMin=np.log10(f_min) - 1, xMax=np.log10(f_max) + 1)
                    else:
                        p.setXRange(0, f_max, padding=0.02)
                        p.setLimits(xMin=0, xMax=f_max * 1.1)
                    
                    if log_y:
                        s_min_safe = s_min if s_min > 0 else 1e-6
                        p.setYRange(np.log10(s_min_safe), np.log10(s_max), padding=0.05)
                        p.setLimits(yMin=np.log10(s_min_safe) - 1, yMax=np.log10(s_max) + 1)
                    else:
                        p.setYRange(0, s_max * 1.05, padding=0)
                        p.setLimits(yMin=0, yMax=s_max * 1.5)

                if p is not first_p:
                    p.setXLink(first_p)
                if hasattr(p, "meta"):
                    p.meta["event_key"] = self._trace_event_key_lookup.get(
                        self._trace_key(tr),
                        self._trace_event_key_lookup.get((tr.id, tr.stats.starttime.ns)),
                    )
                    p.meta["dur"] = tr.stats.npts * tr.stats.delta
                    p.meta["trace_id_start"] = (tr.id, tr.stats.starttime.ns)

                # Draw channel name
                fill_col = (255, 255, 255, 180) if self._is_light_bg(getattr(self, "current_bg", "#1e1e1e")) else (0, 0, 0, 180)
                label = pg.TextItem(
                    f"{tr.stats.channel}",
                    color=color,
                    anchor=(1, 0),
                    fill=fill_col,
                )
                p.addItem(label)
                label.setParentItem(p.vb)
                label.setPos(p.vb.boundingRect().width() - 20, 0)

                self.plots.append(p)

    def _time_refs(self, traces):
        """Common time zero of the panels when "Align traces" is checked.

        Traces overlapping in time form a group (one event); every trace of a group is drawn
        from the start of the earliest one. Returns {(id, start ns): reference UTCDateTime},
        empty when the option is off (each panel starts at its own trace).
        """
        refs = {}
        if not self.align_traces.isChecked():
            return refs
        group, g_start, g_end = [], None, None
        for tr in sorted(traces, key=lambda t: t.stats.starttime) + [None]:
            if tr is None or (group and tr.stats.starttime > g_end):
                for t in group:
                    refs[(t.id, t.stats.starttime.ns)] = g_start
                group, g_start, g_end = [], None, None
                if tr is None:
                    break
            if not group:
                g_start, g_end = tr.stats.starttime, tr.stats.endtime
            g_end = max(g_end, tr.stats.endtime)
            group.append(tr)
        return refs

    def _x_origin(self, tr):
        "(time of x = 0, x where the trace starts) of the panel of `tr`"
        ref = getattr(self, "_x_refs", {}).get((tr.id, tr.stats.starttime.ns))
        if ref is None:
            return tr.stats.starttime, 0.0
        return ref, float(tr.stats.starttime - ref)

    def _trace_color(self, chan):
        "Colour of a channel according to the Color Mode combo"
        chan = chan.upper()
        if self.color_mode.currentIndex() == 0:
            colors_cfg = self.config.get("colors", {})
            color = colors_cfg.get(chan[-1], colors_cfg.get("other", "gray"))
            if chan[-1] == "N" and self._is_light_bg(getattr(self, "current_bg", "#1e1e1e")):
                color = "#b7950b"
            return color
        return self.fg_color

    def _plot_waveform(self, p, tr, color, theo_arrs, old_view_range=None, normalized=False):
        "Time-domain trace on plot `p`, with its picks"
        dur = tr.stats.npts * tr.stats.delta
        ref, x_off = self._x_origin(tr)
        data_token = (id(tr.data), tr.stats.npts)
        cached_absmax = getattr(tr, "_cached_absmax", None)
        if cached_absmax is None or cached_absmax[0] != data_token:
            if len(tr.data) > 0:
                # max(abs(data)) without allocating a full temporary absolute-value array.
                data_min = float(np.min(tr.data))
                data_max_value = float(np.max(tr.data))
                data_max = max(abs(data_min), abs(data_max_value))
            else:
                data_max = 1.0
            if not np.isfinite(data_max) or data_max <= 0:
                data_max = 1.0
            tr._cached_absmax = (data_token, data_max)
        else:
            data_max = cached_absmax[1]
        p.setLimits(
            xMin=0,
            xMax=x_off + dur,
            yMin=-data_max * 10,
            yMax=data_max * 10,
        )
        if old_view_range is not None:
            p.setXRange(old_view_range[0][0], old_view_range[0][1], padding=0)
        else:
            p.setXRange(0, x_off + dur, padding=0)
        if normalized:
            p.setYRange(-1, 1)
        else:
            p.setYRange(-data_max, data_max)

        times = getattr(tr, "_cached_times", None)
        if times is None or len(times) != tr.stats.npts:
            times = tr.times()
            tr._cached_times = times

        # Zero reference line
        zero_pen = pg.mkPen(color=pg.mkColor(128, 128, 128, 90), width=1, style=Qt.PenStyle.DashLine)
        zero_line = pg.InfiniteLine(pos=0, angle=0, pen=zero_pen)
        zero_line.setZValue(-10)
        p.addItem(zero_line)

        p.plot(
            times + x_off if x_off else times,
            tr.data,
            pen=pg.mkPen(color, width=1.2),
            autoDownsample=True,
            downsampleMethod='peak',
            clipToView=True,
        )
        p.meta = {
            "sta": tr.stats.station,
            "cha": tr.stats.channel,
            "st": ref,
            "x_off": x_off,
            "dur": dur,
            "trace_key": self._trace_key(tr),
            "event_key": self._trace_event_key_lookup.get(self._trace_key(tr)),
        }
        p.pick_items = []
        self._draw_picks(p, tr, theo_arrs)

    def _draw_picks(self, p, tr, theo_arrs):
        "Existing picks and theoretical arrivals of `tr` on plot `p`"
        dur = tr.stats.npts * tr.stats.delta
        ref, x_off = self._x_origin(tr)

        y_max = 1.0
        if hasattr(p, "viewRange"):
            try:
                vr = p.viewRange()
                if len(vr) > 1 and len(vr[1]) > 1:
                    y_max = float(vr[1][1])
            except Exception:  # noqa: BLE001
                y_max = 1.0
        y_pick = y_max * 0.70
        y_theo = y_max * 0.50

        trace_key = self._trace_key(tr)
        trace_id_start = (tr.id, tr.stats.starttime.ns)
        event_key = self._trace_event_key_lookup.get(trace_key)
        if event_key is None:
            event_key = self._trace_event_key_lookup.get(trace_id_start)
        if hasattr(p, "meta"):
            p.meta["event_key"] = event_key
            p.meta["dur"] = dur
            p.meta["st"] = ref
            p.meta["x_off"] = x_off
            p.meta["trace_key"] = trace_key
            p.meta["trace_id_start"] = trace_id_start

        # On the scalogram the phase colours would blend into the colormap
        mono = getattr(p, "is_scalogram", False)
        mono_kw = {"color": QColor(0, 0, 0), "band_color": QColor(128, 128, 128, 110),
                   "text_fill": (255, 255, 255, 170)} if mono else {}

        if not hasattr(self, "show_picks") or self.show_picks.isChecked():
            picks_to_draw = self._picks_by_event_key.get(event_key, ())
            if not picks_to_draw:
                # Fallback: draw any pick matching this station that falls within trace bounds
                sta = tr.stats.station
                fallback_picks = []
                c_cfg = self.config.get("colors", {})
                for pk in self.picks:
                    if pk.get("sta") == sta:
                        try:
                            pk_t = UTCDateTime(pk.get("abs_t"))
                            t_rel = pk_t - tr.stats.starttime
                            if 0 <= t_rel <= dur:
                                ph = (pk.get("phase") or "").strip().upper()
                                if ph.startswith("P"):
                                    col = QColor(c_cfg.get("pick_p", "#2ecc71"))
                                elif ph.startswith("S"):
                                    col = QColor(c_cfg.get("pick_s", "#e056fd"))
                                else:
                                    col = QColor(c_cfg.get("pick_line", "#8e44ad"))
                                fallback_picks.append((pk, pk_t, col))
                        except Exception:
                            pass
                picks_to_draw = fallback_picks

            for pk, pick_time, color in picks_to_draw:
                t_rel = pick_time - ref
                if x_off <= t_rel <= x_off + dur:
                    self._add_visual_pick(
                        p,
                        t_rel,
                        pk.get("phase") or "Custom",
                        pk.get("uncertainty", 0.0),
                        **({"color": color} | mono_kw),
                        y_pos=y_pick,
                    )

        # Draw theoretical arrivals
        if tr.stats.station in theo_arrs:
            for ph, arr_time in theo_arrs[tr.stats.station].items():
                t_rel = arr_time - ref
                if x_off <= t_rel <= x_off + dur:
                    ph_u = ph.upper()
                    if ph_u.startswith("P"):
                        t_col = QColor(46, 204, 113, 140)
                    elif ph_u.startswith("S"):
                        t_col = QColor(224, 86, 253, 140)
                    else:
                        t_col = QColor(142, 68, 173, 140)
                    self._add_visual_pick(
                        p, t_rel, f"{ph} (theo)", 0.0, **({"color": t_col} | mono_kw),
                        style=Qt.PenStyle.DashDotLine, y_pos=y_theo,)

    def _detail_blocks(self, raw_st, raw_disp_st, proc_st, comp=None):
        """One (raw, raw_disp, processed) trio per source file.

        With `comp` only the traces of that component are used, so each file gives the
        block of that component (files without it give none). Without `comp`, the first
        component of each file:
        One file per component -> every file gives a block.
        One file per station   -> a single block, for the first component (Z before N, E).
        """
        by_file = {}
        for raw, raw_disp, proc in zip(raw_st, raw_disp_st, proc_st):
            if comp is not None and self._component_of(raw) != comp:
                continue
            key = raw.stats.get("filename") or raw.id  # no filename: one trace = one block
            by_file.setdefault(key, []).append((raw, raw_disp, proc))
        firsts = [
            max(pairs, key=lambda rp: rp[0].stats.channel[-1])
            for pairs in by_file.values()
        ]
        return sorted(firsts, key=lambda rp: rp[0].stats.channel[-1], reverse=True)

    def _plot_detail(self, params, old_view_range=None):
        """Focus Mode panels for the current station, one block per file."""
        sta_idx = self.sta_sel.currentIndex()
        if sta_idx < 0:
            return
        sta = self.stations[sta_idx]["sta"]
        self.sta_count_label.setText(f"{sta_idx + 1}/{self.sta_sel.count()}")

        # The whole station is preprocessed, so normalisation is shared between its
        # components as in the other modes. select() keeps the order, hence the zip.
        raw_st = self._get_selected_station_stream(sta)
        raw_params = {
            "demean": params.get("demean", False),
            "detrend": params.get("detrend", False),
            "normalize": False,
            "filter_type": "None",
            "low_f": 1.0,
            "high_f": 20.0,
        }
        raw_disp_st = self._get_preprocessed_stream(raw_st, raw_params)
        proc_st = self._get_preprocessed_stream(raw_st, params)
        comp = self.comp_sel.currentData()
        blocks = self._detail_blocks(raw_st, raw_disp_st, proc_st, comp)
        if not blocks:
            if comp is not None and len(raw_st):
                self.win.addItem(  # ty: ignore[unresolved-attribute]
                    pg.LabelItem(f"Station {sta}: no component {comp}", size="12pt", color=self.fg_color)
                )
            return

        theo_arrs = self._get_theoretical_arrivals()
        self._x_refs = self._time_refs(raw_st)  # all components: same zero when switching

        self.win.setMinimumHeight(max(len(blocks) * (3 * 150 + 40), 300))
        duration = self.scalo_duration.value()
        first_p = None
        row = 0
        for raw, raw_disp, proc in blocks:
            cha = raw.stats.channel
            color = self._trace_color(cha)
            self.win.addItem(
                pg.LabelItem(f"<b>STATION: {sta} - {cha}</b>", size="12pt", color=self.fg_color),
                row=row,  # ty: ignore[unknown-argument]
                col=0,  # ty: ignore[unknown-argument]
            )
            p_raw = self.win.addPlot(row=row + 1, col=0)  # ty: ignore[unresolved-attribute]
            p_filt = self.win.addPlot(row=row + 2, col=0)  # ty: ignore[unresolved-attribute]
            p_scalo = self.win.addPlot(row=row + 3, col=0)  # ty: ignore[unresolved-attribute]
            row += 4
            for p in (p_raw, p_filt, p_scalo):
                p.getAxis("left").setWidth(60)  # same width: linked X axes stay aligned

            self._plot_waveform(p_raw, raw_disp, color, theo_arrs, old_view_range, normalized=False)
            self._plot_waveform(
                p_filt, proc, color, theo_arrs, old_view_range, normalized=params["normalize"]
            )
            p_raw.meta["proc_params"] = raw_params  # also the scalogram's (same dict)
            p_raw.meta["panel"] = "Raw"
            p_filt.meta["proc_params"] = params
            p_filt.meta["panel"] = "Filtered"
            p_scalo.meta = p_raw.meta  # needed by _start_picking when clicking on the scalogram
            self._plot_scalogram(p_scalo, raw, duration, old_view_range, theo_arrs)

            event_key = self._trace_event_key_lookup.get(
                self._trace_key(raw),
                self._trace_event_key_lookup.get((raw.id, raw.stats.starttime.ns)),
            )
            for panel in (p_raw, p_filt, p_scalo):
                if not hasattr(panel, "meta"):
                    panel.meta = {}
                panel.meta["event_key"] = event_key
                panel.meta["dur"] = raw.stats.npts * raw.stats.delta
                panel.meta["trace_key"] = self._trace_key(raw)
                panel.meta["trace_id_start"] = (raw.id, raw.stats.starttime.ns)

            if first_p is None:
                first_p = p_raw
            for panel in (p_raw, p_filt, p_scalo):
                if panel is not first_p:
                    panel.setXLink(first_p)

            p_raw.setLabel("left", "Raw")
            p_filt.setLabel("left", "Filtered")
            self._add_inner_axis_label(p_scalo, "Time (s)")
            self.plots.extend([p_raw, p_filt, p_scalo])  # plots[0] is always a raw panel

        # Linked X axes sync through the on-screen geometry of the panels: compute the layout
        # first and re-apply the range, otherwise the view can start a few seconds later
        self.win.ci.layout.activate()  # ty: ignore[unresolved-attribute]
        if old_view_range is not None:
            first_p.setXRange(old_view_range[0][0], old_view_range[0][1], padding=0)  # ty: ignore[unresolved-attribute]
        else:
            if self._x_refs:
                x_end = max(self._x_origin(raw)[1] + raw.stats.npts * raw.stats.delta for raw, _d, _p in blocks)
            else:
                x_end = blocks[0][0].stats.npts * blocks[0][0].stats.delta
            first_p.setXRange(0, x_end, padding=0)  # ty: ignore[unresolved-attribute]

    def _add_inner_axis_label(self, p, text):
        """X axis label drawn inside the plot, bottom right.

        An axis label would take height from the plot area, making this panel shorter
        than the others of the block.
        """
        label = pg.TextItem(text, color=(0, 0, 0), anchor=(1, 1), fill=(255, 255, 255, 170))
        label.setParentItem(p.vb)  # view-box coordinates (pixels), not data coordinates
        label.setZValue(100)

        def place():
            rect = p.vb.boundingRect()
            label.setPos(rect.width() - 4, rect.height() - 4)

        p.vb.sigResized.connect(place)
        place()

    def _plot_scalogram(self, p, tr, duration, old_view_range, theo_arrs):
        "Scalogram of the raw trace."
        if tr.stats.npts < 2:
            return
        key = (self._trace_key(tr), round(duration, 3))
        if key not in self._scalo_cache:
            if len(self._scalo_cache) >= 12:
                self._scalo_cache.pop(next(iter(self._scalo_cache)))
            # Apply cosine taper on a copy to eliminate edge artifacts/flaring
            scalo_tr = tr.copy()
            scalo_tr.taper(max_percentage=0.05, type="cosine")
            self._scalo_cache[key] = utils.Morlet_scalogram(scalo_tr.data, scalo_tr.stats.delta, duration)
        if self._scalo_cache[key] is None:  # flat or non-finite trace
            return
        db, freqs, width, levels = self._scalo_cache[key]

        # Rows are evenly spaced in log10(f): the Y axis is log10(f) with ticks in Hz
        dur = tr.stats.npts * tr.stats.delta
        _ref, x_off = self._x_origin(tr)
        y = np.log10(freqs)
        dy = (y[-1] - y[0]) / (len(y) - 1)

        img = pg.ImageItem()
        img.setImage(db.T, autoLevels=False)  # (n_time, n_freq): x = time, y = frequency
        img.setLevels(levels)
        img.setLookupTable(utils.jet_colormap())
        img.setRect(QRectF(x_off, y[0] - dy / 2, width, (y[-1] - y[0]) + dy))
        p.addItem(img)

        # Frequencies of interest: tick labels and thin horizontal guide lines
        ticks = [f for f in (1, 2, 5, 10, 20, 30) if freqs[0] <= f <= freqs[-1]]
        for f in ticks:
            p.addItem(pg.InfiniteLine(pos=np.log10(f), angle=0, pen=pg.mkPen((0, 0, 0, 77))))
        p.getAxis("left").setTicks([[(np.log10(f), f"{f:g}") for f in ticks]])
        p.setLabel("left", "Wavelet frequency (Hz)")

        # The view starts exactly at the lowest frequency (1 Hz)
        p.setLimits(xMin=0, xMax=x_off + dur, yMin=y[0], yMax=y[-1] + dy / 2)
        p.setYRange(y[0], y[-1] + dy / 2, padding=0)
        if old_view_range is not None:
            p.setXRange(old_view_range[0][0], old_view_range[0][1], padding=0)
        else:
            p.setXRange(0, x_off + dur, padding=0)

        p.pick_items = []
        p.is_scalogram = True  # picks drawn in black/grey: the colormap would hide them
        self._draw_picks(p, tr, theo_arrs)  # picks are shown on the scalogram too

    def _start_picking(self, scene_pos):
        target_p = None
        for p in self.plots:
            if p.sceneBoundingRect().contains(scene_pos):
                target_p = p
                break
        if target_p is None or not hasattr(target_p, "meta"):
            return
        
        mouse_point = target_p.vb.mapSceneToView(scene_pos)
        self.pick_start_point = scene_pos
        pick_abs_time = target_p.meta["st"] + mouse_point.x()
        event_key = target_p.meta.get("event_key")

        phase = self.ph_sel.currentText()
        if phase == "Custom":
            txt = self.ph_custom.text().strip()
            phase = txt if txt else "Custom"

        self.current_picking_data = {
            "sta": target_p.meta["sta"],
            "cha_source": target_p.meta["cha"],
            "phase": phase,
            "abs_t": str(pick_abs_time),
            "t_rel": mouse_point.x() - target_p.meta.get("x_off", 0.0),
            "polarity": self.polarity_sel.currentText(),
            "onset": self.onset_sel.currentText(),
        }

        self._active_pick_target_plot = target_p
        self._active_pick_abs_time = pick_abs_time
        self.active_pick_items = []
        # Only mirror the temporary pick across components of this station/event.
        candidate_plots = [target_p]
        if event_key is not None:
            candidate_plots = [
                plot for plot in self.plots
                if getattr(plot, "meta", {}).get("sta") == target_p.meta.get("sta")
                and getattr(plot, "meta", {}).get("event_key") == event_key
            ]

        for plot in candidate_plots:
            meta = getattr(plot, "meta", {})
            start_time = meta.get("st")
            duration = meta.get("dur")
            if start_time is None:
                continue
            center = float(pick_abs_time - start_time)
            x_off = meta.get("x_off", 0.0)
            if duration is not None and not (x_off <= center <= x_off + float(duration)):
                continue
            pick_item = pg.LinearRegionItem(
                values=[center, center],
                brush=pg.mkBrush(142, 68, 173, 100),
                pen=pg.mkPen("black", width=2),
                movable=False,
            )
            plot.addItem(pick_item)
            self.active_pick_items.append((plot, pick_item, center))

    # ------------------------------------------------ window spectrum (plugin)
    def start_spectrum_window_selection(self):
        """Start the two-click selection of a window whose spectrum is shown by the plugin."""
        if self._spec_sel is not None:  # second press of the shortcut: cancel
            self.cancel_spectrum_window_selection()
            return
        if not self.original_stream:
            QMessageBox.warning(self, "No Data Loaded", "Please load seismic waveforms first.")
            return
        if not self.view_wave.isChecked():
            QMessageBox.information(
                self, "Window Spectrum", "Switch to the Waveform view to select a time window."
            )
            return
        if self.active_pick_items:
            return
        self._clear_spectrum_window_marks()
        self._spec_sel = {"plot": None, "t0": None, "regions": []}
        self.win.setCursor(Qt.CursorShape.CrossCursor)
        self._show_spectrum_hint("Window spectrum: click the <b>start</b> of the window (Esc / right click: cancel)")

    def cancel_spectrum_window_selection(self):
        """Abort a window selection in progress (if any)."""
        if self._spec_sel is None:
            return
        for plot, region, _offset in self._spec_sel["regions"]:
            try:
                plot.removeItem(region)
            except Exception:  # noqa: BLE001, S110
                pass
        self._spec_sel = None
        self.win.unsetCursor()
        self._show_spectrum_hint(None)

    def _show_spectrum_hint(self, html):
        """Overlay hint on the plot area during the selection (None hides it)."""
        label = getattr(self, "_spec_hint", None)
        if html is None:
            if label is not None:
                label.hide()
            return
        if label is None:
            label = QLabel(self.scroll)
            label.setTextFormat(Qt.TextFormat.RichText)
            label.setStyleSheet(
                "background-color: rgba(52, 152, 219, 220); color: white;"
                "border-radius: 4px; padding: 4px 8px;"
            )
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            self._spec_hint = label
        label.setText(html)
        label.adjustSize()
        label.move(12, 8)
        label.raise_()
        label.show()

    def _clear_spectrum_window_marks(self):
        """Remove the marks of the window shown in the spectrum dialog."""
        for plot, region in getattr(self, "_spec_window_marks", []):
            try:
                plot.removeItem(region)
            except Exception:  # noqa: BLE001, S110
                pass
        self._spec_window_marks = []

    def _spectrum_selection_click(self, event):
        sel = self._spec_sel
        if event.button() == Qt.MouseButton.RightButton:
            self.cancel_spectrum_window_selection()
            return
        if event.button() != Qt.MouseButton.LeftButton:
            return
        scene_pos = event.scenePos()

        if sel["plot"] is None:
            target = next(
                (p for p in self.plots
                 if p.sceneBoundingRect().contains(scene_pos) and "proc_params" in getattr(p, "meta", {})),
                None,
            )
            if target is None:
                return
            x = self._clamp_to_plot(target, target.vb.mapSceneToView(scene_pos).x())
            sel["plot"], sel["t0"] = target, x
            # Mirror the window on the components of the same station/event, as for picks
            meta = target.meta
            siblings = [target] + [
                p for p in self.plots
                if p is not target and getattr(p, "meta", {}).get("sta") == meta.get("sta")
                and getattr(p, "meta", {}).get("event_key") == meta.get("event_key")
                and getattr(p, "meta", {}).get("st") is not None
            ]
            for plot in siblings:
                offset = float(meta["st"] - plot.meta["st"])
                region = pg.LinearRegionItem(
                    values=[x + offset, x + offset],
                    brush=pg.mkBrush(52, 152, 219, 60),
                    pen=pg.mkPen("#3498db", width=2),
                    movable=False,
                )
                region.setZValue(10 if getattr(plot, "is_scalogram", False) else -5)
                plot.addItem(region)
                sel["regions"].append((plot, region, offset))
            self._show_spectrum_hint(
                "Window spectrum: click the <b>end</b> of the window (Esc / right click: cancel)"
            )
            return

        target = sel["plot"]
        x = self._clamp_to_plot(target, target.vb.mapSceneToView(scene_pos).x())
        t0, t1 = sorted((sel["t0"], x))
        delta = 1.0 / max(self._plot_sampling_rate(target), 1e-9)
        if t1 - t0 < 4 * delta:
            self._show_spectrum_hint(
                "Window too short: click the <b>end</b> of the window again (Esc / right click: cancel)"
            )
            return
        abs0, abs1 = target.meta["st"] + t0, target.meta["st"] + t1
        regions = sel["regions"]
        sel["regions"] = []  # kept on screen as the mark of the window shown in the dialog
        self.cancel_spectrum_window_selection()
        self._spec_window_marks = [(plot, region) for plot, region, _o in regions]
        for _plot, region, offset in regions:
            region.setRegion([t0 + offset, t1 + offset])
        self._open_spectrum_window(target, abs0, abs1)

    def _spectrum_selection_move(self, pos):
        sel = self._spec_sel
        target = sel["plot"]
        if target is None:
            return
        x = self._clamp_to_plot(target, target.vb.mapSceneToView(pos).x())
        lo, hi = sorted((sel["t0"], x))
        for _plot, region, offset in sel["regions"]:
            region.setRegion([lo + offset, hi + offset])

    @staticmethod
    def _clamp_to_plot(plot, x):
        dur = plot.meta.get("dur")
        x_off = plot.meta.get("x_off", 0.0)
        x = max(x_off, float(x))
        return min(x, x_off + float(dur)) if dur is not None else x

    def _plot_sampling_rate(self, plot):
        key = plot.meta.get("trace_key")
        for tr in self.original_stream:
            if self._trace_key(tr) == key:
                return tr.stats.sampling_rate
        return 100.0

    def _spectrum_window_traces(self, target, abs0, abs1):
        """Traces of the station/event of `target`, processed as its panel and cut to [abs0, abs1]."""
        meta = target.meta
        sta, event_key = meta["sta"], meta.get("event_key")
        if self.view_mode.currentText() == "All Stations":
            raw_st = Stream([tr for tr in self.original_stream if tr.stats.station == sta])
        else:
            raw_st = self._get_selected_station_stream(sta)
        proc_st = self._get_preprocessed_stream(raw_st, meta["proc_params"])
        out = []
        for tr in proc_st:
            if event_key is not None and self._trace_event_key_lookup.get(self._trace_key(tr)) != event_key:
                continue
            if tr.stats.starttime > abs1 or tr.stats.endtime < abs0:
                continue
            cut = tr.slice(abs0, abs1).copy()
            if cut.stats.npts >= 2:
                out.append(cut)
        return out

    @staticmethod
    def _describe_processing(params, panel=None):
        steps = []
        if params.get("demean"):
            steps.append("demean")
        if params.get("detrend"):
            steps.append("detrend")
        f_type = params.get("filter_type") or "None"
        if f_type != "None":
            low, high = params.get("low_f", 1.0), params.get("high_f", 20.0)
            if "BandPass" in f_type:
                steps.append(f"band-pass {low:g}–{high:g} Hz")
            elif "LowPass" in f_type:
                steps.append(f"low-pass {high:g} Hz")
            elif "HighPass" in f_type:
                steps.append(f"high-pass {low:g} Hz")
        if params.get("normalize"):
            steps.append("normalized")
        text = ", ".join(steps) if steps else "no processing"
        return f"{panel} ({text})" if panel else text

    def _open_spectrum_window(self, target, abs0, abs1):
        """Open (or update) the window-spectrum plugin for the selected window."""
        try:
            traces = self._spectrum_window_traces(target, abs0, abs1)
        except Exception as exc:
            logger.exception("Error preparing the window spectrum")
            QMessageBox.critical(self, "Window Spectrum", f"{type(exc).__name__}: {exc}")
            self._clear_spectrum_window_marks()
            return
        if not traces:
            QMessageBox.warning(self, "Window Spectrum", "No data in the selected window.")
            self._clear_spectrum_window_marks()
            return

        try:
            try:
                from config.plugins.spectrum_window_plugin import SpectrumWindowDialog
            except ImportError:
                try:
                    from plugins.spectrum_window_plugin import SpectrumWindowDialog  # ty: ignore[import-not-found]
                except ImportError:
                    from spectrum_window_plugin import SpectrumWindowDialog  # ty: ignore[import-not-found]
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "Plugin Error", f"Failed to load Window Spectrum plugin:\n\n{e}")
            self._clear_spectrum_window_marks()
            return

        panel = target.meta.get("panel")
        info = {
            "station": target.meta["sta"],
            "start": abs0,
            "end": abs1,
            "source": self._describe_processing(target.meta["proc_params"], panel),
        }
        if self._spectrum_dialog is None:
            self._spectrum_dialog = SpectrumWindowDialog(parent=self)
            self._spectrum_dialog.finished.connect(lambda _r: self._clear_spectrum_window_marks())
        self._spectrum_dialog.set_window(traces, channel=target.meta.get("cha"), info=info)
        self._spectrum_dialog.show()
        self._spectrum_dialog.raise_()
        self._spectrum_dialog.activateWindow()

    def start_pick_from_shortcut(self, phase):
        if (not self.last_mouse_pos or not self.view_wave.isChecked() or self.active_pick_items
                or self._spec_sel is not None):
            return
        self.ph_sel.setCurrentText(phase)
        self._start_picking(self.last_mouse_pos)

    def on_mouse_click_release(self, event):
        """Start or finalize a pick on mouse click."""
        if self._spec_sel is not None:
            self._spectrum_selection_click(event)
            return
        if hasattr(self, "active_pick_items") and self.active_pick_items:
            # End picking
            first_pick_item = self.active_pick_items[0][1]
            unc = (
                first_pick_item.getRegion()[1]
                - first_pick_item.getRegion()[0]
            ) / 2
            self.current_picking_data["uncertainty"] = round(unc, 4)  # ty: ignore[invalid-assignment]
            
            if self.picking_mode_sel.currentText() == "Popup":
                cur_phase = self.current_picking_data.get("phase", "P")  # ty: ignore[unresolved-attribute]
                cust_init = ""
                if cur_phase not in ["P", "S"]:
                    cust_init = "" if cur_phase == "Custom" else cur_phase
                elif self.ph_sel.currentText() == "Custom":
                    cust_init = self.ph_custom.text().strip()
                dialog = PickDetailsDialog(
                    self, 
                    default_phase=cur_phase,
                    custom_phase=cust_init
                )
                if dialog.exec():
                    data = dialog.get_data()
                    self.current_picking_data["phase"] = data["phase"]  # ty: ignore[invalid-assignment]
                    self.current_picking_data["polarity"] = data["polarity"]  # ty: ignore[invalid-assignment]
                    self.current_picking_data["onset"] = data["onset"]  # ty: ignore[invalid-assignment]
                    self.picks.append(self.current_picking_data)
            else:
                self.picks.append(self.current_picking_data)

            for plot, pick_item, _center in self.active_pick_items:
                try:
                    plot.removeItem(pick_item)
                except Exception:  # noqa: BLE001, S110
                    pass
            self.active_pick_items = []
            self._active_pick_target_plot = None
            self._active_pick_abs_time = None
            self.update_table()
            self.update_pick_overlays()
            return

        if event.button() == Qt.MouseButton.LeftButton and self.view_wave.isChecked():
            self._start_picking(event.scenePos())

    def on_mouse_move(self, pos):
        """Update uncertainty visual range based on vertical mouse movement."""
        self.last_mouse_pos = pos
        if self._spec_sel is not None:
            self._spectrum_selection_move(pos)
            return
        if self.active_pick_items and self.pick_start_point and self._active_pick_target_plot:
            diff_y = abs(pos.y() - self.pick_start_point.y())
            view_range = self._active_pick_target_plot.viewRange()[0]
            uncertainty = (diff_y / 500) * (view_range[1] - view_range[0])
            for _plot, item, t_center in self.active_pick_items:
                item.setRegion([t_center - uncertainty, t_center + uncertainty])

    def _add_visual_pick(self, plot, x_pos, label, uncertainty=0.0, color=None, style=Qt.PenStyle.DashLine, y_pos=None,
                         band_color=None, text_fill=None):
        c_cfg = self.config.get("colors", {})
        
        if color:
            main_color = color
        else:
            lbl_clean = label.upper().replace("(THEO)", "").strip()
            if lbl_clean.startswith("P"):
                main_color = "#2ecc71" 
            elif lbl_clean.startswith("S"):
                main_color = "magenta" 
            else:
                main_color = c_cfg.get("pick_line", "#8e44ad")

        items = []
        if uncertainty > 0:
            if band_color is not None:
                brush_color = pg.mkColor(band_color)
            else:
                brush_color = pg.mkColor(main_color)
                brush_color.setAlpha(c_cfg.get("pick_area_alpha", 50))
            region = pg.LinearRegionItem(
                values=[x_pos - uncertainty, x_pos + uncertainty],
                brush=pg.mkBrush(brush_color),
                pen=pg.mkPen(None),
                movable=False,
            )
            plot.addItem(region)
            items.append(region)

        line = pg.InfiniteLine(
            pos=x_pos,
            angle=90,
            pen=pg.mkPen(main_color, width=1.7, style=style),
        )
        plot.addItem(line)
        items.append(line)
        
        if y_pos is None:
            y_max = 1.0
            if hasattr(plot, "viewRange"):
                try:
                    vr = plot.viewRange()
                    if len(vr) > 1 and len(vr[1]) > 1:
                        y_max = float(vr[1][1])
                except Exception:  # noqa: BLE001
                    y_max = 1.0
            y_pos = y_max * 0.82

        text = pg.TextItem(label, color=main_color, anchor=(0, 1), fill=text_fill)
        font = QFont()
        font.setBold(True)
        if "(theo)" in label:
            font.setPointSize(12)
        else:
            font.setPointSize(16)
        text.setFont(font)
        plot.addItem(text)
        text.setPos(x_pos, y_pos)
        items.append(text)

        if hasattr(plot, "pick_items"):
            plot.pick_items.extend(items)

    def update_table(self):
        self.table.blockSignals(True) 
        self.table.setSortingEnabled(False)
        
        self.table.setRowCount(len(self.picks))
        for i, pk in enumerate(self.picks):
            pol_val = utils.normalize_polarity(pk.get("polarity", "undecidable"))
            onset_val = utils.normalize_onset(pk.get("onset", "Unknown"))
            items = [
                QTableWidgetItem(pk["sta"]),
                QTableWidgetItem(pk["cha_source"]),
                QTableWidgetItem(pk["phase"]),
                QTableWidgetItem(pk["abs_t"].split('T')[0]),
                QTableWidgetItem(pk["abs_t"].split("T")[-1][:-1]),
                QTableWidgetItem(str(pk.get("uncertainty", 0.0))),
                QTableWidgetItem(pol_val),
                QTableWidgetItem(onset_val)
            ]
            
            for col, item in enumerate(items):
                item.setData(Qt.ItemDataRole.UserRole, i)
                if col in (0, 1, 6, 7):
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                else:
                    item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
                self.table.setItem(i, col, item)

            cb_pol = QComboBox()
            cb_pol.addItems(["undecidable", "positive", "negative"])
            cb_pol.setCurrentText(pol_val)
            cb_pol.currentTextChanged.connect(
                lambda val, p=pk, row_idx=i: self._on_pick_polarity_changed(p, row_idx, val)
            )
            self.table.setCellWidget(i, 6, cb_pol)

            cb_onset = QComboBox()
            cb_onset.addItems(["Unknown", "Emergent", "Impulsive"])
            cb_onset.setCurrentText(onset_val)
            cb_onset.currentTextChanged.connect(
                lambda val, p=pk, row_idx=i: self._on_pick_onset_changed(p, row_idx, val)
            )
            self.table.setCellWidget(i, 7, cb_onset)

            btn = QPushButton("Remove")
            btn.setStyleSheet("background-color: #a2292b; color: white;")
            btn.clicked.connect(lambda _, p=pk: self.delete_pick_by_ref(p))
            self.table.setCellWidget(i, 8, btn)
            
        self.table.blockSignals(False)
        self.table.setSortingEnabled(True)
        if hasattr(self, "phase_diff_text"):
            self.update_phase_differences()

    def _on_pick_polarity_changed(self, pk, row, val):
        norm_val = utils.normalize_polarity(val)
        pk["polarity"] = norm_val
        item = self.table.item(row, 6)
        if item:
            item.setText(norm_val)

    def _on_table_polarity_changed(self, pk_idx, row, val):
        if 0 <= pk_idx < len(self.picks):
            norm_val = utils.normalize_polarity(val)
            self.picks[pk_idx]["polarity"] = norm_val
            item = self.table.item(row, 6)
            if item:
                item.setText(norm_val)

    def _on_pick_onset_changed(self, pk, row, val):
        norm_val = utils.normalize_onset(val)
        pk["onset"] = norm_val
        item = self.table.item(row, 7)
        if item:
            item.setText(norm_val)

    def _on_table_onset_changed(self, pk_idx, row, val):
        if 0 <= pk_idx < len(self.picks):
            norm_val = utils.normalize_onset(val)
            self.picks[pk_idx]["onset"] = norm_val
            item = self.table.item(row, 7)
            if item:
                item.setText(norm_val)

    def delete_pick_by_ref(self, pk):
        if pk in self.picks:
            self.picks.remove(pk)
            if hasattr(self, "original_stream") and self.original_stream:
                utils.remove_pick_from_sac(
                    self.original_stream, 
                    pk["sta"], 
                    pk["cha_source"], 
                    pk["phase"]
                )
            self.update_table()
            self.update_pick_overlays()

    def delete_pick(self, idx):
        if 0 <= idx < len(self.picks):
            pk = self.picks.pop(idx)
            if hasattr(self, "original_stream") and self.original_stream:
                utils.remove_pick_from_sac(
                    self.original_stream, 
                    pk["sta"], 
                    pk["cha_source"], 
                    pk["phase"]
                )
            self.update_table()
            self.update_pick_overlays()

    def update_pick_overlays(self):
        """Update only pick lines and labels on existing plots without rebuilding."""
        if not self.plots:
            return
        try:
            self._prepare_pick_render_index()
            theo_arrs = self._get_theoretical_arrivals()
            trace_lookup = {self._trace_key(tr): tr for tr in self.original_stream}
            trace_id_start_lookup = {
                (tr.id, tr.stats.starttime.ns): tr for tr in self.original_stream
            }
            simple_lookup = {}
            for tr in self.original_stream:
                simple_lookup.setdefault(
                    (tr.stats.station, tr.stats.channel, tr.stats.starttime.ns), tr
                )
            for plot in self.plots:
                meta = getattr(plot, "meta", None)
                if not meta:
                    continue
                for item in getattr(plot, "pick_items", ()):
                    try:
                        plot.removeItem(item)
                    except Exception:  # noqa: BLE001, S110
                        pass
                plot.pick_items = []
                matched_tr = trace_lookup.get(meta.get("trace_key"))
                if matched_tr is None:
                    matched_tr = trace_id_start_lookup.get(meta.get("trace_id_start"))
                if matched_tr is None:
                    st_meta = meta.get("st")
                    st_ns = getattr(st_meta, "ns", st_meta)
                    matched_tr = simple_lookup.get(
                        (meta.get("sta"), meta.get("cha"), st_ns)
                    )
                if matched_tr is None:
                    matched_tr = next(
                        (tr for tr in self.original_stream
                         if tr.stats.station == meta.get("sta") and tr.stats.channel == meta.get("cha")),
                        None,
                    )
                if matched_tr is not None:
                    self._draw_picks(plot, matched_tr, theo_arrs)
        except Exception:
            logging.exception("Error updating pick overlays")

    def update_phase_differences(self):
        """Update the Phase Time Differences (Δt) display panel."""
        if not hasattr(self, "phase_diff_text") or not hasattr(self, "diff_mode_sel"):
            return

        if not self.picks:
            self.phase_diff_text.setHtml("<span style='color: gray;'><i>No picks available.</i></span>")
            return

        mode = self.diff_mode_sel.currentText()

        def _get_utc(pk):
            try:
                return UTCDateTime(pk["abs_t"])
            except Exception:  # noqa: BLE001
                return None

        is_dark = getattr(self, "fg_color", "#000000") == "#ffffff"
        head_color = "#5dade2" if is_dark else "#2746ae"
        hl_color = "#f39c12" if is_dark else "#d35400"
        sec_color = "#2ecc71" if is_dark else "#27ae60"

        if mode == "Network Summary":
            html = ["<div style='font-family: sans-serif; font-size: 11px;'>"]
            html.append(f"<b style='color: {head_color};'>=== NETWORK SUMMARY ===</b><br>")

            # 1. S - P across all stations
            sta_picks = {}
            for pk in self.picks:
                sta = pk.get("sta")
                if sta and _get_utc(pk):
                    sta_picks.setdefault(sta, []).append(pk)

            sp_results = []
            for sta, pks in sta_picks.items():
                p_pks = [p for p in pks if (p.get("phase") or "").strip().upper().startswith("P")]
                s_pks = [p for p in pks if (p.get("phase") or "").strip().upper().startswith("S")]
                if p_pks and s_pks:
                    p_first = min(p_pks, key=lambda x: _get_utc(x))
                    s_first = min(s_pks, key=lambda x: _get_utc(x))
                    dt_sp = float(_get_utc(s_first) - _get_utc(p_first))
                    sp_results.append((sta, dt_sp, p_first.get("phase"), s_first.get("phase")))

            html.append(f"<br><b style='color: {hl_color};'>S - P Times:</b><br>")
            if sp_results:
                sp_sorted = sorted(sp_results, key=lambda x: x[1])
                min_sta, min_sp, _, _ = sp_sorted[0]
                max_sta, max_sp, _, _ = sp_sorted[-1]

                html.append(f"&nbsp;• <b>Min S-P:</b> <code>{min_sp:.3f} s</code> ({min_sta})<br>")
                html.append(f"&nbsp;• <b>Max S-P:</b> <code>{max_sp:.3f} s</code> ({max_sta})<br>")
                if len(sp_sorted) > 1:
                    html.append(f"&nbsp;• <b>Range:</b> <code>{(max_sp - min_sp):.3f} s</code><br>")

                html.append("<br><b>Station S-P List:</b><br>")
                for sta, dt_sp, p_ph, s_ph in sp_sorted:
                    html.append(f"&nbsp;&nbsp;<b>{sta}:</b> <code>{dt_sp:.3f} s</code> ({s_ph}-{p_ph})<br>")
            else:
                html.append("&nbsp;<i>No stations with both P and S picks.</i><br>")

            # 2. Maximum Phase Differences across network (Δt_max per phase)
            html.append(f"<br><b style='color: {sec_color};'>Phase Travel Time Spans (Δt_max):</b><br>")
            phase_groups = {}
            for pk in self.picks:
                ph = (pk.get("phase") or "Custom").strip()
                t = _get_utc(pk)
                sta = pk.get("sta")
                if ph and t and sta:
                    phase_groups.setdefault(ph, []).append((sta, t, pk))

            has_phase_span = False
            for ph in sorted(phase_groups.keys()):
                entries = phase_groups[ph]
                sta_earliest = {}
                for sta, t, pk in entries:
                    if sta not in sta_earliest or t < sta_earliest[sta][0]:
                        sta_earliest[sta] = (t, pk)

                if len(sta_earliest) >= 2:
                    has_phase_span = True
                    sorted_stas = sorted(sta_earliest.items(), key=lambda item: item[1][0])
                    first_sta, (first_t, _) = sorted_stas[0]
                    last_sta, (last_t, _) = sorted_stas[-1]
                    dt_max = float(last_t - first_t)

                    t1_str = first_t.strftime("%H:%M:%S.%f")[:-3]
                    t2_str = last_t.strftime("%H:%M:%S.%f")[:-3]

                    html.append(f"&nbsp;<b>{ph}</b> ({len(sta_earliest)} stas):<br>")
                    html.append(f"&nbsp;&nbsp;• <b>Δt_max:</b> <code>{dt_max:.3f} s</code><br>")
                    html.append(f"&nbsp;&nbsp;• First: {first_sta} ({t1_str})<br>")
                    html.append(f"&nbsp;&nbsp;• Last:&nbsp; {last_sta} ({t2_str})<br>")
                elif len(sta_earliest) == 1:
                    first_sta, (first_t, _) = next(iter(sta_earliest.items()))
                    t1_str = first_t.strftime("%H:%M:%S.%f")[:-3]
                    html.append(f"&nbsp;<b>{ph}</b> (1 sta): {first_sta} ({t1_str})<br>")

            if not has_phase_span and not any(len(g) == 1 for g in phase_groups.values()):
                html.append("&nbsp;<i>Need picks on ≥ 2 stations to calculate spans.</i><br>")

            html.append("</div>")
            self.phase_diff_text.setHtml("".join(html))

        elif mode == "All Pairs (Network)":
            html = ["<div style='font-family: sans-serif; font-size: 11px;'>"]
            html.append(f"<b style='color: {head_color};'>=== ALL PICKS (TIMELINE) ===</b><br>")

            valid_picks = [p for p in self.picks if _get_utc(p)]
            if not valid_picks:
                html.append("<i>No valid pick times.</i></div>")
                self.phase_diff_text.setHtml("".join(html))
                return

            sorted_picks = sorted(valid_picks, key=lambda p: _get_utc(p))
            t_ref = _get_utc(sorted_picks[0])
            ref_str = t_ref.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
            html.append(f"<small>Reference: {ref_str}</small><br><br>")

            for i, pk in enumerate(sorted_picks):
                t_pk = _get_utc(pk)
                dt = float(t_pk - t_ref)
                sta = pk.get("sta", "")
                ph = pk.get("phase", "")
                cha = pk.get("cha_source", "")
                time_str = t_pk.strftime("%H:%M:%S.%f")[:-3]
                if i == 0:
                    html.append(f"<b>+0.000 s:</b> {sta}.{cha} <b>{ph}</b> [ref]<br>")
                else:
                    html.append(f"<b>+{dt:.3f} s:</b> {sta}.{cha} <b>{ph}</b> ({time_str})<br>")

            html.append("</div>")
            self.phase_diff_text.setHtml("".join(html))

        else:  # "By Station (S - P)" (default)
            html = ["<div style='font-family: sans-serif; font-size: 11px;'>"]
            html.append(f"<b style='color: {head_color};'>=== PICKS BY STATION ===</b><br>")

            sta_picks = {}
            for pk in self.picks:
                sta = pk.get("sta")
                if sta and _get_utc(pk):
                    sta_picks.setdefault(sta, []).append(pk)

            if not sta_picks:
                html.append("<i>No valid picks.</i></div>")
                self.phase_diff_text.setHtml("".join(html))
                return

            current_sta = None
            if 0 <= self.sta_sel.currentIndex() < len(self.stations):
                current_sta = self.stations[self.sta_sel.currentIndex()]["sta"]

            prefix = "▶ "
            curr_tag = f" <span style='color: {hl_color};'>[Current]</span>"
            pks = sorted(sta_picks.get(current_sta, []), key=lambda p: _get_utc(p))
            if current_sta:
                html.append(f"<br><b style='color: {head_color};'>{prefix}STATION: {current_sta}</b>{curr_tag} ({len(pks)} picks)<br>")
                if not pks:
                    html.append("&nbsp;<i>No picks for this station.</i><br>")
                else:
                    p_pks = [p for p in pks if (p.get("phase") or "").strip().upper().startswith("P")]
                    s_pks = [p for p in pks if (p.get("phase") or "").strip().upper().startswith("S")]
                    if p_pks and s_pks:
                        dt_sp = float(_get_utc(s_pks[0]) - _get_utc(p_pks[0]))
                        p_name = p_pks[0].get("phase")
                        s_name = s_pks[0].get("phase")
                        html.append(f"&nbsp;• <b style='color: {hl_color};'>{s_name} - {p_name}:</b> <code>{dt_sp:.3f} s</code><br>")

                    if len(pks) >= 2:
                        html.append("&nbsp;<b>Pairwise Δt:</b><br>")
                        for i in range(len(pks)):
                            for j in range(i + 1, len(pks)):
                                p1 = pks[i]
                                p2 = pks[j]
                                dt = float(_get_utc(p2) - _get_utc(p1))
                                ph1 = p1.get("phase", "?")
                                ph2 = p2.get("phase", "?")
                                html.append(f"&nbsp;&nbsp;{ph2} - {ph1}: <code>{dt:.3f} s</code><br>")
                    else:
                        pk = pks[0]
                        t_str = _get_utc(pk).strftime("%H:%M:%S.%f")[:-3]
                        html.append(f"&nbsp;• {pk.get('phase')}: {t_str} (single pick)<br>")

            html.append("</div>")
            self.phase_diff_text.setHtml("".join(html))

    def on_table_cell_changed(self, row, col):
        """Apply changes made in the table to the corresponding pick data."""
        pk_idx = self._pick_index_from_row(row)
        if pk_idx is None:
            return
        item = self.table.item(row, col)
        if not item:
            return
        new_text = item.text().strip()
        pk = self.picks[pk_idx]

        try:
            if col == 0:    # Colonna 0: Stazione (Sta)
                pk["sta"] = new_text
            elif col == 1:    # Colonna 1: Canale (Cha)
                pk["cha_source"] = new_text
            if col == 2:    # Colonna 2: Fase (Phase)
                pk["phase"] = new_text if new_text else "Custom"
            elif col == 3 or col == 4:    # Colonna 3 (Data) o Colonna 4 (Ora)
                current_abs = pk["abs_t"]
                if 'T' in current_abs:
                    date_part, time_part = current_abs.split('T')
                else:
                    date_part, time_part = current_abs.split(' ') if ' ' in current_abs else (current_abs, "00:00:00Z")
                if col == 3:
                    date_part = new_text
                else:
                    time_part = new_text
                    if not time_part.endswith('Z'):
                        time_part += 'Z'
                new_abs_t = f"{date_part}T{time_part}"
                dt_new = UTCDateTime(new_abs_t)                
                pk["abs_t"] = str(dt_new)
                for p in self.plots:
                    if p.meta["sta"] == pk["sta"] and p.meta["cha"] == pk["cha_source"]:
                        pk["t_rel"] = float(dt_new - p.meta["st"]) - p.meta.get("x_off", 0.0)
                        break
            elif col == 5:    # Colonna 5: Incertezza (Unc (s))
                new_unc = abs(float(new_text))
                pk["uncertainty"] = round(new_unc, 4)
            elif col == 6:    # Colonna 6: Polarità (Polarity)
                pk["polarity"] = utils.normalize_polarity(new_text)
            elif col == 7:    # Colonna 7: Onset
                pk["onset"] = utils.normalize_onset(new_text)

            self.update_pick_overlays()
            if hasattr(self, "phase_diff_text"):
                self.update_phase_differences()
        except Exception as e:  # noqa: BLE001
            print(f"Error in the format: {e}")
            self.update_table()      

    def _pick_index_from_row(self, row):
        """Convert selected row in the table to the corresponding index in self.picks."""
        item = self.table.item(row, 0)
        if item is None:
            return None
        idx = item.data(Qt.ItemDataRole.UserRole)
        if idx is None or not (0 <= idx < len(self.picks)):
            return None
        return idx

    def on_table_row_double_clicked(self, row, _col):
        """Show the waveform for the pick in the selected row."""
        if _col not in (0, 1):
            return
        idx = self._pick_index_from_row(row)
        if idx is None:
            return
        pk = self.picks[idx]

        sta_idx = next(
            (i for i, s in enumerate(self.stations) if s["sta"] == pk["sta"]), -1
        )
        if sta_idx < 0:
            QMessageBox.information(
                self, "Station not found", f"No waveform loaded for station {pk['sta']}."
            )
            return

        detail = self.view_mode.currentText() == "Focus Mode"
        widgets = (self.view_mode, self.sta_sel, self.view_wave)
        for w in widgets:
            w.blockSignals(True)
        if not detail:
            self.view_mode.setCurrentText("Single Station")
            self.view_wave.setChecked(True)
        self.view_mode.setCurrentText("Single Station")
        self.sta_sel.setCurrentIndex(sta_idx)
        self._update_group_selector()

        # If pick has channel or time info, try to select the matching group in group_sel
        pk_cha = pk.get("cha_source") or ""
        pk_t = pk.get("abs_t")
        if pk_cha and self.group_sel.count() > 1:
            matched_group_idx = None
            for g_i in range(1, self.group_sel.count()):
                g_data = self.group_sel.itemData(g_i)
                if g_data and isinstance(g_data, dict):
                    traces = g_data.get("traces", [])
                    if any(tr.stats.channel == pk_cha for tr in traces):
                        if matched_group_idx is None:
                            matched_group_idx = g_i
                        if pk_t:
                            try:
                                t_obj = UTCDateTime(pk_t)
                                if any(tr.stats.starttime <= t_obj <= tr.stats.endtime for tr in traces):
                                    matched_group_idx = g_i
                                    break
                            except Exception:  # noqa: BLE001, S110
                                pass
                        else:
                            break
            if matched_group_idx is not None:
                self.group_sel.blockSignals(True)
                self.group_sel.setCurrentIndex(matched_group_idx)
                self.group_sel.blockSignals(False)
                data = self.group_sel.currentData()
                if data and isinstance(data, dict):
                    key = data.get("key")
                    if key and key != "all" and not str(key).startswith("ev_"):
                        self._preferred_channel_group = key

        for w in widgets:
            w.blockSignals(False)
        self._sync_view_widgets()
        self.update_plots(reset_zoom=True)

    def reset_view(self):
        self.update_plots(reset_zoom=True)

    def import_picks(self):
        filters = (
            "All Supported Formats (*.qml *.xml *.csv *.pick *.obs *.nll *.hyp *.pha *.h71 *.dat);;"
            "CSV Files (*.csv);;"
            "QuakeML / ObsPy XML (*.qml *.xml);;"
            "SeisGram2K (*.pick);;"
            "NonLinLoc Phase (*.obs *.nll *.hyp *.dat);;"
            "HYPO71 / HYPOELLIPSE (*.pha *.h71 *.dat);;"
            "All Files (*)"
        )
        path, filt = QFileDialog.getOpenFileName(
            self, "Import Picks", "", filters
        )
        if path:
            try:
                new_picks = utils.load_picks_from_file(path, format_hint=filt)
                if not new_picks:
                    QMessageBox.warning(self, "Import Picks", "No picks could be extracted from the selected file.")
                    return
                # Deduplicate: avoid adding identical pick (sta, phase, abs_t)
                existing = {(p.get("sta"), p.get("phase"), p.get("abs_t")) for p in self.picks}
                added = 0
                for npk in new_picks:
                    key = (npk.get("sta"), npk.get("phase"), npk.get("abs_t"))
                    if key not in existing:
                        self.picks.append(npk)
                        existing.add(key)
                        added += 1
                self.update_table()
                self.update_pick_overlays()
                skipped = len(new_picks) - added
                if skipped > 0:
                    QMessageBox.information(
                        self, "Done", f"Imported {added} picks ({skipped} duplicate(s) skipped)."
                    )
                else:
                    QMessageBox.information(self, "Done", f"Successfully imported {added} picks.")
            except Exception as e:  # noqa: BLE001
                QMessageBox.critical(self, "Error", f"Could not import picks: {e}")

    def export_picks(self):
        if not self.picks:
            QMessageBox.information(self, "Export Picks", "No picks to export.")
            return
        filters = (
            "CSV Files (*.csv);;"
            "QuakeML / ObsPy XML (*.qml);;"
            "SeisGram2K (*.pick);;"
            "NonLinLoc Phase (*.obs);;"
            "HYPO71 / HYPOELLIPSE (*.pha);;"
            "All Files (*)"
        )
        path, filt = QFileDialog.getSaveFileName(
            self, "Export Picks", "picks", filters
        )
        if path:
            try:
                path_lower = path.lower()
                filt_lower = filt.lower() if filt else ""

                if "csv" in filt_lower or path_lower.endswith(".csv"):
                    if not path_lower.endswith(".csv"):
                        path += ".csv"
                    utils.export_to_csv(self.picks, path)
                elif "seisgram" in filt_lower or path_lower.endswith(".pick"):
                    if not path_lower.endswith(".pick"):
                        path += ".pick"
                    utils.export_to_seisgram_pick(self.picks, path)
                elif "nonlinloc" in filt_lower or path_lower.endswith((".obs", ".nll")):
                    if not any(path_lower.endswith(ext) for ext in (".obs", ".nll", ".hyp", ".dat")):
                        path += ".obs"
                    utils.export_to_nlloc(self.picks, path)
                elif "hypo71" in filt_lower or "hypoellipse" in filt_lower or path_lower.endswith((".pha", ".h71")):
                    if not any(path_lower.endswith(ext) for ext in (".pha", ".h71", ".dat")):
                        path += ".pha"
                    utils.export_to_hypo71(self.picks, path)
                elif "quakeml" in filt_lower or path_lower.endswith((".qml", ".xml")):
                    if not (path_lower.endswith((".qml", ".xml"))):
                        path += ".qml"
                    utils.export_to_quakeml(self.picks, path)
                else:
                    if not Path(path).suffix:
                        path += ".csv"
                    utils.export_to_csv(self.picks, path)

                QMessageBox.information(self, "Done", f"Picks exported to {Path(path).name}")
            except Exception as e:  # noqa: BLE001
                QMessageBox.critical(self, "Error", f"Could not export picks: {e}")

    def save_to_sac(self):
        if not self.picks:
            return
        reply = QMessageBox.question(
            self,
            "Save",
            "Update SAC headers?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            utils.save_picks_to_sac(self.original_stream, self.picks)
            QMessageBox.information(self, "Saved", "SAC files updated.")

    def sort_stations(self):
        mode = self.sort_sel.currentText()
        if mode == "Original":
            if hasattr(self, "base_stream") and self.base_stream:
                self.original_stream = self.base_stream.copy()
        elif mode == "Alphabetical":
            self.original_stream = utils.reorder_stream_by_name(self.original_stream)
        elif mode == "By Distance":
            self.original_stream = utils.reorder_stream_by_distance(self.original_stream)
        elif mode == "By P/S Arrival":
            self.original_stream = utils.reorder_stream_by_arrival(self.original_stream, self.picks)
        
        self._setup_after_load()

    def open_plugins_folder(self):
        """Open user plugins directory in file manager."""
        utils.sync_configuration()
        p_dir = utils.get_plugins_dir()
        if not utils.open_path_in_system(p_dir):
            QMessageBox.warning(
                self,
                "Plugins Folder",
                f"Unable to open the plugins folder automatically:\n{p_dir}",
            )

    def open_velocity_model_file(self):
        """Open user velocity_model.json file in system default editor."""
        v_path = utils.get_velocity_model_path()
        if not v_path.exists():
            utils.sync_velocity_model()
        if not utils.open_path_in_system(v_path):
            QMessageBox.warning(
                self,
                "Velocity Model",
                f"Unable to open the velocity model file:\n{v_path}",
            )

    def open_seismic_catalog(self):
        """Open the GIS-ready tab-separated seismic catalog (.txt) in system default editor/spreadsheet viewer."""
        cat_path = utils.get_default_catalog_path(self.config)
        if not cat_path.exists():
            # If not yet created, initialize with headers so the user can inspect it
            utils.update_seismic_catalog(cat_path, {})
        if not utils.open_path_in_system(cat_path):
            QMessageBox.warning(
                self,
                "Seismic Catalog",
                f"Unable to open the seismic catalog file:\n{cat_path}",
            )

    def open_hypo71_dialog(self):
        """Open or show the Hypo71 earthquake location dialog."""
        if not self.original_stream or len(self.original_stream) == 0:
            QMessageBox.warning(
                self,
                "No Data Loaded",
                "Please open seismic waveforms and pick at least 4 arrivals before running earthquake location."
            )
            return

        if not hasattr(self, "_hypo71_dialog") or self._hypo71_dialog is None:
            self._hypo71_dialog = Hypo71Dialog(parent=self)
        self._hypo71_dialog.refresh_picks()
        self._hypo71_dialog.show()
        self._hypo71_dialog.raise_()
        self._hypo71_dialog.activateWindow()

    def open_map_window(self):
        """Open or show the geographic map window with stations and event."""
        try:
            try:
                from config.plugins.map_plugin import MapDialog
            except ImportError:
                try:
                    from plugins.map_plugin import MapDialog  # ty: ignore[import-not-found]
                except ImportError:
                    import map_plugin  # ty: ignore[import-not-found]
                    MapDialog = map_plugin.MapDialog
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(
                self,
                "Plugin Error",
                f"Failed to load geographic map plugin:\n\n{e}"
            )
            return

        stream = getattr(self, "original_stream", None)
        client_name = self.config.get("defaults", {}).get("station_client", "INGV")

        fm = getattr(self, "focal_mechanism", None)
        if not hasattr(self, "_map_dialog") or self._map_dialog is None:
            self._map_dialog = MapDialog(stream=stream, parent=self, client_name=client_name)
        else:
            self._map_dialog.update_stream(stream)
        if fm:
            self._map_dialog.update_focal_mechanism(fm)

        self._map_dialog.show()
        self._map_dialog.raise_()
        self._map_dialog.activateWindow()

    def open_focmec_dialog(self, hypocenter=None):
        """Open or show the FOCMEC focal mechanism determination dialog."""
        if not self.original_stream or len(self.original_stream) == 0:
            QMessageBox.warning(
                self,
                "No Data Loaded",
                "Please open seismic waveforms and pick at least 4 P arrivals with polarities before calculating focal mechanism."
            )
            return

        try:
            try:
                from config.plugins.focmec_plugin import FocmecDialog
            except ImportError:
                try:
                    from plugins.focmec_plugin import FocmecDialog  # ty: ignore[import-not-found]
                except ImportError:
                    import focmec_plugin  # ty: ignore[import-not-found]
                    FocmecDialog = focmec_plugin.FocmecDialog
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(
                self,
                "Plugin Error",
                f"Failed to load FOCMEC plugin:\n\n{e}"
            )
            return

        # If hypocenter not passed, check if hypo71 dialog has a completed result
        if hypocenter is None and hasattr(self, "_hypo71_dialog") and self._hypo71_dialog is not None:
            hypocenter = getattr(self._hypo71_dialog, "results", None)

        self._focmec_dialog = FocmecDialog(parent=self, hypocenter=hypocenter)
        self._focmec_dialog.show()
        self._focmec_dialog.raise_()
        self._focmec_dialog.activateWindow()

    def open_sac_header_dialog(self):
        """Open or show the SAC header viewer."""

        if not self.original_stream:
            QMessageBox.warning(
                self,
                "No Data Loaded",
                "Please load seismic waveforms first."
            )
            return

        try:
            try:
                from config.plugins.sac_header_plugin import SACHeaderDialog
            except ImportError:
                try:
                    from plugins.sac_header_plugin import SACHeaderDialog  # ty: ignore[import-not-found]
                except ImportError:
                    from sac_header_plugin import SACHeaderDialog  # ty: ignore[import-not-found]

        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(
                self,
                "Plugin Error",
                f"Failed to load SAC Header Viewer:\n\n{e}"
            )
            return

        if not hasattr(self, "_sac_header_dialog") or self._sac_header_dialog is None:
            self._sac_header_dialog = SACHeaderDialog(
                stream=self.original_stream,
                parent=self
            )
        else:
            self._sac_header_dialog.update_stream(self.original_stream)

        self._sac_header_dialog.show()
        self._sac_header_dialog.raise_()
        self._sac_header_dialog.activateWindow()

    def open_wadati_dialog(self):
        """Open or show the Standard and Modified Wadati analysis plugin."""
        if not self.original_stream:
            QMessageBox.warning(
                self,
                "No Data Loaded",
                "Please load seismic waveforms before opening Wadati Analysis."
            )
            return

        try:
            try:
                from config.plugins.wadati_plugin import WadatiAnalysisDialog
            except ImportError:
                try:
                    from plugins.wadati_plugin import WadatiAnalysisDialog  # ty: ignore[import-not-found]
                except ImportError:
                    from wadati_plugin import WadatiAnalysisDialog  # ty: ignore[import-not-found]
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(
                self,
                "Plugin Error",
                f"Failed to load Wadati Analysis plugin:\n\n{e}"
            )
            return

        if not hasattr(self, "_wadati_dialog") or self._wadati_dialog is None:
            self._wadati_dialog = WadatiAnalysisDialog(parent=self)
        else:
            self._wadati_dialog.refresh_data()

        self._wadati_dialog.show()
        self._wadati_dialog.raise_()
        self._wadati_dialog.activateWindow()

    def open_residuals_window(self):
        """Open or show the interactive residual diagnostics dialog."""
        residuals = []
        hypocenter = None
        model_name = None
        stats = None

        if hasattr(self, "_hypo71_dialog") and self._hypo71_dialog and self._hypo71_dialog.results:
            hypocenter = self._hypo71_dialog.results
            residuals = hypocenter.get("residuals", [])
            model_name = hypocenter.get("velocity_model_name")
            stats = hypocenter.get("residuals_stats")

        if not residuals:
            if not self.picks or len(self.picks) == 0:
                QMessageBox.warning(
                    self,
                    "No Picks Available",
                    "Please pick arrivals or run earthquake location before opening Residual Diagnostics."
                )
                return

            stream = getattr(self, "original_stream", None)
            try:
                vmod = utils.load_velocity_model()
                model_name = vmod.get("name", "1D Model")
                residuals, stats = utils.calculate_travel_time_residuals(
                    stream, self.picks, model_name="velocity_model.json"
                )
            except Exception as e:
                QMessageBox.warning(
                    self,
                    "Hypocenter Required",
                    f"Please run earthquake location first to obtain a hypocenter solution.\n\n({e})"
                )
                return

        if not residuals:
            QMessageBox.information(self, "No Residuals", "No travel-time residuals available.")
            return

        try:
            try:
                from residuals_plugin import ResidualDiagnosticsDialog
            except ImportError:
                from config.plugins.residuals_plugin import ResidualDiagnosticsDialog
        except ImportError as exc:
            QMessageBox.critical(self, "Plugin Error", f"Could not load Residual Diagnostics plugin:\n\n{exc}")
            return

        self._residuals_dialog = ResidualDiagnosticsDialog(
            residuals=residuals,
            hypocenter=hypocenter,
            model_name=model_name,
            stats=stats,
            parent=self,
        )
        self._residuals_dialog.show()
        self._residuals_dialog.raise_()
        self._residuals_dialog.activateWindow()

    def open_documentation_viewer(self, doc="README.md"):
        """Open or show the in-app documentation viewer dialog."""
        if not hasattr(self, "_doc_dialog") or self._doc_dialog is None:
            self._doc_dialog = DocumentationViewerDialog(parent=self, initial_doc=doc)
        else:
            self._doc_dialog.load_doc(doc)
        self._doc_dialog.show()
        self._doc_dialog.raise_()
        self._doc_dialog.activateWindow()

    def show_about_dialog(self):
        """Show About PyPicker dialog with application logo and build details."""
        theme_mode = getattr(self, "current_theme_mode", self.theme_sel.currentText())
        about_box = QMessageBox(self)
        about_box.setWindowTitle("About PyPicker")
        about_box.setWindowIcon(utils.get_app_icon(theme_mode))

        logo_path = utils.get_app_logo_path(theme_mode)
        if logo_path.exists():
            pix = QPixmap(str(logo_path))
            if not pix.isNull():
                about_box.setIconPixmap(pix.scaledToWidth(160, Qt.TransformationMode.SmoothTransformation))

        about_box.setText(
            f"<h2>PyPicker</h2>"
            f"<p><b>Version:</b> {__version__}<br>"
            f"<b>License:</b> GPL-3.0</p>"
            f"<p>A modern seismic waveform analyzer and arrival picking tool with "
            f"Hypo71 hypocenter inversion, ObsPy TauP theoretical ray tracing, "
            f"and Cartopy station mapping.</p>"
            f"<p><a href='https://github.com/DonatoTalone/PyPicker'>https://github.com/DonatoTalone/PyPicker</a></p>"
        )
        about_box.exec()

def main():
    if "--test-frozen" in sys.argv or os.environ.get("PYPICKER_SELF_TEST") == "1":
        print("PyPicker frozen self-test mode activated.")
        from obspy.core.util.base import ENTRY_POINTS
        waveform_plugins = list(ENTRY_POINTS.get("waveform", {}).keys())
        print(f"Waveform plugins count: {len(waveform_plugins)}")
        print(f"Waveform plugins: {waveform_plugins}")
        assert "MSEED" in ENTRY_POINTS.get("waveform", {}), "MSEED not found in waveform entry points!"
        assert "SAC" in ENTRY_POINTS.get("waveform", {}), "SAC not found in waveform entry points!"

        import tempfile

        from obspy import Stream, Trace
        st = Stream(traces=[Trace(data=np.zeros(100, dtype=np.int32))])
        st[0].stats.station = "TEST"
        st[0].stats.channel = "HHZ"
        st[0].stats.sampling_rate = 100.0

        with tempfile.NamedTemporaryFile(suffix=".mseed", delete=False) as f:
            mseed_file = f.name
        try:
            st.write(mseed_file, format="MSEED")
            r_st = read(mseed_file)
            assert len(r_st) == 1, "Failed to read MSEED stream"
            print("Successfully wrote and read MSEED waveform.")
        finally:
            if os.path.exists(mseed_file):
                os.remove(mseed_file)

        with tempfile.NamedTemporaryFile(suffix=".sac", delete=False) as f:
            sac_file = f.name
        try:
            st.write(sac_file, format="SAC")
            r_st = read(sac_file)
            assert len(r_st) == 1, "Failed to read SAC stream"
            print("Successfully wrote and read SAC waveform.")
        finally:
            if os.path.exists(sac_file):
                os.remove(sac_file)

        import obspy.imaging.cm as obspy_cm
        assert "viridis" in obspy_cm.__dict__, "viridis colormap missing!"
        print("Colormap 'viridis' present in obspy.imaging.cm.")

        print("ALL FROZEN SELF-TESTS PASSED SUCCESSFULLY!")
        sys.exit(0)

    app = QApplication(sys.argv)
    app.setApplicationName("PyPicker")
    init_theme = "dark" if utils.detect_system_dark_mode() is not False else "light"
    app.setWindowIcon(utils.get_app_icon(init_theme))
    try:
        window = SeismicPickerQT()
    except RuntimeError as exc:
        QMessageBox.critical(
            None,
            "Configuration Error",
            str(exc),
        )
        sys.exit(1)

    window.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
