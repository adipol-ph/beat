/*
 * BEAT infrared receiver
 *
 * Reads the phototransistor (GPIO 34, see circuit/) 200,000 times a second and
 * picks out the light that flashes at the emitter's rate, so that it works in a
 * lit room. Replaces i2s_dmw, which is kept as a simpler fallback.
 *
 * Sends about 50 lines a second at 115200 baud, for the BEAT app:
 *   microseconds, signal (V), average level at the pin (V)
 */
#include <driver/i2s.h>
#include "lock_in.h"

// Must be the same as pulseHz in ir_emitter.ino.
const float FLASH_HZ = 275;
// Mains frequency where BEAT is used: 50 or 60. With 60, make both rates 330.
const float MAINS_HZ = 50;

const i2s_port_t ADC_I2S = I2S_NUM_0;
const int SAMPLE_HZ = 200000;     // asked for
const float REAL_SAMPLE_HZ = 198440;  // what the ESP32's clock dividers make of it (measured)

// The ADC delivers samples in blocks, and each block disturbs the reading slightly.
// With exactly 4 blocks to a result, that repeats at a multiple of the mains frequency,
// where the lock-in cancels it. Otherwise it makes a ripple that looks like a pulsar.
const int STEP_SAMPLES  = LockIn::stepSamplesFor(REAL_SAMPLE_HZ, MAINS_HZ);
const int BLOCK_SAMPLES = STEP_SAMPLES * LockIn::STEPS_PER_RESULT / 4;

uint16_t buffer[1024];  // the largest block the ADC allows
LockIn lockIn;
float sampleHz;

// Read the ADC through I2S, because analogRead() only manages 25,000 a second.
void setupAdc() {
  i2s_config_t config = {
    .mode = (i2s_mode_t)(I2S_MODE_MASTER | I2S_MODE_RX | I2S_MODE_ADC_BUILT_IN),
    .sample_rate = SAMPLE_HZ,
    .bits_per_sample = I2S_BITS_PER_SAMPLE_16BIT,
    .channel_format = I2S_CHANNEL_FMT_ONLY_RIGHT,
    .communication_format = I2S_COMM_FORMAT_I2S_MSB,
    .intr_alloc_flags = ESP_INTR_FLAG_LEVEL1,
    .dma_buf_count = 8,   // 40 ms in reserve, so no samples are lost while sending
    .dma_buf_len = BLOCK_SAMPLES,
    .use_apll = false
  };
  i2s_driver_install(ADC_I2S, &config, 0, NULL);
  i2s_set_adc_mode(ADC_UNIT_1, ADC1_CHANNEL_6);  // GPIO 34
  i2s_adc_enable(ADC_I2S);
}

// Wait for the next samples; returns how many there are.
int readSamples() {
  size_t bytes = 0;
  i2s_read(ADC_I2S, buffer, BLOCK_SAMPLES * sizeof(buffer[0]), &bytes, portMAX_DELAY);
  return bytes / sizeof(buffer[0]);
}

// The lock-in needs the true sampling rate, which can differ from the one asked for.
float measureSampleHz() {
  for (int i = 0; i < 20; i++) readSamples();  // let it settle and empty the reserve
  uint32_t start = micros();
  uint32_t count = 0;
  while (count < SAMPLE_HZ / 2) count += readSamples();
  return count * 1e6f / (micros() - start);
}

void setup() {
  Serial.begin(115200);
  setupAdc();
  sampleHz = measureSampleHz();
  Serial.printf("BEAT receiver: %.0f samples a second, listening for %.1f Hz\n", sampleHz, FLASH_HZ);
  lockIn.begin(sampleHz, FLASH_HZ, STEP_SAMPLES);
}

void loop() {
  int count = readSamples();
  uint32_t newest = micros();  // when the last of these samples was taken
  for (int i = 0; i < count; i++) {
    if (lockIn.add(buffer[i] & 0xFFF)) {  // the top 4 bits are the channel number
      uint32_t taken = newest - (uint32_t)((count - 1 - i) * 1e6f / sampleHz);
      Serial.printf("%lu,%.6f,%.3f\n", (unsigned long)taken, lockIn.signalVolts, lockIn.levelVolts);
    }
  }
}
