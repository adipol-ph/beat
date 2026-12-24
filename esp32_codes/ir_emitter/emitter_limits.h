/*
 * How hard the IR LED may be driven.
 *
 * Peak brightness is set by the series resistor, not by the code. What the code
 * controls is how long and how often the LED is on, and therefore how hot it
 * gets. These functions work out the peak current from the circuit and return
 * the longest pulse that stays inside the TSAL6100 ratings
 * (Vishay document 81009, Rev. 1.8, at 25 C ambient). Two limits apply:
 * the average current and power, and the peak current allowed for a given pulse
 * length and duty (Fig. 3 of the datasheet).
 *
 * Plain C++ with no Arduino calls, so it can also be tested on a PC.
 */
#pragma once
#include <math.h>

struct EmitterCircuit {
  float supplyVolts;  // LED supply
  float seriesOhms;   // resistor in series with each LED
};

// TSAL6100 ratings
const float LED_MAX_AVG_AMPS   = 0.100f;  // continuous forward current
const float LED_MAX_AVG_WATTS  = 0.160f;  // power dissipation
const float LED_MAX_PEAK_AMPS  = 1.0f;    // highest current with specified behaviour
const float LED_MAX_PULSE_US   = 300.0f;  // longest pulse in the table below
const float LED_DERATING       = 0.75f;   // use only this share of every limit

// Peak current allowed, read from Fig. 3 and rounded down.
const float FIG3_PULSE_US[]  = {100.0f, 200.0f, 300.0f};
const float FIG3_AMPS_5PC[]  = {1.00f, 0.86f, 0.78f};  // at 5% duty
const float FIG3_AMPS_10PC[] = {0.65f, 0.60f, 0.57f};  // at 10% duty
const float FIG3_AMPS_50PC   = 0.21f;                  // at 50% duty, any of these lengths

// Straight line through the datasheet's typical forward voltages:
// 1.35 V at 100 mA and 2.2 V at 1 A.
const float LED_VF_OFFSET = 1.256f;
const float LED_VF_OHMS   = 0.944f;

// Current through one LED while the MOSFET is on.
inline float ledPeakAmps(const EmitterCircuit &c) {
  float amps = (c.supplyVolts - LED_VF_OFFSET) / (c.seriesOhms + LED_VF_OHMS);
  return amps > 0 ? amps : 0;
}

// Largest fraction of the time the LED may be on.
inline float ledMaxDuty(const EmitterCircuit &c) {
  float amps = ledPeakAmps(c);
  if (amps <= 0 || amps > LED_MAX_PEAK_AMPS) return 0;  // wrong resistor: stay dark
  float watts = amps * (LED_VF_OFFSET + LED_VF_OHMS * amps);
  float byCurrent = LED_DERATING * LED_MAX_AVG_AMPS / amps;
  float byPower   = LED_DERATING * LED_MAX_AVG_WATTS / watts;
  float duty = byCurrent < byPower ? byCurrent : byPower;
  return duty < 0.5f ? duty : 0.5f;
}

// Fig. 3: peak current allowed for pulses of this length and duty. Shorter
// pulses and lower duties than the table covers get its first entries, which is
// on the safe side.
inline float ledPulseAmpsLimit(float pulseUs, float duty) {
  int i = pulseUs > FIG3_PULSE_US[1] ? 1 : 0;
  float along = (pulseUs - FIG3_PULSE_US[i]) / (FIG3_PULSE_US[i + 1] - FIG3_PULSE_US[i]);
  if (along < 0) along = 0;
  float at5  = FIG3_AMPS_5PC[i]  + along * (FIG3_AMPS_5PC[i + 1]  - FIG3_AMPS_5PC[i]);
  float at10 = FIG3_AMPS_10PC[i] + along * (FIG3_AMPS_10PC[i + 1] - FIG3_AMPS_10PC[i]);
  // The figure's axes are logarithmic, so go between its curves that way too.
  if (duty <= 0.05f) return at5;
  if (duty <= 0.10f) return at5 * powf(at10 / at5, logf(duty / 0.05f) / logf(2.0f));
  return at10 * powf(FIG3_AMPS_50PC / at10, logf(duty / 0.10f) / logf(5.0f));
}

// Longest allowed pulse, in microseconds, at a given pulse rate.
inline float ledMaxPulseUs(const EmitterCircuit &c, float pulseHz) {
  if (pulseHz <= 0) return 0;
  float amps = ledPeakAmps(c);
  float high = ledMaxDuty(c) * 1e6f / pulseHz;
  if (high > LED_MAX_PULSE_US) high = LED_MAX_PULSE_US;
  // A longer pulse always lowers the Fig. 3 limit, so halve the range until it fits.
  float low = 0;
  for (int i = 0; i < 16; i++) {
    float us = i == 0 ? high : (low + high) / 2;
    bool allowed = amps <= LED_DERATING * ledPulseAmpsLimit(us, us * 1e-6f * pulseHz);
    if (allowed) low = us; else high = us;
  }
  return low;
}
