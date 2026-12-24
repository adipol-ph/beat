"""Checks the receiver's lock-in detector by compiling lock_in.h on this computer."""

from pathlib import Path
import re
import shutil
import subprocess

import numpy as np
import pytest

from beat.signal.signal import gaussian_pulses
from test_signal import analysed

CODES = Path(__file__).parent.parent / "esp32_codes"
FLASH_HZ, WIDTH_S, MAINS_HZ = 275.0, 180e-6, 50.0
SAMPLE_HZ = 200_000

pytestmark = pytest.mark.skipif(shutil.which("g++") is None, reason="needs g++")

PROGRAM = """
#include <cstdio>
#include <cstdlib>
#include "lock_in.h"
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif
int main(int, char **args) {
#ifdef _WIN32
  _setmode(_fileno(stdin), _O_BINARY);   // Windows would change some of the bytes
#endif
  static LockIn lockIn;
  float hz = atof(args[1]);
  lockIn.begin(hz, atof(args[2]), LockIn::stepSamplesFor(hz, atof(args[3])));
  uint16_t reading;
  for (long n = 1; fread(&reading, 2, 1, stdin) == 1; n++)
    if (lockIn.add(reading)) printf("%ld %.7f %.4f\\n", n, lockIn.signalVolts, lockIn.levelVolts);
}
"""


@pytest.fixture(scope="module")
def lock_in(tmp_path_factory):
    """Return a function: volts at the pin -> (times, signal, level) from the ESP32 code."""
    folder = tmp_path_factory.mktemp("receiver")
    (folder / "main.cpp").write_text(PROGRAM)
    subprocess.run(["g++", "-O2", "-Wall", "-Wextra", "-Werror", f"-I{CODES / 'ir_receiver'}",
                    "-o", folder / "lock_in", folder / "main.cpp"], check=True)

    def _lock_in(volts, sample_hz=SAMPLE_HZ, noise=0.006, flash_hz=FLASH_HZ, mains_hz=MAINS_HZ):
        volts = volts + np.random.default_rng(0).normal(0, noise, volts.size)
        readings = np.clip(np.round(volts / 3.3 * 4095), 0, 4095).astype(np.uint16)
        result = subprocess.run([folder / "lock_in", str(sample_hz), str(flash_hz), str(mains_hz)],
                                input=readings.tobytes(), capture_output=True, check=True)
        n, signal, level = np.loadtxt(result.stdout.decode().splitlines()).T
        return n / sample_hz, signal, level

    return _lock_in


def times(seconds, sample_hz=SAMPLE_HZ):
    return np.arange(int(seconds * sample_hz)) / sample_hz


def flashes(t, clock_error=30e-6):
    """1 while the emitter's LED is lit, 0 otherwise. The boards' clocks differ slightly."""
    return ((t * FLASH_HZ * (1 + clock_error)) % 1.0 < FLASH_HZ * WIDTH_S).astype(float)


def lamp(t, depth=0.4):
    """Fluorescent light with a magnetic ballast on 50 Hz mains; averages 1."""
    return 1 + depth * (np.abs(np.sin(2 * np.pi * 50 * t)) * np.pi / 2 - 1)


def test_measures_the_strength_of_the_flashing(lock_in):
    t = times(1)
    _, signal, level = lock_in(2.0 - 0.5 * flashes(t))
    expected = 0.5 * 2 / np.pi * np.sin(np.pi * FLASH_HZ * WIDTH_S)   # 275 Hz part of the pulses
    assert signal == pytest.approx(expected, rel=0.01)
    assert level == pytest.approx(2.0 - 0.5 * FLASH_HZ * WIDTH_S, abs=0.005)


def test_sends_50_results_a_second(lock_in):
    t, _, _ = lock_in(np.full(SAMPLE_HZ * 2, 1.5))
    assert np.diff(t) == pytest.approx(0.02)


@pytest.mark.parametrize("sample_hz", [180_000, 200_000, 214_000])
def test_works_at_the_sampling_rate_it_is_told(lock_in, sample_hz):
    t = times(1, sample_hz)
    _, signal, _ = lock_in(2.0 - 0.5 * flashes(t), sample_hz)
    assert signal == pytest.approx(0.0493, rel=0.02)


def test_ignores_steady_and_flickering_room_light(lock_in):
    t = times(2)
    ballast = 0.2 * np.cos(2 * np.pi * 84_000 * t)
    _, signal, _ = lock_in(2.5 - 0.5 * lamp(t) - ballast)
    assert signal.max() < 0.001   # against flicker of about 300 mV


def test_finds_a_pulsar_far_weaker_than_the_lamp_flicker(lock_in):
    t = times(10.4)
    beam = gaussian_pulses(t, period=0.722, width=0.024, amp=0.01, baseline=0)   # 10 mV
    seconds, signal, _ = lock_in(2.5 - 0.5 * lamp(t) - beam * flashes(t))
    hub = analysed(seconds, signal)
    assert hub.period_s == pytest.approx(0.722, rel=0.01)


def hum(t, mains_hz):
    """Mains pickup as measured on the real receiver, in volts: strongest at the odd multiples."""
    parts = {1: 17, 2: 1.3, 4: 0.2, 5: 1.0, 6: 0.2, 7: 0.4, 9: 0.15, 11: 0.2, 13: 0.3, 17: 0.3}
    return sum(mv / 1000 * np.sin(2 * np.pi * n * mains_hz * t + n) for n, mv in parts.items())


@pytest.mark.parametrize("nominal, flash_hz", [(50, 275), (60, 330)])
@pytest.mark.parametrize("drift", [-0.2, 0, 0.2])
def test_ignores_hum_even_when_the_mains_frequency_drifts(lock_in, nominal, flash_hz, drift):
    t = times(10.4)
    settings = {"flash_hz": flash_hz, "mains_hz": nominal}
    seconds, signal, _ = lock_in(2.9 + hum(t, nominal + drift), **settings)
    assert signal.max() < 0.0004
    assert analysed(seconds, signal).period_s is None


def test_ignores_the_disturbance_of_each_adc_block(lock_in):
    # Measured on the real receiver: about 2 mV at the block rate and its multiples.
    block = np.arange(times(10.4).size) % (124 * 8)   # 4 blocks to a result, as in the sketch
    seconds, signal, _ = lock_in(2.9 - 0.05 * np.exp(-block / 40))
    assert signal.max() < 0.0004
    assert analysed(seconds, signal).period_s is None


def test_lamp_without_a_pulsar_gives_no_period(lock_in):
    seconds, signal, _ = lock_in(2.5 - 0.5 * lamp(times(10.4)))
    assert analysed(seconds, signal).period_s is None


def test_receiver_listens_for_the_rate_the_emitter_sends():
    emitter = (CODES / "ir_emitter/ir_emitter.ino").read_text()
    receiver = (CODES / "ir_receiver/ir_receiver.ino").read_text()
    sent = float(re.search(r"\bpulseHz\s*=\s*([\d.]+)", emitter).group(1))
    heard = float(re.search(r"\bFLASH_HZ\s*=\s*([\d.]+)", receiver).group(1))
    mains = float(re.search(r"\bMAINS_HZ\s*=\s*([\d.]+)", receiver).group(1))
    assert sent == heard == FLASH_HZ
    assert heard / mains % 1 == 0.5   # halfway between two multiples of the mains frequency
