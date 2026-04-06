#!/usr/bin/env python3
"""
GRBL Serial Bridge via ESP32
ESP32 TX (GPIO17) -> CNC RX (Pin 5)
CNC TX (Pin 6) -> 1K -> ESP32 RX (GPIO16) -> 2.2K -> GND
Common GND: ESP32 GND -> CNC Pin 3
"""

import serial
import time
import sys
import re

PORT = "/dev/tty.usbserial-3120"
BAUD = 115200


def connect():
    """Open serial with DTR/RTS disabled to prevent ESP32 reset."""
    ser = serial.Serial()
    ser.port = PORT
    ser.baudrate = BAUD
    ser.timeout = 1
    ser.dsrdtr = False
    ser.rtscts = False
    ser.dtr = False
    ser.rts = False
    ser.open()
    ser.dtr = False
    ser.rts = False
    return ser


def flush_and_wait(ser, wait=3):
    """Wait for GRBL/ESP32 boot, flush startup messages."""
    time.sleep(wait)
    startup = b''
    while ser.in_waiting:
        startup += ser.read(ser.in_waiting)
        time.sleep(0.1)
    if startup:
        print(f"Boot: {startup.decode('utf-8', errors='replace').strip()}")
    # Wake GRBL with empty lines
    ser.write(b'\n\n')
    time.sleep(0.5)
    while ser.in_waiting:
        ser.read(ser.in_waiting)


def send_command(ser, cmd, timeout=2):
    """Send a command and wait for ok/error response."""
    ser.reset_input_buffer()
    ser.write((cmd.strip() + '\n').encode())

    lines = []
    end_time = time.time() + timeout
    while time.time() < end_time:
        if ser.in_waiting:
            line = ser.readline().decode('utf-8', errors='replace').strip()
            if line:
                lines.append(line)
                if line.startswith('ok') or line.startswith('error'):
                    break
        time.sleep(0.01)
    return lines


def get_status(ser, timeout=1):
    """Send ? and parse <Status|WPos:x,y,z|...> response."""
    ser.reset_input_buffer()
    ser.write(b'?')

    response = b''
    end_time = time.time() + timeout
    while time.time() < end_time:
        if ser.in_waiting:
            response += ser.read(ser.in_waiting)
            if b'>' in response:
                break
        time.sleep(0.01)

    decoded = response.decode('utf-8', errors='replace').strip()
    # Extract the <...> status string
    match = re.search(r'<[^>]+>', decoded)
    if match:
        return match.group(0)
    return decoded if decoded else None


def jog(ser, axis, distance, feed=500):
    """Send jog command: $J=G91 G21 <axis><distance> F<feed>"""
    cmd = f'$J=G91 G21 {axis}{distance} F{feed}'
    print(f"Jog: {cmd}")
    lines = send_command(ser, cmd)
    for line in lines:
        print(f"  GRBL: {line}")
    return lines


def main():
    print(f"Connecting to ESP32 bridge at {PORT}...")
    ser = connect()
    print("Waiting for GRBL boot (3s)...")
    flush_and_wait(ser, wait=3)

    # Test 1: Status query
    print("\n--- Status Query ---")
    status = get_status(ser)
    if status:
        print(f"  Status: {status}")
        if '<' in status:
            print("  CONNECTION VERIFIED!")
    else:
        print("  No status response.")
        print("  Check: CNC 24V power on? Wiring correct?")
        ser.close()
        sys.exit(1)

    # Test 2: Get GRBL settings
    print("\n--- GRBL Info ---")
    lines = send_command(ser, '$I')
    for line in lines:
        print(f"  {line}")

    # Test 3: Jog test
    print("\n--- Jog Test ---")
    print("Jogging X +5mm...")
    jog(ser, 'X', 5, feed=500)
    time.sleep(1)

    status = get_status(ser)
    print(f"  Status after jog: {status}")

    print("\nJogging X -5mm (return)...")
    jog(ser, 'X', -5, feed=500)
    time.sleep(1)

    status = get_status(ser)
    print(f"  Status after return: {status}")

    ser.close()
    print("\nDone.")


if __name__ == "__main__":
    main()
