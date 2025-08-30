"""
Sentiment Analysis Component
Uses Amazon Comprehend for emotion detection and sentiment analysis
"""

import json
import logging
from typing import Dict, List, Optional, Any, Tuple
import boto3
from botocore.exceptions import ClientError

from .models import SentimentInfo, SentimentType

logger = logging.getLogger(__name__)

class SentimentAnalyzer:
    """
    Sentiment analysis using Amazon Comprehend
    """
    
    def __init__(self):
        """Initialize the sentiment analyzer"""
        self.comprehend_client = boto3.client('comprehend')
        
        # Sentiment thresholds
        self.positive_threshold = 0.6
        self.negative_threshold = 0.4
        
        # Emotion mapping
        self.emotion_mapping = {
            'JOY': 'positive',
            'SADNESS': 'negative',
            'ANGER': 'negative',
            'FEAR': 'negative',
            'SURPRISE': 'neutral',
            'DISGUST': 'negative',
            'CONFUSED': 'neutral'
        }
        
        # Sentiment keywords for fallback analysis
        self.sentiment_keywords = {
            'positive': [
                'good', 'great', 'excellent', 'amazing', 'wonderful', 'fantastic',
                'perfect', 'love', 'like', 'happy', 'satisfied', 'pleased',
                'helpful', 'useful', 'working', 'solved', 'fixed', 'resolved'
            ],
            'negative': [
                'bad', 'terrible', 'awful', 'horrible', 'hate', 'dislike',
                'angry', 'frustrated', 'upset', 'disappointed', 'unhappy',
                'broken', 'not working', 'problem', 'issue', 'error', 'fail',
                'useless', 'waste', 'annoying', 'difficult', 'confusing'
            ],
            'neutral': [
                'okay', 'fine', 'normal', 'average', 'standard', 'regular',
                'question', 'ask', 'tell', 'explain', 'describe', 'information'
            ]
        }

    async def analyze_sentiment(self, text: str) -> SentimentInfo:
        """
        Analyze sentiment of the given text
        
        Args:
            text: Text to analyze
            
        Returns:
            SentimentInfo with sentiment analysis results
        """
        try:
            logger.info(f"Analyzing sentiment for text: {text[:100]}...")
            
            # Try Comprehend first for more accurate analysis
            try:
                comprehend_sentiment = await self._analyze_with_comprehend(text)
                if comprehend_sentiment:
                    return comprehend_sentiment
            except Exception as e:
                logger.warning(f"Comprehend analysis failed: {e}")
            
            # Fallback to keyword-based analysis
            keyword_sentiment = await self._analyze_with_keywords(text)
            if keyword_sentiment:
                return keyword_sentiment
            
            # Default to neutral sentiment
            return SentimentInfo(
                sentiment_type=SentimentType.NEUTRAL,
                confidence=0.5,
                scores={},
                mixed_sentiment=None
            )
            
        except Exception as e:
            logger.error(f"Error analyzing sentiment: {e}")
            return SentimentInfo(
                sentiment_type=SentimentType.NEUTRAL,
                confidence=0.3,
                scores={},
                mixed_sentiment=None
            )

    async def _analyze_with_comprehend(self, text: str) -> Optional[SentimentInfo]:
        """Analyze sentiment using Amazon Comprehend"""
        try:
            # Detect sentiment
            sentiment_response = self.comprehend_client.detect_sentiment(
                Text=text,
                LanguageCode='en'
            )
            
            # Detect emotions (if text is long enough)
            emotions = {}
            if len(text.split()) >= 3:  # Comprehend requires at least 3 words for emotion detection
                try:
                    emotion_response = self.comprehend_client.detect_sentiment(
                        Text=text,
                        LanguageCode='en'
                    )
                    if 'SentimentScore' in emotion_response:
                        emotions = emotion_response['SentimentScore']
                except Exception as e:
                    logger.debug(f"Emotion detection failed: {e}")
            
            # Map Comprehend sentiment to our enum
            sentiment_type = self._map_comprehend_sentiment(sentiment_response['Sentiment'])
            
            # Calculate confidence
            sentiment_scores = sentiment_response.get('SentimentScore', {})
            confidence = self._calculate_sentiment_confidence(sentiment_scores)
            
            # Determine if sentiment is mixed
            mixed_sentiment = None
            if len(sentiment_scores) > 1:
                max_score = max(sentiment_scores.values())
                if max_score < 0.7:  # If no sentiment is strongly dominant
                    mixed_sentiment = sentiment_scores
            
            return SentimentInfo(
                sentiment_type=sentiment_type,
                confidence=confidence,
                scores=sentiment_scores,
                mixed_sentiment=mixed_sentiment
            )
            
        except ClientError as e:
            logger.warning(f"Comprehend sentiment analysis failed: {e}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error in Comprehend analysis: {e}")
            return None

    async def _analyze_with_keywords(self, text: str) -> Optional[SentimentInfo]:
        """Analyze sentiment using keyword matching"""
        try:
            text_lower = text.lower()
            word_count = len(text.split())
            
            # Count sentiment keywords
            sentiment_counts = {
                'positive': 0,
                'negative': 0,
                'neutral': 0
            }
            
            for sentiment, keywords in self.sentiment_keywords.items():
                for keyword in keywords:
                    if keyword in text_lower:
                        sentiment_counts[sentiment] += 1
            
            # Calculate sentiment scores
            total_keywords = sum(sentiment_counts.values())
            if total_keywords == 0:
                return None
            
            # Normalize scores
            scores = {
                'positive': sentiment_counts['positive'] / total_keywords,
                'negative': sentiment_counts['negative'] / total_keywords,
                'neutral': sentiment_counts['neutral'] / total_keywords
            }
            
            # Determine dominant sentiment
            dominant_sentiment = max(scores, key=scores.get)
            confidence = scores[dominant_sentiment]
            
            # Map to SentimentType enum
            sentiment_type = self._map_keyword_sentiment(dominant_sentiment)
            
            # Check for mixed sentiment
            mixed_sentiment = None
            if max(scores.values()) < 0.6:  # If no sentiment is strongly dominant
                mixed_sentiment = scores
            
            return SentimentInfo(
                sentiment_type=sentiment_type,
                confidence=min(confidence, 0.8),  # Cap confidence for keyword analysis
                scores=scores,
                mixed_sentiment=mixed_sentiment
            )
            
        except Exception as e:
            logger.error(f"Error in keyword-based sentiment analysis: {e}")
            return None

    def _map_comprehend_sentiment(self, comprehend_sentiment: str) -> SentimentType:
        """Map Comprehend sentiment to our SentimentType enum"""
        mapping = {
            'POSITIVE': SentimentType.POSITIVE,
            'NEGATIVE': SentimentType.NEGATIVE,
            'NEUTRAL': SentimentType.NEUTRAL,
            'MIXED': SentimentType.MIXED
        }
        return mapping.get(comprehend_sentiment, SentimentType.NEUTRAL)

    def _map_keyword_sentiment(self, keyword_sentiment: str) -> SentimentType:
        """Map keyword sentiment to our SentimentType enum"""
        mapping = {
            'positive': SentimentType.POSITIVE,
            'negative': SentimentType.NEGATIVE,
            'neutral': SentimentType.NEUTRAL
        }
        return mapping.get(keyword_sentiment, SentimentType.NEUTRAL)

    def _calculate_sentiment_confidence(self, sentiment_scores: Dict[str, float]) -> float:
        """Calculate confidence based on sentiment scores"""
        if not sentiment_scores:
            return 0.5
        
        # Confidence is based on how strongly one sentiment dominates
        max_score = max(sentiment_scores.values())
        return max_score

    async def analyze_sentiment_batch(self, texts: List[str]) -> List[SentimentInfo]:
        """Analyze sentiment for multiple texts in batch"""
        try:
            results = []
            
            # Use Comprehend batch processing if available
            if len(texts) > 1:
                try:
                    batch_results = await self._analyze_batch_with_comprehend(texts)
                    if batch_results:
                        return batch_results
                except Exception as e:
                    logger.warning(f"Batch Comprehend analysis failed: {e}")
            
            # Fallback to individual analysis
            for text in texts:
                sentiment = await self.analyze_sentiment(text)
                results.append(sentiment)
            
            return results
            
        except Exception as e:
            logger.error(f"Error in batch sentiment analysis: {e}")
            # Return neutral sentiment for all texts on error
            return [
                SentimentInfo(
                    sentiment_type=SentimentType.NEUTRAL,
                    confidence=0.3,
                    scores={},
                    mixed_sentiment=None
                )
                for _ in texts
            ]

    async def _analyze_batch_with_comprehend(self, texts: List[str]) -> Optional[List[SentimentInfo]]:
        """Analyze sentiment for multiple texts using Comprehend batch processing"""
        try:
            # Comprehend batch sentiment detection
            batch_response = self.comprehend_client.batch_detect_sentiment(
                TextList=texts,
                LanguageCode='en'
            )
            
            results = []
            for result in batch_response['ResultList']:
                if 'Sentiment' in result:
                    sentiment_type = self._map_comprehend_sentiment(result['Sentiment'])
                    confidence = 0.8  # Default confidence for batch processing
                    
                    sentiment_info = SentimentInfo(
                        sentiment_type=sentiment_type,
                        confidence=confidence,
                        scores={},
                        mixed_sentiment=None
                    )
                    results.append(sentiment_info)
                else:
                    # Fallback to neutral sentiment
                    results.append(SentimentInfo(
                        sentiment_type=SentimentType.NEUTRAL,
                        confidence=0.5,
                        scores={},
                        mixed_sentiment=None
                    ))
            
            return results
            
        except Exception as e:
            logger.error(f"Error in batch Comprehend analysis: {e}")
            return None

    def add_custom_keywords(self, sentiment: str, keywords: List[str]):
        """Add custom keywords for sentiment analysis"""
        if sentiment in self.sentiment_keywords:
            self.sentiment_keywords[sentiment].extend(keywords)
        else:
            self.sentiment_keywords[sentiment] = keywords
        logger.info(f"Added {len(keywords)} custom keywords for {sentiment} sentiment")

    def get_sentiment_statistics(self) -> Dict[str, Any]:
        """Get statistics about sentiment analysis"""
        stats = {
            'total_keywords': sum(len(keywords) for keywords in self.sentiment_keywords.values()),
            'sentiment_categories': len(self.sentiment_keywords),
            'keyword_distribution': {
                sentiment: len(keywords) 
                for sentiment, keywords in self.sentiment_keywords.items()
            },
            'thresholds': {
                'positive_threshold': self.positive_threshold,
                'negative_threshold': self.negative_threshold
            }
        }
        return stats

    def update_thresholds(self, positive_threshold: float, negative_threshold: float):
        """Update sentiment thresholds"""
        self.positive_threshold = max(0.0, min(1.0, positive_threshold))
        self.negative_threshold = max(0.0, min(1.0, negative_threshold))
        logger.info(f"Updated thresholds: positive={self.positive_threshold}, negative={self.negative_threshold}")

    async def detect_emotion(self, text: str) -> Dict[str, float]:
        """Detect specific emotions in text"""
        try:
            # This would use Comprehend's emotion detection
            # For now, return a simplified emotion analysis
            emotions = {
                'joy': 0.0,
                'sadness': 0.0,
                'anger': 0.0,
                'fear': 0.0,
                'surprise': 0.0,
                'disgust': 0.0
            }
            
            text_lower = text.lower()
            
            # Simple emotion detection based on keywords
            if any(word in text_lower for word in ['happy', 'joy', 'excited', 'great']):
                emotions['joy'] = 0.8
            if any(word in text_lower for word in ['sad', 'unhappy', 'disappointed']):
                emotions['sadness'] = 0.8
            if any(word in text_lower for word in ['angry', 'frustrated', 'mad']):
                emotions['anger'] = 0.8
            if any(word in text_lower for word in ['scared', 'afraid', 'worried']):
                emotions['fear'] = 0.8
            
            return emotions
            
        except Exception as e:
            logger.error(f"Error detecting emotions: {e}")
            return {}
