#!/bin/bash
# Script to generate SSL certificates for Scribit MQTT Server

# Create directories
mkdir -p mosquitto/certs
cd mosquitto/certs

# Generate CA key and certificate
openssl genrsa -out ca.key 2048
openssl req -new -x509 -days 3650 -key ca.key -out ca.crt -subj "/CN=ScribitCA"

# Generate server key and certificate
openssl genrsa -out server.key 2048
openssl req -new -key server.key -out server.csr -subj "/CN=scribit-mqtt-server"
openssl x509 -req -days 3650 -in server.csr -CA ca.crt -CAkey ca.key -CAcreateserial -out server.crt

# Copy certificates to scribit server directory
mkdir -p ../../scribit-server/certs
cp ca.crt server.crt server.key ../../scribit-server/certs/

echo "Certificates generated successfully!"
echo "CA certificate: mosquitto/certs/ca.crt"
echo "Server certificate: mosquitto/certs/server.crt"
echo "Server key: mosquitto/certs/server.key"

# Return to original directory
cd ../..

echo "Creating mosquitto config directories"
mkdir -p mosquitto/config
mkdir -p mosquitto/data
mkdir -p mosquitto/log

# Copy mosquitto.conf to config directory
cp ../mosquitto.conf mosquitto/config/

# Create password file
touch mosquitto/config/passwd

echo "Configuration setup complete!"
echo "Next steps:"
echo "1. Set up mosquitto password with: docker-compose exec mosquitto mosquitto_passwd -c /mosquitto/config/passwd scribit"
echo "2. Start the services with: docker-compose up -d"