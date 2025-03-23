# Open Firmware for Scribit Vertical Plotter

This repository contains the open-source firmware for the Scribit vertical plotter.

## How to Compile the Firmware

### Preparing the Environment
- Copy the file `ExtraFile/SIConfig.hpp.example` to `Firmware/ScribitESP/SIConfig.hpp`
- Copy the file `ExtraFile/Mk4duoVersion.h.example` to `Firmware/MK4Duo/Mk4duoVersion.h`
- Copy the file `ExtraFile/ScribitVersion.hpp.example` to `Firmware/ScribitESP/ScribitVersion.hpp`
- Make the necessary configurations and compile

### SDK Installation
Follow the instruction on the document [MBC-W](docs/MBC-WB-UserManual_v-2-1-min-1.pdf) page 38 (Arduino platform manual installation)
To compile correctly, the following steps are required (All files are located in the `Extrafile` folder):
- Copy the files `8MB_ffat.csv` and `8MB_spiffs.csv` to `Arduino/hardware/METECA/mbc-wb/tools/partitions`
- Copy the `arduino-mqtt` folder to `Arduino/libraries`
- Copy the `StepperDriver` folder to `Arduino/libraries`
- Copy the `SERCOM.cpp` file to `Arduino/hardware/METECA/mbc-wb/cores/samd21`

## Connecting Scribit to a Local MQTT Server

The Scribit firmware uses MQTT for communication. You can configure it to connect to a local MQTT server running on your computer or a Raspberry Pi.

### Option 1: Docker-based Server Setup

1. Navigate to the `docker` directory where the Docker Compose configuration is located
2. Follow the setup instructions in the docker README.md to generate certificates and start the server
3. The server will be available at `localhost:5001` for web access and `localhost:1883` for MQTT

### Option 2: Raspberry Pi Server Setup

#### Installing on Raspberry Pi OS (Raspbian)

1. **Update the system**:
   ```bash
   sudo apt update
   sudo apt upgrade -y
   ```

2. **Install Docker and Docker Compose**:
   ```bash
   curl -sSL https://get.docker.com | sh
   sudo apt-get install -y python3-pip
   sudo pip3 install docker-compose
   sudo usermod -aG docker $USER
   ```
   (Log out and back in for group changes to take effect)

3. **Clone the repository**:
   ```bash
   git clone https://github.com/yourusername/open-firmware.git
   cd open-firmware/docker
   ```

4. **Generate SSL certificates** (if needed):
   ```bash
   chmod +x generate-certs.sh
   ./generate-certs.sh
   ```

5. **Start the services**:
   ```bash
   docker-compose up -d
   ```

6. **Set up MQTT password** (optional):
   ```bash
   docker-compose exec mosquitto mosquitto_passwd -c /mosquitto/config/passwd scribit
   docker-compose restart mosquitto
   ```

7. **Access the web interface**:
   Open a browser and go to `http://raspberry-pi-ip:5001` (replace `raspberry-pi-ip` with your Pi's IP address)

#### Finding Your Raspberry Pi's IP Address

```bash
hostname -I
```
Use the first IP address shown for configuring the Scribit device.

### Configuring the Firmware

To connect the Scribit firmware to your local MQTT server, you need to modify the `SIConfig.hpp` file:

1. Open the `Firmware/ScribitESP/SIConfig.hpp` file (create it from the example if you haven't already)
2. Modify the MQTT configuration parameters:

```cpp
// MQTT Configuration
const char SI_MQTT_USER[] = "";                          // MQTT user (leave empty if no authentication)
const char SI_MQTT_PASS[] = "";                          // MQTT password (leave empty if no authentication)
const unsigned long SI_MQTT_PORT = 1883;                 // Use 1883 for non-SSL connection
const char SI_MQTT_HOST[] = "your-server-ip-address";    // Replace with your computer or Pi's IP address
```

3. For non-SSL mode (port 1883), modify the `SIMQTT.cpp` file to disable SSL certificate verification:

```cpp
// In the begin() method of SIMQTT.cpp (around line 45-47)
//net.setCACert(ca_cert);  // Comment out this line
client.begin(SI_MQTT_HOST, SI_MQTT_PORT, net);
```

4. Compile and upload the firmware to your Scribit device

### Important Notes

1. **IP Address**: Replace `your-server-ip-address` with your actual computer or Raspberry Pi's IP address on the local network, not "localhost" or "127.0.0.1", as these refer to the Scribit device itself
2. **SSL Mode**: The default firmware uses SSL (port 8883). For simplicity in local testing, we recommend using non-SSL mode (port 1883) initially
3. **Network Connectivity**: Ensure your Scribit device and server are on the same local network
4. **Firewall Settings**: Check that your firewall allows incoming connections on port 1883 (and 5001 for web access)

### Testing the Connection

1. Start the Docker services (if not already running)
2. Configure and upload the firmware to your Scribit device
3. Open the web interface at `http://your-server-ip:5001`
4. The device should appear in the connected devices list once it connects to the MQTT server

## MQTT Communication Protocol

The Scribit firmware uses these MQTT topics:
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

## Wi-Fi Configuration

### New Wi-Fi Configuration
- Connect to the `ScribIt-AP` AP
- Send a POST request to `http://192.168.240.1:8888`. The body must contain a JSON formatted as follows: `{ "ssid": "networkSSID", "password": "networkPsk" }`
- The device blinks faster and responds:
  - **200**: The request is correct. The body contains a JSON formatted as follows: `{"ID":"id_device"}`
  - **400**: Error in the request. The body contains details about the error in the format: `{"error":"error", "ID":"id_device"}`
- If the connection is successful, the device turns the LEDs green and reboots; otherwise, it turns them red for 2 seconds and waits for a new configuration packet

### Delete Saved Wi-Fi
To reset the Wi-Fi configuration, press the button for at least 2 seconds. The device will reboot.

## OTA Firmware Updates
- Compile the firmware
- Connect to the AP and open the OTA tool
- Connect to `192.168.240.1` on port `3232` without a password
- Follow the document [MBC-W](docs/MBC-WB-UserManual_v-2-1-min-1.pdf)

## Troubleshooting

### Connection Issues
- If the device doesn't connect to your local MQTT server, check:
  - Your server's IP address is correctly configured in `SIConfig.hpp`
  - The server's firewall allows incoming connections on port 1883
  - Both devices are on the same network
  - The Docker services are running (`docker-compose ps` should show all services as "Up")
  - Try temporarily disabling SSL if you're having certificate issues

### Device Not Moving
- After downloading, if the robot does not move and the debug shows many serial errors:
  - Follow **SDK Installation** and verify that the `SERCOM.cpp` file has been correctly overwritten

### Space Issues
- If the device reports insufficient space even if the GCODE is much smaller than 5MB:
  - Follow **SDK Installation** and try flashing again
  - Follow the procedure for flashing the partition table, ensuring that this firmware for the ESP does not coexist with the one for the SAMD partition table

### Raspberry Pi Specific Issues
- If the Docker containers don't start properly on the Pi, check:
  - System resources with `htop` (ensure sufficient memory and CPU)
  - Docker logs with `docker-compose logs`
  - Make sure you're using a compatible Pi model (Raspberry Pi 3/4/5 recommended)
  - Try increasing swap space if you encounter memory issues