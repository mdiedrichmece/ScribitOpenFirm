# Scribit MQTT Protocol Reference

## Topic Structure

The Scribit firmware uses the following MQTT topic structure:

- **Input Topics** (for sending commands to devices):
  `tin/DEVICE_ID/COMMAND`

- **Output Topics** (for receiving responses from devices):
  `tout/DEVICE_ID/RESPONSE_TYPE`

Where:
- `DEVICE_ID` is a 12-character hexadecimal identifier (6 bytes)
- `COMMAND` is one of the supported command types
- `RESPONSE_TYPE` indicates the type of response (e.g., "idle", "printing", "error")

## Command Types

The firmware supports the following command types:

| Command | Description | Payload Format | Example |
|---------|-------------|----------------|---------|
| `print` | Start printing a file | `"target;sendOnStopCommand"` | `"https://example.com/file.gcode;G1 X0 Y0"` |
| `status` | Request device status | Optional smart config JSON | `{"ps":true,"sc":true}` or empty |
| `reset` | Reset the device | `"Y"` for hard reset, anything else for soft reset | `"Y"` |
| `erase` | Erase operation | `"target;sendOnStopCommand"` | `"https://example.com/file.gcode;G1 X0 Y0"` |
| `update` | Update firmware | `"DEV:url"` where DEV is ESP, SAM, or SPI | `"ESP:https://example.com/firmware.bin"` |
| `pause` | Pause/resume operation | `"Y"` to pause, anything else to resume | `"Y"` |
| `wifiConfig` | Configure WiFi settings | JSON with SSID and password | `{"ssid":"MyNetwork","pass":"password123"}` |
| `manualMove` | Manual movement commands | GCODE string | `"G1 X10 Y10 F1000"` |
| `calibration` | Run calibration procedure | `"G1 commands;wallID"` | `"G1 X0 Y0;1"` |
| `GCODE` | Direct GCODE command (debug only) | GCODE string | `"M105"` |

## Response Types

The device can send responses on these output topics:

| Response Topic | Format | Example |
|----------------|--------|---------|
| `tout/DEVICE_ID/error` | `{ "Code": code, "Description": "message" }` | `{ "Code": 1, "Description": "Unable to print" }` |
| `tout/DEVICE_ID/debug` | `"tag: message"` | `"SIMQTT: Connected to broker"` |
| `tout/DEVICE_ID/printing` | `{ "ET": elapsed_time, "Paused": paused_status }` | `{ "ET": 120, "Paused": "0" }` |
| `tout/DEVICE_ID/erasing` | `{ "ET": elapsed_time, "Paused": paused_status }` | `{ "ET": 120, "Paused": "0" }` |
| `tout/DEVICE_ID/idle` | `{ "RSSI": signal_strength, "Temp": temperature }` | `{ "RSSI": -65, "Temp": 25.5 }` |
| `tout/DEVICE_ID/success` | `{ "Op": "operation" }` | `{ "Op": "calibration" }` |
| `tout/DEVICE_ID/boot` | `{ "SAM": version, "ESP": version, "SPI": version, "RSSI": signal_strength }` | `{ "SAM": 102, "ESP": 101, "SPI": 100, "RSSI": -70 }` |

## Special Topics

Some topics have specific behavior:

- `calibration` - Starts the calibration procedure, processes IMU data, and returns positioning commands
- `wifiConfig` - Can reset configuration if payload is empty
- `update` - Expects different target devices: ESP (main processor), SAM (companion processor), SPI (SPIFFS filesystem)

## State Machine

The device operates as a state machine with the following states:

- `SI_BOOT` - Initial boot state
- `SI_IDLE` - Ready for commands
- `SI_PRINTING` - Printing a file
- `SI_ERASING` - Erasing operation
- `SI_CALIBRATING` - Running calibration
- `SI_MANUAL` - Manual movement mode
- `SI_DISCONNECTED` - Lost connection
- `SI_ERROR` - Error state

## Calibration Process

The calibration procedure follows these steps:

1. Device receives a calibration command with wall ID
2. Downloads calibration GCODE from a URL
3. Executes the GCODE, collecting IMU data during movement
4. Sends IMU data to the server for processing
5. Server calculates proper positioning based on this data
6. Server returns GCODE commands to set correct device position
7. Device applies these commands

## Security

The MQTT communication uses SSL/TLS on port 8883 with a hardcoded Let's Encrypt Authority X3 certificate in the firmware.

## Implementation Notes

- Firmware has buffer limits for messages (`SIMQTTMESSAGE_MAX_LEN` and `SI_MQTT_MAX_PAYLOAD_LEN`)
- Messages that exceed these limits may be split or rejected
- The device maintains a buffer of received messages and processes them sequentially