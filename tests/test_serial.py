import time

import numpy as np
import pytest

from beat.signal.signal import ESP32SerialHub

STEP_US = 20480


@pytest.fixture
def hub(esp32):
    hub = ESP32SerialHub(esp32.port)
    hub.start()
    yield hub
    hub.stop()


def pull_until(hub, condition, timeout=3.0):
    deadline = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < deadline, "the expected readings did not arrive"
        hub.pull()
        time.sleep(0.005)


def values(hub):
    return hub.get_timeseries()[1].tolist()


def test_reads_timed_lines_and_skips_everything_else(esp32, hub):
    esp32.send(b"34,9.99\r\n"   # tail of a line that was already on its way
               b"ets Jul 29 2019 12:21:46\r\nload:0x3fff0030,len:1184\r\n\xff\xfe\r\n\r\n"
               b"1,2,3,4\r\nnan\r\n1000000,0.50\r\n1020480,0.75\r\n")
    pull_until(hub, lambda: len(values(hub)) == 2)
    t, x = hub.get_timeseries()
    assert x.tolist() == [0.5, 0.75]
    assert np.diff(t) == pytest.approx([0.02048])


def test_reads_the_lock_in_receiver(esp32, hub):
    esp32.send(b"\nBEAT receiver: 200000 samples a second, listening for 275.0 Hz\n"
               b"1000000,0.000512,2.345\n1020480,0.000640,2.340\n")
    pull_until(hub, lambda: len(values(hub)) == 2)
    assert values(hub) == [0.000512, 0.00064]
    assert hub.zero_is_dark and hub.level_v == 2.34


def test_line_split_across_reads(esp32, hub):
    esp32.send(b"\n1000,1.")
    time.sleep(0.3)   # longer than the port's read timeout
    esp32.send(b"25\n")
    pull_until(hub, lambda: values(hub))
    assert values(hub) == [1.25]


def test_plain_values_are_timed_on_arrival(esp32, hub):
    esp32.send(b"\n100\n")
    pull_until(hub, lambda: len(values(hub)) == 1)
    time.sleep(0.1)
    esp32.send(b"200\n")
    pull_until(hub, lambda: len(values(hub)) == 2)
    t, x = hub.get_timeseries()
    assert x.tolist() == [100, 200]
    assert 0.05 < t[1] - t[0] < 1.0


def test_time_keeps_running_when_the_esp32_clock_wraps(esp32, hub):
    micros = (2**32 - 3 * STEP_US + STEP_US * np.arange(6)) % 2**32
    esp32.send(b"\n" + b"".join(b"%d,1.0\n" % m for m in micros))
    pull_until(hub, lambda: len(values(hub)) == 6)
    assert np.diff(hub.get_timeseries()[0]) == pytest.approx([STEP_US * 1e-6] * 5)


def test_esp32_restart_begins_a_new_recording(esp32, hub):
    esp32.send(b"\n500000000,1.0\n500020480,1.0\n1000,2.0\n21480,2.0\n")
    pull_until(hub, lambda: 2.0 in values(hub))
    assert values(hub) == [2.0, 2.0]


def test_unplugging_is_reported_and_stop_still_works(esp32, hub):
    esp32.send(b"\n1000,1.0\n")
    pull_until(hub, lambda: values(hub))
    esp32.unplug()
    with pytest.raises(OSError):
        pull_until(hub, lambda: False)
    hub.stop()


def test_missing_port_raises_oserror():
    with pytest.raises(OSError):
        ESP32SerialHub("/dev/does-not-exist").start()
