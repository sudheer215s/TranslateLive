"""
Session repository for managing meeting sessions in Redis.

Provides CRUD operations and queries for MeetingSession objects.
"""

import time
from datetime import datetime
from typing import List, Optional

from app.config import settings
from app.db.redis_client import RedisClient
from app.models.session import MeetingSession, Participant
from app.utils.logging import get_logger


logger = get_logger(__name__)


class SessionRepository:
    """Repository for meeting session persistence."""

    # Redis key prefixes
    SESSION_KEY_PREFIX = "session:"
    ACTIVE_SESSIONS_KEY = "sessions:active"

    def __init__(self, redis_client: RedisClient):
        """
        Initialize session repository.

        Args:
            redis_client: Redis client instance
        """
        self.redis = redis_client

    def _session_key(self, meeting_id: str) -> str:
        """Generate Redis key for session."""
        return f"{self.SESSION_KEY_PREFIX}{meeting_id}"

    async def create(self, session: MeetingSession) -> MeetingSession:
        """
        Create a new meeting session.

        Args:
            session: Meeting session to create

        Returns:
            Created session

        Raises:
            ValueError: If session already exists
        """
        key = self._session_key(session.meeting_id)

        # Check if already exists
        exists = await self.redis.exists(key)
        if exists:
            raise ValueError(f"Session {session.meeting_id} already exists")

        # Store session
        session.created_at = datetime.utcnow()
        session.updated_at = datetime.utcnow()

        await self.redis.set(
            key,
            session.model_dump_json(),
            ttl=settings.session_ttl,
        )

        # Add to active sessions sorted set (score = creation timestamp)
        await self.redis.zadd(
            self.ACTIVE_SESSIONS_KEY,
            {session.meeting_id: time.time()},
        )

        logger.info(
            "session_created",
            meeting_id=session.meeting_id,
            ttl=settings.session_ttl,
        )

        return session

    async def get(self, meeting_id: str) -> Optional[MeetingSession]:
        """
        Get session by meeting ID.

        Args:
            meeting_id: Meeting identifier

        Returns:
            Meeting session or None if not found
        """
        key = self._session_key(meeting_id)

        data = await self.redis.get(key)
        if not data:
            return None

        session = MeetingSession.model_validate_json(data)

        # Refresh TTL on access
        await self.redis.expire(key, settings.session_ttl)

        return session

    async def update(self, session: MeetingSession) -> MeetingSession:
        """
        Update existing session.

        Args:
            session: Session to update

        Returns:
            Updated session

        Raises:
            ValueError: If session doesn't exist
        """
        key = self._session_key(session.meeting_id)

        # Check if exists
        exists = await self.redis.exists(key)
        if not exists:
            raise ValueError(f"Session {session.meeting_id} not found")

        # Update timestamp
        session.updated_at = datetime.utcnow()

        # Store updated session
        await self.redis.set(
            key,
            session.model_dump_json(),
            ttl=settings.session_ttl,
        )

        logger.debug("session_updated", meeting_id=session.meeting_id)

        return session

    async def delete(self, meeting_id: str) -> bool:
        """
        Delete a session.

        Args:
            meeting_id: Meeting identifier

        Returns:
            True if deleted, False if not found
        """
        key = self._session_key(meeting_id)

        deleted = await self.redis.delete(key)

        # Remove from active sessions
        await self.redis.zadd(
            self.ACTIVE_SESSIONS_KEY,
            {meeting_id: 0},  # Score 0 will be filtered in queries
        )

        if deleted:
            logger.info("session_deleted", meeting_id=meeting_id)

        return deleted > 0

    async def get_or_create(
        self,
        meeting_id: str,
        **session_kwargs,
    ) -> tuple[MeetingSession, bool]:
        """
        Get existing session or create new one.

        Args:
            meeting_id: Meeting identifier
            **session_kwargs: Additional session parameters if creating

        Returns:
            Tuple of (session, created) where created is True if new session
        """
        session = await self.get(meeting_id)

        if session:
            return session, False

        # Create new session
        session = MeetingSession(
            meeting_id=meeting_id,
            **session_kwargs,
        )

        await self.create(session)

        return session, True

    async def add_participant(
        self,
        meeting_id: str,
        participant: Participant,
    ) -> MeetingSession:
        """
        Add participant to session.

        Args:
            meeting_id: Meeting identifier
            participant: Participant to add

        Returns:
            Updated session

        Raises:
            ValueError: If session not found
        """
        session = await self.get(meeting_id)
        if not session:
            raise ValueError(f"Session {meeting_id} not found")

        session.add_participant(participant)

        return await self.update(session)

    async def remove_participant(
        self,
        meeting_id: str,
        user_id: str,
    ) -> MeetingSession:
        """
        Remove participant from session.

        Args:
            meeting_id: Meeting identifier
            user_id: User identifier

        Returns:
            Updated session

        Raises:
            ValueError: If session not found
        """
        session = await self.get(meeting_id)
        if not session:
            raise ValueError(f"Session {meeting_id} not found")

        session.remove_participant(user_id)

        return await self.update(session)

    async def increment_exchanges(self, meeting_id: str) -> MeetingSession:
        """
        Increment exchange counter for session.

        Args:
            meeting_id: Meeting identifier

        Returns:
            Updated session

        Raises:
            ValueError: If session not found
        """
        session = await self.get(meeting_id)
        if not session:
            raise ValueError(f"Session {meeting_id} not found")

        session.increment_exchanges()

        return await self.update(session)

    async def list_active(
        self,
        min_timestamp: Optional[float] = None,
        limit: int = 100,
    ) -> List[MeetingSession]:
        """
        List active sessions.

        Args:
            min_timestamp: Minimum creation timestamp
            limit: Maximum number of sessions to return

        Returns:
            List of active sessions
        """
        # Get active session IDs from sorted set
        min_score = min_timestamp if min_timestamp else 0
        max_score = time.time()

        meeting_ids = await self.redis.zrangebyscore(
            self.ACTIVE_SESSIONS_KEY,
            min_score,
            max_score,
        )

        # Limit results
        meeting_ids = meeting_ids[:limit]

        # Fetch sessions
        sessions = []
        for meeting_id in meeting_ids:
            session = await self.get(meeting_id)
            if session and session.status == "active":
                sessions.append(session)

        return sessions

    async def get_session_stats(self, meeting_id: str) -> dict:
        """
        Get session statistics.

        Args:
            meeting_id: Meeting identifier

        Returns:
            Dictionary with session stats
        """
        session = await self.get(meeting_id)
        if not session:
            return {}

        active_participants = session.get_active_participants()

        return {
            "meeting_id": meeting_id,
            "status": session.status,
            "total_participants": session.total_participants,
            "active_participants": len(active_participants),
            "total_exchanges": session.total_exchanges,
            "created_at": session.created_at.isoformat(),
            "updated_at": session.updated_at.isoformat(),
        }

