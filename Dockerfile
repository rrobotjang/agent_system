# Use an official Python runtime as a parent image
FROM python:3.10-slim

# Set the working directory in the container
WORKDIR /app

# Copy the current directory contents into the container at /app
COPY . /app

# Install any needed packages specified in requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Create a volume for logs and data persistence
VOLUME ["/app/data", "/app/logs"]

# Define environment variables (should be overridden at runtime)
ENV EXCHANGE_API_KEY=""
ENV EXCHANGE_SECRET=""
ENV IS_LIVE_TRADING="false"

# Run app.py when the container launches
CMD ["python", "app.py"]
