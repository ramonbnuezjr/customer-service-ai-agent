"""
Knowledge Base Component
Implements RAG (Retrieval-Augmented Generation) with OpenSearch for semantic search
"""

import json
import logging
import os
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime, timezone
import hashlib

import boto3
from opensearchpy import OpenSearch, RequestsHttpConnection
from opensearchpy.exceptions import OpenSearchException
import numpy as np

from .models import KnowledgeDocument, IntentType

logger = logging.getLogger(__name__)

class KnowledgeBase:
    """
    Knowledge base using OpenSearch for semantic search and retrieval
    """
    
    def __init__(self):
        """Initialize the knowledge base"""
        # OpenSearch configuration
        self.opensearch_endpoint = os.getenv('OPENSEARCH_ENDPOINT', 'localhost:9200')
        self.opensearch_username = os.getenv('OPENSEARCH_USERNAME', 'admin')
        self.opensearch_password = os.getenv('OPENSEARCH_PASSWORD', 'admin')
        self.opensearch_use_ssl = os.getenv('OPENSEARCH_USE_SSL', 'true').lower() == 'true'
        
        # Initialize OpenSearch client
        self.opensearch_client = self._initialize_opensearch_client()
        
        # Bedrock client for embeddings
        self.bedrock_client = boto3.client('bedrock-runtime')
        
        # Configuration
        self.index_name = 'customer-service-knowledge'
        self.embedding_dimension = 1536  # Claude 3 embedding dimension
        self.max_search_results = 10
        self.similarity_threshold = 0.7
        
        # Initialize knowledge base
        self._initialize_knowledge_base()

    def _initialize_opensearch_client(self) -> OpenSearch:
        """Initialize OpenSearch client"""
        try:
            client = OpenSearch(
                hosts=[self.opensearch_endpoint],
                http_auth=(self.opensearch_username, self.opensearch_password),
                use_ssl=self.opensearch_use_ssl,
                verify_certs=False,  # Set to True in production with proper certificates
                connection_class=RequestsHttpConnection,
                timeout=30,
                max_retries=3,
                retry_on_timeout=True
            )
            
            # Test connection
            client.info()
            logger.info("OpenSearch client initialized successfully")
            return client
            
        except Exception as e:
            logger.error(f"Failed to initialize OpenSearch client: {e}")
            # Return None to indicate failure
            return None

    def _initialize_knowledge_base(self):
        """Initialize the knowledge base index and load initial data"""
        try:
            if not self.opensearch_client:
                logger.warning("OpenSearch client not available, skipping initialization")
                return
            
            # Create index if it doesn't exist
            if not self.opensearch_client.indices.exists(index=self.index_name):
                self._create_knowledge_index()
                self._load_initial_knowledge()
            
            logger.info("Knowledge base initialized successfully")
            
        except Exception as e:
            logger.error(f"Error initializing knowledge base: {e}")

    def _create_knowledge_index(self):
        """Create the knowledge base index with proper mappings"""
        try:
            index_mapping = {
                "mappings": {
                    "properties": {
                        "title": {
                            "type": "text",
                            "analyzer": "standard"
                        },
                        "content": {
                            "type": "text",
                            "analyzer": "standard"
                        },
                        "content_type": {
                            "type": "keyword"
                        },
                        "tags": {
                            "type": "keyword"
                        },
                        "embedding": {
                            "type": "knn_vector",
                            "dimension": self.embedding_dimension,
                            "method": {
                                "name": "hnsw",
                                "space_type": "cosinesimil",
                                "engine": "nmslib",
                                "parameters": {
                                    "ef_construction": 128,
                                    "m": 16
                                }
                            }
                        },
                        "created_at": {
                            "type": "date"
                        },
                        "updated_at": {
                            "type": "date"
                        },
                        "relevance_score": {
                            "type": "float"
                        }
                    }
                },
                "settings": {
                    "index": {
                        "knn": True,
                        "knn.algo_param.ef_search": 100
                    }
                }
            }
            
            self.opensearch_client.indices.create(
                index=self.index_name,
                body=index_mapping
            )
            
            logger.info(f"Created knowledge base index: {self.index_name}")
            
        except Exception as e:
            logger.error(f"Error creating knowledge index: {e}")

    def _load_initial_knowledge(self):
        """Load initial knowledge base documents"""
        try:
            initial_documents = self._get_initial_knowledge_documents()
            
            for doc in initial_documents:
                await self.add_document(doc)
            
            logger.info(f"Loaded {len(initial_documents)} initial knowledge documents")
            
        except Exception as e:
            logger.error(f"Error loading initial knowledge: {e}")

    def _get_initial_knowledge_documents(self) -> List[KnowledgeDocument]:
        """Get initial knowledge base documents"""
        return [
            KnowledgeDocument(
                document_id="faq_billing_001",
                title="How do I update my billing information?",
                content="To update your billing information, log into your account and go to the Billing section. You can update your credit card, billing address, and payment preferences there. Changes take effect immediately for future charges.",
                content_type="faq",
                tags=["billing", "payment", "account"],
                created_at=datetime.now(timezone.utc)
            ),
            KnowledgeDocument(
                document_id="faq_technical_001",
                title="What should I do if the software crashes?",
                content="If the software crashes, try restarting the application first. If the problem persists, check for updates, clear the cache, or contact technical support with the error message and your system information.",
                content_type="faq",
                tags=["technical", "crash", "error", "support"],
                created_at=datetime.now(timezone.utc)
            ),
            KnowledgeDocument(
                document_id="policy_refund_001",
                title="What is your refund policy?",
                content="We offer a 30-day money-back guarantee for all software purchases. If you're not satisfied with your purchase, contact our support team within 30 days for a full refund. Refunds are processed within 5-7 business days.",
                content_type="policy",
                tags=["refund", "policy", "money-back", "guarantee"],
                created_at=datetime.now(timezone.utc)
            ),
            KnowledgeDocument(
                document_id="guide_account_001",
                title="How to create and manage your account",
                content="Creating an account is simple: visit our website, click 'Sign Up', and provide your email and password. You can manage your profile, preferences, and subscription settings from your account dashboard.",
                content_type="guide",
                tags=["account", "signup", "profile", "management"],
                created_at=datetime.now(timezone.utc)
            ),
            KnowledgeDocument(
                document_id="faq_support_001",
                title="How can I contact customer support?",
                content="You can contact our customer support team through multiple channels: live chat on our website, email at support@company.com, or phone at 1-800-SUPPORT. Our support team is available 24/7 to assist you.",
                content_type="faq",
                tags=["support", "contact", "help", "assistance"],
                created_at=datetime.now(timezone.utc)
            )
        ]

    async def add_document(self, document: KnowledgeDocument) -> bool:
        """
        Add a document to the knowledge base
        
        Args:
            document: KnowledgeDocument to add
            
        Returns:
            True if successful, False otherwise
        """
        try:
            if not self.opensearch_client:
                logger.warning("OpenSearch client not available")
                return False
            
            # Generate embedding for the document
            embedding = await self._generate_embedding(document.content)
            if embedding is None:
                logger.warning(f"Failed to generate embedding for document: {document.document_id}")
                return False
            
            # Prepare document for indexing
            doc_body = {
                "title": document.title,
                "content": document.content,
                "content_type": document.content_type,
                "tags": document.tags,
                "embedding": embedding,
                "created_at": document.created_at.isoformat(),
                "updated_at": document.updated_at.isoformat() if document.updated_at else document.created_at.isoformat()
            }
            
            # Index the document
            response = self.opensearch_client.index(
                index=self.index_name,
                id=document.document_id,
                body=doc_body
            )
            
            if response['result'] in ['created', 'updated']:
                logger.info(f"Document indexed successfully: {document.document_id}")
                return True
            else:
                logger.warning(f"Document indexing result: {response['result']}")
                return False
                
        except Exception as e:
            logger.error(f"Error adding document to knowledge base: {e}")
            return False

    async def search_relevant_knowledge(
        self,
        query: str,
        intent: Optional[IntentType] = None,
        limit: int = 5
    ) -> List[KnowledgeDocument]:
        """
        Search for relevant knowledge base documents
        
        Args:
            query: Search query
            intent: Optional intent to filter results
            limit: Maximum number of results to return
            
        Returns:
            List of relevant KnowledgeDocument objects
        """
        try:
            if not self.opensearch_client:
                logger.warning("OpenSearch client not available")
                return []
            
            # Generate embedding for the query
            query_embedding = await self._generate_embedding(query)
            if query_embedding is None:
                logger.warning("Failed to generate query embedding, using text search")
                return await self._search_by_text(query, intent, limit)
            
            # Build search query
            search_query = self._build_search_query(query, query_embedding, intent, limit)
            
            # Execute search
            response = self.opensearch_client.search(
                index=self.index_name,
                body=search_query
            )
            
            # Process results
            documents = []
            for hit in response['hits']['hits']:
                if hit['_score'] >= self.similarity_threshold:
                    doc = self._hit_to_document(hit)
                    if doc:
                        documents.append(doc)
            
            # Sort by relevance score
            documents.sort(key=lambda x: x.relevance_score or 0, reverse=True)
            
            logger.info(f"Found {len(documents)} relevant documents for query: {query[:50]}...")
            return documents[:limit]
            
        except Exception as e:
            logger.error(f"Error searching knowledge base: {e}")
            # Fallback to text search
            return await self._search_by_text(query, intent, limit)

    def _build_search_query(
        self,
        query: str,
        query_embedding: List[float],
        intent: Optional[IntentType] = None,
        limit: int = 5
    ) -> Dict[str, Any]:
        """Build OpenSearch search query"""
        # Base query with vector search
        search_query = {
            "size": limit * 2,  # Get more results to filter
            "query": {
                "bool": {
                    "must": [
                        {
                            "knn": {
                                "embedding": {
                                    "vector": query_embedding,
                                    "k": limit * 2
                                }
                            }
                        }
                    ]
                }
            },
            "_source": ["title", "content", "content_type", "tags", "created_at", "updated_at"],
            "highlight": {
                "fields": {
                    "content": {},
                    "title": {}
                }
            }
        }
        
        # Add intent-based filtering if provided
        if intent:
            intent_tags = self._get_intent_tags(intent)
            if intent_tags:
                search_query["query"]["bool"]["filter"] = [
                    {
                        "terms": {
                            "tags": intent_tags
                        }
                    }
                ]
        
        # Add text-based boosting
        search_query["query"]["bool"]["should"] = [
            {
                "multi_match": {
                    "query": query,
                    "fields": ["title^2", "content"],
                    "type": "best_fields",
                    "fuzziness": "AUTO"
                }
            }
        ]
        
        return search_query

    def _get_intent_tags(self, intent: IntentType) -> List[str]:
        """Get relevant tags for an intent"""
        intent_tag_mapping = {
            IntentType.BILLING: ["billing", "payment", "refund", "cost"],
            IntentType.TECHNICAL_SUPPORT: ["technical", "error", "crash", "support"],
            IntentType.GENERAL_INFORMATION: ["guide", "information", "help"],
            IntentType.COMPLAINT: ["policy", "support", "escalation"],
            IntentType.ACCOUNT_MANAGEMENT: ["account", "profile", "signup"],
            IntentType.PRODUCT_INQUIRY: ["product", "feature", "specification"],
            IntentType.ORDER_STATUS: ["order", "shipping", "delivery"],
            IntentType.REFUND_REQUEST: ["refund", "policy", "money-back"],
            IntentType.FEEDBACK: ["feedback", "review", "rating"],
            IntentType.ESCALATION: ["support", "escalation", "supervisor"]
        }
        
        return intent_tag_mapping.get(intent, [])

    async def _search_by_text(
        self,
        query: str,
        intent: Optional[IntentType] = None,
        limit: int = 5
    ) -> List[KnowledgeDocument]:
        """Fallback text-based search"""
        try:
            search_query = {
                "size": limit,
                "query": {
                    "bool": {
                        "must": [
                            {
                                "multi_match": {
                                    "query": query,
                                    "fields": ["title^2", "content"],
                                    "type": "best_fields",
                                    "fuzziness": "AUTO"
                                }
                            }
                        ]
                    }
                },
                "_source": ["title", "content", "content_type", "tags", "created_at", "updated_at"]
            }
            
            # Add intent filtering
            if intent:
                intent_tags = self._get_intent_tags(intent)
                if intent_tags:
                    search_query["query"]["bool"]["filter"] = [
                        {
                            "terms": {
                                "tags": intent_tags
                            }
                        }
                    ]
            
            response = self.opensearch_client.search(
                index=self.index_name,
                body=search_query
            )
            
            documents = []
            for hit in response['hits']['hits']:
                doc = self._hit_to_document(hit)
                if doc:
                    documents.append(doc)
            
            return documents[:limit]
            
        except Exception as e:
            logger.error(f"Error in text-based search: {e}")
            return []

    def _hit_to_document(self, hit: Dict[str, Any]) -> Optional[KnowledgeDocument]:
        """Convert OpenSearch hit to KnowledgeDocument"""
        try:
            source = hit['_source']
            
            # Calculate relevance score
            relevance_score = hit.get('_score', 0.0)
            
            # Parse dates
            created_at = datetime.fromisoformat(source['created_at'].replace('Z', '+00:00'))
            updated_at = None
            if 'updated_at' in source:
                updated_at = datetime.fromisoformat(source['updated_at'].replace('Z', '+00:00'))
            
            return KnowledgeDocument(
                document_id=hit['_id'],
                title=source['title'],
                content=source['content'],
                content_type=source['content_type'],
                tags=source.get('tags', []),
                created_at=created_at,
                updated_at=updated_at,
                relevance_score=relevance_score
            )
            
        except Exception as e:
            logger.error(f"Error converting hit to document: {e}")
            return None

    async def _generate_embedding(self, text: str) -> Optional[List[float]]:
        """Generate embedding using Amazon Bedrock"""
        try:
            # Use Claude 3 for embeddings
            payload = {
                "input": text,
                "model": "cohere.embed-english-v3"
            }
            
            response = self.bedrock_client.invoke_model(
                modelId="cohere.embed-english-v3",
                body=json.dumps(payload)
            )
            
            response_body = json.loads(response['body'].read())
            embedding = response_body['embeddings'][0]
            
            return embedding
            
        except Exception as e:
            logger.error(f"Error generating embedding: {e}")
            return None

    async def update_document(self, document_id: str, updates: Dict[str, Any]) -> bool:
        """Update an existing document"""
        try:
            if not self.opensearch_client:
                return False
            
            # Get existing document
            existing = self.opensearch_client.get(
                index=self.index_name,
                id=document_id
            )
            
            if not existing['found']:
                logger.warning(f"Document not found: {document_id}")
                return False
            
            # Update fields
            update_body = {"doc": updates}
            
            # If content was updated, regenerate embedding
            if 'content' in updates:
                embedding = await self._generate_embedding(updates['content'])
                if embedding:
                    update_body["doc"]["embedding"] = embedding
                update_body["doc"]["updated_at"] = datetime.now(timezone.utc).isoformat()
            
            # Update document
            response = self.opensearch_client.update(
                index=self.index_name,
                id=document_id,
                body=update_body
            )
            
            return response['result'] == 'updated'
            
        except Exception as e:
            logger.error(f"Error updating document: {e}")
            return False

    async def delete_document(self, document_id: str) -> bool:
        """Delete a document from the knowledge base"""
        try:
            if not self.opensearch_client:
                return False
            
            response = self.opensearch_client.delete(
                index=self.index_name,
                id=document_id
            )
            
            return response['result'] == 'deleted'
            
        except Exception as e:
            logger.error(f"Error deleting document: {e}")
            return False

    def get_knowledge_statistics(self) -> Dict[str, Any]:
        """Get statistics about the knowledge base"""
        try:
            if not self.opensearch_client:
                return {"error": "OpenSearch client not available"}
            
            # Get index stats
            stats = self.opensearch_client.indices.stats(index=self.index_name)
            index_stats = stats['indices'][self.index_name]
            
            # Get document count
            count_response = self.opensearch_client.count(index=self.index_name)
            document_count = count_response['count']
            
            return {
                "total_documents": document_count,
                "index_size_bytes": index_stats['total']['store']['size_in_bytes'],
                "index_health": "green" if self.opensearch_client.cluster.health()['status'] == 'green' else "unhealthy"
            }
            
        except Exception as e:
            logger.error(f"Error getting knowledge statistics: {e}")
            return {"error": str(e)}

    def health_check(self) -> bool:
        """Check if the knowledge base is healthy"""
        try:
            if not self.opensearch_client:
                return False
            
            # Check cluster health
            health = self.opensearch_client.cluster.health()
            return health['status'] in ['green', 'yellow']
            
        except Exception as e:
            logger.error(f"Knowledge base health check failed: {e}")
            return False
