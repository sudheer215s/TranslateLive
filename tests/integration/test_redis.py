"""
Integration tests for Redis repositories and context management.

These tests require a running Redis instance.
"""

import pytest
import time
from datetime import datetime

from app.db.redis_client import RedisClient
from app.db.repositories.cache import TranslationCache
from app.db.repositories.context import ContextRepository
from app.db.repositories.session import SessionRepository
from app.core.context_manager import ContextManager
from app.models.session import MeetingSession, Participant


@pytest.fixture
async def redis_client():
    """Create and connect Redis client for testing."""
    client = RedisClient()
    try:
        await client.connect()
        yield client
    finally:
        await client.close()


@pytest.fixture
async def session_repo(redis_client):
    """Create session repository."""
    return SessionRepository(redis_client)


@pytest.fixture
async def context_repo(redis_client):
    """Create context repository."""
    return ContextRepository(redis_client)


@pytest.fixture
async def translation_cache(redis_client):
    """Create translation cache."""
    return TranslationCache(redis_client)


@pytest.fixture
async def context_manager(context_repo):
    """Create context manager."""
    return ContextManager(context_repo)


@pytest.mark.asyncio
@pytest.mark.requires_redis
class TestRedisClient:
    """Test Redis client basic operations."""

    async def test_connection(self, redis_client):
        """Test Redis connection."""
        assert await redis_client.ping()

    async def test_set_get(self, redis_client):
        """Test basic set/get operations."""
        await redis_client.set("test_key", "test_value")
        value = await redis_client.get("test_key")
        assert value == "test_value"

        # Cleanup
        await redis_client.delete("test_key")

    async def test_set_get_json(self, redis_client):
        """Test JSON serialization."""
        data = {"foo": "bar", "count": 42}
        await redis_client.set("test_json", data)
        retrieved = await redis_client.get("test_json", as_json=True)
        assert retrieved == data

        # Cleanup
        await redis_client.delete("test_json")

    async def test_ttl(self, redis_client):
        """Test TTL expiration."""
        await redis_client.set("test_ttl", "value", ttl=1)
        assert await redis_client.exists("test_ttl") == 1

        # Wait for expiration
        await asyncio.sleep(1.1)
        assert await redis_client.exists("test_ttl") == 0


@pytest.mark.asyncio
@pytest.mark.requires_redis
class TestSessionRepository:
    """Test session repository operations."""

    async def test_create_session(self, session_repo):
        """Test creating a session."""
        session = MeetingSession(meeting_id="test_meeting_1")
        created = await session_repo.create(session)

        assert created.meeting_id == "test_meeting_1"
        assert created.status == "active"

        # Cleanup
        await session_repo.delete("test_meeting_1")

    async def test_get_session(self, session_repo):
        """Test retrieving a session."""
        session = MeetingSession(meeting_id="test_meeting_2")
        await session_repo.create(session)

        retrieved = await session_repo.get("test_meeting_2")
        assert retrieved is not None
        assert retrieved.meeting_id == "test_meeting_2"

        # Cleanup
        await session_repo.delete("test_meeting_2")

    async def test_get_or_create(self, session_repo):
        """Test get_or_create functionality."""
        # First call should create
        session, created = await session_repo.get_or_create("test_meeting_3")
        assert created is True
        assert session.meeting_id == "test_meeting_3"

        # Second call should retrieve
        session2, created2 = await session_repo.get_or_create("test_meeting_3")
        assert created2 is False
        assert session2.meeting_id == "test_meeting_3"

        # Cleanup
        await session_repo.delete("test_meeting_3")

    async def test_add_participant(self, session_repo):
        """Test adding participants to a session."""
        session = MeetingSession(meeting_id="test_meeting_4")
        await session_repo.create(session)

        participant = Participant(
            user_id="user_1",
            display_name="Alice",
            source_language="en",
            target_language="es",
        )

        updated = await session_repo.add_participant("test_meeting_4", participant)
        assert len(updated.participants) == 1
        assert updated.participants[0].user_id == "user_1"

        # Cleanup
        await session_repo.delete("test_meeting_4")

    async def test_increment_exchanges(self, session_repo):
        """Test incrementing exchange counter."""
        session = MeetingSession(meeting_id="test_meeting_5")
        await session_repo.create(session)

        updated = await session_repo.increment_exchanges("test_meeting_5")
        assert updated.total_exchanges == 1

        updated = await session_repo.increment_exchanges("test_meeting_5")
        assert updated.total_exchanges == 2

        # Cleanup
        await session_repo.delete("test_meeting_5")


@pytest.mark.asyncio
@pytest.mark.requires_redis
class TestContextRepository:
    """Test context repository operations."""

    async def test_add_exchange(self, context_repo):
        """Test adding a translation exchange."""
        exchange = await context_repo.add_exchange(
            meeting_id="test_meeting_6",
            speaker_id="user_1",
            original_text="Hello",
            translated_text="Hola",
            source_lang="en",
            target_lang="es",
            confidence_score=0.95,
            latency_ms=250.0,
        )

        assert exchange.original_text == "Hello"
        assert exchange.translated_text == "Hola"
        assert exchange.meeting_id == "test_meeting_6"

        # Cleanup
        await context_repo.clear_context("test_meeting_6")

    async def test_get_recent(self, context_repo):
        """Test retrieving recent exchanges."""
        # Add multiple exchanges
        for i in range(5):
            await context_repo.add_exchange(
                meeting_id="test_meeting_7",
                speaker_id="user_1",
                original_text=f"Message {i}",
                translated_text=f"Mensaje {i}",
                source_lang="en",
                target_lang="es",
                confidence_score=0.95,
                latency_ms=250.0,
            )

        # Retrieve
        exchanges = await context_repo.get_recent("test_meeting_7", limit=3)
        assert len(exchanges) == 3
        # Should be newest first
        assert "Message 4" in exchanges[0].original_text

        # Cleanup
        await context_repo.clear_context("test_meeting_7")

    async def test_context_trimming(self, context_repo):
        """Test that context is trimmed to max length."""
        # Add many exchanges
        for i in range(25):
            await context_repo.add_exchange(
                meeting_id="test_meeting_8",
                speaker_id="user_1",
                original_text=f"Message {i}",
                translated_text=f"Mensaje {i}",
                source_lang="en",
                target_lang="es",
                confidence_score=0.95,
                latency_ms=250.0,
            )

        length = await context_repo.get_context_length("test_meeting_8")
        # Should be trimmed to max_context_exchanges * 2
        assert length <= 20

        # Cleanup
        await context_repo.clear_context("test_meeting_8")


@pytest.mark.asyncio
@pytest.mark.requires_redis
class TestTranslationCache:
    """Test translation cache operations."""

    async def test_cache_miss(self, translation_cache):
        """Test cache miss."""
        result = await translation_cache.get(
            "Hello", "en", "es"
        )
        assert result is None

    async def test_cache_hit(self, translation_cache):
        """Test cache hit."""
        # Set cache
        await translation_cache.set(
            "Hello",
            "en",
            "es",
            "Hola",
        )

        # Get from cache
        result = await translation_cache.get(
            "Hello", "en", "es"
        )
        assert result == "Hola"

        # Cleanup
        await translation_cache.invalidate("Hello", "en", "es")

    async def test_cache_with_context(self, translation_cache):
        """Test cache with context flag."""
        # Cache with context
        await translation_cache.set(
            "Hello",
            "en",
            "es",
            "Hola (with context)",
            include_context=True,
        )

        # Cache without context
        await translation_cache.set(
            "Hello",
            "en",
            "es",
            "Hola (no context)",
            include_context=False,
        )

        # Should get different results
        result_with_context = await translation_cache.get(
            "Hello", "en", "es", include_context=True
        )
        result_without_context = await translation_cache.get(
            "Hello", "en", "es", include_context=False
        )

        assert result_with_context == "Hola (with context)"
        assert result_without_context == "Hola (no context)"

        # Cleanup
        await translation_cache.invalidate("Hello", "en", "es", include_context=True)
        await translation_cache.invalidate("Hello", "en", "es", include_context=False)


@pytest.mark.asyncio
@pytest.mark.requires_redis
class TestContextManager:
    """Test context manager operations."""

    async def test_get_formatted_context(self, context_manager):
        """Test getting formatted context."""
        # Add some exchanges
        for i in range(3):
            await context_manager.add_exchange_to_context(
                meeting_id="test_meeting_9",
                speaker_id="user_1",
                original_text=f"Hello {i}",
                translated_text=f"Hola {i}",
                source_lang="en",
                target_lang="es",
                confidence_score=0.95,
                latency_ms=250.0,
            )

        # Get formatted context
        context = await context_manager.get_formatted_context("test_meeting_9")

        assert context is not None
        assert "Hello" in context
        assert "Hola" in context

        # Cleanup
        await context_manager.clear_context("test_meeting_9")

    async def test_empty_context(self, context_manager):
        """Test getting context when none exists."""
        context = await context_manager.get_formatted_context("nonexistent_meeting")
        assert context is None

    async def test_token_budget(self, context_manager):
        """Test token budget limiting."""
        # Add many long exchanges
        for i in range(10):
            await context_manager.add_exchange_to_context(
                meeting_id="test_meeting_10",
                speaker_id="user_1",
                original_text="This is a very long message that should consume many tokens " * 10,
                translated_text="Este es un mensaje muy largo que debería consumir muchos tokens " * 10,
                source_lang="en",
                target_lang="es",
                confidence_score=0.95,
                latency_ms=250.0,
            )

        # Get with small token budget
        context = await context_manager.get_formatted_context(
            "test_meeting_10",
            max_tokens=100,
        )

        # Should be limited (at least one exchange is always included)
        assert context is not None
        # With token budget of 100, we should get 1-2 exchanges max
        # Each exchange is ~1200 chars, so we expect < 2500 chars
        assert len(context) < 2500  # Roughly limited

        # Cleanup
        await context_manager.clear_context("test_meeting_10")


# Import asyncio for sleep
import asyncio

