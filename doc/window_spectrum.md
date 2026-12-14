# Window Spectrum Plugin: Spectrum of a Selected Time Window

The **Window Spectrum plugin** shows the amplitude spectrum of a time window chosen directly on the
waveforms with two mouse clicks (start and end). While the **Spectrum** view of the main window
(see [Waveform Analysis](./waveform_analysis.md#4-frequency-spectrum-analysis)) uses the whole loaded
trace, this tool isolates a phase (e.g. the P or S wave train, the coda or a noise window before the P).

---

## 1. Overview & Key Capabilities

- **Two-click window selection** on any waveform panel, in all view modes (*Single Station*,
  *All Stations*, *Focus Mode*, including the scalogram panel).
- **One component at a time**: the spectrum of the clicked component is shown first; a
  **Component** selector switches to the other components of the same station and event, cut to the
  same time window.
- **Same calculation and scales as the main Spectrum view**: demeaned samples, |FFT| amplitude, DC
  removed; **Lin-Lin**, **Log-Lin**, **Lin-Log** and **Log-Log** scales.
- **Optional Hann window** to reduce spectral leakage on short windows.
- **Navigable plot**: mouse-wheel zoom, drag to pan, right-click menu, **Reset View**.
- **Point inspection**: hover the plot to read frequency, period and amplitude of the nearest spectral
  sample; left-click to pin the value, click a pinned point again to remove it.
- **Export** of the spectrum (CSV) and of the plot (PNG).
- **Read-only**: picks, waveform samples and SAC headers are never modified.

---

## 2. Selecting the Window

1. Switch to the **Waveform** view (the selection is not available in the Spectrum view).
2. Press **`S`** (default shortcut) or choose **Plugins → Window Spectrum (S)**. The cursor becomes a
   cross and a blue hint appears at the top of the plot area.
3. **First click**: start of the window. A blue band follows the mouse on all the components of the
   same station and event.
4. **Second click**: end of the window (start and end can be clicked in any order). The window must
   contain at least 4 samples.
5. The Window Spectrum dialog opens (or is updated if already open). The selected window stays marked
   in blue on the waveforms while the dialog is open.

Press **`Esc`**, right-click, or press **`S`** again to cancel a selection in progress. While a
selection is in progress, clicks do not create picks.

The shortcut can be changed in `config/config.json` or in the user configuration file:

```json
{
    "shortcuts": {
        "spectrum_window": "S"
    }
}
```

> **Note**: the `S` key was previously bound to *Select S phase* (`phase_s`), which has been removed:
> the S phase can still be selected with **`Q`** (toggle P/S) or picked directly with **`2`**.
> A `phase_s` entry left in an existing user configuration is ignored.

---

## 3. Which Signal Is Used

The spectrum is computed on the signal of the panel where the window was selected, with the processing
shown in the dialog header (*signal: …*):

| View mode | Panel | Signal |
| --- | --- | --- |
| Single Station / All Stations | waveform | current preprocessing (demean, detrend, filter, normalize) |
| Focus Mode | **Raw** and scalogram | demean/detrend only, no filter |
| Focus Mode | **Filtered** | current preprocessing |

The other components offered by the **Component** selector are processed in the same way. With
*Normalize* active, the amplitudes are scaled by the normalization factor shared by the station's
components (the shape of the spectrum does not change).

---

## 4. The Spectrum Dialog

- **Header**: station, window start/end (UTC) and duration, number of samples and sampling rate,
  processing, spectral peak (frequency, period, amplitude), frequency resolution Δf = 1 / window length
  and Nyquist frequency.
- **Component**: components of the same station and event (Z, N, E, …).
- **Scale**: Lin-Lin, Log-Lin, Lin-Log, Log-Log (first value taken from the main window's
  *Spectrum Scale*). On logarithmic axes non-positive values are not drawn.
- **Hann window**: when checked, the demeaned window is multiplied by a Hann taper before the FFT and the
  amplitudes are divided by the window's mean (coherent gain, 0.5), so that peak amplitudes remain
  comparable with the untapered spectrum. Unchecked, the result is identical to the main Spectrum view.
- **Reset View**: restores the full frequency and amplitude range.
- **Clear Pins**: removes all pinned points.
- **Export CSV**: frequency (Hz), period (s) and amplitude of the current component, with the trace id,
  window, processing and Hann option written as `#` comment lines.
- **Export PNG**: image of the plot.

### Inspecting the Spectrum

- **Hover**: a crosshair snaps to the spectral sample nearest to the mouse along the frequency axis and
  shows *f* (Hz), *T = 1/f* (s) and *A* (amplitude); the same values appear in the status line.
- **Left click**: pins the sample under the cursor (several pins are allowed). Pins are kept when the
  scale changes and cleared when the component or the window changes.
- **Click on a pinned point**: removes it.

Selecting a new window (with `S`) updates the same dialog, keeping the chosen scale and Hann option.

---

## 5. Notes

- The frequency resolution is Δf = 1/T for a window of length T: short windows give coarse spectra.
- The spectrum is not corrected for the instrument response: amplitudes are in the units of the loaded
  data (counts, or physical units if the data were already corrected).
- Code: [`config/plugins/spectrum_window_plugin.py`](../config/plugins/spectrum_window_plugin.py)
  (`SpectrumWindowDialog`, `compute_window_spectrum`).
