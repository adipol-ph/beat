## LED current

$$I_f=\frac{V_\text{in}-V_\text{LED}}{R}$$

where $V_\text{LED}$ of the TSAL6100 rises with current: about 1.35 V at 0.1 A and 2.2 V at 1 A (typical).

With $V_\text{in}$ = 12 V and an 18 $\Omega$ resistor, $I_f$ is about 0.57 A in each LED. That is far above the 0.1 A the LED can take continuously, so it must only be lit in short pulses. `esp32_codes/ir_emitter` limits the pulse length to protect it, keeping a quarter of the TSAL6100's rated limits (Rev. 1.8, including Fig. 3) in reserve.

Keep the 18 $\Omega$ resistors. With 12 $\Omega$ or less the current is too high for that reserve, and the sketch keeps the LEDs off if `CIRCUIT` says so.

## Why 275 pulses a second, each 180 µs long

- **Long pulses.** The receiver's 68 k$\Omega$ pull-up makes the phototransistor slow, so a very short flash ends before it has fully responded.
- **Few pulses.** The LED may only be lit for a small share of the time (here 5%), so longer pulses have to be fewer.
- **Away from the mains.** Lamps flicker at multiples of 100 Hz, and the receiver's wiring picks up hum at multiples of 50 Hz (measured with no emitter: 17 mV at 50 Hz, 1 mV at 250 Hz). 275 Hz is exactly halfway between two of them. An earlier rate of 253 Hz was too close to 250 Hz and gave a false pulsar.
- **Not in step with the samples.** At 250 or 1000 Hz the pulses keep step with the samples of the simpler receiver, `i2s_dmw`. The small difference between the two boards' clocks then makes a slow ripple that can look like a pulsar.

## Finding the pulses in a lit room

`esp32_codes/ir_receiver` multiplies all 200,000 samples a second by a sine wave at the flash rate and averages the result over two mains cycles, twice (a lock-in detector). Light flashing at that rate adds up, while steady light, lamp flicker and hum cancel out.

In a simulation of the whole chain under fluorescent lamps, this found pulses 75 to 540 times fainter than version 1 could. That can be spent on distance (9 to 23 times as far with the same aim) or on poor aim (about 20° off target at the same distance). The phototransistor's properties, the lamp flicker and the noise were assumed, and **the range has not been measured on the real hardware yet**. What has been measured is the receiver's background with no emitter: 0.08 mV, and no false pulsar in 30 seconds. Last year's test reached 1-2 m, but aim may have been the limit, so it does not tell how far this version will reach.

To check it, with the room lights on:

1. Switch the emitter off. BEAT should not show a spin period.
2. Point the emitter at the receiver without spinning it. BEAT should say "Steady beam found" and still not show a spin period.
3. Spin it and move away step by step, aiming again each time (see the [user manual](../docs/user-manual.md#3-aim)).
