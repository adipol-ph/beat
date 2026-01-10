# this code test data reading from esp32 using pyserial, and plot on a matplotlib?
import serial
import json
import time

# Connect to Arduino
arduino = serial.Serial('/dev/ttyUSB1', 115200, timeout=2)
time.sleep(2)  # Wait for Arduino reset

t0 = time.perf_counter()

try:
    while True:
        # Read JSON data from Arduino
        signal = arduino.readline().decode('utf-8').strip()
        signal = float(signal)
        t = time.perf_counter() - t0
        print(f"{signal:.2f} V; {t:.2f} s")
            
                
except KeyboardInterrupt:
    print("Monitoring stopped")
finally:
    arduino.close()