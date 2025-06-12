"""
Prometheus metrics for monitoring the translation pipeline.

Tracks latencies, errors, and throughput for all services.
"""

from prometheus_client import Counter, Histogram, Gauge, Info, REGISTRY
from typing import Optional

from app.utils.logging import get_logger


logger = get_logger(__name__)


def _safe_create_metric(metric_class, name, description, labelnames=None, **kwargs):
    """Safely create a Prometheus metric, handling duplicates."""
    try:
        if labelnames:
            return metric_class(name, description, labelnames, **kwargs)
        else:
            return metric_class(name, description, **kwargs)
    except ValueError as e:
        if "Duplicated timeseries" in str(e):
            # Metric already registered, this is OK in test environments
            logger.debug(f"Metric {name} already registered, skipping")
            # Return a dummy object that has the same interface
            class DummyMetric:
                def labels(self, **labels):
                    return self
                def inc(self, amount=1):
                    pass
                def dec(self, amount=1):
                    pass
                def set(self, value):
                    pass
                def observe(self, value):
                    pass
                def info(self, data):
                    pass
            return DummyMetric()
        raise


# Application info
app_info = _safe_create_metric(Info, "translatelive_app", "Application information")

# WebSocket connections
websocket_connections = _safe_create_metric(
    Gauge,
    "translatelive_websocket_connections",
    "Number of active WebSocket connections",
    ["meeting_id"],
)

websocket_connections_total = _safe_create_metric(
    Counter,
    "translatelive_websocket_connections_total",
    "Total WebSocket connections",
    ["status"],  # connected, disconnected, rejected
)

# Audio buffer metrics
audio_buffer_size = _safe_create_metric(
    Histogram,
    "translatelive_audio_buffer_size_bytes",
    "Audio buffer size in bytes",
    buckets=[100, 500, 1000, 2000, 5000, 10000, 50000],
)

audio_buffer_fill = _safe_create_metric(
    Gauge,
    "translatelive_audio_buffer_fill_percentage",
    "Audio buffer fill percentage",
    ["meeting_id", "user_id"],
)

audio_chunks_received = _safe_create_metric(
    Counter,
    "translatelive_audio_chunks_received_total",
    "Total audio chunks received",
    ["meeting_id"],
)

audio_chunks_dropped = _safe_create_metric(
    Counter,
    "translatelive_audio_chunks_dropped_total",
    "Total audio chunks dropped",
    ["meeting_id"],
)

# STT metrics
stt_requests = _safe_create_metric(
    Counter,
    "translatelive_stt_requests_total",
    "Total STT requests",
    ["provider", "language", "status"],  # status: success, error, fallback
)

stt_latency = _safe_create_metric(
    Histogram,
    "translatelive_stt_latency_seconds",
    "STT processing latency",
    ["provider", "language"],
    buckets=[0.1, 0.25, 0.5, 0.75, 1.0, 2.0, 5.0],
)

stt_confidence = _safe_create_metric(
    Histogram,
    "translatelive_stt_confidence",
    "STT confidence scores",
    ["provider", "language"],
    buckets=[0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 1.0],
)

# Translation metrics
translation_requests = _safe_create_metric(
    Counter,
    "translatelive_translation_requests_total",
    "Total translation requests",
    ["source_lang", "target_lang", "status"],
)

translation_latency = _safe_create_metric(
    Histogram,
    "translatelive_translation_latency_seconds",
    "Translation processing latency",
    ["source_lang", "target_lang"],
    buckets=[0.1, 0.25, 0.5, 0.75, 1.0, 2.0, 5.0],
)

translation_tokens = _safe_create_metric(
    Histogram,
    "translatelive_translation_tokens",
    "Tokens used per translation",
    ["source_lang", "target_lang"],
    buckets=[10, 25, 50, 100, 250, 500, 1000],
)

translation_context_used = _safe_create_metric(
    Counter,
    "translatelive_translation_context_used_total",
    "Translations using conversation context",
    ["source_lang", "target_lang"],
)

# TTS metrics
tts_requests = _safe_create_metric(
    Counter,
    "translatelive_tts_requests_total",
    "Total TTS requests",
    ["provider", "language", "status"],
)

tts_latency = _safe_create_metric(
    Histogram,
    "translatelive_tts_latency_seconds",
    "TTS processing latency",
    ["provider", "language"],
    buckets=[0.1, 0.25, 0.5, 1.0, 2.0, 5.0, 10.0],
)

tts_audio_duration = _safe_create_metric(
    Histogram,
    "translatelive_tts_audio_duration_seconds",
    "Generated audio duration",
    ["provider", "language"],
    buckets=[0.5, 1.0, 2.0, 5.0, 10.0, 30.0],
)

# Pipeline metrics
pipeline_requests = _safe_create_metric(
    Counter,
    "translatelive_pipeline_requests_total",
    "Total pipeline requests",
    ["source_lang", "target_lang", "status"],  # status: success, partial, error
)

pipeline_latency = _safe_create_metric(
    Histogram,
    "translatelive_pipeline_latency_seconds",
    "End-to-end pipeline latency",
    ["source_lang", "target_lang"],
    buckets=[0.5, 1.0, 2.0, 3.0, 5.0, 10.0, 30.0],
)

# Circuit breaker metrics
circuit_breaker_state = _safe_create_metric(
    Gauge,
    "translatelive_circuit_breaker_state",
    "Circuit breaker state (0=closed, 1=open, 2=half_open)",
    ["service"],
)

circuit_breaker_failures = _safe_create_metric(
    Counter,
    "translatelive_circuit_breaker_failures_total",
    "Circuit breaker failures",
    ["service"],
)

# Retry metrics
retry_attempts = _safe_create_metric(
    Counter,
    "translatelive_retry_attempts_total",
    "Total retry attempts",
    ["service", "success"],  # success: true, false
)

# Error metrics
errors_total = _safe_create_metric(
    Counter,
    "translatelive_errors_total",
    "Total errors by type",
    ["service", "error_type"],
)


class MetricsCollector:
    """Helper class for collecting metrics."""

    @staticmethod
    def record_websocket_connection(meeting_id: str, status: str):
        """Record WebSocket connection event."""
        websocket_connections_total.labels(status=status).inc()
        if status == "connected":
            websocket_connections.labels(meeting_id=meeting_id).inc()
        elif status == "disconnected":
            websocket_connections.labels(meeting_id=meeting_id).dec()

    @staticmethod
    def record_audio_buffer_stats(meeting_id: str, user_id: str, size: int, fill_pct: float):
        """Record audio buffer statistics."""
        audio_buffer_size.observe(size)
        audio_buffer_fill.labels(meeting_id=meeting_id, user_id=user_id).set(fill_pct)

    @staticmethod
    def record_audio_chunk(meeting_id: str, dropped: bool = False):
        """Record audio chunk received or dropped."""
        audio_chunks_received.labels(meeting_id=meeting_id).inc()
        if dropped:
            audio_chunks_dropped.labels(meeting_id=meeting_id).inc()

    @staticmethod
    def record_stt_request(provider: str, language: str, latency_seconds: float, confidence: float, status: str = "success"):
        """Record STT request metrics."""
        stt_requests.labels(provider=provider, language=language, status=status).inc()
        stt_latency.labels(provider=provider, language=language).observe(latency_seconds)
        stt_confidence.labels(provider=provider, language=language).observe(confidence)

    @staticmethod
    def record_translation_request(source_lang: str, target_lang: str, latency_seconds: float, tokens: int, context_used: bool, status: str = "success"):
        """Record translation request metrics."""
        translation_requests.labels(source_lang=source_lang, target_lang=target_lang, status=status).inc()
        translation_latency.labels(source_lang=source_lang, target_lang=target_lang).observe(latency_seconds)
        translation_tokens.labels(source_lang=source_lang, target_lang=target_lang).observe(tokens)
        if context_used:
            translation_context_used.labels(source_lang=source_lang, target_lang=target_lang).inc()

    @staticmethod
    def record_tts_request(provider: str, language: str, latency_seconds: float, audio_duration_seconds: float, status: str = "success"):
        """Record TTS request metrics."""
        tts_requests.labels(provider=provider, language=language, status=status).inc()
        tts_latency.labels(provider=provider, language=language).observe(latency_seconds)
        tts_audio_duration.labels(provider=provider, language=language).observe(audio_duration_seconds)

    @staticmethod
    def record_pipeline_request(source_lang: str, target_lang: str, latency_seconds: float, status: str = "success"):
        """Record full pipeline request metrics."""
        pipeline_requests.labels(source_lang=source_lang, target_lang=target_lang, status=status).inc()
        pipeline_latency.labels(source_lang=source_lang, target_lang=target_lang).observe(latency_seconds)

    @staticmethod
    def record_circuit_breaker_state(service: str, state: str):
        """Record circuit breaker state."""
        state_value = {"closed": 0, "open": 1, "half_open": 2}.get(state, 0)
        circuit_breaker_state.labels(service=service).set(state_value)

    @staticmethod
    def record_circuit_breaker_failure(service: str):
        """Record circuit breaker failure."""
        circuit_breaker_failures.labels(service=service).inc()

    @staticmethod
    def record_retry(service: str, success: bool):
        """Record retry attempt."""
        retry_attempts.labels(service=service, success=str(success).lower()).inc()

    @staticmethod
    def record_error(service: str, error_type: str):
        """Record error."""
        errors_total.labels(service=service, error_type=error_type).inc()


# Initialize app info
def initialize_metrics(app_name: str, version: str, environment: str):
    """Initialize application metrics."""
    app_info.info({
        "name": app_name,
        "version": version,
        "environment": environment,
    })
    logger.info("metrics_initialized", app_name=app_name, version=version)


