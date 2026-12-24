"""
Signal acquisition and analysis.

A "hub" collects samples from one source, keeps the last minute or so, and works
out the power spectrum, the spin period, the folded pulse profile and the arrival
time of every pulse.

Main components:
- SimSignalHub: simulated pulsar, needs no hardware.
- ESP32SerialHub: readings from the ESP32 receiver over USB serial.
- BaseSignalHub: buffering and analysis shared by both.

Usage:
    hub = SimSignalHub()
    hub.start()
    while running:
        hub.pull()                  # call this often, e.g. from a GUI timer
        t, x = hub.get_timeseries(seconds=10)
        print(hub.period_s)         # None until a periodic signal is found
        stack = hub.get_stack()     # the latest turns, one row each
    hub.stop()
"""

from dataclasses import dataclass
import queue
import threading
import time
from typing import Optional, Tuple

import numpy as np
import serial


# Slowest spin we look for. Anything slower is treated as drift.
MIN_SPIN_HZ = 0.2

# How much signal to collect before the first analysis; less gives wild periods.
MIN_SPAN_S = 5.0

# A spectrum peak counts as a real signal when it is this many times stronger
# than the typical (median) power. Pure noise reaches about 10 to 20.
DETECTION_RATIO = 40.0

# Above this ratio the period found is practically always the right one.
SAFE_RATIO = 100.0

# With the lock-in receiver the signal is almost zero when the beam points away. A
# smaller swing than this share of its peak is a ripple on a steady beam, not a spin.
MIN_SWING = 0.1

# A beam counts as steady when its level is this many times larger than its scatter.
STEADY_RATIO = 6.0

# A pulse train has power at the spin frequency and at multiples of it, and noise
# can make a multiple the strongest. If there is a peak at 1/2, 1/3 or 1/4 of the
# strongest frequency with at least this share of its power, that is the spin.
FUNDAMENTAL_SHARE = 0.1

# Fewest pulses that give a better period than the spectrum does.
MIN_TIMED_PULSES = 4

# A turn counts as having a pulse if it is at least this strong, compared with the average.
MIN_PULSE_SHARE = 0.3


def gaussian_pulses(time, period=0.5, width=0.04, amp=1.2, baseline=0.1):
    """
    Generate periodic Gaussian pulses on a constant baseline.

    Parameters
    ----------
    time : array-like
        Times at which to evaluate the signal.
    period : float, optional
        Pulse period, in the same units as time (default: 0.5).
    width : float, optional
        Standard deviation of each pulse, as a fraction of the period (default: 0.04).
    amp : float, optional
        Pulse height above the baseline (default: 1.2).
    baseline : float, optional
        Signal level between pulses (default: 0.1).

    Returns
    -------
    array-like
        The signal values.
    """
    phase = (time / period) % 1.0 - 0.5   # [-0.5, 0.5)
    return baseline + amp * np.exp(-0.5 * (phase / width)**2)


@dataclass
class PSDResult:
    """
    Power spectrum.

    Attributes
    ----------
    f_hz : np.ndarray
        Frequencies in Hz, from 0 to half the sampling frequency.
    pxx : np.ndarray
        Power at each frequency: the squared amplitude of a sine wave there.
    fs_hz : float
        Sampling frequency in Hz, measured from the time stamps.
    """
    f_hz: np.ndarray
    pxx: np.ndarray
    fs_hz: float


@dataclass
class FoldResult:
    """
    Average pulse shape over one turn.

    Attributes
    ----------
    phase : np.ndarray
        Bin centres, from 0 to 1 turn. The pulse is centred near 0.5.
    profile : np.ndarray
        Mean signal in each bin; NaN where a bin received no samples.
    counts : np.ndarray
        Number of samples in each bin.
    """
    phase: np.ndarray
    profile: np.ndarray
    counts: np.ndarray


@dataclass
class StackResult:
    """
    The latest turns, one below the other.

    All rows are cut with the same period, so the pulses line up while the spin is
    steady and drift sideways when it changes.

    Attributes
    ----------
    phase : np.ndarray
        Position within the turn, from 0 to 1, with the pulse near 0.5.
    rows : np.ndarray
        Signal, one row per turn, oldest first.
    """
    phase: np.ndarray
    rows: np.ndarray


class BaseSignalHub:
    """
    Buffering and analysis shared by all sources.

    Subclasses implement `_acquire_batch`, and `start`/`stop` if they need them.
    Everything here runs in the caller's thread.

    Parameters
    ----------
    buffer_seconds : float, optional
        How much signal to keep (default: 90.0), which limits the pulse stack.
    analysis_window_seconds : float, optional
        How much recent signal the analysis uses (default: 10.0). Longer gives a
        steadier period but reacts more slowly to a change of speed. It must hold
        at least two or three turns, so 10 s covers periods up to about 4 s.
    analysis_min_interval_s : float, optional
        Shortest time between two analyses (default: 0.5).
    fold_bins : int, optional
        Number of phase bins in the first, rough profile (default: 64).
    profile_bins : int, optional
        Number of phase bins once the pulses have been timed (default: 128).
    stack_turns : int, optional
        Most turns in the pulse stack (default: 24).

    Attributes
    ----------
    period_s : float or None
        Measured spin period, or None if no periodic signal is present.
    spin_history : list of (float, float)
        (time, period) of every analysis that found a period, for the last `HISTORY_S`.
    zero_is_dark : bool
        True if a value of zero means that no light from the pulsar arrives.
    level_v : float or None
        Average voltage at the receiver's pin, if the source reports it: about 3 V
        in the dark, near 0 V when room light swamps the phototransistor.
    """

    zero_is_dark = False
    level_v: Optional[float] = None

    HISTORY_S = 180.0

    def __init__(
        self,
        buffer_seconds: float = 90.0,
        analysis_window_seconds: float = 10.0,
        analysis_min_interval_s: float = 0.5,
        fold_bins: int = 64,
        profile_bins: int = 128,
        stack_turns: int = 24,
    ):
        self.stack_turns = int(stack_turns)
        self.buffer_seconds = float(buffer_seconds)
        self.analysis_window_seconds = float(analysis_window_seconds)
        self.analysis_min_interval_s = float(analysis_min_interval_s)
        self.fold_bins = int(fold_bins)
        self.profile_bins = int(profile_bins)
        self.clear()

    # ---- lifecycle ----
    def start(self):
        """Begin a fresh recording."""
        self.clear()

    def stop(self):
        """Stop recording. The data already collected stays available."""

    def clear(self):
        """Forget all samples and results."""
        self._t = np.empty(0)
        self._x = np.empty(0)
        self.period_s: Optional[float] = None
        self._psd: Optional[PSDResult] = None
        self._fold: Optional[FoldResult] = None
        self._arrivals = np.empty(0)
        self.spin_history = []
        self._last_analysis_wall = -np.inf

    # ---- public API ----
    def pull(self) -> Tuple[np.ndarray, np.ndarray]:
        """
        Collect the samples that have arrived and refresh the analysis if it is due.

        Returns the new (times, values).
        """
        t_new, x_new = self._acquire_batch()
        if t_new.size:
            t = np.concatenate([self._t, t_new])
            x = np.concatenate([self._x, x_new])
            first = np.searchsorted(t, t[-1] - self.buffer_seconds)
            self._t, self._x = t[first:], x[first:]

        now = time.perf_counter()
        if now - self._last_analysis_wall >= self.analysis_min_interval_s:
            self._last_analysis_wall = now
            self._update_analysis()
        return t_new, x_new

    def get_timeseries(self, seconds: Optional[float] = None) -> Tuple[np.ndarray, np.ndarray]:
        """Return (times, values): the last `seconds` of signal, or all of it if None."""
        if seconds is None or not self._t.size:
            return self._t, self._x
        first = np.searchsorted(self._t, self._t[-1] - seconds)
        return self._t[first:], self._x[first:]

    def get_psd(self) -> Optional[PSDResult]:
        """Return the latest power spectrum, or None before the first analysis."""
        return self._psd

    def get_folded(self) -> Optional[FoldResult]:
        """Return the latest folded profile, or None if no period has been found."""
        return self._fold

    def get_stack(self) -> Optional[StackResult]:
        """Return the latest turns, one row each, or None if there are not enough yet."""
        arrivals = self._arrivals[-self.stack_turns:]
        turn = np.arange(arrivals.size)
        timed = np.isfinite(arrivals)
        if np.count_nonzero(timed) < MIN_TIMED_PULSES:
            return None
        period, first = np.polyfit(turn[timed], arrivals[timed], 1)
        phase = np.linspace(0, 1, 101)
        times = first + (turn[:, None] + phase - 0.5) * period
        return StackResult(phase=phase, rows=np.interp(times, self._t, self._x))

    def last_pulse_s(self) -> Optional[float]:
        """Return the time of the latest pulse that was timed, or None."""
        timed = self._arrivals[np.isfinite(self._arrivals)]
        return float(timed[-1]) if timed.size else None

    def reach(self) -> Optional[float]:
        """
        Return how many times farther the pulsar could be and still be found reliably.

        Light fades with the square of the distance, and the power in the spectrum
        goes with the square of the light. Assumes that the background and the aim
        stay the same. 1 means that the pulsar is about to be lost.
        """
        if self.period_s is None or self._psd is None:
            return None
        power = self._psd.pxx[self._psd.f_hz > MIN_SPIN_HZ]
        return float(max(np.max(power) / np.median(power) / SAFE_RATIO, 1.0) ** 0.25)

    def signal_strength(self, seconds: float = 2.0) -> Optional[float]:
        """
        Return how far the recent signal rises above darkness.

        Uses only the last `seconds` (or a little more than one turn if that is
        longer), so it responds quickly while aiming. If zero does not mean dark,
        the median is used instead, which assumes the pulse takes up less than half
        of each turn.
        """
        seconds = max(seconds, 1.2 * (self.period_s or 0.0))
        _, x = self.get_timeseries(seconds)
        if not x.size:
            return None
        return float(np.max(x) - (0.0 if self.zero_is_dark else np.median(x)))

    def has_steady_beam(self, seconds: float = 2.0) -> bool:
        """Return whether light from the pulsar arrives all the time, as when aiming without spin."""
        t, x = self.get_timeseries(seconds)
        if not self.zero_is_dark or not t.size or t[-1] - t[0] < 0.9 * seconds:
            return False
        # Noise alone has a median of only about twice its scatter.
        return bool(np.median(x) > STEADY_RATIO * np.std(x))

    # ---- to be provided by each source ----
    def _acquire_batch(self) -> Tuple[np.ndarray, np.ndarray]:
        """Return the (times, values) that arrived since the last call; may be empty."""
        raise NotImplementedError

    # ---- analysis ----
    def _update_analysis(self):
        """Recompute the spectrum, period and folded profile from the recent signal."""
        t, x = self.get_timeseries(self.analysis_window_seconds)
        if t.size < 16 or t[-1] - t[0] < MIN_SPAN_S:
            return
        self._psd = self._compute_psd(t, x)
        self.period_s = self._estimate_period(self._psd, t[-1] - t[0])
        self._fold = (self._compute_fold(t, x, self.period_s, self.fold_bins)
                      if self.period_s else None)
        if self._fold and self.zero_is_dark:
            top, bottom = np.nanmax(self._fold.profile), np.nanmin(self._fold.profile)
            if top - bottom < MIN_SWING * top:
                self.period_s = self._fold = None

        self._arrivals = (self._time_pulses(t, x, self.period_s, self._fold)
                          if self.period_s else np.empty(0))
        if self.period_s:
            self.period_s = self._refine_period(self.period_s, self._arrivals, t[0])
            self.spin_history.append((float(t[-1]), self.period_s))
            self._fold = self._fold_timed_pulses(self._arrivals, self.profile_bins) or self._fold
        while self.spin_history and self.spin_history[0][0] < t[-1] - self.HISTORY_S:
            self.spin_history.pop(0)

    def _time_pulses(self, t: np.ndarray, x: np.ndarray, period: float,
                     fold: FoldResult) -> np.ndarray:
        """
        Find when each pulse arrived, the way pulsar astronomers do it.

        Slides the average pulse shape along the signal and notes where it fits
        best. Starts from the middle of (t, x), where the folded profile is the most
        accurate, and follows the pulses in both directions through all the signal
        kept, so that it can follow a spin that slowly changes.

        Returns
        -------
        np.ndarray
            One time per turn, oldest first; NaN for turns without a clear pulse.
        """
        filled = fold.counts > 0
        steps = 64   # per turn
        phase = np.linspace(0, 1, steps + 1)
        shape = np.interp(phase, fold.phase[filled], fold.profile[filled], period=1)
        shape = shape - shape.mean()
        norm = shape @ shape
        shifts = np.arange(-steps // 4, steps // 4 + 1)
        if not norm > 0:
            return np.empty(0)

        def arrival(expected: float, spacing: float) -> float:
            y = np.interp(expected + np.linspace(-0.75, 0.75, steps * 3 // 2 + 1) * spacing,
                          self._t, self._x)
            fit = np.correlate(y, shape, "valid") / norm   # shape has no mean, so y's drops out
            best = int(np.argmax(fit))
            if fit[best] < MIN_PULSE_SHARE:
                return np.nan
            offset = 0.0
            if 0 < best < fit.size - 1:
                a, b, c = fit[best - 1:best + 2]
                offset = 0.5 * (a - c) / (a - 2 * b + c)
            return expected + (shifts[best] + offset) / steps * spacing

        def follow(expected: float, direction: int) -> list:
            found, spacing, previous = [], period, None
            while (self._t[0] <= expected - 0.75 * spacing
                   and expected + 0.75 * spacing <= self._t[-1]
                   and len(found) < max(self.stack_turns, self.analysis_window_seconds / period)):
                time_s = arrival(expected, spacing)
                found.append(time_s)
                if np.isfinite(time_s):
                    if previous is not None:
                        spacing += 0.3 * (abs(time_s - previous) - spacing)
                        spacing = min(max(spacing, 0.95 * period), 1.05 * period)
                    previous = time_s
                    expected = time_s
                else:
                    previous = None
                expected += direction * spacing
            return found

        middle = 0.5 * (t[0] + t[-1])
        start = middle + (0.5 - self._phase_at(t, x, period, middle)) * period
        later = follow(start, +1)
        earlier = follow(start - period, -1)
        return np.array(earlier[::-1] + later)

    def _fold_timed_pulses(self, arrivals: np.ndarray, nbins: int) -> Optional[FoldResult]:
        """
        Average the turns after lining up each pulse by its own arrival time.

        A motor never turns quite evenly. Folding with one period for all turns
        therefore smears the pulse, which makes it look wider and lower than it is.
        Returns None if too few pulses were timed.
        """
        turn = np.arange(arrivals.size)
        timed = np.isfinite(arrivals)
        if np.count_nonzero(timed) < MIN_TIMED_PULSES:
            return None
        times = np.interp(turn, turn[timed], arrivals[timed])
        first, last = np.searchsorted(self._t, (times[0], times[-1]))
        turns = np.interp(self._t[first:last], times, turn)   # a whole number at each pulse
        has_pulse = timed[np.round(turns).astype(int)]
        return self._average_by_phase((turns[has_pulse] + 0.5) % 1.0,
                                      self._x[first:last][has_pulse], nbins)

    @staticmethod
    def _refine_period(period: float, arrivals: np.ndarray, since: float) -> float:
        """Return the average time between the pulses after `since`, if enough were timed."""
        turn = np.arange(arrivals.size)
        timed = np.isfinite(arrivals)
        recent = timed & (arrivals >= since)
        if np.count_nonzero(recent) < MIN_TIMED_PULSES:   # slow spin: go back a little further
            recent = timed & (turn > arrivals.size - MIN_TIMED_PULSES - 2)
        if np.count_nonzero(recent) < MIN_TIMED_PULSES:
            return period
        refined = float(np.polyfit(turn[recent], arrivals[recent], 1)[0])
        return refined if abs(refined / period - 1) < 0.05 else period

    @staticmethod
    def _compute_psd(t: np.ndarray, x: np.ndarray) -> PSDResult:
        """Compute the power spectrum with a Hann window."""
        # The FFT needs evenly spaced samples and serial data is not quite even,
        # so interpolate onto an even grid with the same average rate.
        n = t.size
        fs = (n - 1) / (t[-1] - t[0])
        x = np.interp(np.linspace(t[0], t[-1], n), t, x)
        x = (x - np.mean(x)) * np.hanning(n)

        # Padding with zeros samples the spectrum finely enough to place the peak.
        nfft = 4 * int(2 ** np.ceil(np.log2(max(256, n))))
        amplitude = 2.0 * np.abs(np.fft.rfft(x, n=nfft)) / np.sum(np.hanning(n))
        return PSDResult(f_hz=np.fft.rfftfreq(nfft, d=1.0 / fs), pxx=amplitude**2, fs_hz=fs)

    @staticmethod
    def _estimate_period(psd: PSDResult, span_s: float) -> Optional[float]:
        """
        Find the spin period from the peaks in the spectrum.

        Parameters
        ----------
        psd : PSDResult
            The power spectrum.
        span_s : float
            Length of the signal it was computed from, which sets how sharp a peak is.

        Returns
        -------
        float or None
            The period in seconds, or None if nothing stands out from the noise.
        """
        f, p = psd.f_hz, psd.pxx
        is_peak = np.zeros(p.size, dtype=bool)
        is_peak[1:-1] = (p[1:-1] > p[:-2]) & (p[1:-1] >= p[2:]) & (f[1:-1] > MIN_SPIN_HZ)
        peaks = np.flatnonzero(is_peak)
        if not peaks.size:
            return None

        threshold = DETECTION_RATIO * np.median(p[f > MIN_SPIN_HZ])
        best = peaks[np.argmax(p[peaks])]
        if p[best] <= threshold:
            return None

        for divisor in (4, 3, 2):
            near = peaks[np.abs(f[peaks] - f[best] / divisor) < 0.5 / span_s]
            near = near[p[near] > max(threshold, FUNDAMENTAL_SHARE * p[best])]
            if near.size:
                best = near[np.argmax(p[near])]
                break

        # The true peak lies between frequency steps: fit a parabola through the
        # top three points (in log power, where a Hann peak is close to one).
        a, b, c = np.log(p[best - 1:best + 2])
        offset = 0.5 * (a - c) / (a - 2 * b + c)
        return float(1.0 / (f[best] + offset * (f[1] - f[0])))

    @staticmethod
    def _phase_at(t: np.ndarray, x: np.ndarray, period: float, when) -> np.ndarray:
        """Return the phase (0 to 1) at the times `when`, with the pulse near 0.5."""
        turns = (t - t[0]) / period
        # Phase of the strongest swing. Without this the pulse would jump sideways
        # each time the measured period changes slightly.
        swing = np.sum((x - np.mean(x)) * np.hanning(t.size) * np.exp(-2j * np.pi * turns))
        return ((when - t[0]) / period + np.angle(swing) / (2 * np.pi) + 0.5) % 1.0

    @staticmethod
    def _compute_fold(t: np.ndarray, x: np.ndarray, period: float, nbins: int) -> FoldResult:
        """Stack every turn on top of each other and average, with the pulse near phase 0.5."""
        return BaseSignalHub._average_by_phase(
            BaseSignalHub._phase_at(t, x, period, t), x, nbins)

    @staticmethod
    def _average_by_phase(phase: np.ndarray, x: np.ndarray, nbins: int) -> FoldResult:
        """Return the mean signal in each of `nbins` equal parts of the turn."""
        bins = np.minimum((phase * nbins).astype(int), nbins - 1)
        counts = np.bincount(bins, minlength=nbins)
        totals = np.bincount(bins, weights=x, minlength=nbins)
        profile = np.divide(totals, counts, out=np.full(nbins, np.nan), where=counts > 0)
        return FoldResult(phase=(np.arange(nbins) + 0.5) / nbins, profile=profile, counts=counts)


class SimSignalHub(BaseSignalHub):
    """
    Simulated pulsar: Gaussian pulses plus noise, generated in real time.

    Parameters
    ----------
    fs_hz : float, optional
        Sampling frequency in Hz (default: 200.0).
    noise_sigma : float, optional
        Standard deviation of the noise (default: 0.25).
    period, width, amp, baseline : float, optional
        Pulse shape; see `gaussian_pulses`.
    seed : int, optional
        Random seed for the noise (default: 0).
    **base_kwargs
        Passed to BaseSignalHub.
    """

    def __init__(
        self,
        fs_hz: float = 200.0,
        noise_sigma: float = 0.25,
        period: float = 0.5,
        width: float = 0.04,
        amp: float = 1.2,
        baseline: float = 0.1,
        seed: int = 0,
        **base_kwargs
    ):
        super().__init__(**base_kwargs)
        self.fs_hz = float(fs_hz)
        self.noise_sigma = float(noise_sigma)
        self.pulse = dict(period=period, width=width, amp=amp, baseline=baseline)
        self._rng = np.random.default_rng(seed)
        self._start_wall = time.perf_counter()
        self._n_made = 0

    def start(self):
        super().start()
        self._start_wall = time.perf_counter()
        self._n_made = 0

    def _acquire_batch(self) -> Tuple[np.ndarray, np.ndarray]:
        n_due = int((time.perf_counter() - self._start_wall) * self.fs_hz)
        t = np.arange(self._n_made, n_due) / self.fs_hz
        self._n_made = n_due
        return t, gaussian_pulses(t, **self.pulse) + self._rng.normal(0.0, self.noise_sigma, t.size)


class ESP32SerialHub(BaseSignalHub):
    """
    Readings from the ESP32 receiver over USB serial.

    Understands the line formats used by the sketches in esp32_codes/:
    "microseconds,signal,level" (ir_receiver, the lock-in receiver),
    "microseconds,value" (i2s_dmw) and "value" (timed on arrival). Anything
    else, such as the ESP32's start-up messages, is ignored.

    Parameters
    ----------
    port : str
        Serial port, e.g. '/dev/ttyUSB0'.
    baudrate : int, optional
        Baud rate (default: 115200).
    **base_kwargs
        Passed to BaseSignalHub.
    """

    # The ESP32's microsecond clock is a 32-bit counter: it returns to 0 every 71.6 minutes.
    MICROS_WRAP = 2**32
    # A longer jump than this between two readings means the ESP32 restarted.
    MAX_GAP_US = 60e6

    def __init__(self, port: str, baudrate: int = 115200, **base_kwargs):
        base_kwargs.setdefault("fold_bins", 40)   # it only sends about 50 readings a second
        super().__init__(**base_kwargs)
        self.port = port
        self.baudrate = int(baudrate)
        self._serial: Optional[serial.Serial] = None
        self._thread: Optional[threading.Thread] = None

    def start(self):
        """Open the port and start listening. Raises OSError if it cannot be opened."""
        super().start()
        self._lines: queue.SimpleQueue = queue.SimpleQueue()
        self._stopping = threading.Event()
        self._start_wall = time.perf_counter()
        self._serial = serial.Serial(self.port, self.baudrate, timeout=0.2, exclusive=True)
        self._thread = threading.Thread(target=self._read_lines, daemon=True)
        self._thread.start()

    def stop(self):
        """Stop listening and close the port."""
        if self._serial is None:
            return
        self._stopping.set()
        self._thread.join(timeout=2)
        self._serial.close()
        self._serial = None

    def clear(self):
        super().clear()
        self._last_micros: Optional[float] = None
        self._clock_s = 0.0
        self.level_v = None

    def _read_lines(self):
        """Background thread: queue (arrival time, line), or the error that ended reading."""
        # Everything before the first newline is probably half a line, so skip it.
        pending, synced = b"", False
        try:
            while not self._stopping.is_set():
                pending += self._serial.read(self._serial.in_waiting or 1)
                *lines, pending = pending.split(b"\n")
                arrived = time.perf_counter() - self._start_wall
                for line in lines if synced else lines[1:]:
                    self._lines.put((arrived, line))
                synced = synced or bool(lines)
        except OSError as error:   # includes serial.SerialException, e.g. when unplugged
            self._lines.put((0.0, error))

    def _acquire_batch(self) -> Tuple[np.ndarray, np.ndarray]:
        """Return new readings. Raises OSError once if the connection was lost."""
        times, values = [], []
        while True:
            try:
                arrived, line = self._lines.get_nowait()
            except queue.Empty:
                break
            if isinstance(line, OSError):
                raise line
            try:
                fields = [float(part) for part in line.decode("ascii").split(",")]
            except ValueError:   # includes UnicodeDecodeError
                continue
            if len(fields) > 3 or not np.isfinite(fields).all():
                continue

            micros = fields[0] if len(fields) > 1 else None
            value = fields[min(len(fields) - 1, 1)]
            if micros is not None:
                if self._last_micros is not None:
                    step = (micros - self._last_micros) % self.MICROS_WRAP
                    if step > self.MAX_GAP_US:
                        self.clear()
                        times, values = [], []
                    else:
                        self._clock_s += step * 1e-6
                self._last_micros = micros
                times.append(self._clock_s)
            else:
                times.append(arrived)
            values.append(value)
            self.zero_is_dark = len(fields) == 3
            self.level_v = fields[2] if len(fields) == 3 else None
        return np.array(times), np.array(values)
