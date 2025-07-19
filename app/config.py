"""
Application configuration using Pydantic Settings.

Loads configuration from environment variables with validation and defaults.
"""

from typing import Literal, Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Application settings loaded from environment variables.

    All settings can be overridden via environment variables with prefix APP_
    Example: APP_LOG_LEVEL=DEBUG
    """

    model_config = SettingsConfigDict(
        env_prefix="APP_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # Application Settings
    app_name: str = Field(default="TranslateLive", description="Application name")
    app_version: str = Field(default="0.1.0", description="Application version")
    environment: Literal["development", "staging", "production"] = Field(
        default="development", description="Deployment environment"
    )
    debug: bool = Field(default=False, description="Enable debug mode")

    # Server Settings
    host: str = Field(default="0.0.0.0", description="Server bind address")
    port: int = Field(default=8000, ge=1, le=65535, description="Server port")
    workers: int = Field(default=1, ge=1, description="Number of worker processes")

    # Logging Settings
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = Field(
        default="INFO", description="Logging level"
    )
    json_logs: bool = Field(
        default=True, description="Output logs in JSON format"
    )

    # Redis Settings
    redis_host: str = Field(default="localhost", description="Redis host")
    redis_port: int = Field(default=6379, ge=1, le=65535, description="Redis port")
    redis_db: int = Field(default=0, ge=0, description="Redis database number")
    redis_password: Optional[str] = Field(default=None, description="Redis password")
    redis_max_connections: int = Field(
        default=50, ge=1, description="Redis connection pool size"
    )
    redis_timeout: int = Field(
        default=5, ge=1, description="Redis operation timeout in seconds"
    )

    # Audio Settings
    audio_chunk_duration_ms: int = Field(
        default=40, ge=10, le=100, description="Audio chunk duration in milliseconds"
    )
    audio_buffer_duration_ms: int = Field(
        default=2000, ge=100, description="Audio buffer capacity in milliseconds"
    )
    audio_sample_rate: int = Field(
        default=16000, description="Audio sample rate in Hz"
    )
    audio_channels: int = Field(default=1, ge=1, le=2, description="Audio channels")
    audio_sample_width: int = Field(
        default=2, ge=1, le=4, description="Audio sample width in bytes"
    )

    # WebSocket Settings
    ws_heartbeat_interval: int = Field(
        default=30, ge=5, description="WebSocket heartbeat interval in seconds"
    )
    ws_max_message_size: int = Field(
        default=10 * 1024 * 1024,  # 10MB
        ge=1024,
        description="Max WebSocket message size in bytes",
    )
    ws_ping_timeout: int = Field(
        default=20, ge=5, description="WebSocket ping timeout in seconds"
    )

    # Session Settings
    session_ttl: int = Field(
        default=3600, ge=60, description="Session TTL in seconds"
    )
    max_context_exchanges: int = Field(
        default=10, ge=1, description="Max conversation exchanges to keep in context"
    )
    context_token_budget: int = Field(
        default=500, ge=100, description="Max tokens for conversation context"
    )

    # API Keys (required in production)
    deepgram_api_key: Optional[str] = Field(
        default=None, description="Deepgram API key for STT"
    )
    anthropic_api_key: Optional[str] = Field(
        default=None, description="Anthropic API key for translation"
    )
    elevenlabs_api_key: Optional[str] = Field(
        default=None, description="ElevenLabs API key for TTS"
    )

    # Service Settings
    stt_provider: Literal["deepgram", "whisper"] = Field(
        default="deepgram", description="Speech-to-text provider"
    )
    tts_provider: Literal["elevenlabs", "google"] = Field(
        default="elevenlabs", description="Text-to-speech provider"
    )

    # Rate Limiting
    rate_limit_enabled: bool = Field(
        default=True, description="Enable rate limiting"
    )
    rate_limit_requests: int = Field(
        default=100, ge=1, description="Max requests per window"
    )
    rate_limit_window: int = Field(
        default=60, ge=1, description="Rate limit window in seconds"
    )

    # Circuit Breaker Settings
    circuit_breaker_failure_threshold: int = Field(
        default=5, ge=1, description="Failures before circuit opens"
    )
    circuit_breaker_timeout: int = Field(
        default=60, ge=1, description="Circuit breaker timeout in seconds"
    )
    circuit_breaker_recovery_timeout: int = Field(
        default=30, ge=1, description="Recovery timeout in seconds"
    )

    # Retry Settings
    retry_max_attempts: int = Field(
        default=3, ge=1, description="Max retry attempts"
    )
    retry_initial_delay: float = Field(
        default=1.0, ge=0.1, description="Initial retry delay in seconds"
    )
    retry_max_delay: float = Field(
        default=60.0, ge=1.0, description="Max retry delay in seconds"
    )
    retry_exponential_base: float = Field(
        default=2.0, ge=1.1, description="Exponential backoff base"
    )

    # Health Check Settings
    health_check_interval: int = Field(
        default=30, ge=5, description="Health check interval in seconds"
    )

    # Metrics Settings
    metrics_enabled: bool = Field(default=True, description="Enable Prometheus metrics")
    metrics_port: int = Field(
        default=9090, ge=1, le=65535, description="Metrics server port"
    )

    # CORS Settings
    cors_enabled: bool = Field(default=True, description="Enable CORS")
    cors_origins: list[str] = Field(
        default=["http://localhost:3000"],
        description="Allowed CORS origins",
    )

    @field_validator("environment", mode='before')
    @classmethod
    def validate_environment(cls, v: str) -> str:
        """Validate environment setting."""
        return v.lower()

    @field_validator("deepgram_api_key", "anthropic_api_key", "elevenlabs_api_key")
    @classmethod
    def validate_api_keys_in_production(cls, v: Optional[str], info) -> Optional[str]:
        """Validate that API keys are set in production."""
        # Get environment from values (if available)
        environment = info.data.get("environment", "development")

        if environment == "production" and not v:
            field_name = info.field_name
            raise ValueError(
                f"{field_name} must be set in production environment"
            )
        return v

    @property
    def redis_url(self) -> str:
        """
        Generate Redis connection URL.

        Returns:
            Redis connection string
        """
        if self.redis_password:
            return f"redis://:{self.redis_password}@{self.redis_host}:{self.redis_port}/{self.redis_db}"
        return f"redis://{self.redis_host}:{self.redis_port}/{self.redis_db}"

    @property
    def is_production(self) -> bool:
        """Check if running in production."""
        return self.environment == "production"

    @property
    def is_development(self) -> bool:
        """Check if running in development."""
        return self.environment == "development"


# Global settings instance
settings = Settings()
