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
    Power Spectral Density result.
    Holds frequency bins, power values, and sampling frequency.
    """
    f_hz: np.ndarray
    pxx: np.ndarray
    fs_hz: float


@dataclass
class FoldResult:
    """
    Folded profile result.
    Holds phase bins, profile values, and counts per bin.
    """
    phase: np.ndarray
    profile: np.ndarray
    counts: np.ndarray


class BaseSignalHub:
    """
    Source-agnostic SignalHub:
      - holds rolling buffers (t, x)
      - produces cached analysis (PSD, folded profile)
      - exposes a consistent API to plots/displays

    Subclasses must implement:
      _acquire_batch() -> (t_new, x_new) arrays (possibly empty).
    """

    def __init__(
        self,
        buffer_seconds: float = 20.0,
        fs_hint_hz: Optional[float] = 200.0,
        analysis_window_seconds: float = 5.0,
        fold_bins: int = 64,
        psd_nfft: Optional[int] = None,
        period_s: Optional[float] = None,              # if None, can estimate from PSD peak
        analysis_min_interval_s: float = 0.10,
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
        """Optional: open device / start tasks."""
        return

    async def stop(self):
        """Optional: close device / stop tasks."""
        return

    # ---- public API ----
    async def pull(self, max_samples: int = 10000):
        """
        Pull new data from the source, append to buffers, and refresh cached analyses (rate-limited).
        Call this repeatedly from your GUI/animation/timer.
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
        return self._psd_cache

    def get_folded(self) -> Optional[FoldResult]:
        return self._fold_cache

    # ---- subclass contract ----
    async def _acquire_batch(self, max_samples: int) -> Tuple[np.ndarray, np.ndarray]:
        """
        Return (t_new, x_new) arrays. May be empty.
        Subclasses implement this.
        """
        raise NotImplementedError

    # ---- analysis internals ----
    def _update_analysis(self):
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

        if P is not None and np.isfinite(P) and P > 0:
            self.period_s = P
            self._fold_cache = self._compute_fold(t, x, P, self.fold_bins)

    def _estimate_fs(self, t: np.ndarray) -> float:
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
    Generates samples using gaussian_pulses(), optionally with Gaussian noise.
    Time advances using wall-clock time * sim_speed.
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
    Reads lines from ESP32 asynchronously and feeds BaseSignalHub.

    Supported line formats:
      - value
      - micros,value  (set use_esp32_timestamps=True)

    If use_esp32_timestamps=False, timestamps are host perf_counter-based.
    """

    def __init__(
        self,
        port: str = '/dev/ttyUSB0',
        baudrate: int = 115200,
        use_esp32_timestamps: bool = False,
        queue_max: int = 200000,
        **base_kwargs
    ):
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
        # import serial  # local import for notebook friendliness

        self._ser = serial.Serial(self.port, self.baudrate, timeout=1)
        time.sleep(0.2)
        try:
            self._ser.reset_input_buffer()
        except Exception:
            pass

        self._t0_host = time.perf_counter()
        self._t0_esp = None

        self._reader_task = asyncio.create_task(self._reader_loop())

    async def stop(self):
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
