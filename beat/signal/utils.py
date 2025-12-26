"""
Utility functions for signal processing in time-domain analysis.
"""

import numpy as np


def fold(time, signal, period, nbins=64):
    """
    Fold a time series signal into a periodic profile.

    This function bins the signal values according to their phase within the given period,
    computing the mean signal in each phase bin. This is useful for detecting periodic
    signals like pulsar pulses.

    Parameters
    ----------
    time : array-like
        Time values corresponding to the signal samples.
    signal : array-like
        Signal values to be folded.
    period : float
        The folding period in the same units as time.
    nbins : int, optional
        Number of bins in the folded profile (default: 64).

    Returns
    -------
    x : ndarray
        Phase values for the bins, ranging from 0 to 1.
    prof : ndarray
        The folded profile, mean signal per phase bin.
    cnt : ndarray
        Number of samples in each phase bin.
    """
    if time.size == 0:
        x = (np.arange(nbins) + 0.5) / nbins
        return x, np.zeros(nbins), np.zeros(nbins, dtype=int)

    phase = (time / period) % 1.0
    bins = np.floor(phase * nbins).astype(int)
    bins = np.clip(bins, 0, nbins - 1)

    prof = np.zeros(nbins, dtype=float)
    cnt = np.zeros(nbins, dtype=int)
    np.add.at(prof, bins, signal)
    np.add.at(cnt,  bins, 1)

    prof = np.divide(prof, cnt, out=np.zeros_like(prof), where=cnt > 0)
    x = (np.arange(nbins) + 0.5) / nbins
    return x, prof, cnt
