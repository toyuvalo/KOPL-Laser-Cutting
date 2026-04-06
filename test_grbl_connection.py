#!/usr/bin/env python3
"""
GRBL Connection Test via ESP32 Serial Bridge
ESP32 USB -> UART2 (GPIO16 RX / GPIO17 TX) -> CNC Woodpecker 3.4 offline port
"""

import serial
import time
import sys

PORT = "/dev/tty.usbserial-3120"  # ESP32 USB serial
BAUD = 115200
TIMEOUT = 2

def main():
    print(f"Connecting to {PORT} at {BAUD} baud...")
    try:
        ser = serial.Serial(PORT, BAUD, timeout=TIMEOUT)
    except serial.SerialException as e:
        print(f"ERROR: Could not open {PORT}: {e}")
        sys.exit(1)

    # Wait for ESP32 + GRBL to initialize after serial open (DTR reset)
    time.sleep(2)

    # Flush any startup messages
    startup = ser.read(ser.in_waiting or 1)
    if startup:
        print(f"Startup: {startup.decode('utf-8', errors='replace').strip()}")

    # Send soft reset to GRBL (Ctrl+X)
    print("\nSending soft reset (Ctrl+X)...")
    ser.write(b'\x18')
    time.sleep(1)

    # Read GRBL welcome message
    while ser.in_waiting:
        line = ser.readline().decode('utf-8', errors='replace').strip()
        if line:
            print(f"  GRBL: {line}")

    # Send status query
    print("\nSending status query '?'...")
    ser.write(b'?')
    time.sleep(0.5)

    response = b''
    end_time = time.time() + TIMEOUT
    while time.time() < end_time:
        if ser.in_waiting:
            chunk = ser.read(ser.in_waiting)
            response += chunk
            # Look for complete status response
            if b'>' in response:
                break
        time.sleep(0.05)

    if response:
        decoded = response.decode('utf-8', errors='replace').strip()
        print(f"  Response: {decoded}")
        if '<' in decoded and '>' in decoded:
            print("\n  CONNECTION VERIFIED - GRBL is responding!")
        else:
            print("\n  Got data but not a valid GRBL status response.")
            print("  Check ESP32 bridge firmware and wiring.")
    else:
        print("  No response received.")
        print("\n  Troubleshooting:")
        print("  1. Is bridge firmware flashed to the ESP32?")
        print("  2. Check wiring: ESP32 GPIO16(RX) -> CNC TX, GPIO17(TX) -> CNC RX")
        print("  3. Check baud rate matches ($110 on GRBL)")
        print("  4. Is the CNC powered on (24V)?")

    # Send $I for firmware info
    print("\nSending '$I' for firmware info...")
    ser.write(b'$I\n')
    time.sleep(0.5)
    while ser.in_waiting:
        line = ser.readline().decode('utf-8', errors='replace').strip()
        if line:
            print(f"  GRBL: {line}")

    ser.close()
    print("\nDone.")

if __name__ == "__main__":
    main()
