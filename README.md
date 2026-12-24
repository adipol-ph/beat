# BEAT - Basic Experiment for Astronomical Timing

This repository hosts a small, hands-on pulsar demonstrator developed for AstroFest 2026. It records a rotating infrared source as a time series and analyses it in both time and frequency domains to reveal hidden spin periods. This playful, hands-on approach introduces concepts of pulsars, periodic signals, and Fourier analysis.

![BEAT showing the signal of the model pulsar](docs/images/show.png)

## Get BEAT

Download the installer for Windows, Linux or macOS from the [Releases page](https://github.com/adipol-ph/beat/releases). The user manual tells [which file you need](docs/user-manual.md#install) and what to do if your computer warns you.

To try it without any hardware, choose the source **Nice Pulsar (simulated)** and press **Start**. The app speaks English and Thai.

## Manuals

| For | Read |
|---|---|
| Running the exhibit: installing, aiming, explaining it to visitors, solving problems | [User manual](docs/user-manual.md) |
| Changing BEAT: how it works, the ESP32 sketches, tests, releases | [Developer guide](docs/developer-guide.md) |
| The electronics: circuit diagrams, and why they are as they are | [Circuit notes](circuit/readme.md) |

## Run from source

With Python 3.10 or newer, in the repository directory:

```bash
pipx install .
```

Then run `beat`. On Linux, reading the receiver needs [permission](docs/developer-guide.md#get-started) that the installer would otherwise give.

## Versions

Version 2 is a desktop app with a receiver that works in a lit room. The earlier notebook (Voilà) version is kept under the tag `1.0.0`.

BEAT is free software under the [MIT licence](LICENSE).
