# J2735 TIM Message Generator Webapp

A self-hosted web application for generating J2735 Traveler Information Messages (TIM) using a visual map interface. This application allows users to draw linestrings on a map and automatically convert them to J2735 TIM message format.

## Features

- **Interactive Map Interface**: Draw linestrings using Leaflet.js map
- **Real-time Coordinate Display**: See coordinates as you draw
- **Manual ITIS Code Entry**: Add ITIS codes for message content
- **J2735 Conversion**: Automatic conversion from GeoJSON to J2735 format
- **Message Customization**: Set priority, frame type, lane width, and directionality
- **Export Options**: Download complete TIM messages or region data only
- **Copy to Clipboard**: Easy copying of generated JSON

## Prerequisites

- Python 3.7 or higher
- pip (Python package installer)

## Installation

1. **Clone or download the application files**

2. **Navigate to the application directory**
   ```bash
   cd tim-generator-webapp
   ```

3. **Create a virtual environment (recommended)**
   ```bash
   python -m venv venv
   
   # On Windows
   venv\Scripts\activate
   
   # On macOS/Linux
   source venv/bin/activate
   ```

4. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

## Usage

1. **Start the application**
   ```bash
   python app.py
   ```

2. **Open your web browser** and navigate to:
   ```
   http://localhost:5000
   ```

3. **Using the interface**:
   - Click "Draw Line" to start drawing mode
   - Click on the map to add points to your linestring
   - Click "Stop Drawing" when finished
   - Add ITIS codes using the input field
   - Configure message settings (priority, frame type, etc.)
   - Click "Generate TIM Message" to create the J2735 message
   - Download or copy the generated JSON

## Interface Guide

### Map Controls
- **Draw Line**: Toggle drawing mode on/off
- **Clear**: Remove all drawn coordinates
- **Coordinate Counter**: Shows number of points in your linestring

### Message Settings
- **Priority**: Set message priority (0-7, where 7 is critical)
- **Frame Type**: Choose between advisory, roadSignage, or commercialSignage
- **Lane Width**: Set lane width in centimeters (default: 2500cm = 25m)
- **Directionality**: Choose both, forward, or backward directions

### ITIS Codes
- Enter ITIS codes (0-65535) for message content
- Common ITIS codes:
  - 268: "Construction"
  - 5128: "Road Work Ahead"
  - 12574: "Speed Limit"
  - 8720: "Weather"

### Output Options
- **Complete TIM Message**: Full J2735 TIM message with metadata
- **Region Data Only**: Just the geometric region data
- **Download**: Save JSON files to your computer
- **Copy to Clipboard**: Copy JSON to clipboard for pasting

## J2735 Format Details

The application generates J2735 TIM messages with the following structure:

```json
{
  "messageId": 31,
  "value": {
    "TravelerInformation": {
      "msgCnt": 0,
      "timeStamp": 1234567890,
      "packetID": "TIM1234567890",
      "dataFrames": [
        {
          "frameType": "advisory",
          "priority": 1,
          "regions": [
            {
              "anchor": {
                "lat": 337604325,
                "long": -844027300,
                "elevation": -4096
              },
              "laneWidth": 2500,
              "directionality": "both",
              "description": {
                "path": {
                  "offset": {
                    "xy": {
                      "nodes": [...]
                    }
                  }
                }
              }
            }
          ],
          "content": {
            "advisory": [
              {"item": {"itis": 268}},
              {"item": {"itis": 5128}}
            ]
          }
        }
      ]
    }
  }
}
```

### Coordinate System
- **Anchor Point**: First coordinate in your linestring
- **XY Offsets**: Relative positions in centimeters from previous node
- **Node Types**: Automatically determined based on distance (node-XY1 through node-XY6, node-LatLon)

## Self-Hosting

### Production Deployment

For production use, consider using a WSGI server like Gunicorn:

1. **Install Gunicorn**
   ```bash
   pip install gunicorn
   ```

2. **Run with Gunicorn**
   ```bash
   gunicorn -w 4 -b 0.0.0.0:5000 app:app
   ```

### Docker Deployment

Create a `Dockerfile`:

```dockerfile
FROM python:3.9-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

EXPOSE 5000
CMD ["python", "app.py"]
```

Build and run:
```bash
docker build -t tim-generator .
docker run -p 5000:5000 tim-generator
```

### Reverse Proxy Setup

For production, use a reverse proxy like Nginx:

```nginx
server {
    listen 80;
    server_name your-domain.com;

    location / {
        proxy_pass http://127.0.0.1:5000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```

## Customization

### Adding ITIS Code Database

To add a comprehensive ITIS code database, modify the `/api/validate-itis` endpoint in `app.py`:

```python
ITIS_DATABASE = {
    268: "Construction",
    5128: "Road Work Ahead",
    12574: "Speed Limit",
    # Add more codes...
}

@app.route('/api/validate-itis', methods=['POST'])
def validate_itis():
    data = request.get_json()
    itis_code = data.get('itisCode')
    
    if itis_code in ITIS_DATABASE:
        return jsonify({
            'valid': True, 
            'description': ITIS_DATABASE[itis_code]
        })
    else:
        return jsonify({'valid': False, 'error': 'Unknown ITIS code'})
```

### Supporting Additional Geometry Types

To support polygons or other geometry types, extend the `J2735Converter` class in `app.py` with additional conversion methods.

## Troubleshooting

### Common Issues

1. **Port already in use**: Change the port in `app.py`:
   ```python
   app.run(debug=True, host='0.0.0.0', port=5001)
   ```

2. **Map not loading**: Check internet connection (requires OpenStreetMap tiles)

3. **Coordinates not saving**: Ensure JavaScript is enabled in your browser

### Debug Mode

The application runs in debug mode by default. For production, set:
```python
app.run(debug=False, host='0.0.0.0', port=5000)
```

## License

This project is open source. Feel free to modify and distribute as needed.

## Contributing

Contributions are welcome! Please feel free to submit pull requests or open issues for bugs and feature requests.
