# BEAT developer guide

For whoever maintains or extends BEAT. How to use it is in the [user manual](user-manual.md); the electronics are explained in [`circuit/readme.md`](../circuit/readme.md).

**Contents:** [Get started](#get-started) · [How it works](#how-it-works) · [Where things are](#where-things-are) · [Data from the receiver](#data-from-the-receiver) · [Finding the pulsar](#finding-the-pulsar) · [The window](#the-window) · [The ESP32 sketches](#the-esp32-sketches) · [Common changes](#common-changes) · [Tests](#tests) · [Installers and releases](#installers-and-releases) · [Known limits](#known-limits)

## Get started

You need Python 3.10 or newer. No hardware is needed for most work.

```bash
git clone https://github.com/adipol-ph/beat.git
cd beat
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[test]"
.venv/bin/beat
```

On Windows, use `.venv\Scripts\python` and `.venv\Scripts\beat`.

Run the tests, which take about half a minute and open no windows:

```bash
.venv/bin/python -m pytest -q
```

When BEAT runs from the source code on Linux, two things that the installer does are up to you:

- **Permission to read the receiver:** run `sudo usermod -aG dialout $USER`, then log out and back in.
- **An entry in the app menu**, if you want one: `.venv/bin/beat --install-launcher`.

Other options: `.venv/bin/beat --port /dev/ttyUSB1` starts with that port, and `.venv/bin/beat --self-test picture.png` finds the simulated pulsar, saves a picture of the window and exits with 0 if it worked.

## How it works

```mermaid
flowchart TB
    subgraph pulsar ["Model pulsar"]
        E["ESP32: ir_emitter"] --> L["Infrared LEDs, 275 flashes a second"]
    end
    subgraph receiver ["Receiver"]
        P["Phototransistor"] --> R["ESP32: ir_receiver, lock-in detector"]
    end
    L -. "beam sweeps past" .-> P
    R -- "USB, 50 lines a second" --> H["Hub: signal.py"]
    H -- "spectrum, period, profile" --> W["Window: app.py"]
```

1. **The emitter** flashes its LEDs 275 times a second, all the time. The motor turns it, so the beam sweeps past the receiver once per turn.
2. **The receiver** takes about 200,000 samples a second and measures only the light that flashes at 275 Hz. Room light, lamp flicker and electrical hum cancel out. That is why BEAT works in a lit room.
3. **A hub** in the app collects these measurements and looks for a repeating pulse, using the methods of real pulsar astronomy.
4. **The window** asks the hub for new results 25 times a second and draws them.

The hub knows nothing about the window, so the analysis can be used and tested without it:

```python
import time
from beat.signal.signal import SimSignalHub

hub = SimSignalHub(period=0.7)
hub.start()
for _ in range(80):
    time.sleep(0.1)
    hub.pull()
print(hub.period_s)   # about 0.7
```

## Where things are

| Path | What it does |
|---|---|
| `beat/signal/signal.py` | Collects samples and analyses them. `BaseSignalHub` has everything shared; `SimSignalHub` and `ESP32SerialHub` are the two sources |
| `beat/desktop/app.py` | The window: layout, buttons, settings, updates, and the command line options |
| `beat/desktop/widgets.py` | The plots, the turning star, the scale of real pulsars, the − and + buttons, the port list |
| `beat/desktop/texts.py` | Every text on screen, in English and Thai |
| `beat/desktop/recording.py` | Saves readings to a CSV file |
| `beat/desktop/launcher.py` | The app menu entry on Linux |
| `esp32_codes/ir_emitter` | Emitter sketch. `emitter_limits.h` protects the LEDs |
| `esp32_codes/ir_receiver` | Receiver sketch. `lock_in.h` is the detector |
| `circuit/` | Circuit diagrams, and the reasons behind the electronics |
| `packaging/` | Builds the installers and tries them |
| `.github/workflows/installers.yml`, `mac.yml` | Run the tests, and build and try the installers on GitHub |
| `docs/` | These manuals. `make_screenshots.py` renews the pictures |

**Left over from version 1 and not used by the app:** `beat/signal/utils.py`, `beat/signal/utils_2.py`, `pyserial_test.py`, and the sketches `adc_read_speed`, `serial_read` and `serial_read_normal`. `i2s_dmw`, the earlier receiver, still works with the app as a simple fallback, but it can mistake lamp flicker for a pulsar.

## Data from the receiver

Plain text at 115200 baud, about 50 lines a second:

```text
12345678,0.007700,2.980
```

| Field | Meaning |
|---|---|
| 1 | Time in microseconds since the ESP32 started. It goes back to 0 every 71.6 minutes, which the app allows for |
| 2 | Strength of the 275 Hz light, in volts at the pin. 0 means that no light from the emitter arrives |
| 3 | Average voltage at the pin: about 3 V in the dark, near 0 V when room light swamps the sensor |

`ESP32SerialHub` also understands two simpler formats: `microseconds,value` and `value` alone. It ignores every other line, such as the ESP32's start-up messages. The third field decides how the app treats the signal: with it, zero means dark (`zero_is_dark`) and the plots use millivolts.

## Finding the pulsar

`BaseSignalHub.pull()` fetches new samples. Every 0.5 seconds it also analyses the last 10 seconds:

1. **Power spectrum** (`_compute_psd`). The samples are put on an even time grid, then go through a Hann window and an FFT.
2. **Spin period** (`_estimate_period`). The strongest peak must be 40 times stronger than the typical power. Pulses also give peaks at multiples of the spin, so peaks at 1/4, 1/3 and 1/2 of that frequency are checked before it is accepted.
3. **Folding** (`_compute_fold`). All turns are laid on top of each other. With the lock-in receiver, a swing of less than 10% is rejected as a ripple on a steady beam.
4. **Pulse timing** (`_time_pulses`, `_refine_period`). The average pulse is slid along the signal to find when each one arrived. A line through these times gives the final, more precise period.
5. **Pulse profile** (`_fold_timed_pulses`). The turns are averaged again, each lined up by its own arrival time, in 128 steps. The motor never turns quite evenly, and folding with a single period smears the pulse: on our recording it looked 76 ms wide instead of 55 ms.

The numbers that decide what counts as a pulsar are at the top of `signal.py`, each with its reason:

| Name | Value | Effect |
|---|---|---|
| `DETECTION_RATIO` | 40 | Lower finds weaker pulsars, but noise alone reaches 10 to 20 |
| `SAFE_RATIO` | 100 | Where the **Detection** panel puts "about to be lost" |
| `MIN_SPAN_S` | 5 s | Signal needed before the first result |
| `MIN_SPIN_HZ` | 0.2 Hz | Slowest spin looked for |
| `MIN_SWING` | 0.1 | Smallest swing that counts as spinning |
| `FUNDAMENTAL_SHARE` | 0.1 | How strong a peak at a lower frequency must be to count as the spin |

If each turn has a second flash more than about half as strong as the first, the app reports half the true period. The two flashes then really do look like one faster pulsar.

## The window

`BeatWindow` in `app.py` is one window with two screens, **Show** and **Setup**. The live plot and the side panel belong to both and move between them.

- **Updates.** `_tick` runs every 40 ms and redraws the live signal and the star. Everything else changes 5 times a second (`READOUT_INTERVAL_S`), so that numbers can be read.
- **Texts.** Never write text into the code. Add it to `TEXTS` in `texts.py` in both languages and show it with `self.texts.show(widget, "name")`. It then follows the language switch by itself.
- **Sizes.** Never use a fixed size. `_fit` works out one zoom factor for the window, and `_apply_look` applies it to everything. A new widget needs its sizes set there, or in `style(zoom)`.
- **Layouts.** `_arrange` puts the parts in place for a wide or a tall window. `WIDE` and `TALL` are the sizes at which the zoom is 1.
- **Settings.** Choices are kept with `QSettings`: a file on Linux, the registry on Windows, preferences on a Mac.
- **Fonts.** Thai is drawn in the included Noto Sans Thai, everything else in the system's own font.

Reading the serial port happens in a background thread, which only puts lines in a queue. All the rest runs in the window's thread, so `pull()` must stay quick.

## The ESP32 sketches

### Load a sketch

You need the Arduino IDE with the **esp32** boards package 3.x (BEAT was last loaded with 3.3.5).

1. **Unplug the emitter's 12 V supply** while its USB cable is connected.
2. Plug the USB cable into the small socket between the BOOT and EN buttons. The sockets on the expansion board only give power.
3. Choose the board **ESP32 Dev Module** and its port. If both boards are plugged in, make sure you have the right one: port numbers can change each time.
4. Open `esp32_codes/ir_emitter/ir_emitter.ino` or `esp32_codes/ir_receiver/ir_receiver.ino`, and press **Upload**.

Close BEAT first, because only one program can use the port at a time.

### Try the emitter without the motor

The emitter accepts commands in the Serial Monitor (115200 baud, line ending **Newline**):

| Command | Effect |
|---|---|
| `status` | Shows the settings and the LED current |
| `spin` | Fakes a rotating pulsar, without the motor |
| `period 1000` | Period of the fake rotation, in ms |
| `beam 20` | How much of each turn is lit, in percent |
| `beacon` | Back to steady flashing |
| `rate 275`, `width 180` | Flashes per second, and their length in µs |

A reset brings back the values written in the sketch. A `rate` other than 275 makes the emitter invisible to the receiver, unless you change the receiver too.

### Protecting the LEDs

Each LED gets about 0.57 A, almost six times what it can take continuously. It survives because it is lit for only 5% of the time. `emitter_limits.h` works out the longest safe pulse from the supply voltage and the resistor, with a quarter of every limit in reserve, and shortens anything longer.

**If you change the resistors or the supply voltage, change `CIRCUIT` in `ir_emitter.ino` too.** The sketch cannot measure them.

## Common changes

### Correct a text

Change it in `beat/desktop/texts.py`. Keep the parts in `{braces}`. If it is one of the messages below the Start button, change it in the user manual as well.

### Add a language

Every entry in `TEXTS` is a pair (English, Thai). Add a third text to each, then a line such as `("ja", "日本語")` to `LANGUAGES`, in the same order. Extend `test_thai_text_matches_the_english_one` as well, which expects two texts. Check on screen that the fonts have the letters, and that long texts fit.

### Add a real pulsar to the scale

Add its name and period in seconds to `REAL_PULSARS` in `widgets.py`, in order of period, and its name to `NAMES_FIRST`. Periods from 1 ms to 100 s fit on the scale.

### Add a source of signal

Write a hub with one method, which returns whatever has arrived since the last call:

```python
class MyHub(BaseSignalHub):
    def _acquire_batch(self):
        return times_in_seconds, values   # two NumPy arrays, which may be empty
```

`docs/make_screenshots.py` has a complete example that plays back a recording. To offer it in the app, add it next to `SIMULATED` and `ESP32` in `app.py`: a constant whose value is also its name in `texts.py`, an entry in `source_box`, and a branch in `start()`. If your source can fail, raise an `OSError` as `ESP32SerialHub` does, and the app stops cleanly. The messages it then shows are about the receiver and use the variable `port`, so add your own to `texts.py`.

### Use BEAT where the mains is 60 Hz

The flash rate must lie halfway between two multiples of the mains frequency. Change all of these, then load both sketches:

| File | Setting | 50 Hz | 60 Hz |
|---|---|---|---|
| `ir_emitter.ino` | `pulseHz` | 275 | 330 |
| `ir_emitter.ino` | `pulseUs` | 180 | 150 |
| `ir_receiver.ino` | `FLASH_HZ` | 275 | 330 |
| `ir_receiver.ino` | `MAINS_HZ` | 50 | 60 |

A test checks that the emitter and the receiver use the same rate. [`circuit/readme.md`](../circuit/readme.md) explains where 275 comes from.

### Renew the screenshots

After changing how BEAT looks:

```bash
.venv/bin/python docs/make_screenshots.py
```

## Tests

All tests run without hardware. Those for the sketches need `g++` and are skipped without it.

| File | What it checks |
|---|---|
| `test_signal.py` | The analysis: precision, noise, gaps, changing speed, and a recording of the real emitter |
| `test_serial.py` | Reading the receiver, played by a fake serial port. Skipped on Windows |
| `test_app.py` | The window: both screens and languages, all window sizes, recording, error messages |
| `test_emitter.py` | Compiles `emitter_limits.h` on your computer and checks that the LEDs stay within their limits |
| `test_receiver.py` | Compiles `lock_in.h` and feeds it simulated lamps, hum and pulses |

The tests cannot tell whether real light reaches the receiver. After changing a sketch, also do this with the hardware and the room lights on:

1. Emitter off: no spin period.
2. Emitter on, not spinning: "Steady beam found", and still no spin period.
3. Emitter spinning: "Pulsar found".

## Installers and releases

`packaging/build.py` makes the installer for the system it runs on. It cannot build for another system, so GitHub does it for all of them whenever a branch named `release-…` is pushed. It then tries every installer on fresh computers: install, open, find the simulated pulsar, remove. The installers and the pictures taken on the way are under **Artifacts** on the page of each run.

| System | Installer | Tried by |
|---|---|---|
| Linux | `.deb`, made with `dpkg-deb` | `packaging/test_deb.sh` |
| Windows | `.exe`, made with Inno Setup from `windows.iss` | `packaging/test_windows.ps1`, which clicks through the setup window |
| macOS | `.dmg`, made with `dmgbuild` from `mac_disk.py`; one for Apple chips and one for Intel | `packaging/test_mac.sh` |

**To release a new version:**

1. Make a branch, for example `release-2.2.0`, and set `__version__` in `beat/__init__.py`. Nothing else holds the version number.
2. Commit and push the branch, and wait until every job on the [Actions page](https://github.com/adipol-ph/beat/actions) is green. If GitHub had no free Mac, a job is shown as cancelled: press **Re-run failed jobs**.
3. Download the installers from that run, and try them once with the real receiver.
4. Merge the branch into `main`.
5. On the [Releases page](https://github.com/adipol-ph/beat/releases), draft a new release with a new tag such as `2.2.0` on `main`, attach the installers and publish it.

Do not build the Linux installer for others on your own computer: it only runs on the Linux version it was built on, or newer. GitHub uses Ubuntu 22.04 for that reason.

**The Mac version uses an older PySide6 (6.9) on purpose.** Versions 6.10 and 6.11 need macOS 15, and 6.12 needs macOS 26, even though they are published as working on older ones. `build.py` stops if anything in the app needs more than macOS 14.

The installers contain Qt and PySide6 under the LGPL. Its licence texts are in `packaging/licences` and must stay in the installers.

## Known limits

- **Finest detail in the pulse:** the receiver averages over about 40 ms to cancel lamp flicker and hum, so it cannot show anything shorter. At one turn per second, that is 4% of a turn, and the pulse itself is about 5% wide. A slower spin shows more detail.
- **Range:** the greatest distance has not been measured with the present sketches. Version 1 reached 1 to 2 m.
- **Not signed:** Windows and macOS warn before the first start. Signing needs a paid certificate for Windows and a paid Apple developer account for macOS.
- **Macs that are not fully tried:** GitHub's Intel Macs with macOS 26 cannot show the window of any Qt app, so there the trial only installs, checks and removes BEAT. macOS 14 is not tried at all.
- **Small laptop screens:** the window opens at 1200 × 760. At 1366 × 768, the taskbar can cover its bottom edge until it is maximised.
- **ESP32 package:** `ir_receiver` reads its sensor through `driver/i2s.h`, which Espressif has replaced with a newer driver. A future major version of the package may drop it.
- **Mains frequency:** 50 or 60 Hz must be set in the sketches; they do not detect it.
