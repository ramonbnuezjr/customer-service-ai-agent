"""
Multi-Modal Customer Service AI Agent - Main Application
FastAPI-based REST API with WebSocket support for real-time chat
"""

import asyncio
import json
import logging
import os
from typing import Dict, List, Optional, Any
from datetime import datetime, timezone

import boto3
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
import uvicorn

from .ai_agent import CustomerServiceAIAgent
from .models import (
    ChatRequest, ChatResponse, VoiceRequest, ImageRequest,
    SessionInfo, IntentInfo, SentimentInfo
)
from .session_manager import SessionManager
from .auth import get_current_user, User

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize FastAPI app
app = FastAPI(
    title="Customer Service AI Agent",
    description="Multi-modal AI-powered customer service system",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize AWS clients
bedrock_client = boto3.client('bedrock-runtime')
lex_client = boto3.client('lexv2-models')
comprehend_client = boto3.client('comprehend')
transcribe_client = boto3.client('transcribe')
rekognition_client = boto3.client('rekognition')

# Initialize core components
ai_agent = CustomerServiceAIAgent()
session_manager = SessionManager()

# WebSocket connection manager
class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)
        logger.info(f"WebSocket connected. Total connections: {len(self.active_connections)}")

    def disconnect(self, websocket: WebSocket):
        self.active_connections.remove(websocket)
        logger.info(f"WebSocket disconnected. Total connections: {len(self.active_connections)}")

    async def send_personal_message(self, message: str, websocket: WebSocket):
        try:
            await websocket.send_text(message)
        except Exception as e:
            logger.error(f"Error sending message: {e}")
            self.disconnect(websocket)

    async def broadcast(self, message: str):
        for connection in self.active_connections:
            try:
                await connection.send_text(message)
            except Exception as e:
                logger.error(f"Error broadcasting message: {e}")
                self.disconnect(connection)

manager = ConnectionManager()

# Health check endpoint
@app.get("/health")
async def health_check():
    """Health check endpoint for load balancers and monitoring"""
    return {
        "status": "healthy",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "version": "1.0.0",
        "services": {
            "bedrock": "available",
            "lex": "available",
            "comprehend": "available"
        }
    }

# Text chat endpoint
@app.post("/api/chat", response_model=ChatResponse)
async def chat_endpoint(
    request: ChatRequest,
    current_user: User = Depends(get_current_user)
):
    """
    Process text-based chat messages
    """
    try:
        logger.info(f"Processing chat request for session: {request.session_id}")
        
        # Get or create session
        session = session_manager.get_or_create_session(
            request.session_id, 
            current_user.user_id
        )
        
        # Process message with AI agent
        response = await ai_agent.process_text_message(
            message=request.message,
            session_id=request.session_id,
            user_context=current_user.context
        )
        
        # Update session with conversation
        session_manager.update_session(
            request.session_id,
            user_message=request.message,
            ai_response=response.response,
            intent=response.intent,
            sentiment=response.sentiment
        )
        
        return response
        
    except Exception as e:
        logger.error(f"Error processing chat request: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# Voice chat endpoint
@app.post("/api/chat/voice", response_model=ChatResponse)
async def voice_chat_endpoint(
    request: VoiceRequest,
    current_user: User = Depends(get_current_user)
):
    """
    Process voice-based chat messages
    """
    try:
        logger.info(f"Processing voice request for session: {request.session_id}")
        
        # Transcribe audio
        transcription = await ai_agent.transcribe_audio(request.audio_data)
        
        # Process transcribed text
        response = await ai_agent.process_text_message(
            message=transcription,
            session_id=request.session_id,
            user_context=current_user.context,
            original_audio=request.audio_data
        )
        
        # Update session
        session_manager.update_session(
            request.session_id,
            user_message=transcription,
            ai_response=response.response,
            intent=response.intent,
            sentiment=response.sentiment,
            audio_processed=True
        )
        
        return response
        
    except Exception as e:
        logger.error(f"Error processing voice request: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# Image analysis endpoint
@app.post("/api/chat/image", response_model=ChatResponse)
async def image_chat_endpoint(
    request: ImageRequest,
    current_user: User = Depends(get_current_user)
):
    """
    Process image-based chat messages
    """
    try:
        logger.info(f"Processing image request for session: {request.session_id}")
        
        # Analyze image
        image_analysis = await ai_agent.analyze_image(request.image_data)
        
        # Process image analysis with context
        response = await ai_agent.process_text_message(
            message=f"Image analysis: {image_analysis}. User query: {request.user_query}",
            session_id=request.session_id,
            user_context=current_user.context,
            image_context=image_analysis
        )
        
        # Update session
        session_manager.update_session(
            request.session_id,
            user_message=f"Image query: {request.user_query}",
            ai_response=response.response,
            intent=response.intent,
            sentiment=response.sentiment,
            image_processed=True
        )
        
        return response
        
    except Exception as e:
        logger.error(f"Error processing image request: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# Conversation history endpoint
@app.get("/api/chat/history/{session_id}")
async def get_chat_history(
    session_id: str,
    current_user: User = Depends(get_current_user)
):
    """
    Retrieve conversation history for a session
    """
    try:
        session = session_manager.get_session(session_id)
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")
        
        return {
            "session_id": session_id,
            "conversations": session.conversations,
            "metadata": session.metadata
        }
        
    except Exception as e:
        logger.error(f"Error retrieving chat history: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# Session management endpoints
@app.get("/api/sessions")
async def list_sessions(current_user: User = Depends(get_current_user)):
    """List all sessions for the current user"""
    try:
        sessions = session_manager.get_user_sessions(current_user.user_id)
        return {"sessions": sessions}
    except Exception as e:
        logger.error(f"Error listing sessions: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.delete("/api/sessions/{session_id}")
async def delete_session(
    session_id: str,
    current_user: User = Depends(get_current_user)
):
    """Delete a specific session"""
    try:
        session_manager.delete_session(session_id, current_user.user_id)
        return {"message": "Session deleted successfully"}
    except Exception as e:
        logger.error(f"Error deleting session: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# WebSocket endpoint for real-time chat
@app.websocket("/ws/chat/{session_id}")
async def websocket_endpoint(websocket: WebSocket, session_id: str):
    """WebSocket endpoint for real-time chat"""
    await manager.connect(websocket)
    
    try:
        while True:
            # Receive message from client
            data = await websocket.receive_text()
            message_data = json.loads(data)
            
            # Process message
            response = await ai_agent.process_text_message(
                message=message_data.get("message", ""),
                session_id=session_id,
                user_context=message_data.get("user_context", {})
            )
            
            # Send response back to client
            await manager.send_personal_message(
                json.dumps({
                    "type": "ai_response",
                    "message": response.response,
                    "intent": response.intent.dict() if response.intent else None,
                    "sentiment": response.sentiment.dict() if response.sentiment else None,
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }),
                websocket
            )
            
    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        manager.disconnect(websocket)

# Analytics endpoints
@app.get("/api/analytics/sentiment")
async def get_sentiment_analytics(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    current_user: User = Depends(get_current_user)
):
    """Get sentiment analytics for conversations"""
    try:
        analytics = session_manager.get_sentiment_analytics(
            user_id=current_user.user_id,
            start_date=start_date,
            end_date=end_date
        )
        return analytics
    except Exception as e:
        logger.error(f"Error retrieving sentiment analytics: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/analytics/intents")
async def get_intent_analytics(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    current_user: User = Depends(get_current_user)
):
    """Get intent analytics for conversations"""
    try:
        analytics = session_manager.get_intent_analytics(
            user_id=current_user.user_id,
            start_date=start_date,
            end_date=end_date
        )
        return analytics
    except Exception as e:
        logger.error(f"Error retrieving intent analytics: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# Error handlers
@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    logger.error(f"Global exception handler: {exc}")
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "error": str(exc)}
    )

if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )
