void setup() {
  // initialize serial communication at 115200 bits per second:
  Serial.begin(115200);
}

// this function takes 50 data points and return the minimum value.
// min val because the higher the voltage, the lower the signal strength
int getMaxIR() { 
  int minVal = 4095;
  for (int i=0; i<50; i++){
    int currentRead = analogRead(34);
    if(currentRead<minVal){
      minVal = currentRead;
    }
  }
  return minVal;
}

void loop() {
  Serial.println(getMaxIR());
  delay(100); 
}
