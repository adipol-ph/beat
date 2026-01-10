const int IR_PIN = 14;
const int PWM_CH = 0;
const int PWM_FREQ = 10000;
const int PWM_RES = 8;

void setup(){
  Serial.begin(115200);
  pinMode(IR_PIN, OUTPUT);
  analogWriteResolution(IR_PIN, PWM_RES);
  analogWriteFrequency(IR_PIN, PWM_FREQ);
  analogWrite(IR_PIN, 25); //10% duty cycle
}

void loop() {
  // fake the spinning pulsar signal by turning on and off the LED
  analogWrite(IR_PIN, 25); //10% duty cycle
  delay(200);
  analogWrite(IR_PIN, 0); //0% duty cycle
  delay(800);
}