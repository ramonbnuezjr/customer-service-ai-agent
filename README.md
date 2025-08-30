# Multi-Modal Customer Service AI Agent

An intelligent customer service system built with Amazon Bedrock that handles text, voice, and image inputs with context-aware responses using RAG (Retrieval-Augmented Generation).

## 🚀 Features

- **Multi-Modal Input Processing**: Text, voice, and image support
- **AI-Powered Responses**: Amazon Bedrock integration with Claude 3 and Titan models
- **Intelligent Intent Recognition**: Amazon Lex for natural language understanding
- **Sentiment Analysis**: Real-time emotion detection and response adaptation
- **Knowledge Base**: RAG implementation with OpenSearch for contextual responses
- **Real-time Communication**: WebSocket support for live chat
- **Scalable Architecture**: AWS Lambda-based serverless design

## 🏗️ Architecture

```
┌─────────────────┐    ┌──────────────────┐    ┌─────────────────┐
│   Frontend      │    │   API Gateway    │    │  Lambda Layer   │
│  - Web Client   │────│  - REST/WS APIs  │────│  - Orchestration│
│  - Mobile App   │    │  - Authentication│    │  - Business     │
└─────────────────┘    └──────────────────┘    │    Logic        │
                                               └─────────────────┘
                                                        │
┌────────────────────────────────────────────────────────────────────--─┐
│                         AWS AI/ML Services Layer                      │
├─────────────────┬─────────────────┬─────────────────┬─────────────────┤
│ Amazon Bedrock  │ Amazon Lex      │ Amazon          │ Amazon          │
│ - Agents        │ - Conversational│ Comprehend      │ Transcribe      │
│ - Knowledge Base│   AI            │ - Sentiment     │ - Speech-to-Text│
│ - LLM Models    │ - Intent        │   Analysis      │ - Real-time     │
│                 │   Recognition   │ - Entity        │   Streaming     │
│                 │                 │   Detection     │                 │
└─────────────────┴─────────────────┴─────────────────┴─────────────────┘
                                    │
┌────────────────────────────────────────────────────────────────────--─┐
│                           Data Layer                                  │
├─────────────────┬─────────────────┬─────────────────┬─────────────────┤
│ OpenSearch      │ S3              │ DynamoDB        │ CloudWatch      │
│ - Vector Store  │ - Document      │ - Session       │ - Logs &        │
│ - Semantic      │   Storage       │   Management    │   Metrics       │
│   Search        │ - Knowledge     │ - User Profiles │ - Performance   │
│                 │   Base          │                 │   Monitoring    │
└─────────────────┴─────────────────┴─────────────────┴─────────────────┘
```

## 🛠️ Tech Stack

### Backend
- **Python 3.11+** with FastAPI
- **AWS Lambda** for serverless functions
- **Amazon Bedrock** for AI models
- **Amazon Lex** for NLP
- **Amazon Comprehend** for sentiment analysis
- **Amazon Transcribe** for speech-to-text
- **Amazon Rekognition** for image analysis

### Frontend
- **React 18** with TypeScript
- **Tailwind CSS** for styling
- **AWS Amplify** for authentication
- **Socket.io** for real-time communication

### Infrastructure
- **AWS CDK/CloudFormation** for IaC
- **OpenSearch** for vector database
- **DynamoDB** for session management
- **S3** for file storage
- **API Gateway** for REST/WebSocket APIs

## 📋 Prerequisites

- AWS Account with appropriate permissions
- Python 3.11+ and Node.js 18+
- AWS CLI configured
- Docker (for local development)

## 🚀 Quick Start

### 1. Clone and Setup

```bash
git clone <repository-url>
cd customer-service-ai-agent
```

### 2. Install Dependencies

```bash
# Python dependencies
pip install -r requirements.txt

# Node.js dependencies
npm install
```

### 3. Configure AWS

```bash
aws configure
export AWS_DEFAULT_REGION=us-east-1
```

### 4. Environment Setup

```bash
cp .env.example .env
# Edit .env with your AWS credentials and configuration
```

### 5. Deploy Infrastructure

```bash
cd src/infrastructure
python deploy.py
```

### 6. Start Development

```bash
# Backend
cd src/lambda
uvicorn main:app --reload

# Frontend
npm run dev
```

## 🔧 Configuration

### Environment Variables

```bash
# AWS Configuration
AWS_ACCESS_KEY_ID=your_access_key
AWS_SECRET_ACCESS_KEY=your_secret_key
AWS_DEFAULT_REGION=us-east-1

# Bedrock Configuration
BEDROCK_MODEL_ID=anthropic.claude-3-sonnet-20240229-v1:0
BEDROCK_AGENT_ID=your_agent_id

# OpenSearch Configuration
OPENSEARCH_ENDPOINT=your_opensearch_endpoint
OPENSEARCH_USERNAME=admin
OPENSEARCH_PASSWORD=your_password

# API Configuration
API_BASE_URL=http://localhost:8000
FRONTEND_URL=http://localhost:3000
```

## 📚 API Documentation

### Endpoints

- `POST /api/chat` - Send text message
- `POST /api/chat/voice` - Send voice message
- `POST /api/chat/image` - Send image for analysis
- `GET /api/chat/history` - Get conversation history
- `WebSocket /ws/chat` - Real-time chat connection

### Example Usage

```python
import requests

# Text chat
response = requests.post("http://localhost:8000/api/chat", json={
    "message": "I need help with my billing",
    "session_id": "user123"
})

# Voice chat
with open("audio.wav", "rb") as f:
    response = requests.post("http://localhost:8000/api/chat/voice", 
                           files={"audio": f},
                           data={"session_id": "user123"})
```

## 🧪 Testing

```bash
# Run all tests
pytest

# Run specific test file
pytest tests/test_chat.py

# Run with coverage
pytest --cov=src tests/
```

## 📊 Monitoring

- **CloudWatch Dashboards** for performance metrics
- **X-Ray** for request tracing
- **Custom Metrics** for business KPIs
- **Alerts** for error rates and performance issues

## 🔒 Security

- **IAM** roles with least privilege access
- **API Gateway** authentication and authorization
- **PII Detection** and redaction
- **Encryption** at rest and in transit
- **VPC** isolation for sensitive resources

## 🚀 Deployment

### Production Deployment

```bash
# Deploy to production
cd src/infrastructure
python deploy.py --environment production

# Update frontend
npm run build
aws s3 sync dist/ s3://your-frontend-bucket
```

### CI/CD Pipeline

The project includes GitHub Actions workflows for:
- Automated testing
- Security scanning
- Infrastructure deployment
- Frontend deployment

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests
5. Submit a pull request

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 🆘 Support

- **Documentation**: [docs/](docs/)
- **Issues**: [GitHub Issues](https://github.com/your-repo/issues)
- **Discussions**: [GitHub Discussions](https://github.com/your-repo/discussions)

## 🗺️ Roadmap

- [ ] Phase 1: MVP with text chat (Week 1-4)
- [ ] Phase 2: Voice and image support (Week 5-8)
- [ ] Phase 3: Production optimization (Week 9-12)
- [ ] Future: Advanced features and integrations

---

**Built with ❤️ using AWS AI/ML services**
