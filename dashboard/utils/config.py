"""
Dashboard configuration settings.

Loads configuration from environment variables with DASHBOARD_ prefix.
"""

from typing import Optional
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class DashboardSettings(BaseSettings):
    """Dashboard configuration settings."""

    model_config = SettingsConfigDict(
        env_prefix="DASHBOARD_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # Backend connection
    backend_host: str = Field(default="localhost", description="Backend host")
    backend_port: int = Field(default=8000, description="Backend port")
    backend_protocol: str = Field(default="ws", description="WebSocket protocol (ws or wss)")

    # Audio settings (must match backend)
    audio_sample_rate: int = Field(default=16000, description="Audio sample rate in Hz")
    audio_channels: int = Field(default=1, description="Number of audio channels (mono=1)")
    audio_sample_width: int = Field(default=2, description="Audio sample width in bytes (16-bit=2)")
    audio_chunk_size: int = Field(default=1280, description="Audio chunk size in bytes")
    audio_chunk_duration_ms: int = Field(default=40, description="Audio chunk duration in milliseconds")

    # Dashboard settings
    dashboard_port: int = Field(default=8501, description="Streamlit dashboard port")
    dashboard_debug: bool = Field(default=True, description="Enable debug mode")
    auto_refresh_interval: float = Field(default=0.5, description="Auto refresh interval in seconds")

    # WebRTC settings (for microphone)
    webrtc_stun_server: str = Field(
        default="stun:stun.l.google.com:19302",
        description="STUN server for WebRTC"
    )

    @property
    def backend_ws_url(self) -> str:
        """Generate WebSocket URL for backend."""
        return f"{self.backend_protocol}://{self.backend_host}:{self.backend_port}"

    @property
    def backend_http_url(self) -> str:
        """Generate HTTP URL for backend."""
        protocol = "https" if self.backend_protocol == "wss" else "http"
        return f"{protocol}://{self.backend_host}:{self.backend_port}"


# Global settings instance
settings = DashboardSettings()

