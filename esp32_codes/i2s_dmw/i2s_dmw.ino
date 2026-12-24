#include <driver/i2s.h>

#define I2S_SAMPLE_RATE 200000 
#define ADC_INPUT ADC1_CHANNEL_6 // GPIO 34
#define BUFFER_SIZE 1024

const int numAverages = 10; //the number of data to find the average (one every 5.12 ms, so about 50 ms; more would flatten the pulse)
const unsigned long printmicrosecond = 20000; //the interval between serial print the data 
int readings[numAverages];
int readIndex = 0;
long total = 0;
unsigned long lastPlotTime = 0;

// this code is to configure the signal reading pin, necessary to achieve high sampling rate (set to 200 kHz)
// because analogRead() only does 25 kHz 
void setup_i2s_adc() {
    i2s_config_t i2s_config = {
        .mode = (i2s_mode_t)(I2S_MODE_MASTER | I2S_MODE_RX | I2S_MODE_ADC_BUILT_IN),
        .sample_rate = I2S_SAMPLE_RATE,
        .bits_per_sample = I2S_BITS_PER_SAMPLE_16BIT,
        .channel_format = I2S_CHANNEL_FMT_ONLY_RIGHT,
        .communication_format = I2S_COMM_FORMAT_I2S_MSB,
        .intr_alloc_flags = ESP_INTR_FLAG_LEVEL1,
        .dma_buf_count = 2,
        .dma_buf_len = BUFFER_SIZE,
        .use_apll = false
    };
    i2s_driver_install(I2S_NUM_0, &i2s_config, 0, NULL);
    i2s_set_adc_mode(ADC_UNIT_1, ADC_INPUT);
    i2s_adc_enable(I2S_NUM_0);
}

void setup() {
    Serial.begin(115200);
    setup_i2s_adc();
    // initialize the reading array to be all zero
    for (int i = 0; i < numAverages; i++) readings[i] = 0;
}

void loop() {
    uint16_t buffer[BUFFER_SIZE];
    size_t bytes_read;
    
    // I2S Read is "blocking" - it waits here until the buffer is full
    i2s_read(I2S_NUM_0, &buffer, sizeof(buffer), &bytes_read, portMAX_DELAY);
    
    int num_samples = bytes_read / 2;
    uint16_t min_val = 4095;

    // this code finds the minimum value (or maximum signal) within x data poitns 
    for (int i = 0; i < num_samples; i++) {
        uint16_t val = buffer[i] & 0xFFF;
        if (val < min_val) min_val = val;
    }

    // Update Rolling Average
    total = total - readings[readIndex];
    readings[readIndex] = min_val;
    total = total + readings[readIndex];
    readIndex = (readIndex + 1) % numAverages;

    // Only print to Serial Plotter every some ms
    unsigned long now = micros();
    if (now - lastPlotTime > printmicrosecond) {
        lastPlotTime = now;
        float finalVal = (4095 - (total / numAverages));
        // we convert the signal into voltage unit
        finalVal = finalVal/4095*3.3;
        // we also send the current time in microsecond
        Serial.print(now);
        Serial.print(",");
        Serial.println(finalVal);
    }
}