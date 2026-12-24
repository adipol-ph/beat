/*
 * How hard the IR LED may be driven.
 *
 * Peak brightness is set by the series resistor, not by the code. What the code
 * controls is how long and how often the LED is on, and therefore how hot it
 * gets. These functions work out the peak current from the circuit and return
 * the longest pulse that stays inside the TSAL6100 ratings
 * (Vishay document 81009, Rev. 1.8, at 25 C ambient).
 *
 * Plain C++ with no Arduino calls, so it can also be tested on a PC.
 */
#pragma once

struct EmitterCircuit {
  float supplyVolts;  // LED supply
  float seriesOhms;   // resistor in series with each LED
};

// TSAL6100 ratings
const float LED_MAX_AVG_AMPS   = 0.100f;  // continuous forward current
const float LED_MAX_AVG_WATTS  = 0.160f;  // power dissipation
const float LED_MAX_PEAK_AMPS  = 1.0f;    // highest current with specified behaviour
const float LED_MAX_PULSE_US   = 100.0f;  // pulse length that current is specified for
const float LED_DERATING       = 0.75f;   // use only this share of the average ratings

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

// Longest allowed pulse, in microseconds, at a given pulse rate.
inline float ledMaxPulseUs(const EmitterCircuit &c, float pulseHz) {
  if (pulseHz <= 0) return 0;
  float us = ledMaxDuty(c) * 1e6f / pulseHz;
  return us < LED_MAX_PULSE_US ? us : LED_MAX_PULSE_US;
}
