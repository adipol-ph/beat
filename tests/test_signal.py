from pathlib import Path

import numpy as np
import pytest

from beat.signal.signal import BaseSignalHub, SimSignalHub, gaussian_pulses

RECEIVER_HZ = 1 / 0.02048   # what i2s_dmw.ino really sends


class Recording(BaseSignalHub):
    """Hub that delivers a prepared signal in one go."""

    def __init__(self, t, x, **kwargs):
        super().__init__(**kwargs)
        self._batch = (np.asarray(t, float), np.asarray(x, float))

    def _acquire_batch(self):
        batch, self._batch = self._batch, (np.empty(0), np.empty(0))
        return batch


def analysed(t, x, **kwargs):
    hub = Recording(t, x, **kwargs)
    hub.pull()
    return hub


def pulses(period, seconds=10.0, fs=RECEIVER_HZ, start=0.0, width=0.06, noise=0.05, seed=0):
    t = start + np.arange(int(seconds * fs)) / fs
    noise = np.random.default_rng(seed).normal(0, noise, t.size)
    return t, gaussian_pulses(t, period=period, width=width) + noise


@pytest.mark.parametrize("period", [0.2, 0.5, 0.722, 1.0, 1.3, 2.0, 3.0])
def test_period_is_accurate(period):
    hub = analysed(*pulses(period, start=37.0))
    assert hub.period_s == pytest.approx(period, rel=0.01)


def test_never_locks_onto_a_multiple_of_the_spin():
    # Version 1 showed half the true period in about 3% of these.
    for seed in range(200):
        t, x = pulses(0.5, fs=200, width=0.04, noise=0.25, seed=seed)
        assert analysed(t, x).period_s == pytest.approx(0.5, rel=0.02)


def test_unequal_opposite_beams_count_as_one_turn():
    t, x = pulses(1.0)
    x = x + 0.4 * gaussian_pulses(t + 0.5, period=1.0, width=0.06, baseline=0)
    assert analysed(t, x).period_s == pytest.approx(1.0, rel=0.01)


def test_period_survives_uneven_timing_and_a_gap():
    t, _ = pulses(0.722)
    t = np.sort(t + np.random.default_rng(0).uniform(0, 0.02, t.size))
    t = t[(t < 4.0) | (t > 4.3)]
    assert analysed(t, gaussian_pulses(t, period=0.722)).period_s == pytest.approx(0.722, rel=0.01)


def test_noise_alone_gives_no_period():
    for seed in range(200):
        t = np.arange(488) / RECEIVER_HZ
        hub = analysed(t, np.random.default_rng(seed).normal(0, 1, t.size))
        assert hub.period_s is None and hub.get_folded() is None


def test_constant_signal_gives_no_period():
    t = np.arange(488) / RECEIVER_HZ
    assert analysed(t, np.full(t.size, 1.5)).period_s is None


def test_no_result_before_enough_signal():
    hub = analysed(*pulses(0.5, seconds=3.0))
    assert hub.get_psd() is None and hub.period_s is None


@pytest.mark.parametrize("start", [0.0, 12.3, 5000.1])
def test_folded_pulse_is_centred_and_keeps_its_height(start):
    fold = analysed(*pulses(0.722, start=start, noise=0.01), fold_bins=20).get_folded()
    assert fold.phase[np.nanargmax(fold.profile)] == pytest.approx(0.5, abs=0.06)
    # The peak is 1.3; averaging over a bin as wide as the pulse lowers it a little.
    assert 1.1 < np.nanmax(fold.profile) < 1.35
    assert np.nanmin(fold.profile) == pytest.approx(0.1, abs=0.05)


def test_bins_without_samples_are_nan():
    # Exactly 10 samples per turn cannot fill 64 bins.
    t = np.arange(500) / 50.0
    fold = analysed(t, gaussian_pulses(t, period=0.2, width=0.1), fold_bins=64).get_folded()
    assert (fold.counts == 0).any()
    assert np.array_equal(np.isnan(fold.profile), fold.counts == 0)


def test_signal_strength_uses_only_recent_signal():
    t = np.arange(500) / 50.0
    x = np.where(t % 1.0 < 0.1, np.where(t < 7, 2.0, 0.5), 0.0)
    assert analysed(t, x).signal_strength() == pytest.approx(0.5)


def test_buffer_keeps_only_the_recent_signal():
    t, x = pulses(0.5, seconds=60)
    kept, _ = analysed(t, x, buffer_seconds=20).get_timeseries()
    assert kept[-1] == t[-1] and kept[-1] - kept[0] == pytest.approx(20, abs=0.05)


def test_simulation_keeps_up_with_real_time(monkeypatch):
    clock = [100.0]
    monkeypatch.setattr("beat.signal.signal.time.perf_counter", lambda: clock[0])
    hub = SimSignalHub()
    hub.start()
    for _ in range(300):
        clock[0] += 0.0413   # not a whole number of samples
        hub.pull()
    t, _ = hub.get_timeseries()
    assert t[-1] == pytest.approx(300 * 0.0413, abs=0.011)
    assert np.allclose(np.diff(t), 1 / 200)
    assert hub.period_s == pytest.approx(0.5, rel=0.01)


def test_ripple_on_a_steady_beam_is_not_a_spin():
    t, _ = pulses(0.722)
    ripple = 0.3 + 0.0015 * np.sin(2 * np.pi * 5.7 * t)
    hub = Recording(t, ripple)
    hub.zero_is_dark = True
    hub.pull()
    assert hub.period_s is None and hub.get_folded() is None
    assert analysed(t, ripple).period_s is not None   # receivers with a resting level keep it


def lock_in_hub(x):
    hub = Recording(np.arange(x.size) * 0.02048, x)
    hub.zero_is_dark = True
    hub.pull()
    return hub


def test_steady_beam_can_be_aimed_without_spinning():
    noise = np.random.default_rng(0).normal(0, 0.0002, 300)
    hub = lock_in_hub(0.004 + noise)
    assert hub.has_steady_beam()
    assert hub.signal_strength() == pytest.approx(0.004, rel=0.2)


def test_noise_or_a_spinning_beam_is_not_a_steady_beam():
    rng = np.random.default_rng(0)
    for _ in range(200):   # the size of a two-dimensional random signal, as the lock-in reports it
        noise = np.hypot(rng.normal(0, 0.0002, 300), rng.normal(0, 0.0002, 300))
        assert not lock_in_hub(noise).has_steady_beam()
    assert not lock_in_hub(noise + pulses(0.722, seconds=6.15)[1][:300] * 0.01).has_steady_beam()


def real_recording():
    """The model pulsar at 42 cm in a lit room, recorded on 2026-12-24 with the ir_receiver sketch."""
    path = Path(__file__).parent / "data" / "spinning_emitter_42cm.csv"
    return np.loadtxt(path, delimiter=",", skiprows=1).T


def test_real_recording():
    t, x = real_recording()
    hub = Recording(t, x, fold_bins=40)
    hub.zero_is_dark = True
    hub.pull()
    assert hub.period_s == pytest.approx(0.973, abs=0.003)   # the motor slowed from 0.960 to 0.975
    stack = hub.get_stack()
    assert stack.rows.shape == (24, 101)
    assert stack.phase[stack.rows.argmax(axis=1)] == pytest.approx(0.5, abs=0.08)
    assert 1.2 < hub.reach() < 3
    # Folded with a single period, this pulse looks 76 ms wide and 5.7 mV high.
    fold = hub.get_folded()
    assert pulse_width(fold) * hub.period_s == pytest.approx(0.055, abs=0.004)
    assert np.nanmax(fold.profile) == pytest.approx(7.6e-3, abs=0.4e-3)


@pytest.mark.parametrize("period", [0.3, 0.722, 1.5, 3.0])
def test_timing_the_pulses_gives_a_precise_period(period):
    hub = analysed(*pulses(period, seconds=30))
    assert hub.period_s == pytest.approx(period, rel=0.003)


def test_follows_a_spin_that_slows_down():
    t = np.arange(0, 40, 0.01)
    turns = t / 0.8 - 0.0008 * t**2   # from 0.80 s to 0.84 s per turn
    x = gaussian_pulses(turns, period=1) + np.random.default_rng(0).normal(0, 0.1, t.size)
    hub = analysed(t, x)
    assert hub.period_s == pytest.approx(1 / (1 / 0.8 - 2 * 0.0008 * 35), rel=0.002)
    phase_error = (np.interp(hub._arrivals, t, turns)) % 1.0 - 0.5
    assert np.abs(phase_error).max() < 0.02


def pulse_width(fold):
    """Width of the folded pulse at half its height, in turns."""
    filled = fold.counts > 0
    phase = np.linspace(0, 1, 1001)
    profile = np.interp(phase, fold.phase[filled], fold.profile[filled])
    return np.mean(profile > 0.5 * (profile.max() + np.median(profile)))


@pytest.mark.parametrize("wobble", [0, 0.3])
def test_uneven_motor_does_not_smear_the_profile(wobble):
    t = np.arange(0, 40, 0.02)
    turns = t / 0.97 + wobble * np.sin(t / 4)   # the speed changes by up to 7%
    x = gaussian_pulses(turns, period=1, width=0.03) + np.random.default_rng(0).normal(0, 0.03, t.size)
    fold = analysed(t, x).get_folded()
    assert fold.phase.size == 128
    assert pulse_width(fold) == pytest.approx(2.355 * 0.03, rel=0.07)
    assert np.nanmax(fold.profile) == pytest.approx(1.3, rel=0.05)
    assert fold.phase[np.nanargmax(fold.profile)] == pytest.approx(0.5, abs=0.02)


def test_turns_without_a_pulse_do_not_lower_the_profile():
    t, x = pulses(1.0, seconds=30, noise=0.01)
    hidden = (t > 18) & (t < 21)
    x[hidden] = 0.1
    assert np.nanmax(analysed(t, x).get_folded().profile) == pytest.approx(1.3, rel=0.03)


def test_missing_pulses_leave_gaps_and_do_not_shift_the_rest():
    t, x = pulses(1.0, seconds=30)
    hidden = (t > 18) & (t < 21)
    x[hidden] = 0.1 + np.random.default_rng(1).normal(0, 0.05, hidden.sum())
    hub = analysed(t, x)
    assert np.isnan(hub._arrivals).sum() == 3
    assert np.nanmax(np.abs(hub._arrivals % 1.0 - 0.5)) < 0.03
    assert hub.period_s == pytest.approx(1.0, rel=0.003)


def test_reach_doubles_when_the_light_is_four_times_stronger():
    rng = np.random.default_rng(0)
    t = np.arange(0, 10, 0.02)
    noise = rng.normal(0, 0.1, t.size)
    near, far = (analysed(t, gaussian_pulses(t, 0.97, amp=amp) + noise).reach() for amp in (4.0, 1.0))
    assert far > 1.2
    assert near / far == pytest.approx(2, rel=0.05)


def test_noise_has_no_stack_timing_or_reach():
    t = np.arange(0, 10, 0.02)
    hub = analysed(t, np.random.default_rng(0).normal(0, 1, t.size))
    assert hub.get_stack() is None and hub.last_pulse_s() is None
    assert hub.reach() is None and hub.spin_history == []


def test_signal_strength_does_not_flicker_when_the_spin_is_slow():
    t, x = pulses(3.5, seconds=20)
    strengths = [analysed(t[t < end], x[t < end]).signal_strength() for end in np.arange(15, 20, 0.5)]
    assert min(strengths) > 0.8 * max(strengths)
