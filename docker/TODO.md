# Scribit Vertical Plotter - Integration Notes

## Raspberry Pi MQTT Server Setup

Setting up an MQTT server on a Raspberry Pi to communicate with the Scribit plotter is straightforward and Python is an excellent choice given the relatively low data rates involved.

### Recommended Setup:

1. **Mosquitto MQTT Broker**:
   ```bash
   sudo apt update
   sudo apt install -y mosquitto mosquitto-clients
   sudo systemctl enable mosquitto.service
   ```

2. **Configure Mosquitto** (edit `/etc/mosquitto/mosquitto.conf`):
   ```
   listener 1883
   listener 8883
   
   # For SSL/TLS
   certfile /etc/mosquitto/certs/server.crt
   keyfile /etc/mosquitto/certs/server.key
   
   # Authentication
   password_file /etc/mosquitto/passwd
   allow_anonymous false
   ```

3. **Create user credentials**:
   ```bash
   sudo mosquitto_passwd -c /etc/mosquitto/passwd scribit
   ```

4. **Generate self-signed certificates** (for SSL/TLS):
   ```bash
   mkdir -p /etc/mosquitto/certs
   cd /etc/mosquitto/certs
   
   # Generate CA key and certificate
   openssl genrsa -out ca.key 2048
   openssl req -new -x509 -days 3650 -key ca.key -out ca.crt
   
   # Generate server key and certificate
   openssl genrsa -out server.key 2048
   openssl req -new -key server.key -out server.csr
   openssl x509 -req -days 3650 -in server.csr -CA ca.crt -CAkey ca.key -CAcreateserial -out server.crt
   ```

5. **Install Python dependencies**:
   ```bash
   pip install paho-mqtt flask numpy pillow gcode-converter
   ```

### Why Python is Suitable:

1. **Performance Considerations**:
   - MQTT messages for the Scribit are small and infrequent
   - The Mosquitto broker handles the MQTT traffic efficiently
   - Python only needs to handle application logic and calibration processing
   - A Raspberry Pi has more than enough processing power for this task

2. **Development Benefits**:
   - Faster development cycle with Python
   - Excellent libraries for both MQTT and data processing
   - Easy to modify and extend functionality 
   - Simple to add web-based control interface

### Example Raspberry Pi Server Implementation:

```python
#!/usr/bin/env python3
import os
import json
import numpy as np
from flask import Flask, request, jsonify, render_template, send_from_directory
import paho.mqtt.client as mqtt
import ssl
import threading
import time
from PIL import Image

# Flask app for web interface
app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = 'uploads'
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# MQTT Configuration
mqtt_broker = "localhost"
mqtt_port = 8883
mqtt_user = "scribit"
mqtt_password = "scribit"

# In-memory device registry
connected_devices = {}

# MQTT client for the server
server_mqtt = mqtt.Client()
server_mqtt.username_pw_set(mqtt_user, mqtt_password)

# Sample calibration data (replace with actual algorithm)
def process_calibration_data(angles, wall_id):
    """
    Process IMU angles to determine device position
    Returns G-code commands for proper positioning
    """
    # This is a placeholder - implement your actual calibration algorithm
    # based on the IMU data collected during calibration
    x_offset = angles[0] * 0.5  # Example calculation
    y_offset = angles[1] * 0.5  # Example calculation
    
    # Return position setting command followed by move command
    return f"G92 X{x_offset} Y{y_offset}; G1 X0 Y0 F1000"

# MQTT callbacks
def on_connect(client, userdata, flags, rc):
    print(f"Connected to MQTT broker with result code {rc}")
    # Subscribe to device discovery
    client.subscribe("tin/+/status")

def on_message(client, userdata, msg):
    topic = msg.topic
    payload = msg.payload.decode()
    print(f"Received: {topic} - {payload}")
    
    # Extract device ID from topic
    parts = topic.split('/')
    if len(parts) >= 2:
        device_id = parts[1]
        
        # If this is a status message, register the device
        if topic.endswith('/status'):
            if device_id not in connected_devices:
                connected_devices[device_id] = {
                    'last_seen': time.time(),
                    'status': 'online'
                }
                print(f"New device registered: {device_id}")
            else:
                connected_devices[device_id]['last_seen'] = time.time()
                
            # Send a response to the status request
            response_topic = f"tout/{device_id}/idle"
            client.publish(response_topic, json.dumps({'RSSI': -65, 'Temp': 25.5}))

# Setup MQTT client
server_mqtt.on_connect = on_connect
server_mqtt.on_message = on_message

# For SSL/TLS
server_mqtt.tls_set(
    ca_certs="/etc/mosquitto/certs/ca.crt",
    certfile="/etc/mosquitto/certs/server.crt",
    keyfile="/etc/mosquitto/certs/server.key",
    cert_reqs=ssl.CERT_REQUIRED
)

# Connect to broker
server_mqtt.connect(mqtt_broker, mqtt_port, 60)
server_mqtt.loop_start()

# Calibration endpoint
@app.route('/api/calibration', methods=['POST'])
def calibration_endpoint():
    data = request.json
    if not data or 'angles' not in data or 'wall_id' not in data or 'device_id' not in data:
        return jsonify({'error': 'Missing required data'}), 400
    
    # Process calibration data
    result = process_calibration_data(data['angles'], data['wall_id'])
    
    # Return GCODE commands
    return jsonify({'commands': result})

# File serving endpoint for calibration GCODE
@app.route('/calibration.gcode')
def serve_calibration_gcode():
    # This is the calibration GCODE that devices will download
    return send_from_directory('gcode_files', 'calibration.gcode')

# Serve uploaded GCODE files
@app.route('/uploads/<path:filename>')
def serve_upload(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

# Web interface routes
@app.route('/')
def index():
    return render_template('index.html', devices=connected_devices)

@app.route('/device/<device_id>')
def device_control(device_id):
    if device_id not in connected_devices:
        return "Device not found", 404
    return render_template('device.html', device_id=device_id, device=connected_devices[device_id])

@app.route('/api/send_command', methods=['POST'])
def send_command():
    data = request.json
    if not data or 'device_id' not in data or 'command' not in data or 'payload' not in data:
        return jsonify({'error': 'Missing required data'}), 400
    
    device_id = data['device_id']
    command = data['command']
    payload = data['payload']
    
    # Send command to device
    topic = f"tin/{device_id}/{command}"
    server_mqtt.publish(topic, payload)
    
    return jsonify({'status': 'success', 'message': f'Command {command} sent to {device_id}'})

@app.route('/api/upload', methods=['POST'])
def upload_file():
    if 'file' not in request.files:
        return jsonify({'error': 'No file part'}), 400
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No selected file'}), 400
    
    # Save the uploaded file
    filename = os.path.join(app.config['UPLOAD_FOLDER'], file.filename)
    file.save(filename)
    
    # Return the URL that can be used to access this file
    file_url = request.host_url + 'uploads/' + file.filename
    return jsonify({'status': 'success', 'file_url': file_url})

# Run the application
if __name__ == '__main__':
    # Make sure the calibration GCODE file exists
    os.makedirs('gcode_files', exist_ok=True)
    with open('gcode_files/calibration.gcode', 'w') as f:
        f.write("""M17
M92 X29.6 Y-29.6
G4 P50
G91
M400
G4 P1000
M777
G4 P1000
M400
G1 F1000
G1 Y-150
G4 P1000
M777
G4 P1000
M400
G1 X-150
G4 P1000
M777
G4 P1000
M400
G1 Y150
G4 P1000
M777
G4 P1000
M400
G1 X150
M400
G4 P4000
G90
M18""")
    
    # Start Flask app
    app.run(host='0.0.0.0', port=5000, debug=True)
```

This implementation provides:
1. An MQTT server interface that listens for device connections
2. A Flask web interface for controlling devices
3. Endpoints for calibration data processing
4. File serving for GCODE files
5. A command API to send instructions to devices

You would need to create HTML templates in a `templates` folder for the web interface pages.

## MQTT Message Types

The Scribit firmware supports the following MQTT message types:

1. `NONE` - Default/uninitialized message
2. `PRINT` - Start printing job
3. `STATUSREQ` - Request device status 
4. `RESET` - Reset device
5. `ERASE` - Erase operation
6. `UPDATE` - Update firmware
7. `PAUSE` - Pause current operation
8. `SETCONFIG` - Set device configuration (WiFi)
9. `MANUALMOVE` - Manual movement commands
10. `GCODE` - Direct GCODE commands (debug only)
11. `CALIBRATION` - Run calibration procedure

## Message Payload Formats

- **Print/Erase**: `"target;sendOnStopCommand"`
  - Example: URL to the file to print/erase followed by a command to execute when finished

- **Update**: `"DEV:url"`
  - Where DEV is one of: ESP (main processor), SAM (companion processor), or SPI (SPIFFS filesystem)

- **Reset**: `"Y"` for hard reset, anything else for soft reset

- **Pause**: `"Y"` to pause, anything else to resume

- **WiFi Config**: JSON format containing SSID and password
  - Empty payload resets WiFi configuration

- **Manual Move**: Contains GCODE string to execute manually

- **Calibration**: `"G1 commands;wallID"`
  - Contains move commands and wall ID for calibration

## MQTT Topic Structure

- Input topics: `tin/XXXXXXXXXXXX/command`
- Output topics: `tout/XXXXXXXXXXXX/response`

Where XXXXXXXXXXXX is the device ID (6 bytes in hex format)

## Calibration Process

The calibration process works as follows:

1. Device receives a calibration command via MQTT
2. Downloads a standard calibration GCODE file from server URL
3. Executes the calibration pattern (a square movement with IMU readings at each corner)
4. Collects IMU angle data during the pattern
5. Sends data to server for processing
6. Server calculates correct position and returns GCODE commands
7. Device applies these commands to set its position correctly

## Sample Python Implementation

```python
import paho.mqtt.client as mqtt
import ssl
import json
import time

class ScribitClient:
    def __init__(self, device_id, broker="mqtt.scribit.design", port=8883):
        # Format device ID as used in topic strings
        self.device_id = device_id  # Expected format: 6 bytes like [01,02,03,04,05,06]
        
        # MQTT client setup
        self.client = mqtt.Client()
        self.client.username_pw_set("scribit", "scribit")  # From SIMQTT.cpp credentials
        self.client.on_message = self.on_message
        self.client.on_connect = self.on_connect
        
        # SSL setup
        self.client.tls_set(certfile=None, cert_reqs=ssl.CERT_REQUIRED)
        
        # Topics
        self.topic_base = f"scribit/{device_id[0]:02x}{device_id[1]:02x}{device_id[2]:02x}/{device_id[3]:02x}{device_id[4]:02x}{device_id[5]:02x}"
        
        # Connect
        self.client.connect(broker, port)
        self.client.loop_start()
    
    def on_connect(self, client, userdata, flags, rc):
        print(f"Connected with result code {rc}")
        # Subscribe to all topics for this device
        self.client.subscribe(f"{self.topic_base}/in/#")
    
    def on_message(self, client, userdata, msg):
        print(f"Received message: {msg.topic} {str(msg.payload)}")
        # Process incoming messages
    
    # Command implementations
    def send_print(self, file_url, on_complete_command=""):
        """Start printing a file"""
        payload = f"{file_url};{on_complete_command}"
        self.client.publish(f"{self.topic_base}/in/print", payload)
    
    def send_status_request(self, smart_config=None):
        """Request device status"""
        payload = ""
        if smart_config:
            # JSON format for smart config
            payload = json.dumps(smart_config)
        self.client.publish(f"{self.topic_base}/in/status", payload)
    
    def send_reset(self, hard_reset=False):
        """Reset the device"""
        payload = "Y" if hard_reset else "N"
        self.client.publish(f"{self.topic_base}/in/reset", payload)
    
    def send_erase(self, file_url, on_complete_command=""):
        """Erase operation"""
        payload = f"{file_url};{on_complete_command}"
        self.client.publish(f"{self.topic_base}/in/erase", payload)
    
    def send_update(self, device_type, url):
        """Update firmware
        device_type: "ESP", "SAM", or "SPI"
        """
        payload = f"{device_type}:{url}"
        self.client.publish(f"{self.topic_base}/in/update", payload)
    
    def send_pause(self, pause=True):
        """Pause/resume operation"""
        payload = "Y" if pause else "N"
        self.client.publish(f"{self.topic_base}/in/pause", payload)
    
    def send_wifi_config(self, ssid, password):
        """Configure WiFi settings"""
        payload = json.dumps({"ssid": ssid, "pass": password})
        self.client.publish(f"{self.topic_base}/in/wifiConfig", payload)
    
    def send_manual_move(self, gcode):
        """Send manual movement commands using G-code"""
        self.client.publish(f"{self.topic_base}/in/manualMove", gcode)
    
    def send_calibration(self, gcode_commands, wall_id):
        """Run calibration procedure"""
        payload = f"{gcode_commands};{wall_id}"
        self.client.publish(f"{self.topic_base}/in/calibration", payload)
    
    def close(self):
        """Close the MQTT connection"""
        self.client.loop_stop()
        self.client.disconnect()


# Example usage
if __name__ == "__main__":
    # Example device ID (needs to be replaced with actual device ID)
    device_id = [0x01, 0x02, 0x03, 0x04, 0x05, 0x06]
    
    # Create client
    client = ScribitClient(device_id)
    
    # Example commands
    client.send_status_request()
    
    # Wait for incoming messages
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        client.close()
```

## Server-Side Requirements for Calibration

To support the calibration process, a server implementation would need:

1. A hosted copy of the calibration GCODE file that the device can download
2. An API endpoint to receive and process IMU angle data
3. Logic to calculate the correct positioning based on IMU readings
4. Ability to return appropriate GCODE commands (G92, G1) to properly position the device

## Next Steps

- Determine the actual MQTT broker address
- Identify the device ID format for your specific Scribit plotter
- Implement or configure the server-side calibration endpoint
- Test basic connectivity with status requests
- Test more complex operations like manual movement and printing