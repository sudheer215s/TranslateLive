# TranslateLive

> Real-time voice translation system enabling seamless multilingual conversations with sub-3-second latency.

[translatelive-demo.webm](https://github.com/yourusername/TranslateLive/assets/demo.webm)

## Overview

TranslateLive is a production-ready WebSocket-based translation service that bridges language barriers in real-time conversations. Built with FastAPI and modern async Python, it orchestrates speech-to-text, neural translation, and text-to-speech services to deliver natural multilingual communication.

### Key Features

- **Low Latency**: <3 second end-to-end translation pipeline
- **Production Ready**: Circuit breakers, retry logic, and comprehensive error handling
- **Scalable**: Kubernetes-native with horizontal pod autoscaling
- **Context-Aware**: Maintains conversation history for coherent translations
- **High Performance**: Redis caching and connection pooling
- **Observable**: Prometheus metrics and structured logging
- **Resilient**: Automatic fallbacks for all external services

## Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                           Client Layer                               │
│         Browser/App → WebSocket → Binary Audio Streaming            │
└───────────────────────────────┬─────────────────────────────────────┘
                                │
                ┌───────────────┼───────────────┐
                │               │               │
            ┌───▼────┐      ┌──▼─────┐     ┌──▼─────┐
            │ Pod 1  │      │ Pod 2  │ ... │ Pod N  │  StatefulSet
            │FastAPI │      │FastAPI │     │FastAPI │  (HPA Scaling)
            └───┬────┘      └──┬─────┘     └──┬─────┘
                │               │               │
                └───────────────┼───────────────┘
                                │
                    ┌───────────▼──────────┐
                    │   Redis Cluster      │
                    │ • Session State      │
                    │ • Context History    │
                    │ • Translation Cache  │
                    └──────────────────────┘
                                │
        ┌───────────────────────┼───────────────────────┐
        │                       │                       │
    ┌───▼────┐          ┌──────▼──────┐        ┌──────▼──────┐
    │Deepgram│          │   Claude    │        │ ElevenLabs  │
    │  STT   │          │ Translation │        │     TTS     │
    └────────┘          └─────────────┘        └─────────────┘
    (Whisper)              (GPT-4)              (Google TTS)
     Fallback              Fallback               Fallback
```

### Translation Pipeline

The system processes audio through a three-stage pipeline:

1. **Speech-to-Text** (Deepgram/Whisper)
   - Streams audio chunks (40ms frames)
   - Circular buffer for smooth processing
   - Automatic language detection

2. **Translation** (Claude 3.5)
   - Context-aware translation with conversation history
   - Maintains natural conversational flow
   - Token budget management

3. **Text-to-Speech** (ElevenLabs/Google)
   - Natural voice synthesis
   - Multi-language voice support
   - Streaming audio output

Each stage includes circuit breakers, retry logic, and automatic fallbacks.

## Quick Start

### Prerequisites

- Python 3.11+
- Redis 6.0+
- Docker & Docker Compose (optional)

### Installation

```bash
# Clone repository
git clone https://github.com/yourusername/TranslateLive.git
cd TranslateLive

# Set up environment
cp .env.example .env
# Edit .env with your API keys

# Install dependencies
make setup
# or
pip install -r requirements/base.txt

# Run locally
make run
# or
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

### Using Docker

```bash
# Start all services
docker-compose up -d

# View logs
docker-compose logs -f app

# Stop services
docker-compose down
```

### Configuration

API keys are required for external services:

```bash
# Required
APP_DEEPGRAM_API_KEY=your_deepgram_key
APP_ANTHROPIC_API_KEY=your_anthropic_key
APP_ELEVENLABS_API_KEY=your_elevenlabs_key

# Optional (with defaults)
APP_REDIS_HOST=localhost
APP_REDIS_PORT=6379
APP_STT_PROVIDER=deepgram  # or whisper
APP_TTS_PROVIDER=elevenlabs  # or google
APP_LOG_LEVEL=INFO
```

## Usage

### WebSocket API

Connect to `/ws/translate/{meeting_id}`:

```javascript
const ws = new WebSocket(
  'ws://localhost:8000/ws/translate/room123?user_id=user456&source_lang=en&target_lang=es'
);

ws.onopen = () => {
  // Send 40ms audio chunks (16kHz, mono, 16-bit PCM)
  const audioChunk = new Uint8Array(1280);
  ws.send(audioChunk);
};

ws.onmessage = (event) => {
  if (event.data instanceof Blob) {
    // Received translated audio
    playAudio(event.data);
  } else {
    // Status message
    const status = JSON.parse(event.data);
    console.log(status);
  }
};
```

### REST API

Health checks and monitoring:

```bash
# Liveness probe
curl http://localhost:8000/health/live

# Readiness probe
curl http://localhost:8000/health/ready

# Detailed health status
curl http://localhost:8000/health

# Metrics (Prometheus format)
curl http://localhost:9090/metrics
```

## Development

### Project Structure

```
TranslateLive/
├── app/
│   ├── main.py                 # Application entry point
│   ├── config.py               # Configuration management
│   ├── api/                    # API endpoints
│   │   ├── websocket.py        # WebSocket handler
│   │   └── health.py           # Health checks
│   ├── core/                   # Core business logic
│   │   ├── pipeline.py         # Translation pipeline
│   │   ├── audio_buffer.py     # Circular audio buffer
│   │   ├── context_manager.py  # Conversation context
│   │   ├── resilience.py       # Circuit breaker & retry
│   │   ├── metrics.py          # Prometheus metrics
│   │   └── websocket_manager.py # Connection management
│   ├── services/               # External service clients
│   │   ├── stt/                # Speech-to-text
│   │   ├── translation/        # Translation
│   │   └── tts/                # Text-to-speech
│   ├── db/                     # Data persistence
│   │   ├── redis_client.py     # Redis wrapper
│   │   └── repositories/       # Data repositories
│   ├── models/                 # Pydantic models
│   └── utils/                  # Utilities
├── tests/
│   ├── unit/                   # Unit tests
│   ├── integration/            # Integration tests
│   ├── load/                   # Load tests (Locust)
│   └── e2e/                    # End-to-end tests
├── k8s/                        # Kubernetes manifests
├── docs/                       # Documentation
└── dashboard/                  # Monitoring dashboard
```

### Running Tests

```bash
# Run all tests
make test

# Run with coverage
make test-cov

# Run specific test suites
make test-unit
make test-integration

# Load testing
make test-load
```

### Code Quality

```bash
# Format code
make format

# Run linters
make lint

# Type checking
make typecheck
```

## Performance

### Latency Breakdown (P95)

| Stage       | Latency | Percentage |
|-------------|---------|------------|
| STT         | ~500ms  | 17%        |
| Translation | ~1000ms | 33%        |
| TTS         | ~1500ms | 50%        |
| **Total**   | **<3s** | **100%**   |

### Scalability

- Horizontal scaling: 3-20 pods (HPA)
- Tested: 50+ concurrent users
- Target: 100+ concurrent meetings per cluster
- Redis caching: 30-40% hit rate

### Resource Usage (per pod)

- CPU: 500m (request), 2000m (limit)
- Memory: 1Gi (request), 2Gi (limit)
- Network: 10-20 Mbps per connection

## Deployment

### Kubernetes

```bash
# Deploy to Kubernetes
kubectl apply -k k8s/overlays/production

# Check status
kubectl get pods -n translation-live

# View logs
kubectl logs -f -n translation-live deployment/translation-live

# Scale manually
kubectl scale deployment/translation-live --replicas=10
```

### Monitoring

Access Grafana dashboards at `http://localhost:3000`:

- System Overview: Request rates, latency, error rates
- Pipeline Metrics: STT/Translation/TTS performance
- Infrastructure: Pod health, Redis stats, resource usage

## Technical Highlights

### Resilience Patterns

- **Circuit Breaker**: Prevents cascade failures (5 failures → OPEN for 60s)
- **Retry Logic**: Exponential backoff for transient errors
- **Fallback Services**: Automatic failover for all external dependencies
- **Graceful Degradation**: System remains operational with reduced functionality

### Performance Optimizations

- **Connection Pooling**: Reuse HTTP/Redis connections
- **Audio Buffering**: Circular buffer minimizes memory footprint
- **Translation Caching**: Content-addressable cache with TTL
- **Context Pruning**: Token budget management for LLM calls
- **Async I/O**: Non-blocking operations throughout

### Production Features

- **Structured Logging**: JSON logs with correlation IDs
- **Metrics Collection**: Prometheus metrics for all operations
- **Health Checks**: Liveness and readiness probes
- **Graceful Shutdown**: Proper connection draining
- **Configuration Management**: Environment-based config
- **API Documentation**: Auto-generated OpenAPI docs

## Roadmap

- [ ] WebRTC support for lower latency
- [ ] Multi-party conversation routing
- [ ] Real-time diarization (speaker identification)
- [ ] Offline mode with local models
- [ ] Mobile SDK (iOS/Android)
- [ ] Browser extension
- [ ] Custom voice cloning

## Contributing

Contributions welcome! Please:

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

Please run tests and linters before submitting:

```bash
make test lint
```

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## Acknowledgments

- Built with [FastAPI](https://fastapi.tiangolo.com/)
- Speech recognition powered by [Deepgram](https://deepgram.com/)
- Translation by [Anthropic Claude](https://www.anthropic.com/)
- Voice synthesis by [ElevenLabs](https://elevenlabs.io/)
- Load testing with [Locust](https://locust.io/)

## Contact

Email: singhsudheer215@gmail.com

LinkedIn: [sudheer Singh](www.linkedin.com/in/sudheer-singh-975889195)

---

⭐ If you find this project useful, please consider giving it a star!
