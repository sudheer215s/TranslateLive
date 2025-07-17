# TranslateLive Architecture

This document provides a comprehensive technical overview of the TranslateLive system architecture, design decisions, and implementation details.

## Table of Contents

- [System Overview](#system-overview)
- [High-Level Architecture](#high-level-architecture)
- [Component Architecture](#component-architecture)
- [Data Flow](#data-flow)
- [State Management](#state-management)
- [Resilience & Reliability](#resilience--reliability)
- [Performance Optimization](#performance-optimization)
- [Deployment Architecture](#deployment-architecture)
- [Observability](#observability)

## System Overview

TranslateLive is a distributed, real-time voice translation system designed for low-latency multilingual communication. The system follows microservice principles while being deployed as a modular monolith for operational simplicity.

### Design Principles

1. **Latency First**: Every design decision optimized for <3s end-to-end latency
2. **Resilience by Default**: Circuit breakers, retries, and fallbacks at every layer
3. **Observable**: Comprehensive metrics, structured logging, and distributed tracing
4. **Stateless Application**: All state in Redis for horizontal scalability
5. **Async Everything**: Non-blocking I/O throughout the stack

## High-Level Architecture

```
                                    ┌─────────────────────────────────┐
                                    │         Load Balancer           │
                                    │      (NGINX Ingress)            │
                                    │   - TLS Termination             │
                                    │   - Session Affinity (Cookies)  │
                                    └────────────┬────────────────────┘
                                                 │
                             ┌───────────────────┼───────────────────┐
                             │                   │                   │
                    ┌────────▼────────┐  ┌───────▼────────┐  ┌──────▼────────┐
                    │   FastAPI Pod 1 │  │  FastAPI Pod 2 │  │ FastAPI Pod N │
                    │   ┌──────────┐  │  │  ┌──────────┐  │  │  ┌──────────┐ │
                    │   │WebSocket │  │  │  │WebSocket │  │  │  │WebSocket │ │
                    │   │ Handler  │  │  │  │ Handler  │  │  │  │ Handler  │ │
                    │   └─────┬────┘  │  │  └─────┬────┘  │  │  └─────┬────┘ │
                    │         │       │  │        │       │  │        │      │
                    │   ┌─────▼────┐  │  │  ┌─────▼────┐  │  │  ┌─────▼────┐ │
                    │   │ Pipeline │  │  │  │ Pipeline │  │  │  │ Pipeline │ │
                    │   │Orchestr. │  │  │  │Orchestr. │  │  │  │Orchestr. │ │
                    │   └──────────┘  │  │  └──────────┘  │  │  └──────────┘ │
                    └────────┬────────┘  └────────┬───────┘  └────────┬──────┘
                             │                    │                   │
                             └────────────────────┼───────────────────┘
                                                  │
                             ┌────────────────────▼──────────────────────┐
                             │          Redis Cluster                    │
                             │  ┌────────────────────────────────────┐   │
                             │  │  Session State (Hash)              │   │
                             │  │  - Meeting metadata                │   │
                             │  │  - Participant list                │   │
                             │  │  - Statistics                      │   │
                             │  ├────────────────────────────────────┤   │
                             │  │  Context History (List + Hashes)   │   │
                             │  │  - Translation exchanges           │   │
                             │  │  - Timestamps                      │   │
                             │  │  - Speaker IDs                     │   │
                             │  ├────────────────────────────────────┤   │
                             │  │  Translation Cache (Strings)       │   │
                             │  │  - Content hash → Translation      │   │
                             │  │  - TTL: 1 hour                     │   │
                             │  └────────────────────────────────────┘   │
                             └───────────────────────────────────────────┘
                                                  │
                    ┌─────────────────────────────┼─────────────────────────────┐
                    │                             │                             │
           ┌────────▼──────────┐       ┌─────────▼──────────┐       ┌──────────▼────────┐
           │   Deepgram API    │       │   Anthropic API    │       │  ElevenLabs API   │
           │  Speech-to-Text   │       │    Translation     │       │  Text-to-Speech   │
           │                   │       │                    │       │                   │
           │ ┌───────────────┐ │       │ ┌────────────────┐ │       │ ┌───────────────┐ │
           │ │ Circuit       │ │       │ │ Circuit        │ │       │ │ Circuit       │ │
           │ │ Breaker       │ │       │ │ Breaker        │ │       │ │ Breaker       │ │
           │ └───────────────┘ │       │ └────────────────┘ │       │ └───────────────┘ │
           │                   │       │                    │       │                   │
           │ Fallback:         │       │ Fallback:          │       │ Fallback:         │
           │ Whisper (local)   │       │ GPT-4 (OpenAI)     │       │ Google TTS        │
           └───────────────────┘       └────────────────────┘       └───────────────────┘
```

## Component Architecture

### WebSocket Handler

The WebSocket handler manages bidirectional audio streaming:

```
┌───────────────────────────────────────────────────────────┐
│              WebSocket Connection Lifecycle                │
└───────────────────────────────────────────────────────────┘

1. Connection Established
   ├─ Extract meeting_id, user_id, languages from query params
   ├─ Validate authentication (future)
   ├─ Get or create session in Redis
   └─ Register connection in ConnectionManager

2. Audio Streaming Loop
   ├─ Receive binary audio chunk (40ms @ 16kHz)
   ├─ Add to circular buffer
   ├─ Check if buffer has >= 1 second
   │  ├─ YES: Extract window and process
   │  │  ├─ Pass to Translation Pipeline
   │  │  ├─ Wait for translated audio
   │  │  └─ Send back to client
   │  └─ NO: Continue buffering
   └─ Repeat

3. Heartbeat Task (Background)
   ├─ Send ping every 30s
   └─ Close connection if no pong within 60s

4. Disconnection
   ├─ Graceful: Client sends close frame
   ├─ Ungraceful: Network error or timeout
   ├─ Cleanup: Remove from ConnectionManager
   └─ Update session participants count
```

### Audio Buffer

Circular buffer implementation for efficient memory usage:

```python
┌─────────────────────────────────────────────────────┐
│            Circular Audio Buffer                     │
│                                                      │
│  ┌──────────────────────────────────────────────┐   │
│  │  Chunk Queue (deque, maxlen=50)             │   │
│  │  ┌───┐ ┌───┐ ┌───┐      ┌───┐ ┌───┐        │   │
│  │  │ 1 │→│ 2 │→│ 3 │ ···→ │49 │→│50 │        │   │
│  │  └───┘ └───┘ └───┘      └───┘ └───┘        │   │
│  │   │                                          │   │
│  │   └─ Each chunk: 40ms = 1280 bytes         │   │
│  │      (16kHz, mono, 16-bit PCM)             │   │
│  └──────────────────────────────────────────────┘   │
│                                                      │
│  Operations:                                         │
│  ├─ add_chunk(bytes): O(1) append                   │
│  ├─ get_window(duration_ms): O(n) concatenation     │
│  ├─ get_stats(): O(1) metadata                      │
│  └─ clear(): O(1) reset                             │
│                                                      │
│  Thread Safety: asyncio.Lock                         │
└─────────────────────────────────────────────────────┘
```

### Translation Pipeline

The core orchestration component:

```
┌──────────────────────────────────────────────────────────────────┐
│                   Translation Pipeline Flow                       │
└──────────────────────────────────────────────────────────────────┘

Input: audio_bytes, source_lang, target_lang, meeting_id, speaker_id
│
├─ [1] Get Conversation Context
│  └─ ContextManager.get_formatted_context(meeting_id)
│     ├─ Fetch last 10 exchanges from Redis
│     ├─ Format as "original → translation" pairs
│     ├─ Estimate tokens (chars / 4)
│     └─ Trim to fit token budget (500 tokens)
│
├─ [2] Check Translation Cache
│  └─ TranslationCache.get(text_hash, source_lang, target_lang)
│     ├─ HIT: Return cached translation → Skip to TTS
│     └─ MISS: Continue to STT
│
├─ [3] Speech-to-Text ────────────────────┐
│  ├─ CircuitBreaker.call(stt_service)   │ Retry Logic
│  │  ├─ Primary: Deepgram API           │ - 3 attempts
│  │  │  ├─ Latency target: <500ms       │ - Exponential backoff
│  │  │  └─ Confidence score tracking    │ - 1s, 2s, 4s delays
│  │  └─ Fallback: Whisper (local)       │
│  └─ Result: transcribed_text           │
│                                         │
├─ [4] Translation ───────────────────────┤
│  ├─ CircuitBreaker.call(translation)   │
│  │  ├─ Primary: Claude 3.5 Sonnet      │
│  │  │  ├─ Context: Injected above      │
│  │  │  ├─ Latency target: <1000ms      │
│  │  │  └─ Token usage tracking         │
│  │  └─ Fallback: GPT-4 (OpenAI)        │
│  └─ Result: translated_text            │
│                                         │
├─ [5] Text-to-Speech ────────────────────┤
│  ├─ CircuitBreaker.call(tts_service)   │
│  │  ├─ Primary: ElevenLabs Turbo v2    │
│  │  │  ├─ Voice: Multilingual support  │
│  │  │  ├─ Latency target: <1500ms      │
│  │  │  └─ Audio quality: 24kHz         │
│  │  └─ Fallback: Google TTS            │
│  └─ Result: audio_bytes                │
│                                         │
├─ [6] Save Exchange to Context ──────────┘
│  └─ ContextRepository.add_exchange()
│     ├─ Store in Redis list (meeting_id)
│     ├─ Trim to max 20 exchanges
│     └─ Set TTL: 1 hour
│
├─ [7] Update Translation Cache
│  └─ TranslationCache.set(text, translation)
│     └─ TTL: 1 hour
│
└─ Output: PipelineResult
   ├─ original_text
   ├─ translated_text
   ├─ audio_data
   ├─ total_latency_ms
   └─ stage_latencies: {stt, translation, tts}
```

## Data Flow

### Request Flow Diagram

```
Client                     Pod                     Redis                External APIs
  │                         │                        │                         │
  │───(1) WS Connect───────▶│                        │                         │
  │   meeting_id=room123    │                        │                         │
  │   user_id=alice         │                        │                         │
  │                         │                        │                         │
  │                         │──(2) Get Session──────▶│                         │
  │                         │    meeting_id          │                         │
  │                         │◀──────────────────────│                         │
  │                         │    session data        │                         │
  │                         │                        │                         │
  │◀──(3) Connected─────────│                        │                         │
  │   {status: "ready"}     │                        │                         │
  │                         │                        │                         │
  │───(4) Audio Chunk──────▶│                        │                         │
  │   [1280 bytes]          │──Add to Buffer───┐     │                         │
  │                         │                  │     │                         │
  │───(5) Audio Chunk──────▶│                  │     │                         │
  │   [1280 bytes]          │──Add to Buffer───┤     │                         │
  │                         │                  │     │                         │
  │      ... x25 chunks     │                  │     │                         │
  │                         │                  │     │                         │
  │                         │◀─Buffer Ready────┘     │                         │
  │                         │  [1 second audio]      │                         │
  │                         │                        │                         │
  │                         │──(6) Get Context──────▶│                         │
  │                         │    meeting_id          │                         │
  │                         │◀──────────────────────│                         │
  │                         │   last 10 exchanges    │                         │
  │                         │                        │                         │
  │                         │──(7) STT Request──────────────────────────────▶│
  │                         │    audio + language                             │
  │                         │◀────────────────────────────────────────────────│
  │                         │    transcribed_text                             │
  │                         │                                                 │
  │                         │──(8) Translation───────────────────────────────▶│
  │                         │    text + context                               │
  │                         │◀────────────────────────────────────────────────│
  │                         │    translated_text                              │
  │                         │                                                 │
  │                         │──(9) TTS Request───────────────────────────────▶│
  │                         │    text + voice                                 │
  │                         │◀────────────────────────────────────────────────│
  │                         │    audio_bytes                                  │
  │                         │                        │                         │
  │                         │──(10) Save Exchange───▶│                         │
  │                         │    original + trans    │                         │
  │                         │◀──────────────────────│                         │
  │                         │    OK                  │                         │
  │                         │                        │                         │
  │◀──(11) Audio Result─────│                        │                         │
  │   [translated audio]    │                        │                         │
  │                         │                        │                         │
  │───(12) Disconnect──────▶│                        │                         │
  │                         │──Update Session───────▶│                         │
  │                         │  remove participant    │                         │
  │                         │                        │                         │
```

## State Management

### Redis Schema Design

```
┌─────────────────────────────────────────────────────────────────┐
│                     Redis Data Structures                        │
└─────────────────────────────────────────────────────────────────┘

1. Sessions (Hash)
   Key: session:{meeting_id}
   TTL: 3600s (auto-refresh on access)
   Value: {
     "meeting_id": "room123",
     "created_at": "2024-01-07T10:00:00Z",
     "updated_at": "2024-01-07T10:15:00Z",
     "participants": [
       {"user_id": "alice", "source_lang": "en", "target_lang": "es"},
       {"user_id": "bob", "source_lang": "es", "target_lang": "en"}
     ],
     "source_language": "en",
     "target_language": "es",
     "status": "active",
     "total_exchanges": 42
   }

2. Active Sessions Index (Sorted Set)
   Key: sessions:active
   Score: timestamp (for range queries)
   Members: meeting_id

3. Context List (List + individual hashes)
   Key: context:{meeting_id}
   Type: List (LPUSH for newest first)
   TTL: 3600s
   Values: [exchange_id_1, exchange_id_2, ...]
   Max Length: 20 (auto-trim)

   Key: exchange:{exchange_id}
   Type: String (JSON)
   TTL: 3600s
   Value: {
     "exchange_id": "uuid",
     "timestamp": "2024-01-07T10:15:00Z",
     "speaker_id": "alice",
     "original_text": "Hello, how are you?",
     "translated_text": "Hola, ¿cómo estás?",
     "source_lang": "en",
     "target_lang": "es",
     "confidence_score": 0.95,
     "latency_ms": 2850
   }

4. Translation Cache (String)
   Key: trans_cache:{source_lang}:{target_lang}:{content_hash}
   Type: String
   TTL: 3600s
   Value: "translated text"

   Hash Function: SHA256(text.lower().strip())
   Example: trans_cache:en:es:a1b2c3d4... → "Hola"

5. Circuit Breaker State (Hash)
   Key: circuit:{service_name}
   TTL: 300s
   Value: {
     "state": "CLOSED|OPEN|HALF_OPEN",
     "failure_count": 3,
     "last_failure": "2024-01-07T10:15:00Z",
     "opened_at": "2024-01-07T10:15:30Z"
   }
```

### State Consistency

- **Session Updates**: Optimistic locking with WATCH/MULTI/EXEC
- **Context Append**: Atomic LPUSH + LTRIM
- **Cache**: Best-effort (no consistency guarantees)
- **TTL Refresh**: On every read operation

## Resilience & Reliability

### Circuit Breaker Pattern

```
┌────────────────────────────────────────────────────────┐
│              Circuit Breaker State Machine              │
└────────────────────────────────────────────────────────┘

              ┌─────────────┐
              │   CLOSED    │ (Normal operation)
              │             │
              │ Allow all   │
              │ requests    │
              └──────┬──────┘
                     │
              failure_count >= threshold (5)
                     │
                     ▼
              ┌─────────────┐
         ┌────│    OPEN     │────┐
         │    │             │    │ (Failing fast)
         │    │ Reject all  │    │
    Success   │ requests    │  timeout (60s)
         │    │ immediately │    │
         │    └─────────────┘    │
         │                       │
         │    ┌─────────────┐    │
         └───▶│  HALF_OPEN  │◀───┘
              │             │ (Testing)
              │ Allow 1     │
              │ request     │
              └──────┬──────┘
                     │
                ┌────┴────┐
                │         │
            Success   Failure
                │         │
                ▼         ▼
            CLOSED      OPEN

Configuration:
- Failure Threshold: 5 consecutive failures
- Open Timeout: 60 seconds
- Half-Open Test: 1 request
```

### Retry Strategy

```python
def calculate_delay(attempt: int, base: float = 2.0) -> float:
    """
    Exponential backoff with jitter

    attempt=1: delay = 1s + jitter
    attempt=2: delay = 2s + jitter
    attempt=3: delay = 4s + jitter
    max_delay: 60s
    """
    delay = min(base ** attempt, 60.0)
    jitter = random.uniform(0, delay * 0.1)  # ±10% jitter
    return delay + jitter

Retry Policy:
- Max Attempts: 3
- Retryable Errors: Network timeouts, 5xx responses
- Non-Retryable: 4xx client errors, authentication failures
- Backoff: Exponential with jitter
```

### Fallback Chain

```
STT Service:
Primary: Deepgram API
   ↓ (on failure)
Fallback: Whisper (local model)
   ↓ (on failure)
Return Error: "transcription_unavailable"

Translation Service:
Primary: Claude 3.5 Sonnet
   ↓ (on failure)
Fallback: GPT-4 (OpenAI)
   ↓ (on failure)
Return Error: "translation_unavailable"

TTS Service:
Primary: ElevenLabs Turbo v2
   ↓ (on failure)
Fallback: Google TTS
   ↓ (on failure)
Return Error: "synthesis_unavailable"
```

## Performance Optimization

### Caching Strategy

1. **Translation Cache**
   - Key: Content hash + language pair
   - Hit Rate: 30-40% (common phrases)
   - Latency Reduction: 2800ms → 0ms
   - Memory: ~500 bytes per entry

2. **Connection Pooling**
   - HTTP: aiohttp.ClientSession (persistent)
   - Redis: Connection pool (50 max)
   - Benefit: No connection overhead

3. **Context Pruning**
   - Keep last 10 exchanges only
   - Token budget: 500 tokens max
   - Estimated size: ~2KB per context

### Async I/O

```python
# Concurrent processing example
async def process_pipeline():
    # These run in parallel where possible
    context_task = context_manager.get_context(meeting_id)
    cache_task = translation_cache.get(text_hash)

    context, cached = await asyncio.gather(
        context_task,
        cache_task
    )

    if cached:
        return cached  # Skip STT + Translation

    # STT and subsequent stages run sequentially
    # (dependencies: STT → Translation → TTS)
```

## Deployment Architecture

### Kubernetes Resources

```yaml
Namespace: translation-live

Workloads:
├─ StatefulSet: translation-bridge
│  ├─ Replicas: 3-20 (HPA controlled)
│  ├─ Image: translatelive:latest
│  ├─ Ports: 8000 (HTTP), 9090 (metrics)
│  ├─ Resources:
│  │  ├─ Requests: CPU 500m, Memory 1Gi
│  │  └─ Limits: CPU 2000m, Memory 2Gi
│  └─ Probes:
│     ├─ Liveness: /health/live (5s interval)
│     └─ Readiness: /health/ready (10s interval)
│
└─ StatefulSet: redis
   ├─ Replicas: 3 (cluster mode)
   ├─ Image: redis:7-alpine
   └─ PersistentVolume: 10Gi per pod

Services:
├─ translation-bridge (ClusterIP)
│  └─ SessionAffinity: ClientIP
│
└─ redis (Headless)
   └─ For DNS-based discovery

Ingress:
└─ translation-bridge
   ├─ Host: translate.example.com
   ├─ TLS: Enabled (cert-manager)
   ├─ Annotations:
   │  ├─ nginx.ingress.kubernetes.io/affinity: cookie
   │  └─ nginx.ingress.kubernetes.io/websocket-services: translation-bridge
   └─ Paths:
      ├─ /ws/* → WebSocket backend
      └─ /* → HTTP backend

HPA (Horizontal Pod Autoscaler):
├─ Min Replicas: 3
├─ Max Replicas: 20
├─ Metrics:
│  ├─ CPU: Target 70%
│  ├─ Memory: Target 80%
│  └─ Custom: websocket_connections (target: 50 per pod)
└─ Behavior:
   ├─ Scale Up: +100% every 60s (max)
   └─ Scale Down: -50% every 300s (max)
```

## Observability

### Metrics (Prometheus)

```
# WebSocket Metrics
websocket_connections_active{meeting_id, pod}
websocket_connections_total{status, pod}
websocket_message_bytes{direction, pod}

# Pipeline Metrics
pipeline_latency_seconds{stage, pod, status}
pipeline_requests_total{source_lang, target_lang, status}

# Service Metrics
stt_requests_total{provider, language, status}
stt_latency_seconds{provider}
stt_confidence_score{provider}

translation_requests_total{provider, source_lang, target_lang, status}
translation_latency_seconds{provider}
translation_tokens_used{provider}
translation_cache_hits_total
translation_cache_misses_total

tts_requests_total{provider, language, status}
tts_latency_seconds{provider}
tts_audio_duration_seconds{provider}

# Circuit Breaker Metrics
circuit_breaker_state{service} # 0=CLOSED, 1=OPEN, 2=HALF_OPEN
circuit_breaker_failures_total{service}
circuit_breaker_opens_total{service}

# Redis Metrics
redis_commands_total{command, status}
redis_command_latency_seconds{command}
redis_connection_pool_size
redis_connection_pool_available
```

### Logging

Structured JSON logs with correlation IDs:

```json
{
  "timestamp": "2024-01-07T10:15:30.123Z",
  "level": "INFO",
  "logger": "app.core.pipeline",
  "message": "Pipeline processing completed",
  "context": {
    "meeting_id": "room123",
    "user_id": "alice",
    "exchange_id": "ex_abc123",
    "correlation_id": "req_xyz789"
  },
  "metrics": {
    "total_latency_ms": 2850,
    "stt_latency_ms": 450,
    "translation_latency_ms": 950,
    "tts_latency_ms": 1450
  },
  "metadata": {
    "source_lang": "en",
    "target_lang": "es",
    "cache_hit": false,
    "context_used": true
  }
}
```

### Alerting Rules

```yaml
Critical Alerts:
- High Error Rate: >5% errors in 5m window
- High Latency: P95 >5s for 10m
- Circuit Breaker Open: Any service for >5m
- Pod Crash Loop: Any pod restarting >3 times in 10m

Warning Alerts:
- Elevated Latency: P95 >3.5s for 15m
- Cache Hit Rate Low: <20% in 1h
- Redis Connection Errors: >10 in 5m
- High Memory Usage: >85% for 10m
```

---

## Design Decisions

### Why Stateless Application?

- **Horizontal Scaling**: Add/remove pods without state migration
- **Fault Tolerance**: Pod failures don't lose data
- **Deployment**: Rolling updates with zero downtime
- **Simplicity**: No complex state synchronization

### Why Redis for State?

- **Performance**: <1ms latency for most operations
- **TTL**: Automatic cleanup of expired sessions
- **Atomic Operations**: WATCH/MULTI/EXEC for consistency
- **Pub/Sub**: Future use for real-time notifications
- **Mature**: Battle-tested, well-understood

### Why Circuit Breakers?

- **Fast Failure**: Don't wait for timeouts on broken services
- **Resource Protection**: Prevent thread/connection pool exhaustion
- **Automatic Recovery**: Self-healing with half-open testing
- **Observable**: Clear metrics on service health

### Why Fallback Services?

- **Availability**: 99.9% uptime even with provider outages
- **Cost**: Cheaper fallbacks for non-critical traffic
- **Performance**: Local fallbacks when API is slow
- **Flexibility**: Easy to switch providers

---

## Future Enhancements

1. **WebRTC**: Direct peer-to-peer for lower latency
2. **Edge Deployment**: CloudFlare Workers for global distribution
3. **Codec Optimization**: Opus for better compression
4. **Model Fine-tuning**: Domain-specific translation models
5. **Caching Improvements**: Semantic similarity matching
6. **Multi-region**: Active-active across regions

---

*Last Updated: 2024-01-07*
