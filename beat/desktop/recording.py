"""Saving the readings to a file."""

import csv
from datetime import datetime
from pathlib import Path
from typing import Optional

import numpy as np


class Recording:
    """
    A CSV file with the columns time_s and signal_V, written while the app runs.

    Parameters
    ----------
    folder : Path
        Where to put the file; created if needed. Raises OSError if that fails.
    """

    def __init__(self, folder: Path):
        folder.mkdir(parents=True, exist_ok=True)
        self.path = folder / f"beat-{datetime.now():%Y-%m-%d-%H%M%S}.csv"
        self._file = open(self.path, "x", newline="")
        self._writer = csv.writer(self._file)
        self._writer.writerow(["time_s", "signal_V"])
        self._start: Optional[float] = None   # source time that counts as 0
        self.seconds = 0.0

    def add(self, t: np.ndarray, x: np.ndarray):
        """Append readings. Raises OSError if the disk is full or gone."""
        if not t.size:
            return
        if self._start is None:
            self._start = t[0]
        elif t[0] - self._start < self.seconds:   # the receiver restarted its clock
            self._start = t[0] - self.seconds
        times = t - self._start
        self._writer.writerows((f"{ti:.6f}", f"{xi:.6g}") for ti, xi in zip(times, x))
        self._file.flush()
        self.seconds = float(times[-1])

    def close(self):
        self._file.close()
