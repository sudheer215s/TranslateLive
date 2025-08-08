"""
Context repository for managing conversation history in Redis.

Stores translation exchanges for context-aware translation.
"""

from typing import List, Optional
from datetime import datetime
import uuid

from app.config import settings
from app.db.redis_client import RedisClient
from app.models.context import TranslationExchange
from app.utils.logging import get_logger


logger = get_logger(__name__)


class ContextRepository:
    """Repository for conversation context persistence."""

    # Redis key prefixes
    CONTEXT_KEY_PREFIX = "context:"
    EXCHANGE_KEY_PREFIX = "exchange:"

    def __init__(self, redis_client: RedisClient):
        """
        Initialize context repository.

            redis_client: Redis client instance
        """
        self.redis = redis_client

    def _context_key(self, meeting_id: str) -> str:
        """Generate Redis key for context list."""
        return f"{self.CONTEXT_KEY_PREFIX}{meeting_id}"

    def _exchange_key(self, exchange_id: str) -> str:
        """Generate Redis key for exchange."""
        return f"{self.EXCHANGE_KEY_PREFIX}{exchange_id}"

    async def add_exchange(
        self,
        meeting_id: str,
        speaker_id: str,
        original_text: str,
        translated_text: str,
        source_lang: str,
        target_lang: str,
        confidence_score: float,
        latency_ms: float,
        speaker_name: Optional[str] = None,
    ) -> TranslationExchange:
        """
        Add a translation exchange to conversation history.

        Args:
            meeting_id: Meeting identifier
            speaker_id: User who spoke
            original_text: Original transcribed text
            translated_text: Translated text
            source_lang: Source language code
            target_lang: Target language code
            confidence_score: STT confidence score
            latency_ms: Processing latency
            speaker_name: Optional speaker display name

        Returns:
            Created exchange
        """
        # Create exchange
        exchange = TranslationExchange(
            exchange_id=f"ex_{uuid.uuid4().hex[:12]}",
            meeting_id=meeting_id,
            speaker_id=speaker_id,
            speaker_name=speaker_name,
            original_text=original_text,
            translated_text=translated_text,
            source_lang=source_lang,
            target_lang=target_lang,
            confidence_score=confidence_score,
            latency_ms=latency_ms,
        )

        # Store exchange as JSON
        exchange_key = self._exchange_key(exchange.exchange_id)
        await self.redis.set(
            exchange_key,
            exchange.model_dump_json(),
            ttl=settings.session_ttl,
        )

        # Add to context list (most recent first)
        context_key = self._context_key(meeting_id)
        await self.redis.lpush(context_key, exchange.exchange_id)

        # Trim to max length
        max_exchanges = settings.max_context_exchanges * 2  # Keep more for flexibility
        await self.redis.ltrim(context_key, 0, max_exchanges - 1)

        # Set TTL on context list
        await self.redis.expire(context_key, settings.session_ttl)

        logger.debug(
            "context_exchange_added",
            meeting_id=meeting_id,
            exchange_id=exchange.exchange_id,
        )

        return exchange

    async def get_recent(
        self,
        meeting_id: str,
        limit: Optional[int] = None,
    ) -> List[TranslationExchange]:
        """
        Get recent exchanges for a meeting.

        Args:
            meeting_id: Meeting identifier
            limit: Maximum number of exchanges (default: max_context_exchanges)

        Returns:
            List of exchanges, newest first
        """
        if limit is None:
            limit = settings.max_context_exchanges

        context_key = self._context_key(meeting_id)

        # Get exchange IDs
        exchange_ids = await self.redis.lrange(context_key, 0, limit - 1)

        if not exchange_ids:
            return []

        # Fetch exchanges
        exchanges = []
        for exchange_id in exchange_ids:
            exchange_key = self._exchange_key(exchange_id)
            data = await self.redis.get(exchange_key)

            if data:
                exchange = TranslationExchange.model_validate_json(data)
                exchanges.append(exchange)

        return exchanges

    async def get_exchange(self, exchange_id: str) -> Optional[TranslationExchange]:
        """
        Get specific exchange by ID.

        Args:
            exchange_id: Exchange identifier

        Returns:
            Exchange or None if not found
        """
        exchange_key = self._exchange_key(exchange_id)
        data = await self.redis.get(exchange_key)

        if not data:
            return None

        return TranslationExchange.model_validate_json(data)

    async def get_context_summary(
        self,
        meeting_id: str,
        limit: Optional[int] = None,
    ) -> dict:
        """
        Get summary statistics for conversation context.

        Args:
            meeting_id: Meeting identifier
            limit: Number of recent exchanges to analyze

        Returns:
            Dictionary with context statistics
        """
        exchanges = await self.get_recent(meeting_id, limit)

        if not exchanges:
            return {
                "meeting_id": meeting_id,
                "exchange_count": 0,
                "languages": [],
                "avg_confidence": 0.0,
                "avg_latency_ms": 0.0,
            }

        # Calculate statistics
        languages = set()
        total_confidence = 0.0
        total_latency = 0.0

        for exchange in exchanges:
            languages.add(f"{exchange.source_lang}-{exchange.target_lang}")
            total_confidence += exchange.confidence_score
            total_latency += exchange.latency_ms

        count = len(exchanges)

        return {
            "meeting_id": meeting_id,
            "exchange_count": count,
            "languages": list(languages),
            "avg_confidence": total_confidence / count,
            "avg_latency_ms": total_latency / count,
            "newest_exchange": exchanges[0].timestamp.isoformat(),
            "oldest_exchange": exchanges[-1].timestamp.isoformat(),
        }

    async def clear_context(self, meeting_id: str) -> bool:
        """
        Clear all context for a meeting.

        Args:
            meeting_id: Meeting identifier

        Returns:
            True if context was cleared
        """
        context_key = self._context_key(meeting_id)

        # Get all exchange IDs
        exchange_ids = await self.redis.lrange(context_key, 0, -1)

        # Delete all exchanges
        if exchange_ids:
            exchange_keys = [self._exchange_key(eid) for eid in exchange_ids]
            await self.redis.delete(*exchange_keys)

        # Delete context list
        deleted = await self.redis.delete(context_key)

        if deleted:
            logger.info("context_cleared", meeting_id=meeting_id, exchanges=len(exchange_ids))

        return deleted > 0

    async def get_context_length(self, meeting_id: str) -> int:
        """
        Get number of exchanges in context.

        Args:
            meeting_id: Meeting identifier

        Returns:
            Number of exchanges
        """
        context_key = self._context_key(meeting_id)
        return await self.redis.llen(context_key)

