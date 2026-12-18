# Waveform Analysis & Visualization

PyPicker provides high-performance interactive waveform plotting and frequency analysis for single stations, network arrays, and multi-component records.

---

## 1. Loading & Managing Waveforms

### Supported File Formats
Thanks to ObsPy, PyPicker natively supports any waveform format ObsPy can read, including:
- **SAC** (Seismic Analysis Code, binary and alphanumeric)
- **MiniSEED** and full SEED
- **GSE2 / SEG-Y / SU**

### Loading Files
1. Click **Open Waveforms** in the left sidebar or select **File → Open Waveforms...** (`Ctrl+O`).
2. Select one or multiple waveform files.

   Alternatively, drag one or more waveform files (or a folder: all the files it contains are read)
   from the file manager and drop them anywhere on the main window.
3. If an existing session is already open:
   - **Add to session**: Appends new traces to the current session (skipping identical duplicates).
   - **Overwrite**: Clears the current session and pick list, replacing it with the newly selected files.
   - **Cancel**: Aborts loading.

---

## 2. Display Modes

### Single Station Mode
- Displays all components (e.g. Z, N, E) for the currently selected station.
- Plots are stacked vertically and share a synchronized time axis.
- Use the **Station** dropdown or the `A` (previous) and `D` (next) keys to navigate between stations.

### All Stations Mode
- Displays waveforms from all loaded stations simultaneously, one component at a time:
  choose it with the **component** dropdown next to the Station selector (default: Z).
- Useful for an overall network view, record section inspection, and identifying regional event arrivals.

### Focus Mode & Morlet Scalograms
Focus Mode provides an in-depth three-panel view for the current station and for the
component chosen in the **component** dropdown (the same one used by All Stations):
1. **Raw Waveform**: Unfiltered original recording with original amplitude scaling.
2. **Processed Waveform**: Filtered, demeaned, and detrended trace (labeled *Filtered*).
3. **Morlet Scalogram**: Continuous wavelet transform computed from the raw trace:
   - Calculated with logarithmically spaced frequency bins (from 1 to 30 Hz).
   - The **Scalogram Duration** factor allows tuning the Morlet wavelet time-frequency resolution (default: `1.0`).
   - Time axes across all three panels remain strictly synchronized during pan and zoom operations.
   - Existing picks and theoretical arrival lines are plotted across all panels.

---

## 3. Waveform Preprocessing

Preprocessing is applied in real time to in-memory copies, preserving raw trace integrity:

- **Demean**: Removes trace mean offset ($\bar{x}$).
- **Detrend**: Removes linear trends.
- **Normalize**: Scales components based on the shared maximum absolute amplitude across all channels of that station, maintaining accurate relative component amplitudes.
- **Align traces**: Draws the traces on a common time axis. Files downloaded from FDSN services often
  start at slightly different times on each component (whole miniSEED records are returned: differences
  of a few seconds are common). By default each panel starts at the first sample of its own trace, so
  components that started at different times appear shifted with respect to each other (the picks are
  always placed at their correct absolute time, hence at different positions on such panels). With
  **Align traces** checked, the time zero of the panels is the start of the earliest trace (of the
  station in *Single Station* and *Focus Mode*, of all the loaded traces overlapping in time in
  *All Stations*) and every trace is shifted to its absolute time: the same instant falls at the same
  position on every panel. The data are not cut or padded; filtering and spectra are unaffected.
- **Filtering**:
  - **None**: Displays unfiltered data (with optional cosine tapering).
  - **BandPass (f1 and f2)**: Zero-phase Butterworth filter between low threshold `f1` and high threshold `f2`.
  - **LowPass (f2)**: Butterworth low-pass filter below `f2`.
  - **HighPass (f1)**: Butterworth high-pass filter above `f1`.
  - Press **`F`** to quickly toggle the filter on and off.

---

## 4. Frequency Spectrum Analysis

Toggle between **Waveform** and **Spectrum** display using the radio buttons in the left sidebar:
- Computes amplitude spectra via FFT for the visible or loaded window.
- **Spectrum Scale**:
  - **Linear / Linear**: Linear frequency (Hz) vs. linear amplitude.
  - **Log / Log**: Logarithmic frequency vs. logarithmic amplitude (Bode plot style).
  - **Log / Linear**: Logarithmic frequency vs. linear amplitude.
- For the spectrum of a selected time window (e.g. only the P or S wave train) use the
  [Window Spectrum plugin](./window_spectrum.md) (shortcut **`S`**).
