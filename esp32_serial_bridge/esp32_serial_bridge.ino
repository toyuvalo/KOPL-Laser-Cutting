/*
 * ESP32 Serial Bridge for GRBL CNC
 * GPIO 25 (TX) -> CNC RX (Pin 5)
 * CNC TX (Pin 6) -> 1K -> GPIO 26 (RX) -> 2.2K -> GND
 *
 * Uses uart_set_line_inverse to test if CNC expects inverted TX
 */

#include "driver/uart.h"

#define CNC_RX 26
#define CNC_TX 25
#define BAUD 115200

HardwareSerial CNCSerial(2);

void setup() {
  pinMode(CNC_TX, OUTPUT);
  digitalWrite(CNC_TX, HIGH);

  Serial.begin(BAUD);
  delay(2000);

  CNCSerial.begin(BAUD, SERIAL_8N1, CNC_RX, CNC_TX);

  // Try inverting TX signal
  // uart_set_line_inverse(UART_NUM_2, UART_SIGNAL_TXD_INV);

  Serial.println("[ESP32 Serial Bridge Ready - Normal TX]");
}

void loop() {
  while (Serial.available()) {
    int b = Serial.read();
    CNCSerial.write(b);
    // Debug: echo what we're sending to PC
    // Serial.print("[TX:");
    // Serial.print(b, HEX);
    // Serial.print("]");
  }

  while (CNCSerial.available()) {
    int b = CNCSerial.read();
    Serial.write(b);
  }
}
