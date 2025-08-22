from flask import Flask, render_template, request, jsonify
import json
import math
from datetime import datetime, timedelta, timezone
import os
import requests
from models import (
    TIMRequest, TIMResponse, ValidationResponse, DecodeResponse,
    TIMMessage, TravelerInformation, DataFrame, Content, AdvisoryItem, ITISItem,
    Region, Anchor, Description, Path, PathOffset, XYOffset, LLOffset, Node, NodeDelta,
    XYNode, LLNode, LatLonNode, MessageId, FrameType, Directionality
)

app = Flask(__name__)

class J2735Converter:
    """J2735 coordinate conversion utilities"""
    
    LAT_LON_TO_J2735 = 1e7  # Convert degrees to 1/10th microdegree
    METERS_TO_CM = 100      # Convert meters to centimeters
    
    def __init__(self, gnis_code=0x0131A0):
        self.earth_radius_meters = 6371000  # Earth's radius in meters
        self.gnis_code = gnis_code  # GNIS code for the deployment area
    
    def degrees_to_j2735_lat_lon(self, degrees: float) -> int:
        """Convert degrees to J2735 lat/lon format (1/10th microdegree units)."""
        return int(degrees * self.LAT_LON_TO_J2735)
    
    def meters_to_cm(self, meters: float) -> int:
        """Convert meters to centimeters."""
        return int(meters * self.METERS_TO_CM)
    
    def haversine_distance(self, lat1: float, lon1: float, lat2: float, lon2: float) -> float:
        """Calculate the great circle distance between two points on Earth."""
        lat1_rad = math.radians(lat1)
        lon1_rad = math.radians(lon1)
        lat2_rad = math.radians(lat2)
        lon2_rad = math.radians(lon2)
        
        dlat = lat2_rad - lat1_rad
        dlon = lon2_rad - lon1_rad
        a = (math.sin(dlat/2)**2 + 
             math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(dlon/2)**2)
        c = 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))
        
        return self.earth_radius_meters * c
    
    def bearing(self, lat1: float, lon1: float, lat2: float, lon2: float) -> float:
        """Calculate the bearing from point 1 to point 2."""
        lat1_rad = math.radians(lat1)
        lon1_rad = math.radians(lon1)
        lat2_rad = math.radians(lat2)
        lon2_rad = math.radians(lon2)
        
        dlon = lon2_rad - lon1_rad
        
        y = math.sin(dlon) * math.cos(lat2_rad)
        x = (math.cos(lat1_rad) * math.sin(lat2_rad) - 
             math.sin(lat1_rad) * math.cos(lat2_rad) * math.cos(dlon))
        
        bearing_rad = math.atan2(y, x)
        return math.degrees(bearing_rad)
    
    def lat_lon_to_xy(self, anchor_lat: float, anchor_lon: float, 
                     point_lat: float, point_lon: float) -> tuple[int, int]:
        """Convert lat/lon coordinates to XY offsets from anchor point."""
        distance_meters = self.haversine_distance(anchor_lat, anchor_lon, point_lat, point_lon)
        bearing_deg = self.bearing(anchor_lat, anchor_lon, point_lat, point_lon)
        
        bearing_rad = math.radians(bearing_deg)
        x_meters = distance_meters * math.sin(bearing_rad)
        y_meters = distance_meters * math.cos(bearing_rad)
        
        x_cm = self.meters_to_cm(x_meters)
        y_cm = self.meters_to_cm(y_meters)
        
        return x_cm, y_cm
    
    def get_node_type_by_distance(self, distance_meters: float) -> str:
        """Determine the appropriate node type based on distance from last node."""
        # XY nodes for smaller distances (X,Y offsets in cm)
        if distance_meters <= 5.11:
            return "node-XY1"
        elif distance_meters <= 10.23:
            return "node-XY2"
        elif distance_meters <= 20.47:
            return "node-XY3"
        elif distance_meters <= 40.96:
            return "node-XY4"
        elif distance_meters <= 81.91:
            return "node-XY5"
        elif distance_meters <= 327.67:
            return "node-XY6"
        else:
            # LL nodes for larger distances (lat/lon offsets in 0.1 microdegrees)
            # Distance thresholds based on J2735 documentation
            if distance_meters <= 45.27:  # ±22.634554 meters * 2
                return "node-LL1"
            elif distance_meters <= 181.14:  # ±90.571389 meters * 2
                return "node-LL2"
            elif distance_meters <= 724.64:  # ±362.31873 meters * 2
                return "node-LL3"
            elif distance_meters <= 2898.62:  # ±1.449308 km * 2
                return "node-LL4"
            elif distance_meters <= 46378.19:  # ±23.189096 km * 2
                return "node-LL5"
            elif distance_meters <= 185512.96:  # ±92.756481 km * 2
                return "node-LL6"
            else:
                # For very large distances, use full lat/lon representation
                return "node-LatLon"
    
    def convert_linestring_to_j2735(self, coordinates: list, lane_width: int = 2500, 
                                   directionality: str = "both") -> Region:
        """Convert GeoJSON LineString coordinates to J2735 region format."""
        if len(coordinates) < 2:
            raise ValueError("LineString must have at least 2 coordinates")
        
        # Use first point as anchor
        anchor_lat, anchor_lon = coordinates[0]
        
        # Convert anchor to J2735 format
        anchor = Anchor(
            lat=self.degrees_to_j2735_lat_lon(anchor_lat),
            long=self.degrees_to_j2735_lat_lon(anchor_lon),
            elevation=-4096  # Default elevation
        )
        
        # Convert path coordinates to XY offsets
        nodes = []
        prev_lat, prev_lon = anchor_lat, anchor_lon
        
        for i, (lat, lon) in enumerate(coordinates[1:], 1):
            # Calculate distance from previous point
            distance_meters = self.haversine_distance(prev_lat, prev_lon, lat, lon)
            
            # Convert to XY offset from previous point
            x_cm, y_cm = self.lat_lon_to_xy(prev_lat, prev_lon, lat, lon)
            
            # Determine node type
            node_type = self.get_node_type_by_distance(distance_meters)
            
            # Create node delta based on type
            node_delta_data = {}
            
            if node_type == "node-LatLon":
                # Full lat/lon representation (absolute coordinates)
                node_delta_data["node-LatLon"] = LatLonNode(
                    lon=self.degrees_to_j2735_lat_lon(lon),
                    lat=self.degrees_to_j2735_lat_lon(lat)
                )
            elif node_type.startswith("node-LL"):
                # LL nodes use lat/lon offsets from previous node
                # Calculate offset from previous point
                lat_offset = self.degrees_to_j2735_lat_lon(lat - prev_lat)
                lon_offset = self.degrees_to_j2735_lat_lon(lon - prev_lon)
                node_delta_data[node_type] = LLNode(
                    lon=lon_offset,
                    lat=lat_offset
                )
            else:
                # XY nodes use Cartesian offsets from previous node
                node_delta_data[node_type] = XYNode(
                    x=x_cm,
                    y=y_cm
                )
            
            # Create node with the appropriate delta
            node = Node(delta=NodeDelta(**node_delta_data))
            nodes.append(node)
            prev_lat, prev_lon = lat, lon
        
        # Determine if we should use XY or LL offsets based on the node types
        # If any node uses LL or LatLon, use LL offset structure
        use_ll = False
        if nodes:
            for node in nodes:
                node_type = next(iter(node.delta.dict(exclude_none=True).keys()))
                if node_type.startswith("node-LL") or node_type == "node-LatLon":
                    use_ll = True
                    break
        
        # Create path offset
        if use_ll:
            path_offset = PathOffset(ll=LLOffset(nodes=nodes))
        else:
            path_offset = PathOffset(xy=XYOffset(nodes=nodes))
        
        # Create region with proper ordering
        region = Region(
            anchor=anchor,
            laneWidth=lane_width,
            directionality=Directionality(directionality),
            closedPath=False,
            description=Description(path=Path(offset=path_offset))
        )
        
        return region

converter = J2735Converter()

@app.route('/')
def index():
    """Main page with map interface"""
    return render_template('index.html')

@app.route('/test')
def test():
    """Test page for API debugging"""
    return app.send_static_file('test_api.html')

@app.route('/api/generate-tim', methods=['POST'])
def generate_tim():
    """Generate J2735 TIM message from map data"""
    try:
        print("API call received")
        data = request.get_json()
        print(f"Received data: {data}")
        
        # Validate request using Pydantic model
        try:
            tim_request = TIMRequest(**data)
        except Exception as e:
            return jsonify(TIMResponse(success=False, error=str(e)).dict()), 400
        
        print(f"Validated coordinates: {tim_request.coordinates}")
        print(f"Validated ITIS codes: {tim_request.itisCodes}")
        print(f"GNIS code input: {tim_request.gnisCode}")
        print(f"Start time: {tim_request.startTime}")
        print(f"Duration time: {tim_request.durationTime}")
        
        # Parse and validate GNIS code
        gnis_code = 0x0131A0  # Default Atlanta GNIS code
        if tim_request.gnisCode:
            try:
                # Parse as decimal only
                gnis_code = int(tim_request.gnisCode)
                
                # Ensure it fits in 3 bytes (24 bits)
                print(f"Parsed GNIS code: {gnis_code} (0x{gnis_code:06X})")
                print(f"Max allowed: {0xFFFFFF} (0x{0xFFFFFF:06X})")
                if gnis_code > 0xFFFFFF:
                    print(f"GNIS code {gnis_code} exceeds maximum {0xFFFFFF}")
                    return jsonify(TIMResponse(success=False, error='GNIS code must be within 3 bytes (0x000000 - 0xFFFFFF)').dict()), 400
                    
            except ValueError:
                return jsonify(TIMResponse(success=False, error='Invalid GNIS code format. Please enter a decimal number.').dict()), 400
        
        # Create converter with user-specified GNIS code
        local_converter = J2735Converter(gnis_code)
        
        # Convert coordinates to J2735 region
        region = local_converter.convert_linestring_to_j2735(
            tim_request.coordinates, tim_request.laneWidth, tim_request.directionality
        )
        
        # Get current time and convert to MOY (Minute of Year)
        now = datetime.now(timezone.utc)
        start_year = now.year
        
        # Calculate current Minute of Year (MOY) for timestamp
        day_of_year = now.timetuple().tm_yday
        current_moy = (day_of_year - 1) * 1440 + now.hour * 60 + now.minute
        
        # Parse start time and duration from user input
        if tim_request.startTime:
            try:
                # Parse start time (expected format: "YYYY-MM-DD HH:MM")
                start_datetime = datetime.strptime(tim_request.startTime, "%Y-%m-%d %H:%M")
                start_datetime = start_datetime.replace(tzinfo=timezone.utc)
                
                # Calculate start MOY
                start_day_of_year = start_datetime.timetuple().tm_yday
                start_moy = (start_day_of_year - 1) * 1440 + start_datetime.hour * 60 + start_datetime.minute
                
                # Validate start time is not in the past
                if start_datetime < now:
                    return jsonify(TIMResponse(success=False, error='Start time cannot be in the past').dict()), 400
                    
            except ValueError:
                return jsonify(TIMResponse(success=False, error='Invalid start time format. Use YYYY-MM-DD HH:MM').dict()), 400
        else:
            # Default to current time if not specified
            start_moy = current_moy
        
        # Parse duration time
        duration_minutes = tim_request.durationTime
        
        # Create ITIS content
        advisory_items = [AdvisoryItem(item=ITISItem(itis=code)) for code in tim_request.itisCodes]
        content = Content(advisory=advisory_items)
        
        # Generate packet ID in 9-octet hex format (18 hex characters)
        # First 3 bytes: GNIS code for the deployment area
        # Remaining 6 bytes: timestamp-based unique identifier
        timestamp_part = int(now.timestamp()) & 0xFFFFFFFFFFFF  # Use last 6 bytes of timestamp
        packet_id = f"{local_converter.gnis_code:06X}{timestamp_part:012X}"  # 18-character hex string
        
        # Create complete TIM message with proper ordering using Pydantic models
        data_frame = DataFrame(
            doNotUse1=0,
            frameType=tim_request.frameType,
            msgId=MessageId(),
            startYear=start_year,
            startTime=start_moy,  # User-specified start time
            durationTime=duration_minutes,  # User-specified duration
            priority=tim_request.priority,
            doNotUse2=0,
            regions=[region],
            doNotUse3=0,
            doNotUse4=0,
            content=content
        )
        
        traveler_info = TravelerInformation(
            msgCnt=0,
            timeStamp=current_moy,  # Current MOY for timestamp
            packetID=packet_id,
            dataFrames=[data_frame]
        )
        
        tim_message = TIMMessage(value=traveler_info)
        
        # Try to encode the TIM message using external API
        encoded_hex = None
        try:
            print(f"Sending TIM message to external API: {tim_message.json(indent=2)}")
            response = requests.post(
                "http://localhost:4000/jer/uper/hex",
                json=tim_message.dict(),
                headers={"Content-Type": "application/json"},
                timeout=10
            )
            if response.status_code == 200:
                encoded_hex = response.text
                print(f"Successfully encoded TIM message to hex: {encoded_hex[:50]}...")
            else:
                print(f"External API returned status {response.status_code}: {response.text}")
                print(f"Request body sent: {tim_message.json(indent=2)}")
        except Exception as e:
            print(f"Failed to encode with external API: {str(e)}")
            encoded_hex = None
        
        return jsonify(TIMResponse(
            success=True,
            tim_message=tim_message,
            encoded_hex=encoded_hex
        ).dict())
        
    except Exception as e:
        print(f"Error in generate_tim: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify(TIMResponse(success=False, error=str(e)).dict()), 500

@app.route('/api/decode-uper', methods=['POST'])
def decode_uper():
    """Decode UPER hex message to JSON using external API"""
    try:
        uper_hex = request.get_data(as_text=True)
        
        if not uper_hex or not uper_hex.strip():
            return jsonify(DecodeResponse(success=False, error='No UPER hex data provided').dict()), 400
        
        # Clean the hex string (remove whitespace, newlines, etc.)
        uper_hex = uper_hex.strip()
        
        print(f"Decoding UPER hex: {uper_hex[:50]}...")
        
        # Send to external API for decoding
        response = requests.post(
            "http://localhost:4000/uper/hex/jer",
            data=uper_hex,
            headers={"Content-Type": "text/plain"},
            timeout=10
        )
        
        if response.status_code == 200:
            decoded_json = response.json()
            print(f"Successfully decoded UPER hex to JSON")
            return jsonify(DecodeResponse(
                success=True,
                decoded_message=decoded_json
            ).dict())
        else:
            print(f"External API returned status {response.status_code}: {response.text}")
            return jsonify(DecodeResponse(success=False, error=f'Failed to decode UPER hex: {response.text}').dict()), 400
            
    except Exception as e:
        print(f"Error in decode_uper: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify(DecodeResponse(success=False, error=str(e)).dict()), 500

@app.route('/api/validate-tim-json', methods=['POST'])
def validate_tim_json():
    """Validate and parse uploaded JSON TIM message"""
    try:
        data = request.get_json()
        
        if not data:
            return jsonify(ValidationResponse(success=False, error='No JSON data provided').dict()), 400
        
        # Basic validation that this looks like a TIM message
        if 'messageId' not in data or data['messageId'] != 31:
            return jsonify(ValidationResponse(success=False, error='Invalid TIM message: messageId must be 31').dict()), 400
        
        if 'value' not in data or 'TravelerInformation' not in data['value']:
            return jsonify(ValidationResponse(success=False, error='Invalid TIM message: missing TravelerInformation').dict()), 400
        
        # Extract ITIS codes from the message
        itis_codes = []
        try:
            ti = data['value']['TravelerInformation']
            if 'dataFrames' in ti and len(ti['dataFrames']) > 0:
                df = ti['dataFrames'][0]
                if 'content' in df and 'advisory' in df['content']:
                    for item in df['content']['advisory']:
                        if 'item' in item and 'itis' in item['item']:
                            itis_codes.append(item['item']['itis'])
        except Exception as e:
            print(f"Warning: Could not extract ITIS codes: {e}")
        
        # Extract message settings from the first data frame
        message_settings = {}
        try:
            ti = data['value']['TravelerInformation']
            if 'dataFrames' in ti and len(ti['dataFrames']) > 0:
                df = ti['dataFrames'][0]
                
                # Extract priority
                if 'priority' in df:
                    message_settings['priority'] = df['priority']
                
                # Extract frame type
                if 'frameType' in df:
                    message_settings['frameType'] = df['frameType']
                
                # Extract lane width from regions
                if 'regions' in df and len(df['regions']) > 0:
                    region = df['regions'][0]
                    if 'laneWidth' in region:
                        message_settings['laneWidth'] = region['laneWidth']
                    if 'directionality' in region:
                        message_settings['directionality'] = region['directionality']
                
                # Extract start year and time
                if 'startYear' in df:
                    message_settings['startYear'] = df['startYear']
                if 'startTime' in df:
                    message_settings['startTime'] = df['startTime']
                if 'durationTime' in df:
                    message_settings['durationTime'] = df['durationTime']
                
        except Exception as e:
            print(f"Warning: Could not extract message settings: {e}")
        
        # Extract coordinates from regions if present
        coordinates = []
        try:
            ti = data['value']['TravelerInformation']
            if 'dataFrames' in ti and len(ti['dataFrames']) > 0:
                df = ti['dataFrames'][0]
                if 'regions' in df and len(df['regions']) > 0:
                    region = df['regions'][0]
                    
                    # Extract anchor point
                    if 'anchor' in region:
                        anchor = region['anchor']
                        anchor_lat = anchor['lat'] / 1e7  # Convert from J2735 format
                        anchor_lon = anchor['long'] / 1e7
                        coordinates.append([anchor_lat, anchor_lon])
                    
                    # Extract path nodes
                    if 'description' in region and 'path' in region['description']:
                        path = region['description']['path']
                        if 'offset' in path:
                            offset = path['offset']
                            
                            # Handle both xy and ll offsets
                            if 'xy' in offset and 'nodes' in offset['xy']:
                                # XY nodes - need to convert back to lat/lon
                                nodes = offset['xy']['nodes']
                                prev_lat, prev_lon = coordinates[0] if coordinates else (0, 0)
                                
                                for node in nodes:
                                    if 'delta' in node:
                                        node_type = next(iter(node['delta'].keys()))
                                        if node_type.startswith('node-XY'):
                                            xy_data = node['delta'][node_type]
                                            # Convert cm back to meters, then to lat/lon offset
                                            x_meters = xy_data['x'] / 100
                                            y_meters = xy_data['y'] / 100
                                            
                                            # Simple approximation - in practice you'd need proper projection
                                            # This is a rough conversion for small distances
                                            lat_offset = y_meters / 111320  # meters to degrees
                                            lon_offset = x_meters / (111320 * math.cos(math.radians(prev_lat)))
                                            
                                            new_lat = prev_lat + lat_offset
                                            new_lon = prev_lon + lon_offset
                                            coordinates.append([new_lat, new_lon])
                                            prev_lat, prev_lon = new_lat, new_lon
                            
                            elif 'll' in offset and 'nodes' in offset['ll']:
                                # LL nodes - lat/lon offsets
                                nodes = offset['ll']['nodes']
                                prev_lat, prev_lon = coordinates[0] if coordinates else (0, 0)
                                
                                for node in nodes:
                                    if 'delta' in node:
                                        node_type = next(iter(node['delta'].keys()))
                                        if node_type.startswith('node-LL'):
                                            ll_data = node['delta'][node_type]
                                            # Convert from J2735 format
                                            lat_offset = ll_data['lat'] / 1e7
                                            lon_offset = ll_data['lon'] / 1e7
                                            
                                            new_lat = prev_lat + lat_offset
                                            new_lon = prev_lon + lon_offset
                                            coordinates.append([new_lat, new_lon])
                                            prev_lat, prev_lon = new_lat, new_lon
                                        
                                        elif node_type == 'node-LatLon':
                                            # Absolute lat/lon coordinates
                                            ll_data = node['delta'][node_type]
                                            lat = ll_data['lat'] / 1e7
                                            lon = ll_data['long'] / 1e7
                                            coordinates.append([lat, lon])
                                            prev_lat, prev_lon = lat, lon
        except Exception as e:
            print(f"Warning: Could not extract coordinates: {e}")
        
        return jsonify(ValidationResponse(
            success=True,
            tim_message=data,
            itis_codes=itis_codes,
            coordinates=coordinates,
            message_settings=message_settings
        ).dict())
        
    except Exception as e:
        print(f"Error in validate_tim_json: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify(ValidationResponse(success=False, error=str(e)).dict()), 500

@app.route('/api/validate-itis', methods=['POST'])
def validate_itis():
    """Validate ITIS codes (placeholder - you can add a real ITIS database)"""
    data = request.get_json()
    itis_code = data.get('itisCode')
    
    # This is a simple validation - you can expand this with a real ITIS database
    if itis_code and isinstance(itis_code, int) and 0 <= itis_code <= 65535:
        return jsonify({'valid': True})
    else:
        return jsonify({'valid': False, 'error': 'ITIS code must be an integer between 0 and 65535'})

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
