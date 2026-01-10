/*
 * This code for Arduino IDE 2 for ESP32, makes a performance test reading analog values.
 * This, efectively, can tell us how ADC behave and the maximum sample speed we can obtain.
 Reference: https://github.com/silderan/esp32_analog_read_speed/blob/main/adc_read_speed.ino
 After the testing, we found that the sampling rate is ~25 kHz, 
 which is not enough for a 10 kHz 10% duty cycle pulsing LED. 
 */

#define ADC_INPUT_PIN   (32)
#define AVERAGE_UTIME   (1000000)

void setup()
{
  Serial.begin(115200);
  analogReadResolution(12);
}

void loop()
{
  uint32_t sTime = micros() + AVERAGE_UTIME;
  uint32_t reads = 0;

  uint32_t initTime = micros();
  while( sTime > micros() )
  {
    analogRead(ADC_INPUT_PIN);
    reads++;
  }
  uint32_t readTime = micros() - initTime;

  Serial.printf("Total analog reads       : %d values.\n", reads);
  Serial.printf("Full read time           : %f seconds.\n", readTime/1000000.0);
  Serial.printf("Average single read time : %f micro seconds per read.\n", readTime/float(reads));
  Serial.printf("Maximum sample rate      : %d sps (samples-per-second).\n", int(float(reads)/readTime*1000000));
  Serial.println("- - - -");
}