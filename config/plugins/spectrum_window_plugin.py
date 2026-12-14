"""PyPicker plugin: amplitude spectrum of a selected time window.

The main window collects, for a station/event, the traces of every component
cut to the window chosen with two clicks (start and end) and passes them to
``SpectrumWindowDialog``. The dialog shows the spectrum of one component at a
time, with:

- a component selector (the other components of the same station/event);
- the same scales as the main Spectrum view (Lin-Lin, Log-Lin, Lin-Log, Log-Log);
- an optional Hann window (amplitude corrected for the window's coherent gain);
- pyqtgraph navigation (wheel zoom, drag pan, right-click menu, Reset View);
- point inspection: hover shows frequency, period and amplitude of the nearest
  spectral sample; left click pins it, a click on a pinned point removes it;
- export of the current spectrum to CSV and of the plot to PNG.

The spectrum is computed as in the main window (``picker_utils_qt.get_spectrum``:
demean + |rfft|, DC removed). The dialog never modifies the traces it receives.
"""

from __future__ import annotations

import csv
import logging
import math
from pathlib import Path

import numpy as np
import pyqtgraph as pg
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

try:
    import picker_utils_qt as utils
except ImportError:
    utils = None

logger = logging.getLogger(__name__)

SCALES = ("Lin-Lin", "Log-Lin", "Lin-Log", "Log-Log")
# A click within this distance (pixels) of a pinned point removes it.
PIN_TOLERANCE_PX = 8


def compute_window_spectrum(trace, hann=False):
    """Amplitude spectrum (freq, amp) of `trace`, as in the main Spectrum view.

    With `hann` the demeaned samples are multiplied by a Hann window and the
    amplitude divided by the window's mean (coherent gain), so that peak
    amplitudes stay comparable with the untapered spectrum.
    """
    data = np.asarray(trace.data, dtype=float)
    n = len(data)
    if n < 2:
        return np.array([]), np.array([])
    if not hann:
        if utils is not None and hasattr(utils, "get_spectrum"):
            return utils.get_spectrum(trace)
        data = data - np.mean(data)
        freq = np.fft.rfftfreq(n, d=trace.stats.delta)
        return freq[1:], np.abs(np.fft.rfft(data))[1:]
    window = np.hanning(n)
    data = (data - np.mean(data)) * window
    freq = np.fft.rfftfreq(n, d=trace.stats.delta)
    spec = np.abs(np.fft.rfft(data)) / max(float(np.mean(window)), 1e-12)
    return freq[1:], spec[1:]


def _component_sort_key(tr):
    order = {"Z": 0, "N": 1, "E": 2}
    cha = tr.stats.channel or ""
    return (cha[:-1], order.get(cha[-1:], 3), cha[-1:], tr.stats.location or "")


class SpectrumWindowDialog(QDialog):
    """Interactive spectrum of a time window, one component at a time.

    ``parent`` is the main ``SeismicPickerQT`` window (used for theme, colors
    and the default spectrum scale). ``traces`` are ObsPy traces already cut to
    the window; ``channel`` is the component shown first.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.main_window = parent
        self.setWindowTitle("PyPicker - Window Spectrum")
        self.resize(1000, 650)

        if utils is not None and hasattr(utils, "get_app_icon"):
            try:
                theme_mode = getattr(parent, "current_theme_mode", "dark") if parent else "dark"
                self.setWindowIcon(utils.get_app_icon(theme_mode))
            except Exception:  # noqa: BLE001
                logger.debug("Could not set PyPicker application icon", exc_info=True)

        self._traces = []
        self._info = {}
        self._freq = np.array([])
        self._amp = np.array([])
        self._curve_x = np.array([])  # plotted samples (view coordinates)
        self._curve_y = np.array([])
        self._curve_idx = np.array([], dtype=int)  # index into _freq/_amp
        self._pins = []  # frequencies (Hz) of pinned points
        self._pin_items = []

        self._init_ui()

    # ------------------------------------------------------------------ UI
    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        self.header_label = QLabel()
        self.header_label.setTextFormat(Qt.TextFormat.RichText)
        self.header_label.setWordWrap(True)
        layout.addWidget(self.header_label)

        controls = QHBoxLayout()
        controls.setSpacing(8)
        controls.addWidget(QLabel("Component:"))
        self.comp_combo = QComboBox()
        self.comp_combo.setMinimumWidth(110)
        self.comp_combo.currentIndexChanged.connect(self._on_component_changed)
        controls.addWidget(self.comp_combo)

        controls.addWidget(QLabel("Scale:"))
        self.scale_combo = QComboBox()
        self.scale_combo.addItems(SCALES)
        main_scale = getattr(getattr(self.main_window, "spec_scale", None), "currentText", None)
        if callable(main_scale) and main_scale() in SCALES:
            self.scale_combo.setCurrentText(main_scale())
        self.scale_combo.currentIndexChanged.connect(lambda _i: self._redraw(reset_view=True))
        controls.addWidget(self.scale_combo)

        self.chk_hann = QCheckBox("Hann window")
        self.chk_hann.setToolTip(
            "Multiply the window by a Hann taper before the FFT (less spectral leakage).\n"
            "Amplitudes are divided by the window's mean (coherent gain)."
        )
        self.chk_hann.toggled.connect(lambda _c: self._recompute(reset_view=False))
        controls.addWidget(self.chk_hann)
        controls.addStretch(1)

        self.btn_reset = QPushButton("Reset View")
        self.btn_reset.clicked.connect(self._reset_view)
        controls.addWidget(self.btn_reset)

        self.btn_clear_pins = QPushButton("Clear Pins")
        self.btn_clear_pins.clicked.connect(self._clear_pins)
        controls.addWidget(self.btn_clear_pins)

        self.btn_csv = QPushButton("Export CSV")
        self.btn_csv.clicked.connect(self._export_csv)
        controls.addWidget(self.btn_csv)

        self.btn_png = QPushButton("Export PNG")
        self.btn_png.clicked.connect(self._export_png)
        controls.addWidget(self.btn_png)
        layout.addLayout(controls)

        bg = getattr(self.main_window, "current_bg", None) or "#1e1e1e"
        self._fg = getattr(self.main_window, "fg_color", None) or "#dddddd"
        self.plot_widget = pg.PlotWidget(background=bg)
        self.plot = self.plot_widget.getPlotItem()
        self.plot.showGrid(x=True, y=True, alpha=0.3)
        self.plot.setLabel("bottom", "Frequency (Hz)")
        self.plot.setLabel("left", "Amplitude")
        for axis in ("bottom", "left"):
            self.plot.getAxis(axis).setPen(pg.mkPen(self._fg))
            self.plot.getAxis(axis).setTextPen(pg.mkPen(self._fg))
        layout.addWidget(self.plot_widget, 1)
        # The scale is set by the Scale combo: the context-menu log transforms would apply twice
        for name in ("logXCheck", "logYCheck"):
            check = getattr(getattr(self.plot, "ctrl", None), name, None)
            if check is not None:
                check.setEnabled(False)

        self.curve = self.plot.plot([], [])

        # Hover cursor: crosshair, marker and readout on the nearest spectral sample
        cross_pen = pg.mkPen(color=pg.mkColor(160, 160, 160, 150), width=1, style=Qt.PenStyle.DashLine)
        self.v_line = pg.InfiniteLine(angle=90, movable=False, pen=cross_pen)
        self.h_line = pg.InfiniteLine(angle=0, movable=False, pen=cross_pen)
        self.hover_marker = pg.ScatterPlotItem(
            size=10, pen=pg.mkPen("#d18b00", width=1.5), brush=pg.mkBrush(255, 247, 214, 200)
        )
        self.hover_text = pg.TextItem(
            "", color="#222222", anchor=(0, 1), fill=pg.mkBrush(255, 247, 214, 235),
            border=pg.mkPen("#665c3b"),
        )
        for item in (self.v_line, self.h_line, self.hover_marker, self.hover_text):
            item.setZValue(20)
            self.plot.addItem(item, ignoreBounds=True)
        self._set_hover_visible(False)

        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)

        scene = self.plot_widget.scene()
        scene.sigMouseMoved.connect(self._on_mouse_move)
        scene.sigMouseClicked.connect(self._on_mouse_click)

    # ------------------------------------------------------------ data in
    def set_window(self, traces, channel=None, info=None):
        """Show the spectra of `traces` (already cut to the window).

        `info` (all optional): station, start (UTCDateTime), end, source
        (description of the processing of the signal).
        """
        self._traces = sorted(traces, key=_component_sort_key)
        self._info = dict(info or {})
        self._pins = []

        channels = [tr.stats.channel for tr in self._traces]
        self.comp_combo.blockSignals(True)
        self.comp_combo.clear()
        for i, tr in enumerate(self._traces):
            label = tr.stats.channel
            if channels.count(tr.stats.channel) > 1:
                label = f"{tr.stats.location}.{tr.stats.channel}" if tr.stats.location else tr.id
            self.comp_combo.addItem(label, i)
        target = 0
        for i, tr in enumerate(self._traces):
            if channel is not None and tr.stats.channel == channel:
                target = i
                break
        self.comp_combo.setCurrentIndex(target)
        self.comp_combo.blockSignals(False)
        self._recompute(reset_view=True)

    def _current_trace(self):
        i = self.comp_combo.currentData()
        if i is None or not (0 <= i < len(self._traces)):
            return None
        return self._traces[i]

    def _on_component_changed(self, _index):
        self._pins = []
        self._recompute(reset_view=True)

    def _recompute(self, reset_view=True):
        tr = self._current_trace()
        if tr is None:
            self._freq, self._amp = np.array([]), np.array([])
        else:
            self._freq, self._amp = compute_window_spectrum(tr, hann=self.chk_hann.isChecked())
        self._update_header(tr)
        self._redraw(reset_view=reset_view)

    # -------------------------------------------------------------- render
    def _scale_flags(self):
        x_part, y_part = self.scale_combo.currentText().split("-")
        return x_part == "Log", y_part == "Log"

    def _trace_color(self, tr):
        mw = self.main_window
        if tr is not None and mw is not None and hasattr(mw, "_trace_color"):
            try:
                return mw._trace_color(tr.stats.channel)
            except Exception:  # noqa: BLE001
                logger.debug("Trace color unavailable", exc_info=True)
        return self._fg

    def _redraw(self, reset_view=True):
        log_x, log_y = self._scale_flags()
        freq, amp = self._freq, self._amp
        mask = np.isfinite(freq) & np.isfinite(amp)
        if log_x:
            mask &= freq > 0
        if log_y:
            mask &= amp > 0
        idx = np.nonzero(mask)[0]
        self._curve_idx = idx
        self._curve_x = np.log10(freq[idx]) if log_x else freq[idx]
        self._curve_y = np.log10(amp[idx]) if log_y else amp[idx]

        # Plot in view coordinates (log10 already applied): the curve, crosshair and pins
        # share one coordinate system and the axes show decades through setLogMode.
        self.plot.setLogMode(x=False, y=False)
        self.curve.setData(self._curve_x, self._curve_y, pen=pg.mkPen(self._trace_color(self._current_trace()), width=1.2))
        for name, log in (("bottom", log_x), ("left", log_y)):
            self.plot.getAxis(name).setLogMode(log)
        self._set_hover_visible(False)
        self._draw_pins()
        if reset_view:
            self._reset_view()
        self._update_axis_prefix(log_x, log_y)

    def _update_axis_prefix(self, log_x, log_y):
        """SI prefix (e.g. "x1e+09") only on linear axes: on log axes it would rescale the decades.

        pyqtgraph's updateAutoSIPrefix ignores the enable flag, so the scale is set here.
        """
        for name, log in (("bottom", log_x), ("left", log_y)):
            axis = self.plot.getAxis(name)
            axis.autoSIPrefix = not log
            if log:
                axis.autoSIPrefixScale = 1.0
                axis.labelUnitPrefix = ""
                axis._updateLabel()
            else:
                axis.updateAutoSIPrefix()
            axis.picture = None
            axis.update()

    def _reset_view(self):
        if len(self._curve_x) == 0:
            return
        log_x, log_y = self._scale_flags()
        x_min, x_max = float(np.min(self._curve_x)), float(np.max(self._curve_x))
        y_min, y_max = float(np.min(self._curve_y)), float(np.max(self._curve_y))
        vb = self.plot.getViewBox()
        vb.setLimits(xMin=-1e307, xMax=1e307, yMin=-1e307, yMax=1e307)  # pyqtgraph defaults
        if log_x:
            self.plot.setXRange(x_min, x_max, padding=0.05)
            vb.setLimits(xMin=x_min - 1, xMax=x_max + 1)
        else:
            self.plot.setXRange(0, x_max, padding=0.02)
            vb.setLimits(xMin=0, xMax=x_max * 1.1)
        if log_y:
            self.plot.setYRange(y_min, y_max, padding=0.05)
            vb.setLimits(yMin=y_min - 1, yMax=y_max + 1)
        else:
            self.plot.setYRange(0, y_max * 1.05, padding=0)
            vb.setLimits(yMin=0, yMax=max(y_max, 1e-30) * 1.5)

    def _update_header(self, tr):
        info = self._info
        start, end = info.get("start"), info.get("end")
        parts = []
        sta = info.get("station") or (tr.stats.station if tr is not None else "")
        if sta:
            parts.append(f"<b>Station {sta}</b>")
        if start is not None and end is not None:
            parts.append(
                f"window {self._fmt_time(start)} → {self._fmt_time(end)} "
                f"(<b>{float(end - start):.3f} s</b>)"
            )
        if tr is not None:
            parts.append(f"{tr.stats.npts} samples @ {tr.stats.sampling_rate:g} Hz")
        if info.get("source"):
            parts.append(f"signal: {info['source']}")
        line2 = ""
        if len(self._amp):
            k = int(np.argmax(self._amp))
            nyq = 0.5 * tr.stats.sampling_rate if tr is not None else float(self._freq[-1])
            df = float(self._freq[1] - self._freq[0]) if len(self._freq) > 1 else float(self._freq[0])
            line2 = (
                f"<br>Peak: <b>{self._freq[k]:.4g} Hz</b> (T = {1.0 / self._freq[k]:.4g} s, "
                f"A = {self._amp[k]:.4g}) · Δf = {df:.4g} Hz · Nyquist = {nyq:.4g} Hz"
            )
        elif tr is not None:
            line2 = "<br>Window too short for a spectrum."
        self.header_label.setText(" · ".join(parts) + line2)
        self.status_label.setText(self._base_status())

    @staticmethod
    def _fmt_time(t):
        try:
            return t.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        except Exception:  # noqa: BLE001
            return str(t)

    def _base_status(self):
        return (
            "Hover to read the spectrum · Left click: pin/unpin a point · "
            "Wheel/drag: zoom/pan · Right click: plot menu"
        )

    # ------------------------------------------------------ interrogation
    def _nearest_sample(self, x_view):
        """Index (in the plotted arrays) of the sample nearest to `x_view` along X."""
        if len(self._curve_x) == 0:
            return None
        k = int(np.searchsorted(self._curve_x, x_view))
        if k <= 0:
            return 0
        if k >= len(self._curve_x):
            return len(self._curve_x) - 1
        return k if abs(self._curve_x[k] - x_view) < abs(self._curve_x[k - 1] - x_view) else k - 1

    def _readout(self, k):
        j = int(self._curve_idx[k])
        f = float(self._freq[j])
        a = float(self._amp[j])
        period = 1.0 / f if f > 0 else math.inf
        return f, a, f"f = {f:.4g} Hz\nT = {period:.4g} s\nA = {a:.4g}"

    def _set_hover_visible(self, visible):
        for item in (self.v_line, self.h_line, self.hover_marker, self.hover_text):
            item.setVisible(visible)

    def _on_mouse_move(self, pos):
        vb = self.plot.getViewBox()
        if not vb.sceneBoundingRect().contains(pos) or len(self._curve_x) == 0:
            self._set_hover_visible(False)
            self.status_label.setText(self._base_status())
            return
        point = vb.mapSceneToView(pos)
        k = self._nearest_sample(point.x())
        if k is None:
            return
        x, y = float(self._curve_x[k]), float(self._curve_y[k])
        f, a, text = self._readout(k)
        self.v_line.setPos(x)
        self.h_line.setPos(y)
        self.hover_marker.setData([x], [y])
        self.hover_text.setText(text)
        self.hover_text.setPos(x, y)
        self._place_text(self.hover_text, x, y)
        self._set_hover_visible(True)
        self.status_label.setText(
            f"f = {f:.6g} Hz · T = {1.0 / f if f > 0 else math.inf:.6g} s · A = {a:.6g}"
        )

    def _place_text(self, item, x, y):
        """Keep the label inside the view: flip it left/down near the right/top edges."""
        (x0, x1), (y0, y1) = self.plot.getViewBox().viewRange()
        ax = 1 if x > x0 + 0.75 * (x1 - x0) else 0
        ay = 0 if y > y0 + 0.75 * (y1 - y0) else 1
        item.setAnchor((ax, ay))
        item.setPos(x, y)

    def _on_mouse_click(self, event):
        if event.button() != Qt.MouseButton.LeftButton or len(self._curve_x) == 0:
            return
        vb = self.plot.getViewBox()
        pos = event.scenePos()
        if not vb.sceneBoundingRect().contains(pos):
            return
        # Click on (near) a pinned point: remove it
        for i, f_pin in enumerate(self._pins):
            k = self._index_of_freq(f_pin)
            if k is None:
                continue
            p_scene = vb.mapViewToScene(pg.Point(float(self._curve_x[k]), float(self._curve_y[k])))
            if (p_scene - pos).manhattanLength() <= 2 * PIN_TOLERANCE_PX:
                del self._pins[i]
                self._draw_pins()
                return
        k = self._nearest_sample(vb.mapSceneToView(pos).x())
        if k is None:
            return
        self._pins.append(float(self._freq[int(self._curve_idx[k])]))
        self._draw_pins()

    def _index_of_freq(self, f_pin):
        """Plotted index of the sample at frequency `f_pin` (None if not plotted)."""
        freqs = self._freq[self._curve_idx]
        if len(freqs) == 0:
            return None
        k = int(np.argmin(np.abs(freqs - f_pin)))
        return k if math.isclose(freqs[k], f_pin, rel_tol=1e-9, abs_tol=1e-12) else None

    def _draw_pins(self):
        for item in self._pin_items:
            self.plot.removeItem(item)
        self._pin_items = []
        for f_pin in self._pins:
            k = self._index_of_freq(f_pin)
            if k is None:
                continue
            x, y = float(self._curve_x[k]), float(self._curve_y[k])
            marker = pg.ScatterPlotItem(
                [x], [y], size=9, pen=pg.mkPen("#665c3b", width=1.2), brush=pg.mkBrush("#d18b00")
            )
            text = pg.TextItem(
                self._readout(k)[2], color="#222222", anchor=(0, 1),
                fill=pg.mkBrush(255, 247, 214, 215), border=pg.mkPen("#665c3b"),
            )
            self._place_text(text, x, y)
            for item in (marker, text):
                item.setZValue(15)
                self.plot.addItem(item, ignoreBounds=True)
            self._pin_items.extend([marker, text])

    def _clear_pins(self):
        self._pins = []
        self._draw_pins()

    # -------------------------------------------------------------- export
    def _default_name(self, ext):
        tr = self._current_trace()
        stem = "window_spectrum"
        if tr is not None:
            stem = f"spectrum_{tr.stats.station}_{tr.stats.channel}"
            start = self._info.get("start")
            if start is not None:
                stem += "_" + start.strftime("%Y%m%dT%H%M%S")
        folder = ""
        mw = self.main_window
        if mw is not None and getattr(mw, "original_stream", None):
            fname = mw.original_stream[0].stats.get("filename") if len(mw.original_stream) else None
            if fname:
                folder = str(Path(fname).parent)
        return str(Path(folder) / f"{stem}.{ext}") if folder else f"{stem}.{ext}"

    def _export_csv(self):
        tr = self._current_trace()
        if tr is None or len(self._freq) == 0:
            return
        filename, _ = QFileDialog.getSaveFileName(
            self, "Export spectrum (CSV)", self._default_name("csv"), "CSV (*.csv)"
        )
        if not filename:
            return
        path = Path(filename)
        if path.suffix.lower() != ".csv":
            path = path.with_suffix(".csv")
        info = self._info
        try:
            with path.open("w", newline="", encoding="utf-8") as handle:
                handle.write(f"# trace: {tr.id}\n")
                if info.get("start") is not None and info.get("end") is not None:
                    handle.write(f"# window: {info['start']} - {info['end']}\n")
                if info.get("source"):
                    handle.write(f"# signal: {info['source']}\n")
                handle.write(f"# hann_window: {self.chk_hann.isChecked()}\n")
                writer = csv.writer(handle)
                writer.writerow(["frequency_hz", "period_s", "amplitude"])
                for f, a in zip(self._freq, self._amp):
                    writer.writerow([f"{f:.6g}", f"{1.0 / f:.6g}" if f > 0 else "inf", f"{a:.6g}"])
        except OSError as exc:
            QMessageBox.critical(self, "Export Error", f"Unable to save:\n{path}\n\n{exc}")
            return
        self.status_label.setText(f"Exported spectrum to {path}")

    def _export_png(self):
        filename, _ = QFileDialog.getSaveFileName(
            self, "Export plot (PNG)", self._default_name("png"), "PNG Image (*.png)"
        )
        if not filename:
            return
        path = Path(filename)
        if path.suffix.lower() != ".png":
            path = path.with_suffix(".png")
        self._set_hover_visible(False)
        if not self.plot_widget.grab().save(str(path), "PNG"):
            QMessageBox.critical(self, "Export Error", f"Unable to save:\n{path}")
            return
        self.status_label.setText(f"Exported plot to {path}")
