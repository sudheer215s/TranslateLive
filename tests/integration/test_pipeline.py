"""
Integration tests for the translation pipeline.

Tests the complete STT → Translation → TTS flow with mocked services.
"""

import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from app.core.pipeline import TranslationPipeline
from app.models.pipeline import STTResult, TranslationResult, TTSResult


@pytest.fixture
def mock_stt_result():
    """Create a mock STT result."""
    return STTResult(
        text="Hello, how are you?",
        confidence=0.95,
        language="en",
        latency_ms=250.0,
        provider="deepgram",
    )


@pytest.fixture
def mock_translation_result():
    """Create a mock translation result."""
    return TranslationResult(
        translated_text="Hola, ¿cómo estás?",
        source_lang="en",
        target_lang="es",
        context_used=False,
        tokens_used=45,
        latency_ms=320.0,
        provider="claude",
    )


@pytest.fixture
def mock_tts_result():
    """Create a mock TTS result."""
    return TTSResult(
        audio_data=b"\x00" * 1000,
        duration_ms=1500.0,
        latency_ms=450.0,
        sample_rate=16000,
        provider="elevenlabs",
    )


@pytest.mark.asyncio
class TestTranslationPipeline:
    """Integration tests for TranslationPipeline."""

    async def test_pipeline_initialization(self):
        """Test pipeline initialization."""
        pipeline = TranslationPipeline()

        assert not pipeline._initialized

        # Mock the factories to avoid requiring API keys
        with patch("app.core.pipeline.STTFactory") as mock_stt_factory, \
             patch("app.core.pipeline.TranslationFactory") as mock_trans_factory, \
             patch("app.core.pipeline.TTSFactory") as mock_tts_factory:

            mock_stt_service = MagicMock()
            mock_stt_service.name = "deepgram"
            mock_stt_factory.create_primary.return_value = mock_stt_service
            mock_stt_factory.create_fallback.return_value = None

            mock_trans_service = MagicMock()
            mock_trans_service.name = "claude"
            mock_trans_factory.create.return_value = mock_trans_service

            mock_tts_service = MagicMock()
            mock_tts_service.name = "elevenlabs"
            mock_tts_factory.create_primary.return_value = mock_tts_service
            mock_tts_factory.create_fallback.return_value = None

            await pipeline.initialize()

            assert pipeline._initialized
            assert pipeline.stt_service is not None
            assert pipeline.translation_service is not None
            assert pipeline.tts_service is not None

    async def test_complete_pipeline_success(
        self, mock_stt_result, mock_translation_result, mock_tts_result
    ):
        """Test successful complete pipeline execution."""
        pipeline = TranslationPipeline()

        # Mock all services
        with patch("app.core.pipeline.STTFactory") as mock_stt_factory, \
             patch("app.core.pipeline.TranslationFactory") as mock_trans_factory, \
             patch("app.core.pipeline.TTSFactory") as mock_tts_factory:

            # Setup STT mock
            mock_stt_service = AsyncMock()
            mock_stt_service.name = "deepgram"
            mock_stt_service.transcribe = AsyncMock(return_value=mock_stt_result)
            mock_stt_factory.create_primary.return_value = mock_stt_service
            mock_stt_factory.create_fallback.return_value = None

            # Setup Translation mock
            mock_trans_service = AsyncMock()
            mock_trans_service.name = "claude"
            mock_trans_service.translate = AsyncMock(return_value=mock_translation_result)
            mock_trans_factory.create.return_value = mock_trans_service

            # Setup TTS mock
            mock_tts_service = AsyncMock()
            mock_tts_service.name = "elevenlabs"
            mock_tts_service.synthesize = AsyncMock(return_value=mock_tts_result)
            mock_tts_factory.create_primary.return_value = mock_tts_service
            mock_tts_factory.create_fallback.return_value = None

            await pipeline.initialize()

            # Process audio
            audio_data = b"\x00" * 1280  # 40ms of audio
            result = await pipeline.process(
                audio_data=audio_data,
                source_lang="en",
                target_lang="es",
                sample_rate=16000,
            )

            # Verify result
            assert result is not None
            assert result.original_text == "Hello, how are you?"
            assert result.translated_text == "Hola, ¿cómo estás?"
            assert result.audio_data == b"\x00" * 1000
            assert result.total_latency_ms > 0

            # Verify services were called
            mock_stt_service.transcribe.assert_called_once()
            mock_trans_service.translate.assert_called_once()
            mock_tts_service.synthesize.assert_called_once()

    async def test_pipeline_with_context(
        self, mock_stt_result, mock_translation_result, mock_tts_result
    ):
        """Test pipeline with conversation context."""
        pipeline = TranslationPipeline()

        with patch("app.core.pipeline.STTFactory") as mock_stt_factory, \
             patch("app.core.pipeline.TranslationFactory") as mock_trans_factory, \
             patch("app.core.pipeline.TTSFactory") as mock_tts_factory:

            mock_stt_service = AsyncMock()
            mock_stt_service.name = "deepgram"
            mock_stt_service.transcribe = AsyncMock(return_value=mock_stt_result)
            mock_stt_factory.create_primary.return_value = mock_stt_service
            mock_stt_factory.create_fallback.return_value = None

            mock_trans_service = AsyncMock()
            mock_trans_service.name = "claude"

            # Update mock to reflect context usage
            translation_with_context = TranslationResult(
                translated_text="Hola, ¿cómo estás?",
                source_lang="en",
                target_lang="es",
                context_used=True,  # Context was used
                tokens_used=65,
                latency_ms=380.0,
                provider="claude",
            )
            mock_trans_service.translate = AsyncMock(return_value=translation_with_context)
            mock_trans_factory.create.return_value = mock_trans_service

            mock_tts_service = AsyncMock()
            mock_tts_service.name = "elevenlabs"
            mock_tts_service.synthesize = AsyncMock(return_value=mock_tts_result)
            mock_tts_factory.create_primary.return_value = mock_tts_service
            mock_tts_factory.create_fallback.return_value = None

            await pipeline.initialize()

            # Process with context
            context = "Previous: 'Good morning' → 'Buenos días'"
            result = await pipeline.process(
                audio_data=b"\x00" * 1280,
                source_lang="en",
                target_lang="es",
                context=context,
            )

            assert result is not None
            assert result.translation_result.context_used is True

            # Verify translation was called with context
            call_args = mock_trans_service.translate.call_args
            assert call_args[0][0].context == context

    async def test_pipeline_stt_failure(self):
        """Test pipeline handles STT failure."""
        pipeline = TranslationPipeline()

        with patch("app.core.pipeline.STTFactory") as mock_stt_factory, \
             patch("app.core.pipeline.TranslationFactory") as mock_trans_factory, \
             patch("app.core.pipeline.TTSFactory") as mock_tts_factory:

            # STT fails
            mock_stt_service = AsyncMock()
            mock_stt_service.name = "deepgram"
            mock_stt_service.transcribe = AsyncMock(side_effect=Exception("STT failed"))
            mock_stt_factory.create_primary.return_value = mock_stt_service
            mock_stt_factory.create_fallback.return_value = None

            mock_trans_service = AsyncMock()
            mock_trans_service.name = "claude"
            mock_trans_factory.create.return_value = mock_trans_service

            mock_tts_service = AsyncMock()
            mock_tts_service.name = "elevenlabs"
            mock_tts_factory.create_primary.return_value = mock_tts_service
            mock_tts_factory.create_fallback.return_value = None

            await pipeline.initialize()

            result = await pipeline.process(
                audio_data=b"\x00" * 1280,
                source_lang="en",
                target_lang="es",
            )

            assert result is None

    async def test_pipeline_translation_failure(
        self, mock_stt_result
    ):
        """Test pipeline handles translation failure."""
        pipeline = TranslationPipeline()

        with patch("app.core.pipeline.STTFactory") as mock_stt_factory, \
             patch("app.core.pipeline.TranslationFactory") as mock_trans_factory, \
             patch("app.core.pipeline.TTSFactory") as mock_tts_factory:

            mock_stt_service = AsyncMock()
            mock_stt_service.name = "deepgram"
            mock_stt_service.transcribe = AsyncMock(return_value=mock_stt_result)
            mock_stt_factory.create_primary.return_value = mock_stt_service
            mock_stt_factory.create_fallback.return_value = None

            # Translation fails
            mock_trans_service = AsyncMock()
            mock_trans_service.name = "claude"
            mock_trans_service.translate = AsyncMock(side_effect=Exception("Translation failed"))
            mock_trans_factory.create.return_value = mock_trans_service

            mock_tts_service = AsyncMock()
            mock_tts_service.name = "elevenlabs"
            mock_tts_factory.create_primary.return_value = mock_tts_service
            mock_tts_factory.create_fallback.return_value = None

            await pipeline.initialize()

            result = await pipeline.process(
                audio_data=b"\x00" * 1280,
                source_lang="en",
                target_lang="es",
            )

            assert result is None

    async def test_pipeline_shutdown(self):
        """Test pipeline shutdown."""
        pipeline = TranslationPipeline()

        with patch("app.core.pipeline.STTFactory") as mock_stt_factory, \
             patch("app.core.pipeline.TranslationFactory") as mock_trans_factory, \
             patch("app.core.pipeline.TTSFactory") as mock_tts_factory:

            mock_stt_service = AsyncMock()
            mock_stt_service.name = "deepgram"
            mock_stt_service.close = AsyncMock()
            mock_stt_factory.create_primary.return_value = mock_stt_service
            mock_stt_factory.create_fallback.return_value = None

            mock_trans_service = AsyncMock()
            mock_trans_service.name = "claude"
            mock_trans_service.close = AsyncMock()
            mock_trans_factory.create.return_value = mock_trans_service

            mock_tts_service = AsyncMock()
            mock_tts_service.name = "elevenlabs"
            mock_tts_service.close = AsyncMock()
            mock_tts_factory.create_primary.return_value = mock_tts_service
            mock_tts_factory.create_fallback.return_value = None

            await pipeline.initialize()
            await pipeline.shutdown()

            # Verify close was called
            mock_stt_service.close.assert_called_once()
            mock_trans_service.close.assert_called_once()
            mock_tts_service.close.assert_called_once()
