"""
Core AI Agent for Customer Service
Integrates Amazon Bedrock, Lex, Comprehend, and other AWS AI services
"""

import asyncio
import base64
import json
import logging
import time
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime, timezone

import boto3
from botocore.exceptions import ClientError, BotoCoreError
import numpy as np

from .models import (
    ChatResponse, IntentInfo, SentimentInfo, IntentType, 
    SentimentType, MessageType, KnowledgeDocument
)
from .knowledge_base import KnowledgeBase
from .intent_recognizer import IntentRecognizer
from .sentiment_analyzer import SentimentAnalyzer

logger = logging.getLogger(__name__)

class CustomerServiceAIAgent:
    """
    Main AI agent class that orchestrates all AI services for customer service
    """
    
    def __init__(self):
        """Initialize the AI agent with AWS clients and components"""
        self.bedrock_client = boto3.client('bedrock-runtime')
        self.lex_client = boto3.client('lexv2-runtime')
        self.comprehend_client = boto3.client('comprehend')
        self.transcribe_client = boto3.client('transcribe')
        self.rekognition_client = boto3.client('rekognition')
        
        # Initialize components
        self.knowledge_base = KnowledgeBase()
        self.intent_recognizer = IntentRecognizer()
        self.sentiment_analyzer = SentimentAnalyzer()
        
        # Configuration
        self.default_model_id = "anthropic.claude-3-sonnet-20240229-v1:0"
        self.fallback_model_id = "amazon.titan-text-express-v1"
        self.max_context_length = 4000
        self.confidence_threshold = 0.7
        
        # System prompt template
        self.system_prompt = """You are a helpful customer service AI agent for a technology company. Your role is to:

1. Provide accurate and helpful information to customer inquiries
2. Maintain a professional and empathetic tone
3. Escalate complex issues when necessary
4. Use the provided knowledge base to give accurate responses
5. Ask clarifying questions when customer needs are unclear

Company Information:
- We provide software solutions and IT services
- Our support hours are 24/7
- We offer technical support, billing assistance, and general information

Guidelines:
- Always be polite and professional
- If you don't know something, say so and offer to connect them with a human agent
- For technical issues, ask for specific error messages or symptoms
- For billing questions, ask for account details or order numbers
- Escalate immediately if the customer seems very frustrated or mentions legal action

Current conversation context: {context}

Knowledge base information: {knowledge}

Respond in a helpful, professional manner."""

    async def process_text_message(
        self,
        message: str,
        session_id: str,
        user_context: Optional[Dict[str, Any]] = None,
        original_audio: Optional[str] = None,
        image_context: Optional[str] = None
    ) -> ChatResponse:
        """
        Process a text message and generate an appropriate response
        
        Args:
            message: User's text message
            session_id: Session identifier
            user_context: User context information
            original_audio: Original audio data if from voice input
            image_context: Image analysis context if from image input
            
        Returns:
            ChatResponse with AI-generated response and metadata
        """
        start_time = time.time()
        
        try:
            logger.info(f"Processing text message for session {session_id}: {message[:100]}...")
            
            # Step 1: Intent Recognition
            intent_info = await self.intent_recognizer.recognize_intent(message)
            logger.info(f"Detected intent: {intent_info.intent_type} (confidence: {intent_info.confidence})")
            
            # Step 2: Sentiment Analysis
            sentiment_info = await self.sentiment_analyzer.analyze_sentiment(message)
            logger.info(f"Detected sentiment: {sentiment_info.sentiment_type} (confidence: {sentiment_info.confidence})")
            
            # Step 3: Knowledge Retrieval
            knowledge_results = await self.knowledge_base.search_relevant_knowledge(
                query=message,
                intent=intent_info.intent_type,
                limit=3
            )
            
            # Step 4: Generate Response
            response = await self._generate_response(
                message=message,
                intent=intent_info,
                sentiment=sentiment_info,
                knowledge_results=knowledge_results,
                user_context=user_context,
                image_context=image_context
            )
            
            # Step 5: Calculate confidence and suggested actions
            confidence = self._calculate_response_confidence(intent_info, sentiment_info, knowledge_results)
            suggested_actions = self._generate_suggested_actions(intent_info, sentiment_info)
            
            processing_time = (time.time() - start_time) * 1000  # Convert to milliseconds
            
            logger.info(f"Generated response in {processing_time:.2f}ms")
            
            return ChatResponse(
                success=True,
                message="Response generated successfully",
                response=response,
                session_id=session_id,
                intent=intent_info,
                sentiment=sentiment_info,
                confidence=confidence,
                suggested_actions=suggested_actions,
                knowledge_sources=[doc.title for doc in knowledge_results]
            )
            
        except Exception as e:
            logger.error(f"Error processing text message: {e}")
            return ChatResponse(
                success=False,
                message="I apologize, but I encountered an error processing your request. Please try again or contact human support.",
                response="I apologize, but I encountered an error processing your request. Please try again or contact human support.",
                session_id=session_id,
                confidence=0.0
            )

    async def transcribe_audio(self, audio_data: str) -> str:
        """
        Transcribe audio data to text using Amazon Transcribe
        
        Args:
            audio_data: Base64 encoded audio data
            
        Returns:
            Transcribed text
        """
        try:
            logger.info("Starting audio transcription")
            
            # Decode base64 audio data
            audio_bytes = base64.b64decode(audio_data)
            
            # For real-time transcription, we'll use the async transcribe service
            # In production, you might want to use Amazon Transcribe Streaming
            
            # For now, we'll simulate transcription (replace with actual implementation)
            # This is a placeholder - implement actual transcription logic
            
            # Placeholder transcription (remove in production)
            transcribed_text = "I need help with my account"  # Replace with actual transcription
            
            logger.info(f"Audio transcribed successfully: {transcribed_text}")
            return transcribed_text
            
        except Exception as e:
            logger.error(f"Error transcribing audio: {e}")
            raise Exception(f"Failed to transcribe audio: {str(e)}")

    async def analyze_image(self, image_data: str) -> str:
        """
        Analyze image data using Amazon Rekognition
        
        Args:
            image_data: Base64 encoded image data
            
        Returns:
            Image analysis description
        """
        try:
            logger.info("Starting image analysis")
            
            # Decode base64 image data
            image_bytes = base64.b64decode(image_data)
            
            # Analyze image with Rekognition
            response = self.rekognition_client.detect_labels(
                Image={'Bytes': image_bytes},
                MaxLabels=10,
                MinConfidence=70.0
            )
            
            # Extract labels and descriptions
            labels = [label['Name'] for label in response['Labels']]
            descriptions = []
            
            for label in response['Labels']:
                if 'Instances' in label:
                    for instance in label['Instances']:
                        if 'BoundingBox' in instance:
                            bbox = instance['BoundingBox']
                            descriptions.append(f"{label['Name']} at position {bbox}")
            
            # Combine analysis results
            analysis = f"Image contains: {', '.join(labels)}"
            if descriptions:
                analysis += f". Objects detected: {'; '.join(descriptions)}"
            
            logger.info(f"Image analysis completed: {analysis}")
            return analysis
            
        except Exception as e:
            logger.error(f"Error analyzing image: {e}")
            return "Unable to analyze image. Please provide a text description of your issue."

    async def _generate_response(
        self,
        message: str,
        intent: IntentInfo,
        sentiment: SentimentInfo,
        knowledge_results: List[KnowledgeDocument],
        user_context: Optional[Dict[str, Any]] = None,
        image_context: Optional[str] = None
    ) -> str:
        """
        Generate AI response using Amazon Bedrock
        
        Args:
            message: User message
            intent: Detected intent
            sentiment: Sentiment analysis
            knowledge_results: Relevant knowledge base results
            user_context: User context
            image_context: Image analysis context
            
        Returns:
            Generated response text
        """
        try:
            # Prepare context for the AI model
            context = self._prepare_context(intent, sentiment, user_context, image_context)
            
            # Prepare knowledge base information
            knowledge_text = self._prepare_knowledge_text(knowledge_results)
            
            # Create the prompt
            prompt = self.system_prompt.format(
                context=context,
                knowledge=knowledge_text
            )
            
            # Add user message
            full_prompt = f"{prompt}\n\nUser: {message}\n\nAssistant:"
            
            # Generate response using Bedrock
            response = await self._call_bedrock_model(full_prompt)
            
            return response
            
        except Exception as e:
            logger.error(f"Error generating response: {e}")
            return self._generate_fallback_response(intent, sentiment)

    async def _call_bedrock_model(self, prompt: str) -> str:
        """
        Call Amazon Bedrock model to generate response
        
        Args:
            prompt: Input prompt for the model
            
        Returns:
            Generated response text
        """
        try:
            # Prepare the request payload for Claude
            payload = {
                "anthropic_version": "bedrock-2023-05-31",
                "max_tokens": 1000,
                "messages": [
                    {
                        "role": "user",
                        "content": prompt
                    }
                ]
            }
            
            # Call Bedrock
            response = self.bedrock_client.invoke_model(
                modelId=self.default_model_id,
                body=json.dumps(payload)
            )
            
            # Parse response
            response_body = json.loads(response['body'].read())
            generated_text = response_body['content'][0]['text']
            
            return generated_text.strip()
            
        except ClientError as e:
            logger.error(f"Bedrock API error: {e}")
            # Try fallback model
            return await self._call_fallback_model(prompt)
        except Exception as e:
            logger.error(f"Unexpected error calling Bedrock: {e}")
            raise

    async def _call_fallback_model(self, prompt: str) -> str:
        """
        Call fallback model if primary model fails
        
        Args:
            prompt: Input prompt
            
        Returns:
            Generated response text
        """
        try:
            # Use Titan as fallback
            payload = {
                "inputText": prompt,
                "textGenerationConfig": {
                    "maxTokenCount": 1000,
                    "temperature": 0.7,
                    "topP": 0.9
                }
            }
            
            response = self.bedrock_client.invoke_model(
                modelId=self.fallback_model_id,
                body=json.dumps(payload)
            )
            
            response_body = json.loads(response['body'].read())
            generated_text = response_body['results'][0]['outputText']
            
            return generated_text.strip()
            
        except Exception as e:
            logger.error(f"Fallback model also failed: {e}")
            return "I apologize, but I'm having trouble generating a response right now. Please try again or contact human support."

    def _prepare_context(
        self,
        intent: IntentInfo,
        sentiment: SentimentInfo,
        user_context: Optional[Dict[str, Any]] = None,
        image_context: Optional[str] = None
    ) -> str:
        """Prepare context string for AI model"""
        context_parts = []
        
        # Intent context
        context_parts.append(f"Intent: {intent.intent_type.value}")
        if intent.entities:
            context_parts.append(f"Entities: {', '.join([str(e) for e in intent.entities])}")
        
        # Sentiment context
        context_parts.append(f"Sentiment: {sentiment.sentiment_type.value}")
        
        # User context
        if user_context:
            if 'previous_issues' in user_context:
                context_parts.append(f"Previous issues: {user_context['previous_issues']}")
            if 'account_type' in user_context:
                context_parts.append(f"Account type: {user_context['account_type']}")
        
        # Image context
        if image_context:
            context_parts.append(f"Image analysis: {image_context}")
        
        return "; ".join(context_parts)

    def _prepare_knowledge_text(self, knowledge_results: List[KnowledgeDocument]) -> str:
        """Prepare knowledge base text for AI model"""
        if not knowledge_results:
            return "No specific knowledge base information available for this query."
        
        knowledge_texts = []
        for doc in knowledge_results:
            knowledge_texts.append(f"Title: {doc.title}\nContent: {doc.content[:200]}...")
        
        return "\n\n".join(knowledge_texts)

    def _calculate_response_confidence(
        self,
        intent: IntentInfo,
        sentiment: SentimentInfo,
        knowledge_results: List[KnowledgeDocument]
    ) -> float:
        """Calculate overall response confidence score"""
        # Intent confidence (40% weight)
        intent_confidence = intent.confidence * 0.4
        
        # Sentiment confidence (30% weight)
        sentiment_confidence = sentiment.confidence * 0.3
        
        # Knowledge availability (30% weight)
        knowledge_confidence = min(len(knowledge_results) / 3.0, 1.0) * 0.3
        
        total_confidence = intent_confidence + sentiment_confidence + knowledge_confidence
        
        return min(total_confidence, 1.0)

    def _generate_suggested_actions(
        self,
        intent: IntentInfo,
        sentiment: SentimentInfo
    ) -> List[str]:
        """Generate suggested next actions based on intent and sentiment"""
        actions = []
        
        # Intent-based actions
        if intent.intent_type == IntentType.BILLING:
            actions.extend([
                "Check account balance",
                "View recent transactions",
                "Update payment method"
            ])
        elif intent.intent_type == IntentType.TECHNICAL_SUPPORT:
            actions.extend([
                "Run diagnostic tests",
                "Check system status",
                "Schedule support call"
            ])
        elif intent.intent_type == IntentType.COMPLAINT:
            actions.extend([
                "Submit formal complaint",
                "Request manager callback",
                "Escalate to supervisor"
            ])
        
        # Sentiment-based actions
        if sentiment.sentiment_type == SentimentType.NEGATIVE:
            actions.append("Request human agent assistance")
            actions.append("Schedule follow-up call")
        
        # Default actions
        if not actions:
            actions.extend([
                "Ask clarifying questions",
                "Provide general information",
                "Connect to relevant department"
            ])
        
        return actions[:5]  # Limit to 5 suggestions

    def _generate_fallback_response(
        self,
        intent: IntentInfo,
        sentiment: SentimentInfo
    ) -> str:
        """Generate fallback response when AI generation fails"""
        if intent.intent_type == IntentType.COMPLAINT and sentiment.sentiment_type == SentimentType.NEGATIVE:
            return "I understand you're experiencing issues and I want to help. Let me connect you with a human agent who can better assist you with your concerns."
        elif intent.intent_type == IntentType.TECHNICAL_SUPPORT:
            return "I'd like to help you with your technical issue. Could you please provide more details about the problem you're experiencing?"
        else:
            return "Thank you for your message. I'm here to help. Could you please provide more details about what you need assistance with?"

    async def get_conversation_summary(self, session_id: str) -> str:
        """Generate a summary of the conversation for the session"""
        try:
            # This would typically get conversation history from the session manager
            # For now, return a placeholder
            return "Conversation summary not available yet."
        except Exception as e:
            logger.error(f"Error generating conversation summary: {e}")
            return "Unable to generate conversation summary."

    async def escalate_conversation(
        self,
        session_id: str,
        reason: str,
        priority: str = "medium"
    ) -> Dict[str, Any]:
        """Escalate conversation to human agent"""
        try:
            escalation_data = {
                "session_id": session_id,
                "reason": reason,
                "priority": priority,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "status": "pending"
            }
            
            # In production, this would create a ticket in your helpdesk system
            logger.info(f"Escalating conversation {session_id}: {reason}")
            
            return {
                "success": True,
                "escalation_id": f"ESC_{session_id}_{int(time.time())}",
                "message": "Your conversation has been escalated to a human agent. They will contact you shortly.",
                "estimated_wait_time": "5-10 minutes"
            }
            
        except Exception as e:
            logger.error(f"Error escalating conversation: {e}")
            return {
                "success": False,
                "message": "Failed to escalate conversation. Please try again or contact support directly."
            }
