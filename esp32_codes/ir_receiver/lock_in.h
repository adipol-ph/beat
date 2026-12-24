/*
 * Lock-in detector: measures only the light that flashes at the emitter's rate.
 *
 * Every sample is multiplied by a sine and a cosine at the flash rate and the
 * products are averaged. Light flashing at that rate adds up; everything else
 * averages out.
 *
 * The averaging lasts a whole number of mains cycles, and the flash rate sits
 * halfway between two multiples of the mains frequency. Together these cancel
 * lamp flicker and the hum that the wiring picks up, at every multiple.
 *
 * Plain C++ with no Arduino calls, so it can also be tested on a PC.
 */
#pragma once
#include <math.h>
#include <stdint.h>
#include <stdlib.h>

class LockIn {
 public:
  // Results, updated each time add() returns true. In volts at the ADC pin.
  float signalVolts = 0;  // strength of the flashing light
  float levelVolts  = 0;  // average level: near 3 in the dark, near 0 when swamped by light

  static const int STEPS_PER_RESULT = 32;  // one mains cycle: a result every 20 ms at 50 Hz

  // Samples to add up in one step, so that the averages last whole mains cycles.
  static int stepSamplesFor(float sampleHz, float mainsHz) {
    return lroundf(sampleHz / mainsHz / STEPS_PER_RESULT);
  }

  // flashHz must be a whole number and a half times mainsHz, such as 5.5 x 50 = 275.
  void begin(float sampleHz, float flashHz, int samplesPerStep) {
    for (int i = 0; i < TABLE; i++) wave[i] = lroundf(AMPLITUDE * cosf(2 * PI_F * i / TABLE));
    // A triangle is the average of an average, each over two mains cycles. Averaging
    // twice keeps cancelling the hum when the mains frequency drifts a little.
    for (int i = 0; i < STEPS; i++) window[i] = AVERAGE_STEPS - abs(i - (AVERAGE_STEPS - 1));
    stepSamples = samplesPerStep;
    phaseStep   = (uint32_t)(flashHz / sampleHz * 4294967296.0);  // 2^32 is one full turn
    phase = 0;
    filled = position = sinceResult = inStep = 0;
    now = Step();
  }

  // Give it one 12-bit ADC reading. Returns true when a new result is ready.
  bool add(uint16_t reading) {
    int32_t c = wave[phase >> 24];
    int32_t s = wave[(phase - QUARTER_TURN) >> 24];
    phase += phaseStep;
    now.cosine += reading * c;
    now.sine   += reading * s;
    now.cosineSum += c;
    now.sineSum   += s;
    now.sum += reading;
    if (++inStep < stepSamples) return false;

    steps[position] = now;
    position = (position + 1) % STEPS;
    now = Step();
    inStep = 0;
    if (filled < STEPS) filled++;
    if (++sinceResult < STEPS_PER_RESULT || filled < STEPS) return false;
    sinceResult = 0;
    findResult();
    return true;
  }

 private:
  static constexpr float PI_F = 3.14159265f;
  static const int AVERAGE_STEPS = 2 * STEPS_PER_RESULT;  // two mains cycles: 40 ms at 50 Hz
  static const int STEPS = 2 * AVERAGE_STEPS - 1;         // the triangle, 80 ms long
  static const int TABLE = 256;
  static const int AMPLITUDE = 1024;
  static const uint32_t QUARTER_TURN = 1UL << 30;

  // Sums over one step. The largest, 4095 x 1024 x 125, fits in 32 bits.
  struct Step {
    int32_t cosine = 0, sine = 0, cosineSum = 0, sineSum = 0, sum = 0;
  };

  int16_t  wave[TABLE];
  float    window[STEPS];
  Step     steps[STEPS], now;
  uint32_t phase, phaseStep;
  int      stepSamples, inStep, position, filled, sinceResult;

  void findResult() {
    float level = 0;
    for (const Step &step : steps) level += step.sum;
    level /= (float)STEPS * stepSamples;

    float c = 0, s = 0, weight = 0;
    for (int i = 0; i < STEPS; i++) {
      const Step &step = steps[(position + i) % STEPS];  // oldest first
      // Taking off the average level keeps steady light out completely.
      c += window[i] * (step.cosine - level * step.cosineSum);
      s += window[i] * (step.sine   - level * step.sineSum);
      weight += window[i];
    }
    const float volts = 3.3f / 4095;
    signalVolts = volts * 2 * sqrtf(c * c + s * s) / (weight * stepSamples * AMPLITUDE);
    levelVolts  = volts * level;
  }
};
