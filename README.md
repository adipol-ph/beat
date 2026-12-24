# BEAT - Basic Experiment for Astronomical Timing

This repository hosts a small, hands-on pulsar demonstrator developed for AstroFest 2026. It records a rotating infrared source as a time series and analyses it in both time and frequency domains to reveal hidden spin periods. This playful, hands-on approach introduces concepts of pulsars, periodic signals, and Fourier analysis.

Version 2 is a Linux desktop app. The earlier notebook (Voilà) version is kept under the tag `1.0.0`.

## Installation

Download the installer from the [Releases page](https://github.com/adipol-ph/beat/releases). It contains everything BEAT needs, so installing works without internet.

| Your computer | File | How to install |
|---|---|---|
| Windows 10 or 11 | `BEAT-…-setup.exe` | Double-click it and follow the steps. No administrator password is needed |
| Ubuntu 22.04 or newer, Linux Mint 21 or newer, Debian 13 | `beat-pulsar_…_amd64.deb` | Double-click it and press **Install** in the software centre |

Then open **BEAT** from the Start menu or the app menu.

- **Windows shows "Windows protected your PC".** The installer is not signed, which costs money every year. Click **More info**, then **Run anyway**.
- **No receiver port on Windows.** Windows normally fetches the driver for the ESP32's USB chip by itself when the board is first plugged in, so do that once with internet. Otherwise, install the driver for the [CH340](https://www.wch-ic.com/downloads/CH341SER_EXE.html) or the [CP2102](https://www.silabs.com/developers/usb-to-uart-bridge-vcp-drivers), depending on the board.
- **To remove BEAT**, use **Installed apps** on Windows or the software centre on Linux. Your recordings stay.

### With Python

On other systems with Python 3.10 or newer, run this in the repository directory:

```bash
pipx install .
```

On Linux, `beat --install-launcher` then adds BEAT to the app menu. To read the ESP32, your user must be in the `dialout` group. If it is not, run this, then log out and back in:

```bash
sudo usermod -aG dialout $USER
```

### Building the installers

[`packaging/build.py`](packaging/build.py) builds the installer for the system it runs on. GitHub does this for both systems whenever a `release-*` branch is pushed, and tries the installers on fresh computers ([workflow](.github/workflows/installers.yml)).

## Using the app

Open BEAT from the app menu, or run `beat`. It has two screens, chosen at the top right.

1. On **Setup**, choose a source: **Nice Pulsar** is simulated and needs no hardware; **Model Pulsar** reads the ESP32 receiver.
2. For the Model Pulsar, choose the receiver's port. With two ESP32 boards plugged in, one of the ports is the emitter; the app tells you if it hears nothing.
3. Press **Start**. The first spin period appears after 5 seconds.
4. Switch to **Show** for the visitors.

The app speaks English and Thai. Choose the language on **Setup**; it changes at once, also while the pulsar is running, and is remembered. All texts are in [`beat/desktop/texts.py`](beat/desktop/texts.py), where a wording can be corrected.

### Show

| On screen | What it shows |
|---|---|
| Live signal | The last 10 seconds |
| Power spectrum | How strongly the signal repeats at each frequency; the dashed line marks the spin |
| Folded pulse profile | Every turn stacked and averaged into one pulse |
| Pulse stack | The latest 24 turns, one above the other. The pulses drift sideways when the spin changes |
| Spin over time | The spin period over the last 3 minutes |
| Your pulsar among real ones | The spin period next to those of real pulsars |
| Turning star | A pulsar as seen from Earth, turning in step with the signal: it flashes when a pulse arrives. It has two beams, like most real pulsars |
| Spin period | Measured from the last 10 seconds, for periods from about 0.2 to 4 seconds |

### Setup

| On screen | What it shows |
|---|---|
| Signal strength | How much of the pulsar's light arrives, with the best value so far; aim for the largest. Far away, a few millivolts is normal. A faster spin lowers it, so keep the speed the same while comparing |
| Detection | How safely the pulsar is found, and how many times farther away it should still be found with the same aim |
| Room light | How close the room's light is to swamping the receiver |
| Recording | **Record** saves the readings as a CSV file in `Documents/BEAT` |
| Language, text size and line thickness | How the app looks, on both screens |

### Screen size

The app fits itself to its window: on a 4K screen it looks the same as on a Full HD one, only sharper. In a tall window, such as half of a wide screen, the parts are arranged differently. To share the screen with a presentation, drag the window to the left or right edge of the screen, or press Super+← or Super+→.

To fine-tune it, use **Text size** and **Line thickness** on **Setup**. Both are remembered. Click the percentage to return to 100%. If the text cannot grow any further in the window, **+** is greyed out.

| Keys, on both screens | |
|---|---|
| Ctrl++ and Ctrl+− | Text size |
| Ctrl+↑ and Ctrl+↓ | Line thickness |
| Ctrl+0 | Both back to 100% |
| F11 and Esc | Full screen, and back |

`beat --port /dev/ttyUSB1` selects a port from the command line.

## ESP32 sketches

Both boards are programmed from the Arduino IDE. The circuits are in [`circuit/`](circuit/readme.md).

| Board | Sketch | Notes |
|---|---|---|
| Emitter | `esp32_codes/ir_emitter` | Needs the esp32 boards package 3.x |
| Receiver | `esp32_codes/ir_receiver` | Lock-in receiver: hears only light flashing at the emitter's rate, so it works in a lit room |

`esp32_codes/i2s_dmw` is the older, simpler receiver. It also works with the app, but lamp flicker can look like a pulsar to it. The other sketches in `esp32_codes/` are tests from development.

The emitter can be adjusted while it runs from the Serial Monitor (115200 baud, newline). For example, `spin` fakes a rotating pulsar without the motor, and `status` shows the settings. All commands are listed at the top of the sketch.

### Aiming

The LED's beam is narrow, so aim matters more than anything else. Light that arrives, compared with perfect aim:

| LED off target by | Light | Range |
|---|---|---|
| 5° | 85% | 92% |
| 10° | 48% | 69% |
| 15° | 12% | 35% |
| 20° | 2% | 14% |

1. Set the LED and the phototransistor to the same height, and make the LED level. The spin sweeps the beam sideways, so only its up-down tilt has to be right.
2. Stop the spin with the LED facing the receiver, and press Start. BEAT should say "Steady beam found". If you cannot stop it, aim while it spins, at about one turn per second.
3. Tilt the LED, then turn and tilt the phototransistor, for the greatest signal strength. The reading holds a peak for 2 seconds, so move slowly.
4. Spin the pulsar.

If aiming stays difficult, bend one LED about 8° up and the other 8° down, both still facing the same way. That costs about a third of the light at the centre, but gives almost 3 times as much at 15° off.

### In a lit room

- Point the phototransistor away from lamps and windows, or put a short dark tube around it. The app warns you if room light swamps it.
- The emitter flashes 275 times a second, which the receiver can tell apart from lamp flicker and electrical hum on 50 Hz mains. On 60 Hz mains, set `pulseHz = 330` and `pulseUs = 150` in `ir_emitter.ino`, and `FLASH_HZ = 330` and `MAINS_HZ = 60` in `ir_receiver.ino`.

## Development

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[test]"
.venv/bin/pytest
```
