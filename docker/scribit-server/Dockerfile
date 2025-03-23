FROM python:3.9-slim

WORKDIR /app

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Create required directories
RUN mkdir -p uploads gcode_files certs templates

# Expose port for the web interface
EXPOSE 5000

# Run the application
CMD ["python", "server.py"]