"""
Data models for the Customer Service AI Agent
Pydantic models for request/response validation and data structures
"""

from datetime import datetime
from typing import List, Optional, Dict, Any, Union
from enum import Enum
from pydantic import BaseModel, Field, validator
import base64

# Enums
class IntentType(str, Enum):
    BILLING = "billing"
    TECHNICAL_SUPPORT = "technical_support"
    GENERAL_INFORMATION = "general_information"
    COMPLAINT = "complaint"
    ACCOUNT_MANAGEMENT = "account_management"
    PRODUCT_INQUIRY = "product_inquiry"
    ORDER_STATUS = "order_status"
    REFUND_REQUEST = "refund_request"
    FEEDBACK = "feedback"
    ESCALATION = "escalation"

class SentimentType(str, Enum):
    POSITIVE = "positive"
    NEUTRAL = "neutral"
    NEGATIVE = "negative"
    MIXED = "mixed"

class MessageType(str, Enum):
    TEXT = "text"
    VOICE = "voice"
    IMAGE = "image"
    DOCUMENT = "document"

class SessionStatus(str, Enum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    ARCHIVED = "archived"

# Base Models
class BaseRequest(BaseModel):
    session_id: str = Field(..., description="Unique session identifier")
    user_id: Optional[str] = Field(None, description="User identifier")

class BaseResponse(BaseModel):
    success: bool = Field(..., description="Request success status")
    message: str = Field(..., description="Response message")
    timestamp: datetime = Field(default_factory=datetime.utcnow)

# Chat Models
class ChatRequest(BaseRequest):
    message: str = Field(..., min_length=1, max_length=1000, description="User message")
    context: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Additional context")
    message_type: MessageType = Field(default=MessageType.TEXT, description="Type of message")

class ChatResponse(BaseResponse):
    response: str = Field(..., description="AI agent response")
    session_id: str = Field(..., description="Session identifier")
    intent: Optional['IntentInfo'] = Field(None, description="Detected intent")
    sentiment: Optional['SentimentInfo'] = Field(None, description="Sentiment analysis")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Response confidence score")
    suggested_actions: Optional[List[str]] = Field(default_factory=list, description="Suggested next actions")
    knowledge_sources: Optional[List[str]] = Field(default_factory=list, description="Knowledge sources used")

# Voice Models
class VoiceRequest(BaseRequest):
    audio_data: str = Field(..., description="Base64 encoded audio data")
    audio_format: str = Field(default="wav", description="Audio format (wav, mp3, etc.)")
    sample_rate: Optional[int] = Field(None, description="Audio sample rate")
    language_code: str = Field(default="en-US", description="Language code for transcription")
    user_query: Optional[str] = Field(None, description="Optional text query with audio")

    @validator('audio_data')
    def validate_audio_data(cls, v):
        try:
            # Validate base64 encoding
            base64.b64decode(v)
            return v
        except Exception:
            raise ValueError('audio_data must be valid base64 encoded string')

# Image Models
class ImageRequest(BaseRequest):
    image_data: str = Field(..., description="Base64 encoded image data")
    image_format: str = Field(default="jpeg", description="Image format (jpeg, png, etc.)")
    user_query: str = Field(..., description="User query about the image")
    max_labels: int = Field(default=10, description="Maximum number of labels to return")

    @validator('image_data')
    def validate_image_data(cls, v):
        try:
            # Validate base64 encoding
            base64.b64decode(v)
            return v
        except Exception:
            raise ValueError('image_data must be valid base64 encoded string')

# Intent Models
class IntentInfo(BaseModel):
    intent_type: IntentType = Field(..., description="Type of detected intent")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Intent confidence score")
    entities: List[Dict[str, Any]] = Field(default_factory=list, description="Extracted entities")
    slots: Dict[str, Any] = Field(default_factory=dict, description="Filled slots")
    utterances: List[str] = Field(default_factory=list, description="Training utterances")

# Sentiment Models
class SentimentInfo(BaseModel):
    sentiment_type: SentimentType = Field(..., description="Detected sentiment")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Sentiment confidence score")
    scores: Dict[str, float] = Field(default_factory=dict, description="Sentiment scores for each category")
    mixed_sentiment: Optional[Dict[str, float]] = Field(None, description="Mixed sentiment breakdown")

# Session Models
class ConversationTurn(BaseModel):
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    user_message: str = Field(..., description="User message")
    ai_response: str = Field(..., description="AI response")
    intent: Optional[IntentInfo] = Field(None, description="Detected intent")
    sentiment: Optional[SentimentInfo] = Field(None, description="Sentiment analysis")
    message_type: MessageType = Field(default=MessageType.TEXT)
    processing_time_ms: Optional[int] = Field(None, description="Processing time in milliseconds")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional metadata")

class SessionInfo(BaseModel):
    session_id: str = Field(..., description="Unique session identifier")
    user_id: str = Field(..., description="User identifier")
    status: SessionStatus = Field(default=SessionStatus.ACTIVE)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    last_activity: datetime = Field(default_factory=datetime.utcnow)
    conversations: List[ConversationTurn] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Session metadata")
    total_turns: int = Field(default=0, description="Total conversation turns")
    average_response_time: Optional[float] = Field(None, description="Average response time in seconds")

    @validator('total_turns', pre=True, always=True)
    def set_total_turns(cls, v, values):
        if 'conversations' in values:
            return len(values['conversations'])
        return v

# User Models
class UserProfile(BaseModel):
    user_id: str = Field(..., description="Unique user identifier")
    email: Optional[str] = Field(None, description="User email")
    name: Optional[str] = Field(None, description="User name")
    preferences: Dict[str, Any] = Field(default_factory=dict, description="User preferences")
    created_at: datetime = Field(default_factory=datetime.utcnow)
    last_login: Optional[datetime] = Field(None, description="Last login timestamp")
    total_sessions: int = Field(default=0, description="Total number of sessions")
    average_satisfaction: Optional[float] = Field(None, ge=0.0, le=5.0, description="Average satisfaction rating")

# Analytics Models
class SentimentAnalytics(BaseModel):
    total_conversations: int = Field(..., description="Total number of conversations")
    sentiment_distribution: Dict[SentimentType, int] = Field(..., description="Count by sentiment type")
    average_sentiment_score: float = Field(..., description="Average sentiment score")
    sentiment_trend: List[Dict[str, Any]] = Field(default_factory=list, description="Sentiment over time")
    top_negative_triggers: List[str] = Field(default_factory=list, description="Common negative triggers")

class IntentAnalytics(BaseModel):
    total_conversations: int = Field(..., description="Total number of conversations")
    intent_distribution: Dict[IntentType, int] = Field(..., description="Count by intent type")
    average_confidence: float = Field(..., description="Average intent confidence")
    intent_trend: List[Dict[str, Any]] = Field(default_factory=list, description="Intent distribution over time")
    top_intents: List[Dict[str, Any]] = Field(default_factory=list, description="Most common intents")

# Knowledge Base Models
class KnowledgeDocument(BaseModel):
    document_id: str = Field(..., description="Unique document identifier")
    title: str = Field(..., description="Document title")
    content: str = Field(..., description="Document content")
    content_type: str = Field(..., description="Type of content (faq, manual, policy)")
    tags: List[str] = Field(default_factory=list, description="Document tags")
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: Optional[datetime] = Field(None, description="Last update timestamp")
    embedding: Optional[List[float]] = Field(None, description="Document embedding vector")
    relevance_score: Optional[float] = Field(None, description="Relevance score for search")

# Error Models
class ErrorResponse(BaseResponse):
    error_code: str = Field(..., description="Error code")
    error_details: Optional[Dict[str, Any]] = Field(None, description="Detailed error information")
    suggestion: Optional[str] = Field(None, description="Suggested resolution")

# WebSocket Models
class WebSocketMessage(BaseModel):
    type: str = Field(..., description="Message type")
    data: Dict[str, Any] = Field(..., description="Message data")
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    session_id: str = Field(..., description="Session identifier")

class WebSocketChatMessage(WebSocketMessage):
    type: str = Field(default="chat_message")
    data: ChatRequest = Field(..., description="Chat request data")

class WebSocketChatResponse(WebSocketMessage):
    type: str = Field(default="chat_response")
    data: ChatResponse = Field(..., description="Chat response data")

# Update forward references
ChatResponse.model_rebuild()
IntentInfo.model_rebuild()
SentimentInfo.model_rebuild()
