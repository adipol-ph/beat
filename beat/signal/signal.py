"""
Signal processing module for real-time data acquisition and analysis.

This module provides tools for handling signal data from various sources,
including simulated periodic pulses and ESP32 serial streams. It includes
classes for data buffering, power spectral density computation, and periodic
profile folding, with a base class for extensible signal hubs.

Main components:
- gaussian_pulses: Function to generate synthetic Gaussian pulse signals.
- PSDResult: Dataclass for PSD computation results.
- FoldResult: Dataclass for folded profile results.
- BaseSignalHub: Abstract base class for signal data management.
- SimSignalHub: Simulated signal hub for testing and demonstration.
- ESP32SerialHub: Serial hub for reading data from ESP32 devices.

Usage:
    Import the desired hub class and use its methods to acquire and analyze data.
    For example, create a SimSignalHub instance, start it, and pull data in a loop.
"""

from typing import Optional, Tuple
import time
import queue
from collections import deque
from dataclasses import dataclass
import numpy as np
import serial
import asyncio
from asyncio import Queue


def gaussian_pulses(time, period=0.5, width=0.04, amp=1.2, baseline=0.1):
    """
    Generate a signal consisting of periodic Gaussian pulses.

    This function creates a time series with Gaussian-shaped pulses repeating at a specified period.
    The pulses are centered at phase 0 and have a baseline offset.

    Parameters
    ----------
    time : array-like
        Time values at which to evaluate the signal.
    period : float, optional
        Period of the pulses in the same units as time (default: 0.5).
    width : float, optional
        Width of the pulses in phase units. This is roughly the FWHM scale;
        smaller values produce narrower pulses (default: 0.04).
    amp : float, optional
        Amplitude of the pulses (default: 1.2).
    baseline : float, optional
        Baseline (DC offset) of the signal (default: 0.1).

    Returns
    -------
    array-like
        The signal values with Gaussian pulses added to the baseline.
    """
    phase = (time / period) % 1.0 - 0.5   # [-0.5, 0.5)
    return baseline + amp * np.exp(-0.5 * (phase / width)**2)


@dataclass
class PSDResult:
    """
    Power Spectral Density (PSD) result container.

    This dataclass holds the results of a power spectral density computation,
    including frequency bins, power spectral density values, and the sampling frequency.

    Attributes
    ----------
    f_hz : np.ndarray
        Frequency bins in Hz, typically from 0 to Nyquist frequency.
    pxx : np.ndarray
        Power spectral density values corresponding to each frequency bin.
    fs_hz : float
        Sampling frequency in Hz used for the PSD computation.
    """
    f_hz: np.ndarray
    pxx: np.ndarray
    fs_hz: float


@dataclass
class FoldResult:
    """
    Folded profile result container.

    This dataclass holds the results of folding a time series into a periodic profile,
    including phase bins, averaged profile values, and the number of samples per bin.

    Attributes
    ----------
    phase : np.ndarray
        Phase bins, ranging from 0 to 1, representing the fractional phase within the period.
    profile : np.ndarray
        Averaged signal values for each phase bin.
    counts : np.ndarray
        Number of data points contributing to each phase bin.
    """
    phase: np.ndarray
    profile: np.ndarray
    counts: np.ndarray


class BaseSignalHub:
    """
    Source-agnostic SignalHub base class.

    This class provides a framework for handling signal data from various sources.
    It maintains rolling buffers for time and signal values, computes cached analyses
    such as Power Spectral Density (PSD) and folded profiles, and exposes a consistent
    API for plots and displays. Subclasses must implement the `_acquire_batch` method
    to provide data acquisition logic.

    Parameters
    ----------
    buffer_seconds : float, optional
        Duration in seconds for the rolling buffer (default: 20.0).
    fs_hint_hz : float, optional
        Hint for sampling frequency in Hz; used if estimation fails (default: 200.0).
    analysis_window_seconds : float, optional
        Window size in seconds for analysis computations (default: 5.0).
    fold_bins : int, optional
        Number of bins for folding the profile (default: 64).
    psd_nfft : int, optional
        Number of FFT points for PSD; if None, computed automatically (default: None).
    period_s : float, optional
        Known period in seconds; if None, estimated from PSD (default: None).
    analysis_min_interval_s : float, optional
        Minimum interval between analysis updates in seconds (default: 0.10).

    Attributes
    ----------
    buffer_seconds : float
        Rolling buffer duration.
    fs_hint_hz : float
        Sampling frequency hint.
    analysis_window_seconds : float
        Analysis window size.
    fold_bins : int
        Number of fold bins.
    psd_nfft : int or None
        FFT points for PSD.
    period_s : float or None
        Signal period.
    analysis_min_interval_s : float
        Minimum analysis update interval.
    t : deque
        Rolling buffer for time values.
    x : deque
        Rolling buffer for signal values.
    _psd_cache : PSDResult or None
        Cached PSD result.
    _fold_cache : FoldResult or None
        Cached folded profile result.
    _last_analysis_wall : float
        Timestamp of last analysis update.
    """

    def __init__(
        self,
        buffer_seconds: float = 20.0,
        fs_hint_hz: Optional[float] = 10.0,
        analysis_window_seconds: float = 5.0,
        fold_bins: int = 64,
        psd_nfft: Optional[int] = None,
        period_s: Optional[float] = None,              # if None, can estimate from PSD peak
        analysis_min_interval_s: float = 0.50,
    ):
        self.buffer_seconds = float(buffer_seconds)
        self.fs_hint_hz = fs_hint_hz if fs_hint_hz is None else float(fs_hint_hz)
        self.analysis_window_seconds = float(analysis_window_seconds)
        self.fold_bins = int(fold_bins)
        self.psd_nfft = psd_nfft
        self.period_s = period_s
        self.analysis_min_interval_s = float(analysis_min_interval_s)

        fs_guess = self.fs_hint_hz if self.fs_hint_hz else 500.0
        self._maxlen = max(200, int(self.buffer_seconds * fs_guess))

        self.t = deque(maxlen=self._maxlen)
        self.x = deque(maxlen=self._maxlen)

        self._psd_cache: Optional[PSDResult] = None
        self._fold_cache: Optional[FoldResult] = None

        self._last_analysis_wall = 0.0

    # ---- lifecycle hooks (optional for subclasses) ----
    async def start(self):
        """
        Start the signal hub.

        Optional lifecycle hook for subclasses to initialize resources,
        such as opening devices or starting tasks.
        """
        return

    async def stop(self):
        """
        Stop the signal hub.

        Optional lifecycle hook for subclasses to clean up resources,
        such as closing devices or stopping tasks.
        """
        return

    # ---- public API ----
    async def pull(self, max_samples: int = 10000):
        """
        Pull new data and update analyses.

        Acquires a batch of new data from the source, appends it to the buffers,
        and refreshes cached analyses if the minimum interval has passed.
        Call this repeatedly from your GUI, animation, or timer loop.

        Parameters
        ----------
        max_samples : int, optional
            Maximum number of samples to acquire in this pull (default: 10000).
        """
        t_new, x_new = await self._acquire_batch(max_samples=max_samples)
        if t_new.size:
            for ti, xi in zip(t_new, x_new):
                self.t.append(float(ti))
                self.x.append(float(xi))

        now = time.perf_counter()
        if now - self._last_analysis_wall >= self.analysis_min_interval_s:
            self._update_analysis()
            self._last_analysis_wall = now

    def get_timeseries(self, seconds: Optional[float] = None) -> Tuple[np.ndarray, np.ndarray]:
        """
        Get the time series data.

        Returns the time and signal arrays from the buffer. If `seconds` is specified,
        returns only the most recent data within that duration.

        Parameters
        ----------
        seconds : float, optional
            Duration in seconds to retrieve; if None, returns all buffered data (default: None).

        Returns
        -------
        t : np.ndarray
            Time values.
        x : np.ndarray
            Signal values.
        """
        if not self.x:
            return np.array([]), np.array([])
        t = np.asarray(self.t, dtype=float)
        x = np.asarray(self.x, dtype=float)
        if seconds is None:
            return t, x
        tmax = t[-1]
        keep = t >= (tmax - float(seconds))
        return t[keep], x[keep]

    def get_psd(self) -> Optional[PSDResult]:
        """
        Get the cached PSD result.

        Returns the most recent Power Spectral Density computation result,
        or None if not yet computed.

        Returns
        -------
        PSDResult or None
            The PSD result containing frequency bins, power values, and sampling frequency.
        """
        return self._psd_cache

    def get_folded(self) -> Optional[FoldResult]:
        """
        Get the cached folded profile result.

        Returns the most recent folded profile computation result,
        or None if not yet computed.

        Returns
        -------
        FoldResult or None
            The folded result containing phase bins, profile values, and counts.
        """
        return self._fold_cache

    # ---- subclass contract ----
    async def _acquire_batch(self, max_samples: int) -> Tuple[np.ndarray, np.ndarray]:
        """
        Acquire a batch of new data.

        Subclasses must implement this method to return new time and signal arrays.
        The arrays may be empty if no new data is available.

        Parameters
        ----------
        max_samples : int
            Maximum number of samples to acquire.

        Returns
        -------
        t_new : np.ndarray
            New time values.
        x_new : np.ndarray
            New signal values.
        """
        raise NotImplementedError

    # ---- analysis internals ----
    def _update_analysis(self):
        """
        Update cached analyses.

        Retrieves the recent time series data, estimates the sampling frequency,
        computes the PSD, estimates the period if needed, and computes the folded profile.
        Skips if insufficient data.
        """
        t, x = self.get_timeseries(seconds=self.analysis_window_seconds)
        if x.size < 16:
            return

        fs = self._estimate_fs(t)
        if not np.isfinite(fs) or fs <= 0:
            return

        self._psd_cache = self._compute_psd(x, fs)

        P = self.period_s
        if P is None and self._psd_cache is not None:
            P = self._estimate_period_from_psd(self._psd_cache)
        P = self._estimate_period_from_psd(self._psd_cache)

        if P is not None and np.isfinite(P) and P > 0:
            self.period_s = P
            self._fold_cache = self._compute_fold(t, x, P, self.fold_bins)

    def _estimate_fs(self, t: np.ndarray) -> float:
        """
        Estimate the sampling frequency from time stamps.

        Computes the median time difference and inverts it to get frequency.
        Falls back to the hint if estimation fails.

        Parameters
        ----------
        t : np.ndarray
            Time values.

        Returns
        -------
        fs : float
            Estimated sampling frequency in Hz.
        """
        if t.size < 3:
            return float(self.fs_hint_hz) if self.fs_hint_hz else np.nan
        dt = np.diff(t)
        dt = dt[np.isfinite(dt) & (dt > 0)]
        if dt.size < 2:
            return float(self.fs_hint_hz) if self.fs_hint_hz else np.nan
        fs = 1.0 / np.median(dt)
        if self.fs_hint_hz:
            fs = 0.7 * fs + 0.3 * float(self.fs_hint_hz)
        return fs

    def _compute_psd(self, x: np.ndarray, fs: float) -> PSDResult:
        """
        Compute the Power Spectral Density.

        Performs FFT on the detrended signal using a Hanning window.

        Parameters
        ----------
        x : np.ndarray
            Signal values.
        fs : float
            Sampling frequency in Hz.

        Returns
        -------
        PSDResult
            The PSD result.
        """
        x = np.asarray(x, dtype=float)
        x = x - np.mean(x)

        n = x.size
        nfft = self.psd_nfft if self.psd_nfft else int(2 ** np.ceil(np.log2(max(256, n))))
        nfft = max(256, int(nfft))

        w = np.hanning(n)
        X = np.fft.rfft(x * w, n=nfft)
        pxx = np.abs(X) ** 2
        f = np.fft.rfftfreq(nfft, d=1.0 / fs)

        return PSDResult(f_hz=f, pxx=pxx, fs_hz=fs)

    def _estimate_period_from_psd(self, psd: PSDResult) -> Optional[float]:
        """
        Estimate the period from the PSD peak.

        Finds the frequency with the highest power above a low-frequency threshold
        and computes the period as 1/frequency.

        Parameters
        ----------
        psd : PSDResult
            The PSD result.

        Returns
        -------
        period : float or None
            Estimated period in seconds, or None if estimation fails.
        """
        f = psd.f_hz
        p = psd.pxx
        if f.size < 5:
            return None
        # ignore DC + very low frequencies
        mask = (f > 0.2)  # tweak if your periods are long
        if not np.any(mask):
            return None
        f0 = f[mask][np.argmax(p[mask])]
        return (1.0 / f0) if f0 > 0 else None

    def _compute_fold(self, t: np.ndarray, x: np.ndarray, P: float, nbins: int) -> FoldResult:
        """
        Compute the folded profile.

        Folds the time series into a periodic profile by binning phases and averaging values.

        Parameters
        ----------
        t : np.ndarray
            Time values.
        x : np.ndarray
            Signal values.
        P : float
            Period in seconds.
        nbins : int
            Number of phase bins.

        Returns
        -------
        FoldResult
            The folded profile result.
        """
        phase = (t / P) % 1.0
        bins = np.floor(phase * nbins).astype(int)
        bins = np.clip(bins, 0, nbins - 1)

        prof = np.zeros(nbins, dtype=float)
        cnt = np.zeros(nbins, dtype=int)
        np.add.at(prof, bins, x)
        np.add.at(cnt, bins, 1)
        prof = np.divide(prof, cnt, out=np.zeros_like(prof), where=cnt > 0)

        ph = (np.arange(nbins) + 0.5) / nbins
        return FoldResult(phase=ph, profile=prof, counts=cnt)


class SimSignalHub(BaseSignalHub):
    """
    Simulated signal hub generating periodic Gaussian pulses with optional noise.

    This subclass generates synthetic signal data using the gaussian_pulses function,
    advancing time based on wall-clock time scaled by sim_speed. It adds Gaussian noise
    to the clean signal and provides data batches asynchronously.

    Parameters
    ----------
    fs_hz : float, optional
        Sampling frequency in Hz (default: 200.0).
    sim_speed : float, optional
        Simulation speed multiplier for time advancement (default: 1.0).
    noise_sigma : float, optional
        Standard deviation of Gaussian noise added to the signal (default: 0.25).
    period : float, optional
        Period of the Gaussian pulses in seconds (default: 0.5).
    width : float, optional
        Width of the pulses in phase units (default: 0.04).
    amp : float, optional
        Amplitude of the pulses (default: 1.2).
    baseline : float, optional
        Baseline offset of the signal (default: 0.1).
    seed : int, optional
        Random seed for noise generation (default: 0).
    **base_kwargs
        Additional keyword arguments passed to BaseSignalHub.

    Attributes
    ----------
    fs_hz : float
        Sampling frequency.
    sim_speed : float
        Simulation speed.
    noise_sigma : float
        Noise standard deviation.
    period : float
        Pulse period.
    width : float
        Pulse width.
    amp : float
        Pulse amplitude.
    baseline : float
        Signal baseline.
    _rng : np.random.Generator
        Random number generator.
    _t_sim : float
        Current simulated time.
    _last_poll_wall : float
        Last wall-clock time of polling.
    """

    def __init__(
        self,
        fs_hz: float = 200.0,
        sim_speed: float = 1.0,
        noise_sigma: float = 0.25,
        # gaussian_pulses params:
        period: float = 0.5,
        width: float = 0.04,
        amp: float = 1.2,
        baseline: float = 0.1,
        seed: int = 0,
        **base_kwargs
    ):
        """
        Initialize the simulated signal hub.

        Parameters
        ----------
        fs_hz : float, optional
            Sampling frequency in Hz (default: 200.0).
        sim_speed : float, optional
            Simulation speed multiplier (default: 1.0).
        noise_sigma : float, optional
            Noise standard deviation (default: 0.25).
        period : float, optional
            Pulse period in seconds (default: 0.5).
        width : float, optional
            Pulse width in phase units (default: 0.04).
        amp : float, optional
            Pulse amplitude (default: 1.2).
        baseline : float, optional
            Signal baseline (default: 0.1).
        seed : int, optional
            Random seed (default: 0).
        **base_kwargs
            Passed to BaseSignalHub.__init__.
        """
        super().__init__(fs_hint_hz=fs_hz, period_s=period, **base_kwargs)
        self.fs_hz = float(fs_hz)
        self.sim_speed = float(sim_speed)
        self.noise_sigma = float(noise_sigma)

        self.period = float(period)
        self.width = float(width)
        self.amp = float(amp)
        self.baseline = float(baseline)

        self._rng = np.random.default_rng(seed)
        self._t_sim = 0.0
        self._last_poll_wall = time.perf_counter()

    async def _acquire_batch(self, max_samples: int) -> Tuple[np.ndarray, np.ndarray]:
        """
        Acquire a batch of simulated data.

        Advances simulated time based on elapsed wall-clock time and generates
        new samples with Gaussian pulses and noise.

        Parameters
        ----------
        max_samples : int
            Maximum number of samples to acquire.

        Returns
        -------
        t_new : np.ndarray
            New time values.
        x_new : np.ndarray
            New signal values.
        """
        now = time.perf_counter()
        dt_wall = now - self._last_poll_wall
        self._last_poll_wall = now

        dt_sim = dt_wall * self.sim_speed
        if dt_sim <= 0:
            return np.array([]), np.array([])

        n_new = int(np.floor(dt_sim * self.fs_hz))
        n_new = min(n_new, max_samples)
        if n_new <= 0:
            return np.array([]), np.array([])

        dt = 1.0 / self.fs_hz
        t_new = self._t_sim + dt * np.arange(1, n_new + 1)
        self._t_sim = float(t_new[-1])

        clean = gaussian_pulses(t_new, period=self.period, width=self.width, amp=self.amp, baseline=self.baseline)
        x_new = clean + self._rng.normal(0.0, self.noise_sigma, size=n_new)

        return t_new, x_new


# =========================
# Source 2: ESP32 serial (pyserial)
# =========================
class ESP32SerialHub(BaseSignalHub):
    """
    Serial hub for reading data from ESP32 via serial port.

    Reads lines from the ESP32 asynchronously, parses them into time and value pairs,
    and feeds them into the BaseSignalHub. Supports two line formats: single value
    (using host timestamps) or "micros,value" (using ESP32 timestamps).

    Parameters
    ----------
    port : str, optional
        Serial port name (default: '/dev/ttyUSB0').
    baudrate : int, optional
        Baud rate for serial communication (default: 115200).
    use_esp32_timestamps : bool, optional
        Whether to use ESP32-provided timestamps (default: False).
    queue_max : int, optional
        Maximum size of the internal data queue (default: 200000).
    **base_kwargs
        Additional keyword arguments passed to BaseSignalHub.

    Attributes
    ----------
    port : str
        Serial port.
    baudrate : int
        Baud rate.
    use_esp32_timestamps : bool
        Timestamp mode flag.
    _q : asyncio.Queue
        Internal queue for data points.
    _reader_task : asyncio.Task or None
        Background reader task.
    _ser : serial.Serial or None
        Serial connection.
    _t0_host : float or None
        Host start time.
    _t0_esp : float or None
        ESP32 start time.
    """

    def __init__(
        self,
        port: str = '/dev/ttyUSB1',
        baudrate: int = 115200,
        use_esp32_timestamps: bool = True,
        queue_max: int = 200000,
        **base_kwargs
    ):  
        """
        Initialize the ESP32 serial hub.

        Parameters
        ----------
        port : str, optional
            Serial port (default: '/dev/ttyUSB0').
        baudrate : int, optional
            Baud rate (default: 115200).
        use_esp32_timestamps : bool, optional
            Use ESP32 timestamps if True (default: False).
        queue_max : int, optional
            Queue max size (default: 200000).
        **base_kwargs
            Passed to BaseSignalHub.__init__.
        """
        super().__init__(**base_kwargs)
        self.port = port
        self.baudrate = int(baudrate)
        self.use_esp32_timestamps = bool(use_esp32_timestamps)

        self._q = Queue(maxsize=queue_max)
        self._reader_task: Optional[asyncio.Task] = None
        self._ser = None

        self._t0_host = None
        self._t0_esp = None

    async def start(self):
        """
        Start the serial hub.

        Opens the serial port, resets buffers, and starts the background reader task.
        """
        # import serial  # local import for notebook friendliness

        self._ser = serial.Serial(self.port, self.baudrate, timeout=1)
        time.sleep(2)
        try:
            self._ser.reset_input_buffer()
        except Exception:
            pass

        self._t0_host = time.perf_counter()
        self._t0_esp = None

        self._reader_task = asyncio.create_task(self._reader_loop())

    async def stop(self):
        """
        Stop the serial hub.

        Cancels the reader task and closes the serial port.
        """
        if self._reader_task:
            self._reader_task.cancel()
            try:
                await self._reader_task
            except asyncio.CancelledError:
                pass
        if self._ser:
            try:
                self._ser.close()
            except Exception:
                pass
        self._ser = None

    async def _reader_loop(self):
        """
        Background loop for reading serial data.

        Continuously reads lines from the serial port, parses them into time-value pairs,
        and puts them into the internal queue.
        """
        while True:
            try:
                line = await asyncio.to_thread(self._ser.readline)
                if not line:
                    continue
                s = line.decode(errors="ignore").strip()
                if not s:
                    continue

                if self.use_esp32_timestamps:
                    a, b = s.split(",", 1)
                    micros = float(a)
                    val = float(b)
                    if self._t0_esp is None:
                        self._t0_esp = micros
                    t_sec = (micros - self._t0_esp) * 1e-6
                else:
                    val = float(s)
                    t_sec = time.perf_counter() - self._t0_host
                try:
                    await self._q.put((t_sec, val))
                except asyncio.QueueFull:
                    # drop if overwhelmed
                    pass

            except asyncio.CancelledError:
                break
            except Exception:
                continue

    async def _acquire_batch(self, max_samples: int) -> Tuple[np.ndarray, np.ndarray]:
        """
        Acquire a batch of data from the queue.

        Retrieves up to max_samples data points from the internal queue.

        Parameters
        ----------
        max_samples : int
            Maximum number of samples to acquire.

        Returns
        -------
        t_new : np.ndarray
            New time values.
        x_new : np.ndarray
            New signal values.
        """
        t_list = []
        x_list = []
        for _ in range(max_samples):
            if self._q.qsize() == 0:
                break
            try:
                t, x = await self._q.get()
            except asyncio.QueueEmpty:
                break
            t_list.append(t)
            x_list.append(x)

        if not t_list:
            return np.array([]), np.array([])

        return np.asarray(t_list, dtype=float), np.asarray(x_list, dtype=float)


if __name__ == "__main__":
    import matplotlib.pyplot as plt

    async def main():
        # simple test of SimSignalHub
        hub = SimSignalHub(sim_speed=10.0)
        await hub.start()
        for _ in range(10):
            await hub.pull()
            t, x = hub.get_timeseries(seconds=5.0)
            psd = hub.get_psd()
            fold = hub.get_folded()
            print(f"Got {t.size} samples, PSD: {psd is not None}, Fold: {fold is not None}")
            print(f"  Period estimate: {hub.period_s:.3f} s" if hub.period_s else "  Period estimate: None")

            fig, ax = plt.subplots()
            if fold is not None:
                ax.plot(fold.phase, fold.profile,'-',c="b")
                # ax.plot(fold.phase, fold.counts,'-',c="r")
            ax.set_title("SimSignalHub Test")
            ax.set_xlabel("X")
            ax.set_ylabel("Y")
            ax.grid(True)
            plt.show()
        
            await asyncio.sleep(3.0)

        await hub.stop()

    asyncio.run(main())
