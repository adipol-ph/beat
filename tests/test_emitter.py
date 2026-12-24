"""Checks the emitter's LED protection by compiling emitter_limits.h on this computer."""

from pathlib import Path
import re
import shutil
import subprocess

import pytest

SKETCH = Path(__file__).parent.parent / "esp32_codes/ir_emitter"

pytestmark = pytest.mark.skipif(shutil.which("g++") is None, reason="needs g++")

PROGRAM = """
#include <cstdio>
#include "emitter_limits.h"
int main() {
  float volts, ohms, hz;
  while (scanf("%f %f %f", &volts, &ohms, &hz) == 3) {
    EmitterCircuit c = {volts, ohms};
    float us = ledMaxPulseUs(c, hz);
    printf("%f %f %f\\n", ledPeakAmps(c), us, ledPulseAmpsLimit(us, us * 1e-6f * hz));
  }
}
"""


@pytest.fixture(scope="module")
def limits(tmp_path_factory):
    """Return a function: (volts, ohms, rate) -> (peak amps, longest pulse in us, allowed amps)."""
    folder = tmp_path_factory.mktemp("emitter")
    (folder / "main.cpp").write_text(PROGRAM)
    subprocess.run(["g++", "-Wall", "-Werror", f"-I{SKETCH}", "-o", folder / "limits",
                    folder / "main.cpp"], check=True)

    def _limits(volts, ohms, hz):
        result = subprocess.run([folder / "limits"], input=f"{volts} {ohms} {hz}",
                                capture_output=True, text=True, check=True)
        return tuple(float(x) for x in result.stdout.split())

    return _limits


def sketch_value(name):
    text = (SKETCH / "ir_emitter.ino").read_text()
    return float(re.search(rf"\b{name}\s*=\s*([\d.]+)", text).group(1))


def test_default_pulse_is_allowed_as_it_is(limits):
    amps, longest, _ = limits(12, 18, sketch_value("pulseHz"))
    assert amps == pytest.approx(0.57, abs=0.01)
    assert sketch_value("pulseUs") <= longest


@pytest.mark.parametrize("hz", [210, 275, 500, 1000, 3000, 10000, 40000])
@pytest.mark.parametrize("volts, ohms", [(12, 18), (12, 15), (5, 5), (12, 100)])
def test_every_limit_keeps_a_quarter_in_reserve(limits, volts, ohms, hz):
    amps, longest, allowed = limits(volts, ohms, hz)
    duty = longest * 1e-6 * hz
    assert 0 < longest <= 300
    assert amps <= 0.751 * allowed
    assert amps * duty <= 0.0751                              # 100 mA average rating
    assert amps * duty * (1.256 + 0.944 * amps) <= 0.1201     # 160 mW rating


@pytest.mark.parametrize("ohms", [5, 10, 12])
def test_too_small_a_resistor_keeps_the_led_dark(limits, ohms):
    assert limits(12, ohms, 275)[1] == 0


def test_receiver_window_always_holds_a_whole_pulse():
    assert 1e6 / sketch_value("MIN_PULSE_HZ") + 300 < 5120
