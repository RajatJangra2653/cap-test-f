FROM python:3.12-slim

# Install system dependencies
RUN apt-get update && apt-get install -y \
    git \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /app

# Copy requirements first for better caching
COPY requirements.txt /app/

# Ensure the libs directory exists and copy
RUN mkdir -p /app/libs
COPY libs/ /app/libs/

# Install pip dependencies
RUN pip install --upgrade pip
RUN pip install --no-cache-dir -r requirements.txt

# Copy the rest of the application files
COPY . .

# Expose the application port
EXPOSE 80

# Run the application
CMD ["streamlit", "run", "app.py", "--server.headless=true", "--server.port=80", "--server.address=0.0.0.0"]