"""
Takes the screenshots for the manuals. Run it again after changing how BEAT looks:

    python docs/make_screenshots.py

It plays back a recording of the real model pulsar, so it needs no hardware.
"""

import os
from pathlib import Path
import tempfile
import time

os.environ["QT_QPA_PLATFORM"] = "offscreen"

import numpy as np
from PySide6 import QtCore, QtWidgets

from beat.desktop import app as beat_app
from beat.signal.signal import BaseSignalHub

ROOT = Path(__file__).resolve().parent.parent
STEP_S = 0.2   # how much of the recording to play between two updates of the window


class RecordedHub(BaseSignalHub):
    """Plays back a file saved with the Record button."""

    zero_is_dark = True   # as with the lock-in receiver
    level_v = 2.98        # not in the file; a typical value indoors

    def __init__(self, path: Path):
        super().__init__(analysis_min_interval_s=0, fold_bins=40, stack_turns=beat_app.STACK_TURNS)
        self._times, self._values = np.loadtxt(path, delimiter=",", skiprows=1).T
        self._played_s = 0.0

    def _acquire_batch(self):
        first, last = np.searchsorted(self._times, (self._played_s, self._played_s + STEP_S))
        self._played_s += STEP_S
        return self._times[first:last], self._values[first:last]


def take(name: str, screen: int, size: tuple):
    window = beat_app.BeatWindow()
    window.resize(*size)
    window.show()
    window._show_screen(screen)
    window.source_box.setCurrentIndex(window.source_box.findData(beat_app.ESP32))
    hub = RecordedHub(ROOT / "tests/data/spinning_emitter_42cm.csv")
    window.hub = hub
    window._set_running(True)

    real_clock, now = time.perf_counter, time.perf_counter()
    window._newest_wall = now
    try:
        while hub._played_s < hub._times[-1]:
            now += STEP_S
            time.perf_counter = lambda: now   # play the recording faster than it was made
            window._tick()
        window.star.set_phase(0.12)
        QtWidgets.QApplication.processEvents()
        window.grab().save(str(ROOT / f"docs/images/{name}.png"))
    finally:
        time.perf_counter = real_clock
    window.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as settings:
        QtCore.QSettings.setPath(QtCore.QSettings.Format.NativeFormat,
                                 QtCore.QSettings.Scope.UserScope, settings)
        app = QtWidgets.QApplication([])
        app.setOrganizationName("BEAT")
        app.setApplicationName("BEAT screenshots")
        beat_app.match_thai_font(app)
        take("show", beat_app.SHOW, (1200, 760))
        take("setup", beat_app.SETUP, (1200, 760))
        take("half-screen", beat_app.SHOW, (800, 1040))
