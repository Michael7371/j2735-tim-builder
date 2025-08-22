from pydantic import BaseModel, Field, validator
from typing import List, Optional, Union, Literal
from datetime import datetime
from enum import Enum


class FrameType(str, Enum):
    ADVISORY = "advisory"
    ROAD_SIGNAGE = "roadSignage"
    COMMERCIAL_SIGNAGE = "commercialSignage"


class Directionality(str, Enum):
    BOTH = "both"
    FORWARD = "forward"
    BACKWARD = "backward"


class NodeType(str, Enum):
    XY1 = "node-XY1"
    XY2 = "node-XY2"
    XY3 = "node-XY3"
    XY4 = "node-XY4"
    XY5 = "node-XY5"
    XY6 = "node-XY6"
    LL1 = "node-LL1"
    LL2 = "node-LL2"
    LL3 = "node-LL3"
    LL4 = "node-LL4"
    LL5 = "node-LL5"
    LL6 = "node-LL6"
    LATLON = "node-LatLon"


class XYNode(BaseModel):
    x: int = Field(..., description="X offset in centimeters")
    y: int = Field(..., description="Y offset in centimeters")


class LLNode(BaseModel):
    lat: int = Field(..., description="Latitude offset in 1/10th microdegrees")
    lon: int = Field(..., description="Longitude offset in 1/10th microdegrees")


class LatLonNode(BaseModel):
    lat: int = Field(..., description="Absolute latitude in 1/10th microdegrees")
    long: int = Field(..., description="Absolute longitude in 1/10th microdegrees")


class NodeDelta(BaseModel):
    node_xy1: Optional[XYNode] = Field(None, alias="node-XY1")
    node_xy2: Optional[XYNode] = Field(None, alias="node-XY2")
    node_xy3: Optional[XYNode] = Field(None, alias="node-XY3")
    node_xy4: Optional[XYNode] = Field(None, alias="node-XY4")
    node_xy5: Optional[XYNode] = Field(None, alias="node-XY5")
    node_xy6: Optional[XYNode] = Field(None, alias="node-XY6")
    node_ll1: Optional[LLNode] = Field(None, alias="node-LL1")
    node_ll2: Optional[LLNode] = Field(None, alias="node-LL2")
    node_ll3: Optional[LLNode] = Field(None, alias="node-LL3")
    node_ll4: Optional[LLNode] = Field(None, alias="node-LL4")
    node_ll5: Optional[LLNode] = Field(None, alias="node-LL5")
    node_ll6: Optional[LLNode] = Field(None, alias="node-LL6")
    node_latlon: Optional[LatLonNode] = Field(None, alias="node-LatLon")

    class Config:
        allow_population_by_field_name = True


class Node(BaseModel):
    delta: NodeDelta


class XYOffset(BaseModel):
    nodes: List[Node]


class LLOffset(BaseModel):
    nodes: List[Node]


class PathOffset(BaseModel):
    xy: Optional[XYOffset] = None
    ll: Optional[LLOffset] = None


class Path(BaseModel):
    offset: PathOffset


class Description(BaseModel):
    path: Path


class Anchor(BaseModel):
    lat: int = Field(..., description="Latitude in 1/10th microdegrees")
    long: int = Field(..., description="Longitude in 1/10th microdegrees")
    elevation: int = Field(-4096, description="Elevation in decimeters")


class Region(BaseModel):
    anchor: Anchor
    laneWidth: int = Field(2500, description="Lane width in centimeters")
    directionality: Directionality = Directionality.BOTH
    closedPath: bool = False
    description: Description


class ITISItem(BaseModel):
    itis: int = Field(..., ge=0, le=65535, description="ITIS code")


class AdvisoryItem(BaseModel):
    item: ITISItem


class Content(BaseModel):
    advisory: List[AdvisoryItem]


class MessageId(BaseModel):
    furtherInfoID: str = "0000"


class DataFrame(BaseModel):
    doNotUse1: int = 0
    frameType: FrameType = FrameType.ADVISORY
    msgId: MessageId
    startYear: int
    startTime: int = Field(..., description="Start time in Minute of Year (MOY)")
    durationTime: int = Field(..., ge=1, le=1440, description="Duration in minutes")
    priority: int = Field(1, ge=0, le=7, description="Priority level")
    doNotUse2: int = 0
    regions: List[Region]
    doNotUse3: int = 0
    doNotUse4: int = 0
    content: Content


class TravelerInformation(BaseModel):
    msgCnt: int = 0
    timeStamp: int = Field(..., description="Current time in Minute of Year (MOY)")
    packetID: str = Field(..., description="18-character hex packet ID")
    dataFrames: List[DataFrame]


class TIMMessage(BaseModel):
    messageId: int = 31
    value: TravelerInformation

    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }


class TIMRequest(BaseModel):
    coordinates: List[List[float]] = Field(..., min_items=2, description="List of [lat, lon] coordinates")
    itisCodes: List[int] = Field(..., min_items=1, description="List of ITIS codes")
    priority: int = Field(1, ge=0, le=7)
    frameType: FrameType = FrameType.ADVISORY
    laneWidth: int = Field(2500, ge=0, le=10000)
    directionality: Directionality = Directionality.BOTH
    gnisCode: Optional[str] = ""
    startTime: Optional[str] = None
    durationTime: int = Field(480, ge=1, le=1440)

    @validator('coordinates')
    def validate_coordinates(cls, v):
        for coord in v:
            if len(coord) != 2:
                raise ValueError("Each coordinate must be [lat, lon]")
            lat, lon = coord
            if not (-90 <= lat <= 90):
                raise ValueError("Latitude must be between -90 and 90")
            if not (-180 <= lon <= 180):
                raise ValueError("Longitude must be between -180 and 180")
        return v

    @validator('itisCodes')
    def validate_itis_codes(cls, v):
        for code in v:
            if not (0 <= code <= 65535):
                raise ValueError("ITIS codes must be between 0 and 65535")
        return v

    @validator('startTime')
    def validate_start_time(cls, v):
        if v is not None:
            try:
                datetime.strptime(v, "%Y-%m-%d %H:%M")
            except ValueError:
                raise ValueError("Start time must be in format 'YYYY-MM-DD HH:MM'")
        return v


class TIMResponse(BaseModel):
    success: bool
    tim_message: Optional[TIMMessage] = None
    encoded_hex: Optional[str] = None
    error: Optional[str] = None


class ValidationResponse(BaseModel):
    success: bool
    tim_message: Optional[dict] = None
    itis_codes: List[int] = []
    coordinates: List[List[float]] = []
    message_settings: Optional[dict] = None
    error: Optional[str] = None


class DecodeResponse(BaseModel):
    success: bool
    decoded_message: Optional[dict] = None
    error: Optional[str] = None
