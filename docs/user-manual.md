# BEAT user manual

For the people who set up and run the exhibit. No programming needed.

BEAT shows how astronomers find pulsars. A model pulsar sends out a beam of invisible infrared light while it spins. A receiver catches a flash each time the beam sweeps past, and the BEAT app works out how fast the pulsar turns.

![The Show screen, for visitors](images/show.png)

**Contents:** [Install](#install) · [First try, without hardware](#first-try-without-hardware) · [Set up the exhibit](#set-up-the-exhibit) · [During the event](#during-the-event) · [What to tell visitors](#what-to-tell-visitors) · [The Setup screen](#the-setup-screen) · [Record the signal](#record-the-signal) · [Solve problems](#solve-problems) · [Safety](#safety)

## Install

Download the file for your computer from the [Releases page](https://github.com/adipol-ph/beat/releases). It contains everything BEAT needs, so installing works without internet.

| Your computer | File | How to install |
|---|---|---|
| Windows 10 or 11 | `BEAT-…-setup.exe` | Double-click it and follow the steps. No administrator password is needed |
| Ubuntu 22.04 or newer, Linux Mint 21 or newer, Debian 13 | `beat-pulsar_…_amd64.deb` | Double-click it and press **Install** in the software centre |
| Mac with an Apple chip (M1 or newer), macOS 14 or newer | `BEAT-…-mac-apple.dmg` | Double-click it and drag BEAT onto the Applications folder |
| Mac with an Intel chip, macOS 14 or newer | `BEAT-…-mac-intel.dmg` | The same |

To see which chip a Mac has, open the Apple menu and choose **About This Mac**.

Then open **BEAT** from the Start menu, the app menu or the Applications folder.

**If the computer warns you.** Windows and macOS warn about every app whose maker has not paid for a yearly certificate. BEAT is one of those.

- **Windows: "Windows protected your PC".** Click **More info**, then **Run anyway**.
- **macOS: "BEAT" Not Opened.** Click **Done**, not **Move to Trash**. Open **System Settings → Privacy & Security**, scroll down and click **Open Anyway** next to BEAT. You only need to do this once.

**To remove BEAT**, use **Installed apps** on Windows or the software centre on Linux. On a Mac, drag BEAT from Applications to the Bin. Your recordings stay.

## First try, without hardware

1. Open BEAT and choose **Setup** at the top right.
2. Under **Source**, choose **Nice Pulsar (simulated)**.
3. Press **Start**, then choose **Show**.

After about 5 seconds, a spin period of 0.500 s appears. If you see it, BEAT works on this computer. The simulated pulsar is also a good stand-in if the hardware fails during the event.

## Set up the exhibit

You need the emitter (the model pulsar) with its 12 V supply, the receiver, a USB **data** cable and a computer with BEAT.

### 1. Connect

1. Plug the USB cable into the receiver's ESP32 board. Use the small socket **between the BOOT and EN buttons**. The sockets on the larger board underneath only give power.
2. Plug the other end into the computer.
3. Switch on the emitter's 12 V supply. The emitter needs no computer.

Its light is invisible. To check that it is on, look at the LEDs through a phone camera: many phones show them as a faint violet glow. If yours shows nothing, try its front camera.

### 2. Start BEAT

1. On **Setup**, choose the source **Model Pulsar (ESP32)**.
2. Under **Receiver port**, choose the receiver.
3. Press **Start**.

If both boards are plugged into the computer, two ports are listed and one of them is the emitter. If BEAT says **"Nothing readable from…"**, choose the other one.

### 3. Aim

The beam is narrow, so aim matters more than anything else.

1. Put the emitter about 50 cm from the receiver. Set the LEDs and the black sensor to the **same height**, and make the LEDs level. The spin sweeps the beam sideways, so only its up-down tilt has to be right.
2. Stop the spin with the LEDs facing the receiver, and wait for **"Steady beam found."** If you cannot stop it, aim while it turns, at about one turn per second.
3. Tilt the LEDs a little at a time, then turn and tilt the sensor. Look for the largest **Signal strength**; the dashed line marks the best so far. The number holds each peak for 2 seconds, so move slowly.
4. Fix both in place, then press **Reset best**.

This is how much light still arrives if the LEDs point past the sensor:

| Off target by | Light | Distance you can reach |
|---|---|---|
| 5° | 85% | 92% |
| 10° | 48% | 69% |
| 15° | 12% | 35% |
| 20° | 2% | 14% |

If aiming stays difficult, bend one LED about 8° up and the other 8° down, both still facing the same way. You lose about a third of the light in the centre, but get almost 3 times as much at 15° off target.

### 4. Spin

Start the motor. After about 5 seconds, BEAT should say **"Pulsar found."** and show the spin period.

Turn slowly at first, about one turn every 1 to 2 seconds. BEAT finds periods from about 0.2 to 4 seconds, but a faster spin gives a weaker signal, because each flash is shorter.

### 5. Move apart

Move the two apart step by step, and aim again each time. **Detection** tells you how much farther you can go. Stop while it still says **Good** or **Strong**, so that a small knock does not lose the pulsar.

These values from our first tests give an idea of what is normal. They were measured by hand and are only rough:

| Distance | Spin | Signal strength |
|---|---|---|
| 42 cm | About 1 turn per second | About 8 mV |
| 42 cm | Slower | Up to about 37 mV |
| 80–90 cm | Not noted | 17 mV or more |
| No emitter | – | Below 1 mV |

The greatest possible distance has not been measured yet.

## During the event

Choose **Show** for the visitors. BEAT opens with the screen, source, language and sizes you used last; you only need to press **Start**.

| To do this | Windows and Linux | Mac |
|---|---|---|
| Full screen on and off | F11 (Esc also leaves it) | Ctrl+Cmd+F (Esc also leaves it) |
| Larger or smaller text | Ctrl and + or − | Cmd and + or − |
| Thicker or thinner lines | Ctrl and ↑ or ↓ | Cmd and ↑ or ↓ |
| Both back to 100% | Ctrl+0 | Cmd+0 |

BEAT fits itself to any screen, from a laptop to a 4K display.

**To share the screen with a presentation**, put BEAT on one half of it. It then rearranges itself. On Windows, press the Windows key and ← or →; on Ubuntu, Super and ← or →.

<img src="images/half-screen.png" alt="BEAT on half of a screen" width="400">

**Before opening each day:**

- [ ] The emitter's 12 V supply is on, and the pulsar spins.
- [ ] BEAT says "Pulsar found."
- [ ] On **Setup**, Detection says **Good** or **Strong**, and Room light says it is fine.
- [ ] **Show** is chosen, in the right language.
- [ ] The laptop is plugged in and will not go to sleep.

## What to tell visitors

**In one sentence:** a pulsar is the tiny, spinning remains of an exploded star, and we see it flash like a lighthouse each time its beam sweeps past the Earth.

| On screen | What to say |
|---|---|
| **Live signal** | "Each spike is the beam sweeping over our receiver." It shows the last 10 seconds |
| **Turning star** | "This is how the pulsar is turning right now." It flashes when a pulse arrives |
| **Spin period** | "One turn takes this long." It is measured from the last 10 seconds |
| **Power spectrum** | "The computer looks for a rhythm in the signal." The dashed line marks the spin. The other peaks are multiples of it, like the overtones of a musical note |
| **Pulse stack** | "Every line is one turn, with the newest at the top." When the spin changes, the pulses drift sideways |
| **Pulse profile** | "We lay all these turns on top of each other, and the noise averages out." This is how astronomers bring out faint pulsars. It is a close-up of the pulse, from a quarter to three quarters of a turn |
| **Your pulsar among real ones** | "Ours turns about as fast as this one in the sky." The first pulsar, B1919+21, was discovered in 1967 and turns once in 1.34 seconds. The fastest known, J1748−2446ad, turns 716 times a second. The slowest known, J0901−4046, takes 76 seconds for one turn. Some newly found objects repeat only every few minutes or hours, but astronomers still debate what they are |
| **Spin period over time** | "Real pulsars also slow down, but so slowly that it takes very precise clocks to notice." It shows the last 3 minutes |

**Things to try with visitors:**

- **Hide the pulsar.** Hold a hand between the emitter and the receiver. The spikes stop at once. The spin period stays for another 6 to 8 seconds, because BEAT always looks at the last 10 seconds.
- **Change the speed.** Watch the spin period, and see the pulses drift in the pulse stack.
- **Beat the computer.** Ask a visitor to time 10 turns with a phone, divide by 10 and compare.

## The Setup screen

![The Setup screen](images/setup.png)

| On screen | What it tells you |
|---|---|
| **Signal strength** | How much of the pulsar's light arrives. Larger is better, and a few millivolts are normal from far away. To compare two positions, keep the spin the same |
| **Detection** | How safely the pulsar is found: **Weak**, **Good** or **Strong**. It also estimates how many times farther away it would still be found with the same aim |
| **Room light** | How close the light in the room is to blinding the receiver. Above 70%, BEAT asks you to shade it |
| **Recording** | Saves the readings to a file, see [below](#record-the-signal) |
| **Language, Text size, Line thickness** | How BEAT looks on both screens. Click a percentage to go back to 100%. If **+** is grey, there is no room for larger text in this window |
| **Source, Receiver port** | Where the signal comes from |

## Record the signal

While BEAT is running, press **Record** on **Setup**, and **Stop recording** when you are done. The file goes into the folder **BEAT** in your **Documents**, with the date and time in its name.

It opens in Excel or any other spreadsheet, and has two columns: `time_s`, the time in seconds, and `signal_V`, the signal in volts. 0.008 V is 8 mV.

## Solve problems

First look at the message below the **Start** button:

| BEAT says | What to do |
|---|---|
| **No USB serial port found.** | Plug in the receiver, in the socket between BOOT and EN. Try another cable: many cables only charge and carry no data. On Windows, see [below](#windows-does-not-show-the-receiver) |
| **Nothing readable from …** | This port is probably the emitter. Choose the other port |
| **… is in use by another program.** | Close the other program, such as the Arduino IDE or a second BEAT |
| **Could not open …** or **Lost the connection to the receiver.** | Check the cable, then press **Start** again |
| **No permission to use …** | Only on Linux, and not if you used the installer. Follow the message, or install BEAT with the installer |
| **Waiting for the receiver…** | Normal for a few seconds |
| **The receiver stopped sending.** | Press the EN button on the receiver |
| **Too much light on the receiver.** | Shade the receiver from the lamps or the sun, for example with a paper tube, or turn it away from them |
| **Steady beam found.** | The beam arrives, but does not turn. Finish aiming, then spin the pulsar |
| **Collecting signal.** | Wait 5 seconds |
| **No steady pulse found.** | See the next section |

### BEAT does not find the pulsar

Try these in order:

1. Is the 12 V supply on? Check the LEDs with a phone camera.
2. Move the emitter to 50 cm, stop the motor and [aim again](#3-aim).
3. Spin more slowly.
4. Look at **Room light** on **Setup**. Sunlight is much stronger than lamps, so keep the receiver away from windows.
5. Press the EN button on both boards.

If nothing helps, choose **Nice Pulsar (simulated)** and carry on with the show.

BEAT is set for 50 Hz mains electricity, as in Thailand. In a country with 60 Hz, someone has to [change the sketches](developer-guide.md#use-beat-where-the-mains-is-60-hz) first.

### The spin period is wrong

- **It is half of what it should be.** The receiver sees two similar flashes in each turn, because something nearby reflects the beam. Remove shiny objects, or turn the receiver away from them.
- **It jumps around.** The signal is weak. Aim again, or move closer.

### Windows does not show the receiver

Windows normally fetches the driver for the board by itself when you first plug it in, so do that once with internet. If the port still does not appear, install the driver for the board's USB chip: [CH340](https://www.wch-ic.com/downloads/CH341SER_EXE.html) or [CP2102](https://www.silabs.com/developers/usb-to-uart-bridge-vcp-drivers).

### Something else is wrong

Describe what you see on the [Issues page](https://github.com/adipol-ph/beat/issues), with a photo of the screen. The BEAT version is in the title of the window.

## Safety

- **Do not look into the emitter's LEDs from close up**, and do not let children do so. Their light is strong but invisible, so your eyes do not react to it.
- **Do not change the emitter's resistors or its supply voltage.** They keep the LEDs from overheating.
- **Keep fingers, hair and loose clothing away** from the spinning part.
- **Switch the 12 V supply off** before you touch the wiring.
