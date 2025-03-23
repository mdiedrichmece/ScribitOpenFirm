# Scribit Plotter - Docker Control System

This directory contains Docker configurations to run a complete Scribit plotter control system, including:

1. MQTT broker with SSL for device communications
2. Python server for device control and calibration
3. Web interface for managing Scribit devices

## Getting Started

### Prerequisites

- Docker and Docker Compose installed
- Basic understanding of MQTT and Scribit plotter operation

### Installing Docker

#### Mac Installation

**Option 1: Docker Desktop**
1. Install Docker Desktop:
   - Download from https://www.docker.com/products/docker-desktop
   - Follow installation wizard
   - Launch Docker Desktop

**Option 2: Homebrew**
1. Install Docker and Docker Compose using Homebrew:
   ```bash
   brew install --cask docker
   ```
   or for CLI-only:
   ```bash
   brew install docker docker-compose
   ```

2. Start Docker service (if using CLI-only):
   ```bash
   brew services start docker
   ```

#### Linux Installation
1. Update package index:
   ```bash
   sudo apt-get update
   ```

2. Install dependencies:
   ```bash
   sudo apt-get install ca-certificates curl gnupg lsb-release
   ```

3. Add Docker GPG key:
   ```bash
   curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /usr/share/keyrings/docker-archive-keyring.gpg
   ```

4. Add repository:
   ```bash
   echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/docker-archive-keyring.gpg] https://download.docker.com/linux/ubuntu $(lsb_release -cs) stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
   ```

5. Install Docker:
   ```bash
   sudo apt-get update
   sudo apt-get install docker-ce docker-ce-cli containerd.io docker-compose-plugin
   ```

6. Add user to docker group:
   ```bash
   sudo usermod -aG docker $USER
   ```
   (Log out and back in)

7. Verify installation:
   ```bash
   docker --version && docker compose version
   ```

### Setup Instructions

1. **Generate SSL certificates**:
   ```bash
   chmod +x generate-certs.sh
   ./generate-certs.sh
   ```

2. **Configure environment variables**:
   Edit the `.env` file to change default passwords and settings.
   
   **Flask Secret Key**: 
   - For local/development use: The default value is sufficient
   - For production/internet-exposed use: You MUST change `FLASK_SECRET_KEY` to a unique, random string
   
   The secret key is used for securing session cookies and protecting against CSRF attacks. Generate a secure key with:
   ```bash
   # Generate a random 24-character key
   openssl rand -base64 24
   ```
   Then replace the default value in the `.env` file with your secure key.

3. **Start the services**:
   ```bash
   docker-compose up -d
   ```

   To stop the services:
   ```bash
   docker-compose down
   ```

   To restart the services:
   ```bash
   docker-compose restart
   ```

   To view logs:
   ```bash
   docker-compose logs
   ```

   To follow logs in real-time:
   ```bash
   docker-compose logs -f
   ```

4. **Set up MQTT password**:
   ```bash
   docker-compose exec mosquitto mosquitto_passwd -c /mosquitto/config/passwd scribit
   # Enter password when prompted
   
   # Restart Mosquitto to apply changes
   docker-compose restart mosquitto
   ```

5. **Access the web interface**:
   Open your browser and go to http://localhost:5001

## Usage

### Web Interface

The web interface allows you to:
- View connected devices
- Send print commands
- Run calibration
- Control device movements
- Upload GCODE files

### MQTT Topics

The system uses these MQTT topics:
- Input topics: `tin/DEVICE_ID/COMMAND`
- Output topics: `tout/DEVICE_ID/RESPONSE`

Where COMMAND can be:
- `print` - Start printing
- `status` - Request device status
- `reset` - Reset device
- `erase` - Erase operation
- `update` - Update firmware
- `pause` - Pause current operation
- `wifiConfig` - Set device configuration 
- `manualMove` - Manual movement commands
- `calibration` - Run calibration procedure

## Directory Structure

- `docker-compose.yml` - Docker Compose configuration
- `mosquitto/` - Mosquitto MQTT broker configuration and certificates
- `scribit-server/` - Python server for device control
- `uploads/` - Directory for uploaded GCODE files
- `gcode_files/` - Directory for system GCODE files (calibration)

## Backup and Restore

To backup your configuration:
```bash
# Backup certificates and configuration
tar -czf scribit-backup.tar.gz mosquitto/ scribit-server/certs/ .env
```

To restore:
```bash
# Extract backup
tar -xzf scribit-backup.tar.gz
# Restart services
docker-compose restart
```

## SSL Certificates and Firmware Compatibility

The Scribit firmware has a hardcoded CA certificate in its code (Let's Encrypt Authority X3 certificate). This needs to be addressed for your self-hosted MQTT server:

### Option 1: Modify the Firmware to Use Your Own Certificate

1. **Locate the certificate in the firmware**:
   The CA certificate is defined in `Firmware/ScribitESP/SIMQTT.cpp` around line 10:
   ```cpp
   const char *ca_cert = "-----BEGIN CERTIFICATE-----\n"
                         "MIIEkjCCA3qgAwIBAgIQCgFBQgAAAVOFc2oLheynCDANBgkqhkiG9w0BAQsFADA/\n"
                         // ... rest of certificate ...
                         "-----END CERTIFICATE-----\n";
   ```

2. **Replace with your own certificate**:
   - Copy the CA certificate generated by our script (`mosquitto/certs/ca.crt`)
   - Convert it to the same string format with newlines
   - Replace the existing certificate in the firmware code
   - Recompile and flash the firmware

3. **Create a PEM-formatted string**:
   ```bash
   # Generate a properly formatted string from your certificate
   awk 'NF {sub(/\r/, ""); printf "%s\\n", $0;}' mosquitto/certs/ca.crt
   ```
   Then replace the existing certificate string in the firmware.

### Option 2: Use Let's Encrypt for Production

If you don't want to modify the firmware:

1. **Set up a domain name** pointing to your Raspberry Pi
2. **Obtain a Let's Encrypt certificate** for your domain
3. **Configure Mosquitto** to use the Let's Encrypt certificate
4. **Update the Docker configuration** to use these certificates

### Option 3: Use Non-SSL MQTT for Testing

For quick testing without certificate issues:

1. **Change SSL configuration** in the `.env` file:
   ```bash
   # Edit the .env file
   nano .env
   
   # Change this line:
   ENABLE_SSL=true
   
   # To:
   ENABLE_SSL=false
   ```

2. **Restart the services** to apply changes:
   ```bash
   docker-compose down
   docker-compose up -d
   ```
   
   This will:
   - Use the non-SSL Mosquitto configuration
   - Configure the Python server to use port 1883 (MQTT_PORT_STANDARD)
   - Allow connections without SSL/TLS

3. **Modify the firmware** to use non-SSL connections (if possible)

## Troubleshooting

- **Device not connecting**: Ensure your Scribit device is configured with the correct MQTT broker address and credentials
- **SSL certificate errors**: 
  - The firmware expects the specific CA certificate hardcoded in the code
  - You'll need to modify the firmware to use your self-signed certificate, or use Let's Encrypt
- **MQTT connection errors**: Verify that ports 1883 and 8883 are accessible on your network

Check the logs for more information:
```bash
docker-compose logs -f
```