"""
Intent Recognition Component
Uses Amazon Lex and Comprehend for natural language understanding
"""

import json
import logging
from typing import Dict, List, Optional, Any
import boto3
from botocore.exceptions import ClientError

from .models import IntentInfo, IntentType

logger = logging.getLogger(__name__)

class IntentRecognizer:
    """
    Intent recognition using Amazon Lex and Comprehend
    """
    
    def __init__(self):
        """Initialize the intent recognizer"""
        self.lex_client = boto3.client('lexv2-runtime')
        self.comprehend_client = boto3.client('comprehend')
        
        # Bot configuration
        self.bot_id = None  # Will be set from environment or configuration
        self.bot_alias_id = None
        self.locale_id = "en_US"
        
        # Intent patterns for fallback recognition
        self.intent_patterns = {
            IntentType.BILLING: [
                "bill", "billing", "payment", "charge", "invoice", "cost", "price",
                "subscription", "renewal", "overcharge", "refund", "credit"
            ],
            IntentType.TECHNICAL_SUPPORT: [
                "error", "bug", "crash", "broken", "not working", "problem", "issue",
                "technical", "support", "help", "fix", "repair", "troubleshoot"
            ],
            IntentType.GENERAL_INFORMATION: [
                "what", "how", "when", "where", "who", "why", "information", "details",
                "explain", "describe", "tell me about", "question"
            ],
            IntentType.COMPLAINT: [
                "complaint", "unhappy", "dissatisfied", "angry", "frustrated", "upset",
                "terrible", "awful", "horrible", "bad experience", "poor service"
            ],
            IntentType.ACCOUNT_MANAGEMENT: [
                "account", "profile", "settings", "preferences", "password", "username",
                "login", "sign in", "register", "sign up", "update", "change"
            ],
            IntentType.PRODUCT_INQUIRY: [
                "product", "feature", "capability", "specification", "comparison",
                "review", "rating", "recommendation", "suggestion"
            ],
            IntentType.ORDER_STATUS: [
                "order", "status", "tracking", "shipping", "delivery", "arrival",
                "when will", "where is", "order number", "confirmation"
            ],
            IntentType.REFUND_REQUEST: [
                "refund", "return", "money back", "cancel", "terminate", "stop",
                "discontinue", "reimbursement", "compensation"
            ],
            IntentType.FEEDBACK: [
                "feedback", "suggestion", "improvement", "comment", "review",
                "rating", "experience", "opinion", "thoughts"
            ],
            IntentType.ESCALATION: [
                "escalate", "supervisor", "manager", "human", "agent", "representative",
                "speak to someone", "talk to person", "real person"
            ]
        }
        
        # Entity patterns
        self.entity_patterns = {
            "product_name": ["software", "app", "tool", "service", "platform"],
            "error_code": ["error", "exception", "fault", "bug", "issue"],
            "account_number": ["account", "customer", "user", "member"],
            "order_number": ["order", "purchase", "transaction", "receipt"],
            "date": ["today", "yesterday", "tomorrow", "next week", "last month"],
            "amount": ["dollar", "cost", "price", "fee", "charge", "payment"]
        }

    async def recognize_intent(self, message: str) -> IntentInfo:
        """
        Recognize intent from user message
        
        Args:
            message: User's text message
            
        Returns:
            IntentInfo with detected intent and confidence
        """
        try:
            # Try Lex first for more accurate intent recognition
            if self.bot_id and self.bot_alias_id:
                lex_intent = await self._recognize_with_lex(message)
                if lex_intent and lex_intent.confidence > 0.7:
                    return lex_intent
            
            # Fallback to pattern-based recognition
            pattern_intent = await self._recognize_with_patterns(message)
            if pattern_intent:
                return pattern_intent
            
            # Use Comprehend as final fallback
            comprehend_intent = await self._recognize_with_comprehend(message)
            if comprehend_intent:
                return comprehend_intent
            
            # Default to general information if no intent detected
            return IntentInfo(
                intent_type=IntentType.GENERAL_INFORMATION,
                confidence=0.5,
                entities=[],
                slots={},
                utterances=[message]
            )
            
        except Exception as e:
            logger.error(f"Error recognizing intent: {e}")
            # Return default intent on error
            return IntentInfo(
                intent_type=IntentType.GENERAL_INFORMATION,
                confidence=0.3,
                entities=[],
                slots={},
                utterances=[message]
            )

    async def _recognize_with_lex(self, message: str) -> Optional[IntentInfo]:
        """Recognize intent using Amazon Lex"""
        try:
            if not self.bot_id or not self.bot_alias_id:
                return None
            
            response = self.lex_client.recognize_text(
                botId=self.bot_id,
                botAliasId=self.bot_alias_id,
                localeId=self.locale_id,
                sessionId="temp_session",
                text=message
            )
            
            if 'interpretations' in response and response['interpretations']:
                interpretation = response['interpretations'][0]
                
                if 'intent' in interpretation:
                    intent = interpretation['intent']
                    intent_name = intent['name']
                    
                    # Map Lex intent names to our IntentType enum
                    intent_type = self._map_lex_intent_to_type(intent_name)
                    
                    # Extract entities and slots
                    entities = self._extract_lex_entities(response)
                    slots = intent.get('slots', {})
                    
                    # Calculate confidence
                    confidence = interpretation.get('nluConfidence', {}).get('score', 0.5)
                    
                    return IntentInfo(
                        intent_type=intent_type,
                        confidence=confidence,
                        entities=entities,
                        slots=slots,
                        utterances=[message]
                    )
            
            return None
            
        except ClientError as e:
            logger.warning(f"Lex recognition failed: {e}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error in Lex recognition: {e}")
            return None

    async def _recognize_with_patterns(self, message: str) -> Optional[IntentInfo]:
        """Recognize intent using pattern matching"""
        try:
            message_lower = message.lower()
            best_match = None
            best_score = 0.0
            
            for intent_type, patterns in self.intent_patterns.items():
                score = self._calculate_pattern_score(message_lower, patterns)
                if score > best_score:
                    best_score = score
                    best_match = intent_type
            
            if best_match and best_score > 0.3:
                # Extract entities
                entities = self._extract_entities_with_patterns(message)
                
                return IntentInfo(
                    intent_type=best_match,
                    confidence=min(best_score, 0.8),  # Cap confidence for pattern matching
                    entities=entities,
                    slots={},
                    utterances=[message]
                )
            
            return None
            
        except Exception as e:
            logger.error(f"Error in pattern-based recognition: {e}")
            return None

    async def _recognize_with_comprehend(self, message: str) -> Optional[IntentInfo]:
        """Recognize intent using Amazon Comprehend"""
        try:
            # Use Comprehend for entity recognition and basic classification
            entities_response = self.comprehend_client.detect_entities(
                Text=message,
                LanguageCode='en'
            )
            
            # Extract entities
            entities = []
            for entity in entities_response['Entities']:
                entities.append({
                    'text': entity['Text'],
                    'type': entity['Type'],
                    'score': entity['Score']
                })
            
            # Basic intent classification based on entities
            intent_type = self._classify_intent_from_entities(entities, message)
            
            return IntentInfo(
                intent_type=intent_type,
                confidence=0.6,  # Lower confidence for Comprehend-only
                entities=entities,
                slots={},
                utterances=[message]
            )
            
        except ClientError as e:
            logger.warning(f"Comprehend recognition failed: {e}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error in Comprehend recognition: {e}")
            return None

    def _calculate_pattern_score(self, message: str, patterns: List[str]) -> float:
        """Calculate pattern matching score"""
        score = 0.0
        message_words = set(message.split())
        
        for pattern in patterns:
            if pattern in message:
                score += 0.3  # Exact match
            elif any(word in message for word in pattern.split()):
                score += 0.2  # Partial match
            elif any(word in message_words for word in pattern.split()):
                score += 0.1  # Word overlap
        
        return min(score, 1.0)

    def _extract_entities_with_patterns(self, message: str) -> List[Dict[str, Any]]:
        """Extract entities using pattern matching"""
        entities = []
        message_lower = message.lower()
        
        for entity_type, patterns in self.entity_patterns.items():
            for pattern in patterns:
                if pattern in message_lower:
                    # Find the actual text in the message
                    start = message_lower.find(pattern)
                    if start != -1:
                        entities.append({
                            'text': message[start:start + len(pattern)],
                            'type': entity_type,
                            'score': 0.8
                        })
        
        return entities

    def _extract_lex_entities(self, lex_response: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Extract entities from Lex response"""
        entities = []
        
        if 'interpretations' in lex_response:
            for interpretation in lex_response['interpretations']:
                if 'intent' in interpretation:
                    intent = interpretation['intent']
                    if 'slots' in intent:
                        for slot_name, slot_value in intent['slots'].items():
                            if slot_value and 'value' in slot_value:
                                entities.append({
                                    'text': slot_value['value']['interpretedValue'],
                                    'type': slot_name,
                                    'score': slot_value.get('confidence', 0.8)
                                })
        
        return entities

    def _map_lex_intent_to_type(self, lex_intent_name: str) -> IntentType:
        """Map Lex intent names to our IntentType enum"""
        intent_mapping = {
            'BillingInquiry': IntentType.BILLING,
            'TechnicalSupport': IntentType.TECHNICAL_SUPPORT,
            'GeneralInformation': IntentType.GENERAL_INFORMATION,
            'Complaint': IntentType.COMPLAINT,
            'AccountManagement': IntentType.ACCOUNT_MANAGEMENT,
            'ProductInquiry': IntentType.PRODUCT_INQUIRY,
            'OrderStatus': IntentType.ORDER_STATUS,
            'RefundRequest': IntentType.REFUND_REQUEST,
            'Feedback': IntentType.FEEDBACK,
            'Escalation': IntentType.ESCALATION
        }
        
        return intent_mapping.get(lex_intent_name, IntentType.GENERAL_INFORMATION)

    def _classify_intent_from_entities(self, entities: List[Dict[str, Any]], message: str) -> IntentType:
        """Classify intent based on Comprehend entities"""
        message_lower = message.lower()
        
        # Check for specific entity types
        if any(e['type'] == 'QUANTITY' for e in entities):
            return IntentType.BILLING
        
        if any(e['type'] == 'ORGANIZATION' for e in entities):
            return IntentType.GENERAL_INFORMATION
        
        # Check message content for intent indicators
        if any(word in message_lower for word in ['error', 'problem', 'issue', 'broken']):
            return IntentType.TECHNICAL_SUPPORT
        
        if any(word in message_lower for word in ['bill', 'payment', 'charge']):
            return IntentType.BILLING
        
        if any(word in message_lower for word in ['account', 'profile', 'settings']):
            return IntentType.ACCOUNT_MANAGEMENT
        
        return IntentType.GENERAL_INFORMATION

    def set_bot_configuration(self, bot_id: str, bot_alias_id: str, locale_id: str = "en_US"):
        """Set Lex bot configuration"""
        self.bot_id = bot_id
        self.bot_alias_id = bot_alias_id
        self.locale_id = locale_id
        logger.info(f"Bot configuration set: {bot_id}/{bot_alias_id}")

    def add_custom_patterns(self, intent_type: IntentType, patterns: List[str]):
        """Add custom patterns for intent recognition"""
        if intent_type in self.intent_patterns:
            self.intent_patterns[intent_type].extend(patterns)
        else:
            self.intent_patterns[intent_type] = patterns
        logger.info(f"Added {len(patterns)} custom patterns for {intent_type}")

    def get_intent_statistics(self) -> Dict[str, Any]:
        """Get statistics about intent recognition patterns"""
        stats = {
            'total_patterns': sum(len(patterns) for patterns in self.intent_patterns.values()),
            'intents_with_patterns': len(self.intent_patterns),
            'pattern_distribution': {
                intent_type.value: len(patterns) 
                for intent_type, patterns in self.intent_patterns.items()
            }
        }
        return stats
