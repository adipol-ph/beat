/*
 * BEAT infrared emitter
 *
 * Drives the TSAL6100 LEDs (GPIO 14 -> MOSFET, see circuit/) with short, bright
 * pulses. Replaces ir_led_pwm and ir_led_pwm_fakespin from version 1.0.0.
 *
 *   beacon  pulses all the time; the motor makes the pulsar signal
 *   spin    pulses in bursts, to fake a rotating pulsar on the bench
 *
 * Settings can be changed live from the Serial Monitor (115200 baud, newline):
 *   rate 275      pulses per second            width 180    pulse length in us
 *   beacon        steady pulses                spin         fake rotation
 *   period 1000   fake spin period in ms       beam 20      % of each turn lit
 *   status        show the current settings
 * They go back to the values below after a reset.
 *
 * Needs the "esp32" boards package 3.x.
 */
#include "driver/gpio.h"
#include "emitter_limits.h"

#if !defined(ESP_ARDUINO_VERSION_MAJOR) || ESP_ARDUINO_VERSION_MAJOR < 3
#error "Please update the esp32 boards package to 3.x"
#endif

// ---- Match these to your circuit -------------------------------------------
// The pulse limit is worked out from these two numbers. If you change the
// resistor, change it here too, or the LEDs can overheat.
const EmitterCircuit CIRCUIT = {
  12.0,  // LED supply (V)
  18.0,  // resistor in series with each LED (ohm)
};
const uint8_t IR_PIN = 14;

// ---- Start-up settings -----------------------------------------------------
bool     spinMode     = false;
// 5% duty, against 10% in version 1. Few long pulses beat many short ones here:
// the receiver's phototransistor is slow, so a very short flash fades before it
// has fully responded.
// The receiver listens for exactly this rate: change FLASH_HZ in ir_receiver.ino too.
// It must be halfway between two multiples of the mains frequency, where the receiver
// hears neither lamp flicker nor electrical hum: 5.5 x 50 = 275 on 50 Hz mains, or
// 5.5 x 60 = 330 on 60 Hz mains (with pulses of 150 us, for the same LED heat).
uint32_t pulseHz      = 275;
float    pulseUs      = 180;
uint32_t spinPeriodMs = 1000;
uint32_t beamPercent  = 20;

// ---- Limits for the live settings ------------------------------------------
const uint32_t MIN_PULSE_HZ = 210;   // i2s_dmw needs a whole pulse every 5.12 ms
const uint32_t MAX_PULSE_HZ = 40000;
const float    MIN_PULSE_US = 2;     // the MOSFET needs about this long to switch

uint8_t  pwmBits   = 0;
uint32_t pulseDuty = 0;      // LEDC duty that gives pulseUs
bool     lit       = false;  // currently sending pulses

// Finest pulse-length steps the 80 MHz LEDC clock allows at this rate.
uint8_t bitsFor(uint32_t hz) {
  uint8_t bits = 14;
  while (bits > 8 && ((uint64_t)hz << bits) > 80000000ULL) bits--;
  return bits;
}

void setLit(bool on) {
  // The new duty starts with the next pulse, so no pulse is ever cut or stretched.
  ledcWrite(IR_PIN, on ? pulseDuty : 0);
  lit = on;
}

// Apply pulseHz and pulseUs, shortening the pulse if the LED could not take it.
void applyPulse() {
  setLit(false);
  delay(6);  // let the last pulse finish (up to 4.8 ms) before changing the timer

  pwmBits = bitsFor(pulseHz);
  if (ledcChangeFrequency(IR_PIN, pulseHz, pwmBits) == 0) {
    pulseDuty = 0;
    Serial.println("Could not set that pulse rate; the LED is off.");
    return;
  }

  float maxUs = ledMaxPulseUs(CIRCUIT, pulseHz);
  if (maxUs < MIN_PULSE_US) {
    pulseDuty = 0;
    Serial.println("LED off: these settings are outside the LED's ratings. "
                   "Check CIRCUIT, or lower the rate.");
    return;
  }
  if (pulseUs > maxUs) {
    Serial.printf("Pulse shortened from %.1f to %.1f us to protect the LED.\n", pulseUs, maxUs);
    pulseUs = maxUs;
  }
  pulseDuty = (uint32_t)(pulseUs * 1e-6f * pulseHz * (1UL << pwmBits));
  setLit(true);
}

void printStatus() {
  float duty = (float)pulseDuty / (1UL << pwmBits);
  float amps = ledPeakAmps(CIRCUIT);
  Serial.printf("%s | %lu Hz x %.1f us (%.1f%% duty, limit %.1f us) | "
                "%.2f A peak, %.0f mA average per LED",
                spinMode ? "spin" : "beacon", (unsigned long)pulseHz,
                duty * 1e6f / pulseHz, duty * 100, ledMaxPulseUs(CIRCUIT, pulseHz),
                amps, amps * duty * 1000);
  if (spinMode) {
    Serial.printf(" while lit | period %lu ms, beam %lu%%",
                  (unsigned long)spinPeriodMs, (unsigned long)beamPercent);
  }
  Serial.println();
}

// Read a number and check its range; leaves `out` alone if it is not usable.
bool readNumber(const String &text, float lo, float hi, float &out) {
  char *end;
  float v = strtof(text.c_str(), &end);
  if (end == text.c_str() || !(v >= lo && v <= hi)) {
    Serial.printf("Expected a number from %g to %g.\n", lo, hi);
    return false;
  }
  out = v;
  return true;
}

void handleCommand(String line) {
  line.trim();
  line.toLowerCase();
  if (line.isEmpty()) return;
  int gap = line.indexOf(' ');
  String name = gap < 0 ? line : line.substring(0, gap);
  String arg  = gap < 0 ? String() : line.substring(gap + 1);
  float v;

  if (name == "rate") {
    if (!readNumber(arg, MIN_PULSE_HZ, MAX_PULSE_HZ, v)) return;
    pulseHz = (uint32_t)v;
    applyPulse();
  } else if (name == "width") {
    if (!readNumber(arg, MIN_PULSE_US, LED_MAX_PULSE_US, v)) return;
    pulseUs = v;
    applyPulse();
  } else if (name == "period") {
    if (!readNumber(arg, 50, 60000, v)) return;
    spinPeriodMs = (uint32_t)v;
  } else if (name == "beam") {
    if (!readNumber(arg, 1, 99, v)) return;
    beamPercent = (uint32_t)v;
  } else if (name == "beacon") {
    spinMode = false;
  } else if (name == "spin") {
    spinMode = true;
  } else if (name != "status") {
    Serial.println("Commands: rate, width, beacon, spin, period, beam, status");
    return;
  }
  printStatus();
}

void readSerial() {
  static String line;
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n' || c == '\r') {
      handleCommand(line);
      line = "";
    } else if (line.length() < 40) {
      line += c;
    }
  }
}

void setup() {
  Serial.begin(115200);
  if (!ledcAttach(IR_PIN, pulseHz, bitsFor(pulseHz))) {
    Serial.println("Could not start the pulse timer; the LED is off.");
    return;
  }
  // Strongest pin drive: charges the MOSFET gate faster, so pulses have sharper
  // edges. The 100 ohm gate resistor keeps the pin below its 40 mA rating.
  gpio_set_drive_capability((gpio_num_t)IR_PIN, GPIO_DRIVE_CAP_3);
  applyPulse();
  printStatus();
}

void loop() {
  readSerial();

  // The timer hardware makes the pulses. Here we only switch the beam on and
  // off, reading the phase from the clock so that timing errors never add up.
  bool wantLit = true;
  if (spinMode) {
    uint64_t period = spinPeriodMs * 1000ULL;
    wantLit = esp_timer_get_time() % period < period * beamPercent / 100;
  }
  if (wantLit != lit) setLit(wantLit);
}
