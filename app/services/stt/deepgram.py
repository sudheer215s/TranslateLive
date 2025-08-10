"""
Deepgram Speech-to-Text service implementation.

Uses Deepgram API for high-quality, low-latency transcription.
"""

import time
from typing import Optional

import httpx

from app.models.pipeline import STTRequest, STTResult
from app.services.base import STTService
from app.utils.logging import get_logger


logger = get_logger(__name__)


class DeepgramSTT(STTService):
    """Deepgram STT service implementation."""

    BASE_URL = "https://api.deepgram.com/v1"

    def __init__(self, api_key: str):
        """
        Initialize Deepgram STT service.

        Args:
            api_key: Deepgram API key
        """
        super().__init__(api_key)
        if not api_key:
            raise ValueError("Deepgram API key is required")

        self.client = httpx.AsyncClient(
            base_url=self.BASE_URL,
            headers={
                "Authorization": f"Token {api_key}",
                "Content-Type": "application/octet-stream",
            },
            timeout=10.0,
        )

    async def transcribe(self, request: STTRequest) -> STTResult:
        """
        Transcribe audio using Deepgram API.

        Args:
            request: STT request with audio data

        Returns:
            STT result with transcribed text

        Raises:
            httpx.HTTPError: If API request fails
        """
        start_time = time.time()

        try:
            # Build query parameters
            params = {
                "language": request.language,
                "model": "nova-2",  # Latest model
                "smart_format": "true",  # Auto-formatting
                "punctuate": "true",
                "diarize": "false",  # Single speaker assumed
                "encoding": request.encoding,
                "sample_rate": request.sample_rate,
            }

            logger.debug(
                "deepgram_request",
                language=request.language,
                audio_size=len(request.audio_data),
            )

            # Make API request
            response = await self.client.post(
                "/listen",
                params=params,
                content=request.audio_data,
            )
            response.raise_for_status()

            # Parse response
            result_data = response.json()

            # Extract transcript
            alternatives = (
                result_data.get("results", {})
                .get("channels", [{}])[0]
                .get("alternatives", [{}])
            )

            if not alternatives:
                raise ValueError("No transcription results returned")

            alternative = alternatives[0]
            transcript = alternative.get("transcript", "")
            confidence = alternative.get("confidence", 0.0)

            latency_ms = (time.time() - start_time) * 1000

            logger.info(
                "deepgram_success",
                transcript_length=len(transcript),
                confidence=confidence,
                latency_ms=latency_ms,
            )

            return STTResult(
                text=transcript,
                confidence=confidence,
                language=request.language,
                latency_ms=latency_ms,
                provider="deepgram",
            )

        except httpx.HTTPError as e:
            latency_ms = (time.time() - start_time) * 1000
            logger.error(
                "deepgram_http_error",
                error=str(e),
                status_code=getattr(e.response, "status_code", None),
                latency_ms=latency_ms,
            )
            raise

        except Exception as e:
            latency_ms = (time.time() - start_time) * 1000
            logger.error(
                "deepgram_error",
                error=str(e),
                error_type=type(e).__name__,
                latency_ms=latency_ms,
            )
            raise

    @property
    def name(self) -> str:
        """Return service name."""
        return "deepgram"

    async def close(self):
        """Close HTTP client."""
        await self.client.aclose()

