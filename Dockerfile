FROM python:3.9-slim

# Set working directory
WORKDIR /app

# Copy requirements first for better caching
COPY src/requirements.txt .

# Install dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy application files
COPY src/ .

# Create templates directory if it doesn't exist
RUN mkdir -p src/templates

# Expose port
EXPOSE 5000

# Run the application
CMD ["python", "app.py"]
