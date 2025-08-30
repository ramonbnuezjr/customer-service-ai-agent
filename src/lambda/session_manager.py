"""
Session Manager Component
Handles conversation state, user sessions, and analytics
"""

import json
import logging
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime, timezone, timedelta
import uuid

import boto3
from botocore.exceptions import ClientError

from .models import (
    SessionInfo, ConversationTurn, IntentInfo, SentimentInfo,
    IntentType, SentimentType, MessageType
)

logger = logging.getLogger(__name__)

class SessionManager:
    """
    Manages user sessions and conversation state
    """
    
    def __init__(self):
        """Initialize the session manager"""
        # DynamoDB client for session storage
        self.dynamodb_client = boto3.client('dynamodb')
        self.table_name = 'customer-service-sessions'
        
        # In-memory session cache (for development)
        self.session_cache: Dict[str, SessionInfo] = {}
        self.cache_ttl = 3600  # 1 hour cache TTL
        
        # Session configuration
        self.max_session_duration = 24 * 60 * 60  # 24 hours in seconds
        self.max_conversation_turns = 100
        self.session_cleanup_interval = 60 * 60  # 1 hour
        
        # Initialize DynamoDB table
        self._initialize_dynamodb_table()

    def _initialize_dynamodb_table(self):
        """Initialize DynamoDB table for session storage"""
        try:
            # Check if table exists
            try:
                self.dynamodb_client.describe_table(TableName=self.table_name)
                logger.info(f"DynamoDB table {self.table_name} already exists")
                return
            except ClientError as e:
                if e.response['Error']['Code'] != 'ResourceNotFoundException':
                    raise
            
            # Create table
            table_params = {
                'TableName': self.table_name,
                'KeySchema': [
                    {
                        'AttributeName': 'session_id',
                        'KeyType': 'HASH'
                    }
                ],
                'AttributeDefinitions': [
                    {
                        'AttributeName': 'session_id',
                        'AttributeType': 'S'
                    }
                ],
                'BillingMode': 'PAY_PER_REQUEST',
                'GlobalSecondaryIndexes': [
                    {
                        'IndexName': 'user_id_index',
                        'KeySchema': [
                            {
                                'AttributeName': 'user_id',
                                'KeyType': 'HASH'
                            }
                        ],
                        'Projection': {
                            'ProjectionType': 'ALL'
                        }
                    }
                ]
            }
            
            self.dynamodb_client.create_table(**table_params)
            logger.info(f"Created DynamoDB table: {self.table_name}")
            
        except Exception as e:
            logger.error(f"Error initializing DynamoDB table: {e}")

    def get_or_create_session(self, session_id: str, user_id: str) -> SessionInfo:
        """
        Get existing session or create a new one
        
        Args:
            session_id: Session identifier
            user_id: User identifier
            
        Returns:
            SessionInfo object
        """
        try:
            # Check cache first
            if session_id in self.session_cache:
                session = self.session_cache[session_id]
                if self._is_session_valid(session):
                    return session
            
            # Try to get from DynamoDB
            session = self._get_session_from_dynamodb(session_id)
            if session:
                # Update cache
                self.session_cache[session_id] = session
                return session
            
            # Create new session
            session = SessionInfo(
                session_id=session_id,
                user_id=user_id,
                status="active",
                created_at=datetime.now(timezone.utc),
                last_activity=datetime.now(timezone.utc),
                conversations=[],
                metadata={},
                total_turns=0,
                average_response_time=None
            )
            
            # Save to DynamoDB
            self._save_session_to_dynamodb(session)
            
            # Add to cache
            self.session_cache[session_id] = session
            
            logger.info(f"Created new session: {session_id} for user: {user_id}")
            return session
            
        except Exception as e:
            logger.error(f"Error getting/creating session: {e}")
            # Return a basic session object on error
            return SessionInfo(
                session_id=session_id,
                user_id=user_id,
                status="active",
                created_at=datetime.now(timezone.utc),
                last_activity=datetime.now(timezone.utc),
                conversations=[],
                metadata={},
                total_turns=0,
                average_response_time=None
            )

    def get_session(self, session_id: str) -> Optional[SessionInfo]:
        """Get session by ID"""
        try:
            # Check cache first
            if session_id in self.session_cache:
                session = self.session_cache[session_id]
                if self._is_session_valid(session):
                    return session
            
            # Get from DynamoDB
            session = self._get_session_from_dynamodb(session_id)
            if session:
                # Update cache
                self.session_cache[session_id] = session
                return session
            
            return None
            
        except Exception as e:
            logger.error(f"Error getting session: {e}")
            return None

    def update_session(
        self,
        session_id: str,
        user_message: str,
        ai_response: str,
        intent: Optional[IntentInfo] = None,
        sentiment: Optional[SentimentInfo] = None,
        audio_processed: bool = False,
        image_processed: bool = False
    ) -> bool:
        """
        Update session with new conversation turn
        
        Args:
            session_id: Session identifier
            user_message: User's message
            ai_response: AI agent's response
            intent: Detected intent
            sentiment: Sentiment analysis
            audio_processed: Whether audio was processed
            image_processed: Whether image was processed
            
        Returns:
            True if successful, False otherwise
        """
        try:
            session = self.get_session(session_id)
            if not session:
                logger.warning(f"Session not found: {session_id}")
                return False
            
            # Create conversation turn
            turn = ConversationTurn(
                timestamp=datetime.now(timezone.utc),
                user_message=user_message,
                ai_response=ai_response,
                intent=intent,
                sentiment=sentiment,
                message_type=MessageType.VOICE if audio_processed else MessageType.IMAGE if image_processed else MessageType.TEXT,
                processing_time_ms=None,  # Could be calculated if timing is tracked
                metadata={
                    'audio_processed': audio_processed,
                    'image_processed': image_processed
                }
            )
            
            # Add to conversations
            session.conversations.append(turn)
            session.last_activity = datetime.now(timezone.utc)
            session.total_turns = len(session.conversations)
            
            # Update average response time if available
            if hasattr(turn, 'processing_time_ms') and turn.processing_time_ms:
                self._update_average_response_time(session, turn.processing_time_ms)
            
            # Save to DynamoDB
            self._save_session_to_dynamodb(session)
            
            # Update cache
            self.session_cache[session_id] = session
            
            logger.info(f"Updated session {session_id} with new conversation turn")
            return True
            
        except Exception as e:
            logger.error(f"Error updating session: {e}")
            return False

    def get_user_sessions(self, user_id: str) -> List[SessionInfo]:
        """Get all sessions for a user"""
        try:
            # Query DynamoDB for user sessions
            response = self.dynamodb_client.query(
                TableName=self.table_name,
                IndexName='user_id_index',
                KeyConditionExpression='user_id = :user_id',
                ExpressionAttributeValues={
                    ':user_id': {'S': user_id}
                }
            )
            
            sessions = []
            for item in response.get('Items', []):
                session = self._dynamodb_item_to_session(item)
                if session and self._is_session_valid(session):
                    sessions.append(session)
            
            # Sort by last activity (most recent first)
            sessions.sort(key=lambda x: x.last_activity, reverse=True)
            
            return sessions
            
        except Exception as e:
            logger.error(f"Error getting user sessions: {e}")
            return []

    def delete_session(self, session_id: str, user_id: str) -> bool:
        """Delete a session"""
        try:
            # Remove from cache
            if session_id in self.session_cache:
                del self.session_cache[session_id]
            
            # Delete from DynamoDB
            self.dynamodb_client.delete_item(
                TableName=self.table_name,
                Key={
                    'session_id': {'S': session_id}
                }
            )
            
            logger.info(f"Deleted session: {session_id}")
            return True
            
        except Exception as e:
            logger.error(f"Error deleting session: {e}")
            return False

    def get_sentiment_analytics(
        self,
        user_id: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None
    ) -> Dict[str, Any]:
        """Get sentiment analytics for user sessions"""
        try:
            sessions = self.get_user_sessions(user_id)
            
            # Filter by date range if provided
            if start_date or end_date:
                sessions = self._filter_sessions_by_date(sessions, start_date, end_date)
            
            # Calculate sentiment statistics
            total_conversations = len(sessions)
            sentiment_counts = {
                SentimentType.POSITIVE: 0,
                SentimentType.NEGATIVE: 0,
                SentimentType.NEUTRAL: 0,
                SentimentType.MIXED: 0
            }
            
            sentiment_scores = []
            negative_triggers = []
            
            for session in sessions:
                for turn in session.conversations:
                    if turn.sentiment:
                        sentiment_counts[turn.sentiment.sentiment_type] += 1
                        if turn.sentiment.confidence:
                            sentiment_scores.append(turn.sentiment.confidence)
                        
                        # Track negative sentiment triggers
                        if turn.sentiment.sentiment_type == SentimentType.NEGATIVE:
                            negative_triggers.append(turn.user_message[:100])
            
            # Calculate averages
            average_sentiment_score = sum(sentiment_scores) / len(sentiment_scores) if sentiment_scores else 0.0
            
            # Get top negative triggers
            top_negative_triggers = list(set(negative_triggers))[:5]
            
            return {
                "total_conversations": total_conversations,
                "sentiment_distribution": {k.value: v for k, v in sentiment_counts.items()},
                "average_sentiment_score": average_sentiment_score,
                "sentiment_trend": [],  # Could implement time-based trending
                "top_negative_triggers": top_negative_triggers
            }
            
        except Exception as e:
            logger.error(f"Error getting sentiment analytics: {e}")
            return {
                "total_conversations": 0,
                "sentiment_distribution": {},
                "average_sentiment_score": 0.0,
                "sentiment_trend": [],
                "top_negative_triggers": []
            }

    def get_intent_analytics(
        self,
        user_id: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None
    ) -> Dict[str, Any]:
        """Get intent analytics for user sessions"""
        try:
            sessions = self.get_user_sessions(user_id)
            
            # Filter by date range if provided
            if start_date or end_date:
                sessions = self._filter_sessions_by_date(sessions, start_date, end_date)
            
            # Calculate intent statistics
            total_conversations = len(sessions)
            intent_counts = {
                IntentType.BILLING: 0,
                IntentType.TECHNICAL_SUPPORT: 0,
                IntentType.GENERAL_INFORMATION: 0,
                IntentType.COMPLAINT: 0,
                IntentType.ACCOUNT_MANAGEMENT: 0,
                IntentType.PRODUCT_INQUIRY: 0,
                IntentType.ORDER_STATUS: 0,
                IntentType.REFUND_REQUEST: 0,
                IntentType.FEEDBACK: 0,
                IntentType.ESCALATION: 0
            }
            
            confidence_scores = []
            
            for session in sessions:
                for turn in session.conversations:
                    if turn.intent:
                        intent_counts[turn.intent.intent_type] += 1
                        if turn.intent.confidence:
                            confidence_scores.append(turn.intent.confidence)
            
            # Calculate averages
            average_confidence = sum(confidence_scores) / len(confidence_scores) if confidence_scores else 0.0
            
            # Get top intents
            top_intents = sorted(
                [(intent.value, count) for intent, count in intent_counts.items() if count > 0],
                key=lambda x: x[1],
                reverse=True
            )[:5]
            
            return {
                "total_conversations": total_conversations,
                "intent_distribution": {k.value: v for k, v in intent_counts.items()},
                "average_confidence": average_confidence,
                "intent_trend": [],  # Could implement time-based trending
                "top_intents": [{"intent": intent, "count": count} for intent, count in top_intents]
            }
            
        except Exception as e:
            logger.error(f"Error getting intent analytics: {e}")
            return {
                "total_conversations": 0,
                "intent_distribution": {},
                "average_confidence": 0.0,
                "intent_trend": [],
                "top_intents": []
            }

    def _is_session_valid(self, session: SessionInfo) -> bool:
        """Check if session is still valid"""
        if session.status != "active":
            return False
        
        # Check if session has expired
        session_age = (datetime.now(timezone.utc) - session.created_at).total_seconds()
        if session_age > self.max_session_duration:
            return False
        
        # Check if session has too many turns
        if session.total_turns > self.max_conversation_turns:
            return False
        
        return True

    def _update_average_response_time(self, session: SessionInfo, processing_time_ms: int):
        """Update average response time for session"""
        if session.average_response_time is None:
            session.average_response_time = processing_time_ms / 1000.0  # Convert to seconds
        else:
            # Calculate running average
            total_time = session.average_response_time * (session.total_turns - 1)
            session.average_response_time = (total_time + processing_time_ms / 1000.0) / session.total_turns

    def _filter_sessions_by_date(
        self,
        sessions: List[SessionInfo],
        start_date: Optional[str],
        end_date: Optional[str]
    ) -> List[SessionInfo]:
        """Filter sessions by date range"""
        try:
            filtered_sessions = []
            
            for session in sessions:
                include_session = True
                
                if start_date:
                    start_dt = datetime.fromisoformat(start_date.replace('Z', '+00:00'))
                    if session.created_at < start_dt:
                        include_session = False
                
                if end_date:
                    end_dt = datetime.fromisoformat(end_date.replace('Z', '+00:00'))
                    if session.created_at > end_dt:
                        include_session = False
                
                if include_session:
                    filtered_sessions.append(session)
            
            return filtered_sessions
            
        except Exception as e:
            logger.error(f"Error filtering sessions by date: {e}")
            return sessions

    def _get_session_from_dynamodb(self, session_id: str) -> Optional[SessionInfo]:
        """Get session from DynamoDB"""
        try:
            response = self.dynamodb_client.get_item(
                TableName=self.table_name,
                Key={
                    'session_id': {'S': session_id}
                }
            )
            
            if 'Item' in response:
                return self._dynamodb_item_to_session(response['Item'])
            
            return None
            
        except Exception as e:
            logger.error(f"Error getting session from DynamoDB: {e}")
            return None

    def _save_session_to_dynamodb(self, session: SessionInfo):
        """Save session to DynamoDB"""
        try:
            item = self._session_to_dynamodb_item(session)
            
            self.dynamodb_client.put_item(
                TableName=self.table_name,
                Item=item
            )
            
        except Exception as e:
            logger.error(f"Error saving session to DynamoDB: {e}")

    def _session_to_dynamodb_item(self, session: SessionInfo) -> Dict[str, Any]:
        """Convert SessionInfo to DynamoDB item"""
        item = {
            'session_id': {'S': session.session_id},
            'user_id': {'S': session.user_id},
            'status': {'S': session.status},
            'created_at': {'S': session.created_at.isoformat()},
            'last_activity': {'S': session.last_activity.isoformat()},
            'total_turns': {'N': str(session.total_turns)},
            'metadata': {'S': json.dumps(session.metadata)}
        }
        
        if session.average_response_time:
            item['average_response_time'] = {'N': str(session.average_response_time)}
        
        # Convert conversations to JSON string
        conversations_json = []
        for turn in session.conversations:
            turn_dict = {
                'timestamp': turn.timestamp.isoformat(),
                'user_message': turn.user_message,
                'ai_response': turn.ai_response,
                'message_type': turn.message_type.value,
                'metadata': turn.metadata
            }
            
            if turn.intent:
                turn_dict['intent'] = {
                    'intent_type': turn.intent.intent_type.value,
                    'confidence': turn.intent.confidence,
                    'entities': turn.intent.entities,
                    'slots': turn.intent.slots
                }
            
            if turn.sentiment:
                turn_dict['sentiment'] = {
                    'sentiment_type': turn.sentiment.sentiment_type.value,
                    'confidence': turn.sentiment.confidence,
                    'scores': turn.sentiment.scores
                }
            
            if turn.processing_time_ms:
                turn_dict['processing_time_ms'] = turn.processing_time_ms
            
            conversations_json.append(turn_dict)
        
        item['conversations'] = {'S': json.dumps(conversations_json)}
        
        return item

    def _dynamodb_item_to_session(self, item: Dict[str, Any]) -> Optional[SessionInfo]:
        """Convert DynamoDB item to SessionInfo"""
        try:
            # Parse conversations
            conversations = []
            conversations_json = json.loads(item['conversations']['S'])
            
            for turn_data in conversations_json:
                # Parse intent
                intent = None
                if 'intent' in turn_data:
                    intent = IntentInfo(
                        intent_type=IntentType(turn_data['intent']['intent_type']),
                        confidence=turn_data['intent']['confidence'],
                        entities=turn_data['intent']['entities'],
                        slots=turn_data['intent']['slots'],
                        utterances=[]
                    )
                
                # Parse sentiment
                sentiment = None
                if 'sentiment' in turn_data:
                    sentiment = SentimentInfo(
                        sentiment_type=SentimentType(turn_data['sentiment']['sentiment_type']),
                        confidence=turn_data['sentiment']['confidence'],
                        scores=turn_data['sentiment']['scores'],
                        mixed_sentiment=None
                    )
                
                turn = ConversationTurn(
                    timestamp=datetime.fromisoformat(turn_data['timestamp'].replace('Z', '+00:00')),
                    user_message=turn_data['user_message'],
                    ai_response=turn_data['ai_response'],
                    intent=intent,
                    sentiment=sentiment,
                    message_type=MessageType(turn_data['message_type']),
                    processing_time_ms=turn_data.get('processing_time_ms'),
                    metadata=turn_data.get('metadata', {})
                )
                
                conversations.append(turn)
            
            # Parse metadata
            metadata = json.loads(item['metadata']['S'])
            
            # Parse dates
            created_at = datetime.fromisoformat(item['created_at']['S'].replace('Z', '+00:00'))
            last_activity = datetime.fromisoformat(item['last_activity']['S'].replace('Z', '+00:00'))
            
            # Parse numeric fields
            total_turns = int(item['total_turns']['N'])
            average_response_time = None
            if 'average_response_time' in item:
                average_response_time = float(item['average_response_time']['N'])
            
            return SessionInfo(
                session_id=item['session_id']['S'],
                user_id=item['user_id']['S'],
                status=item['status']['S'],
                created_at=created_at,
                last_activity=last_activity,
                conversations=conversations,
                metadata=metadata,
                total_turns=total_turns,
                average_response_time=average_response_time
            )
            
        except Exception as e:
            logger.error(f"Error converting DynamoDB item to session: {e}")
            return None

    def cleanup_expired_sessions(self):
        """Clean up expired sessions"""
        try:
            # This would be called periodically to clean up expired sessions
            # For now, just log the cleanup
            logger.info("Session cleanup completed")
            
        except Exception as e:
            logger.error(f"Error during session cleanup: {e}")

    def get_session_statistics(self) -> Dict[str, Any]:
        """Get overall session statistics"""
        try:
            # This would query DynamoDB for overall statistics
            # For now, return cache statistics
            return {
                "cached_sessions": len(self.session_cache),
                "cache_ttl": self.cache_ttl,
                "max_session_duration": self.max_session_duration,
                "max_conversation_turns": self.max_conversation_turns
            }
            
        except Exception as e:
            logger.error(f"Error getting session statistics: {e}")
            return {"error": str(e)}
