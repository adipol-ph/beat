/*
  AnalogReadSerial

  Reads an analog input on a pin, prints the result to the Serial Monitor.
*/

// the setup routine runs once when you press reset:
void setup() {
  // initialize serial communication at 115200 bits per second:
  Serial.begin(115200);
}

// the loop routine runs over and over again forever:
void loop() {
  // read the input on analog pin 0:
  int sensorValue = analogRead(34);
  Serial.println(sensorValue);
}
