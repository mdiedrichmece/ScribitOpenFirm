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
import logging

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger('scribit-server')

# Flask app for web interface
app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['SECRET_KEY'] = os.environ.get('FLASK_SECRET_KEY', 'dev_key')
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# MQTT Configuration from environment
mqtt_broker = os.environ.get('MQTT_BROKER', 'localhost')
enable_ssl = os.environ.get('ENABLE_SSL', 'true').lower() == 'true'

# Select appropriate port based on SSL setting
mqtt_port_secure = int(os.environ.get('MQTT_PORT_SECURE', 8883))
mqtt_port_standard = int(os.environ.get('MQTT_PORT_STANDARD', 1883))
mqtt_port = mqtt_port_secure if enable_ssl else mqtt_port_standard

mqtt_user = os.environ.get('MQTT_USER', 'scribit')
mqtt_password = os.environ.get('MQTT_PASSWORD', 'scribit')
ssl_ca_cert = os.environ.get('SSL_CA_CERT', '/app/certs/ca.crt')
ssl_cert = os.environ.get('SSL_CERT', '/app/certs/server.crt')
ssl_key = os.environ.get('SSL_KEY', '/app/certs/server.key')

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
    logger.info(f"Connected to MQTT broker with result code {rc}")
    # Subscribe to device discovery
    client.subscribe("tin/+/status")
    
    # Subscribe to all input topics for all devices
    client.subscribe("tin/+/+")
    
    # Subscribe to all output topics from all devices
    client.subscribe("tout/+/+")

def on_message(client, userdata, msg):
    topic = msg.topic
    payload = msg.payload.decode()
    logger.debug(f"Received: {topic} - {payload}")
    
    # Extract device ID from topic
    parts = topic.split('/')
    if len(parts) >= 2:
        device_id = parts[1]
        
        # Process incoming messages based on topic
        if topic.startswith('tin/'):
            # This is an input message to a device
            if topic.endswith('/status'):
                if device_id not in connected_devices:
                    connected_devices[device_id] = {
                        'last_seen': time.time(),
                        'status': 'online'
                    }
                    logger.info(f"New device registered: {device_id}")
                else:
                    connected_devices[device_id]['last_seen'] = time.time()
                    
                # Send a response to the status request
                response_topic = f"tout/{device_id}/idle"
                client.publish(response_topic, json.dumps({'RSSI': -65, 'Temp': 25.5}))
        
        elif topic.startswith('tout/'):
            # This is an output message from a device
            if device_id in connected_devices:
                connected_devices[device_id]['last_seen'] = time.time()
                
                # Update device status based on message type
                if 'idle' in topic:
                    connected_devices[device_id]['status'] = 'idle'
                    # Parse payload for additional info
                    try:
                        data = json.loads(payload)
                        if 'RSSI' in data:
                            connected_devices[device_id]['rssi'] = data['RSSI']
                        if 'Temp' in data:
                            connected_devices[device_id]['temperature'] = data['Temp']
                    except json.JSONDecodeError:
                        pass
                
                elif 'printing' in topic:
                    connected_devices[device_id]['status'] = 'printing'
                    try:
                        data = json.loads(payload)
                        if 'ET' in data:
                            connected_devices[device_id]['elapsed_time'] = data['ET']
                        if 'Paused' in data:
                            connected_devices[device_id]['paused'] = data['Paused']
                    except json.JSONDecodeError:
                        pass
                
                elif 'erasing' in topic:
                    connected_devices[device_id]['status'] = 'erasing'
                    try:
                        data = json.loads(payload)
                        if 'ET' in data:
                            connected_devices[device_id]['elapsed_time'] = data['ET']
                        if 'Paused' in data:
                            connected_devices[device_id]['paused'] = data['Paused']
                    except json.JSONDecodeError:
                        pass
                
                elif 'error' in topic:
                    connected_devices[device_id]['status'] = 'error'
                    try:
                        data = json.loads(payload)
                        if 'Code' in data and 'Description' in data:
                            connected_devices[device_id]['error_code'] = data['Code']
                            connected_devices[device_id]['last_error'] = data['Description']
                        else:
                            connected_devices[device_id]['last_error'] = payload
                    except json.JSONDecodeError:
                        connected_devices[device_id]['last_error'] = payload
                    logger.error(f"Device {device_id} reported error: {payload}")
                
                elif 'boot' in topic:
                    try:
                        data = json.loads(payload)
                        if 'SAM' in data:
                            connected_devices[device_id]['sam_version'] = data['SAM']
                        if 'ESP' in data:
                            connected_devices[device_id]['esp_version'] = data['ESP']
                        if 'SPI' in data:
                            connected_devices[device_id]['spi_version'] = data['SPI']
                        if 'RSSI' in data:
                            connected_devices[device_id]['rssi'] = data['RSSI']
                    except json.JSONDecodeError:
                        pass
                
                elif 'success' in topic:
                    try:
                        data = json.loads(payload)
                        if 'Op' in data:
                            connected_devices[device_id]['last_operation'] = data['Op']
                            logger.info(f"Device {device_id} completed operation: {data['Op']}")
                    except json.JSONDecodeError:
                        pass

# Setup MQTT client
server_mqtt.on_connect = on_connect
server_mqtt.on_message = on_message

# Check if SSL/TLS files exist before using them
def setup_ssl():
    try:
        # For SSL/TLS
        if enable_ssl and os.path.exists(ssl_ca_cert) and os.path.exists(ssl_cert) and os.path.exists(ssl_key):
            server_mqtt.tls_set(
                ca_certs=ssl_ca_cert,
                certfile=ssl_cert,
                keyfile=ssl_key,
                cert_reqs=ssl.CERT_REQUIRED
            )
            logger.info("SSL/TLS configured successfully")
        else:
            logger.warning("SSL/TLS disabled or certificates not found, connecting without SSL")
    except Exception as e:
        logger.error(f"Error setting up SSL: {e}")

# Connect to MQTT broker
def connect_mqtt():
    try:
        setup_ssl()
        server_mqtt.connect(mqtt_broker, mqtt_port, 60)
        server_mqtt.loop_start()
        logger.info(f"Connected to MQTT broker at {mqtt_broker}:{mqtt_port}")
        return True
    except Exception as e:
        logger.error(f"Failed to connect to MQTT broker: {e}")
        return False

# Calibration endpoint
@app.route('/api/calibration', methods=['POST'])
def calibration_endpoint():
    data = request.json
    if not data or 'angles' not in data or 'wall_id' not in data or 'device_id' not in data:
        return jsonify({'error': 'Missing required data'}), 400
    
    logger.info(f"Processing calibration data for device {data['device_id']}")
    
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
    
    logger.info(f"Sending command {command} to device {device_id}")
    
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
    
    logger.info(f"File uploaded: {file.filename}")
    
    # Return the URL that can be used to access this file
    file_url = request.host_url + 'uploads/' + file.filename
    return jsonify({'status': 'success', 'file_url': file_url})

@app.route('/api/devices', methods=['GET'])
def get_devices():
    # Clean up devices that haven't been seen in a while (5 minutes)
    now = time.time()
    to_remove = []
    for device_id, device in connected_devices.items():
        if now - device['last_seen'] > 300:  # 5 minutes
            to_remove.append(device_id)
    
    for device_id in to_remove:
        del connected_devices[device_id]
        logger.info(f"Removed inactive device: {device_id}")
    
    return jsonify(connected_devices)

# Create default calibration GCODE file
def create_calibration_gcode():
    os.makedirs('gcode_files', exist_ok=True)
    calibration_path = 'gcode_files/calibration.gcode'
    
    if not os.path.exists(calibration_path):
        logger.info("Creating default calibration GCODE file")
        with open(calibration_path, 'w') as f:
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

# Create default HTML templates if they don't exist
def create_default_templates():
    os.makedirs('templates', exist_ok=True)
    
    # Create index.html
    index_path = 'templates/index.html'
    if not os.path.exists(index_path):
        logger.info("Creating default index.html template")
        with open(index_path, 'w') as f:
            f.write("""<!DOCTYPE html>
<html>
<head>
    <title>Scribit Control Center</title>
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <style>
        body { font-family: Arial, sans-serif; margin: 0; padding: 20px; }
        .device-card { border: 1px solid #ccc; border-radius: 5px; padding: 15px; margin: 10px 0; }
        .online { color: green; }
        .offline { color: red; }
        .error { color: orange; }
        h1 { color: #333; }
        a { color: #0066cc; text-decoration: none; }
        a:hover { text-decoration: underline; }
        .upload-form { margin: 20px 0; padding: 15px; background: #f5f5f5; border-radius: 5px; }
    </style>
</head>
<body>
    <h1>Scribit Control Center</h1>
    
    <div class="upload-form">
        <h2>Upload GCODE File</h2>
        <form id="upload-form" enctype="multipart/form-data">
            <input type="file" name="file" accept=".gcode,.GCODE" required>
            <button type="submit">Upload</button>
        </form>
        <div id="upload-result"></div>
    </div>
    
    <h2>Connected Devices</h2>
    <div id="devices-container">
        {% if devices %}
            {% for id, device in devices.items() %}
                <div class="device-card">
                    <h3><a href="/device/{{ id }}">Device {{ id }}</a></h3>
                    <p>Status: <span class="{{ device.status }}">{{ device.status }}</span></p>
                    {% if device.rssi %}
                        <p>Signal Strength: {{ device.rssi }} dBm</p>
                    {% endif %}
                    {% if device.temperature %}
                        <p>Temperature: {{ device.temperature }}°C</p>
                    {% endif %}
                    {% if device.last_error %}
                        <p>Last Error: {{ device.last_error }}</p>
                    {% endif %}
                </div>
            {% endfor %}
        {% else %}
            <p>No devices connected. Make sure your Scribit device is powered on and connected to Wi-Fi.</p>
        {% endif %}
    </div>

    <script>
        // Refresh device list every 10 seconds
        setInterval(() => {
            fetch('/api/devices')
                .then(response => response.json())
                .then(devices => {
                    const container = document.getElementById('devices-container');
                    container.innerHTML = '';
                    
                    if (Object.keys(devices).length === 0) {
                        container.innerHTML = '<p>No devices connected. Make sure your Scribit device is powered on and connected to Wi-Fi.</p>';
                        return;
                    }
                    
                    for (const [id, device] of Object.entries(devices)) {
                        const card = document.createElement('div');
                        card.className = 'device-card';
                        
                        let html = `<h3><a href="/device/${id}">Device ${id}</a></h3>`;
                        html += `<p>Status: <span class="${device.status}">${device.status}</span></p>`;
                        
                        if (device.rssi) {
                            html += `<p>Signal Strength: ${device.rssi} dBm</p>`;
                        }
                        
                        if (device.temperature) {
                            html += `<p>Temperature: ${device.temperature}°C</p>`;
                        }
                        
                        if (device.last_error) {
                            html += `<p>Last Error: ${device.last_error}</p>`;
                        }
                        
                        card.innerHTML = html;
                        container.appendChild(card);
                    }
                })
                .catch(error => console.error('Error fetching devices:', error));
        }, 10000);
        
        // Handle file upload
        document.getElementById('upload-form').addEventListener('submit', function(e) {
            e.preventDefault();
            
            const formData = new FormData(this);
            const resultDiv = document.getElementById('upload-result');
            
            resultDiv.textContent = 'Uploading...';
            
            fetch('/api/upload', {
                method: 'POST',
                body: formData
            })
            .then(response => response.json())
            .then(data => {
                if (data.status === 'success') {
                    resultDiv.innerHTML = `File uploaded successfully! URL: <a href="${data.file_url}" target="_blank">${data.file_url}</a>`;
                } else {
                    resultDiv.textContent = `Error: ${data.error}`;
                }
            })
            .catch(error => {
                resultDiv.textContent = `Error: ${error.message}`;
            });
        });
    </script>
</body>
</html>""")
    
    # Create device.html
    device_path = 'templates/device.html'
    if not os.path.exists(device_path):
        logger.info("Creating default device.html template")
        with open(device_path, 'w') as f:
            f.write("""<!DOCTYPE html>
<html>
<head>
    <title>Scribit Device Control</title>
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <style>
        body { font-family: Arial, sans-serif; margin: 0; padding: 20px; }
        .control-panel { border: 1px solid #ccc; border-radius: 5px; padding: 15px; margin: 10px 0; }
        .status { font-weight: bold; }
        .online { color: green; }
        .printing, .erasing { color: blue; }
        .error { color: red; }
        h1, h2 { color: #333; }
        .btn { 
            padding: 8px 16px; 
            margin: 5px;
            background-color: #4CAF50;
            color: white;
            border: none;
            border-radius: 4px;
            cursor: pointer;
        }
        .btn:hover { background-color: #45a049; }
        .btn-danger { background-color: #f44336; }
        .btn-danger:hover { background-color: #d32f2f; }
        .btn-warning { background-color: #ff9800; }
        .btn-warning:hover { background-color: #e68a00; }
        .control-group { margin: 15px 0; }
        input[type="text"], input[type="number"] { 
            padding: 8px; 
            margin: 5px 0;
            width: 100%;
            max-width: 300px;
        }
        #response { 
            margin-top: 20px; 
            padding: 10px; 
            background-color: #f5f5f5;
            border-radius: 5px;
            min-height: 50px;
        }
        .file-list { margin: 15px 0; }
        .file-item { 
            padding: 8px; 
            margin: 5px 0;
            background-color: #f5f5f5;
            border-radius: 4px;
            display: flex;
            justify-content: space-between;
        }
        a { color: #0066cc; text-decoration: none; }
        a:hover { text-decoration: underline; }
    </style>
</head>
<body>
    <h1>Scribit Device: {{ device_id }}</h1>
    <p><a href="/">← Back to Device List</a></p>
    
    <div class="control-panel">
        <h2>Device Status</h2>
        <p>Status: <span class="status {{ device.status }}">{{ device.status }}</span></p>
        {% if device.rssi %}
            <p>Signal Strength: {{ device.rssi }} dBm</p>
        {% endif %}
        {% if device.temperature %}
            <p>Temperature: {{ device.temperature }}°C</p>
        {% endif %}
        {% if device.elapsed_time %}
            <p>Elapsed Time: {{ device.elapsed_time }} seconds</p>
        {% endif %}
        {% if device.last_error %}
            <p>Last Error: {{ device.last_error }}</p>
        {% endif %}
    </div>
    
    <div class="control-panel">
        <h2>Print Control</h2>
        <div class="control-group">
            <label>File URL:</label>
            <input type="text" id="print-url" placeholder="https://example.com/file.gcode">
            <label>On Complete Command (optional):</label>
            <input type="text" id="on-complete" placeholder="G1 X0 Y0">
            <button class="btn" onclick="sendCommand('print')">Start Print</button>
        </div>
        
        <div class="control-group">
            <button class="btn btn-warning" onclick="sendCommand('pause', 'Y')">Pause</button>
            <button class="btn" onclick="sendCommand('pause', 'N')">Resume</button>
            <button class="btn btn-danger" onclick="sendCommand('reset')">Stop/Reset</button>
        </div>
    </div>
    
    <div class="control-panel">
        <h2>Calibration</h2>
        <div class="control-group">
            <label>Wall ID (1-9):</label>
            <input type="number" id="wall-id" min="1" max="9" value="1">
            <label>G-Code Commands (optional):</label>
            <input type="text" id="calib-gcode" placeholder="G1 X0 Y0">
            <button class="btn" onclick="sendCommand('calibration')">Start Calibration</button>
        </div>
    </div>
    
    <div class="control-panel">
        <h2>Manual Movement</h2>
        <div class="control-group">
            <label>G-Code Commands:</label>
            <input type="text" id="manual-gcode" placeholder="G1 X10 Y10 F1000">
            <button class="btn" onclick="sendCommand('manualMove')">Send Movement</button>
        </div>
    </div>
    
    <div class="control-panel">
        <h2>Available Files</h2>
        <div id="file-list" class="file-list">
            <p>Loading files...</p>
        </div>
    </div>
    
    <div id="response">Response will appear here...</div>
    
    <script>
        // Function to send commands to the device
        function sendCommand(command, customPayload = null) {
            const responseDiv = document.getElementById('response');
            responseDiv.textContent = 'Sending command...';
            
            let payload = '';
            
            // Prepare payload based on command
            if (command === 'print' || command === 'erase') {
                const url = document.getElementById('print-url').value;
                const onComplete = document.getElementById('on-complete').value;
                payload = `${url};${onComplete}`;
            } else if (command === 'calibration') {
                const wallId = document.getElementById('wall-id').value;
                const gcode = document.getElementById('calib-gcode').value;
                payload = `${gcode};${wallId}`;
            } else if (command === 'manualMove') {
                payload = document.getElementById('manual-gcode').value;
            } else if (customPayload !== null) {
                payload = customPayload;
            }
            
            // Send the command
            fetch('/api/send_command', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({
                    device_id: '{{ device_id }}',
                    command: command,
                    payload: payload
                })
            })
            .then(response => response.json())
            .then(data => {
                responseDiv.textContent = JSON.stringify(data, null, 2);
            })
            .catch(error => {
                responseDiv.textContent = `Error: ${error.message}`;
            });
        }
        
        // Load available files
        function loadFiles() {
            fetch('/api/files')
                .then(response => response.json())
                .then(files => {
                    const fileList = document.getElementById('file-list');
                    fileList.innerHTML = '';
                    
                    if (files.length === 0) {
                        fileList.innerHTML = '<p>No files available. Upload files on the home page.</p>';
                        return;
                    }
                    
                    for (const file of files) {
                        const item = document.createElement('div');
                        item.className = 'file-item';
                        
                        const nameSpan = document.createElement('span');
                        nameSpan.textContent = file.name;
                        
                        const actions = document.createElement('div');
                        
                        const printBtn = document.createElement('button');
                        printBtn.className = 'btn';
                        printBtn.textContent = 'Print';
                        printBtn.onclick = function() {
                            document.getElementById('print-url').value = file.url;
                            // Optionally auto-click the print button
                            // sendCommand('print');
                        };
                        
                        actions.appendChild(printBtn);
                        item.appendChild(nameSpan);
                        item.appendChild(actions);
                        fileList.appendChild(item);
                    }
                })
                .catch(error => {
                    console.error('Error loading files:', error);
                    document.getElementById('file-list').innerHTML = '<p>Error loading files</p>';
                });
        }
        
        // Refresh device status periodically
        function updateDeviceStatus() {
            fetch(`/api/devices`)
                .then(response => response.json())
                .then(devices => {
                    if ('{{ device_id }}' in devices) {
                        const device = devices['{{ device_id }}'];
                        const statusElem = document.querySelector('.status');
                        statusElem.textContent = device.status;
                        statusElem.className = `status ${device.status}`;
                        
                        // Update other status fields
                        let html = '';
                        if (device.rssi) {
                            html += `<p>Signal Strength: ${device.rssi} dBm</p>`;
                        }
                        if (device.temperature) {
                            html += `<p>Temperature: ${device.temperature}°C</p>`;
                        }
                        if (device.elapsed_time) {
                            html += `<p>Elapsed Time: ${device.elapsed_time} seconds</p>`;
                        }
                        if (device.last_error) {
                            html += `<p>Last Error: ${device.last_error}</p>`;
                        }
                        
                        // Insert updated HTML after status line
                        const statusLine = statusElem.parentElement;
                        statusLine.insertAdjacentHTML('afterend', html);
                    }
                })
                .catch(error => console.error('Error updating device status:', error));
        }
        
        // Initialize
        document.addEventListener('DOMContentLoaded', function() {
            loadFiles();
            // Update status every 5 seconds
            setInterval(updateDeviceStatus, 5000);
        });
    </script>
</body>
</html>""")

# Run the application
if __name__ == '__main__':
    # Create required files
    create_calibration_gcode()
    create_default_templates()
    
    # Try to connect to MQTT broker
    # If connection fails, we'll still start the web server
    # so users can at least access the UI
    mqtt_connected = connect_mqtt()
    if not mqtt_connected:
        logger.warning("MQTT connection failed, but starting web server anyway")
        # Try to reconnect periodically in the background
        def mqtt_reconnect_thread():
            while True:
                time.sleep(10)
                if connect_mqtt():
                    logger.info("Successfully reconnected to MQTT broker")
                    break
                
        # Start reconnection thread
        threading.Thread(target=mqtt_reconnect_thread, daemon=True).start()
    
    # Start Flask app
    if os.environ.get('FLASK_ENV') == 'development':
        app.run(host='0.0.0.0', port=5000, debug=True)
    else:
        # Production mode using gunicorn
        import gunicorn.app.base
        
        class StandaloneApplication(gunicorn.app.base.BaseApplication):
            def __init__(self, app, options=None):
                self.options = options or {}
                self.application = app
                super().__init__()

            def load_config(self):
                for key, value in self.options.items():
                    if key in self.cfg.settings and value is not None:
                        self.cfg.set(key.lower(), value)

            def load(self):
                return self.application

        options = {
            'bind': '0.0.0.0:5000',
            'workers': 2,
            'accesslog': '-',
            'errorlog': '-',
            'loglevel': 'info',
        }
        
        StandaloneApplication(app, options).run()