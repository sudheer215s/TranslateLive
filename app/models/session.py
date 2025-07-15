"""
Session and participant data models for meeting management.

Tracks active translation sessions and participant states.
"""

from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field


class Participant(BaseModel):
    """Participant in a translation session."""

    user_id: str = Field(description="Unique user identifier")
    display_name: Optional[str] = Field(default=None, description="Display name")
    joined_at: datetime = Field(default_factory=datetime.utcnow)
    last_active: datetime = Field(default_factory=datetime.utcnow)
    is_active: bool = Field(default=True, description="Currently connected")
    source_language: str = Field(description="User's source language")
    target_language: str = Field(description="User's target language")


class MeetingSession(BaseModel):
    """Meeting session state."""

    meeting_id: str = Field(description="Unique meeting identifier")
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    status: Literal["active", "paused", "ended"] = Field(default="active")

    participants: List[Participant] = Field(default_factory=list)

    # Statistics
    total_exchanges: int = Field(default=0, description="Total translation exchanges")
    total_participants: int = Field(default=0, description="Total participants (including left)")

    # Metadata
    metadata: dict = Field(default_factory=dict, description="Additional metadata")

    class Config:
        json_schema_extra = {
            "example": {
                "meeting_id": "meeting_123",
                "status": "active",
                "participants": [
                    {
                        "user_id": "user_456",
                        "display_name": "Alice",
                        "source_language": "en",
                        "target_language": "es",
                        "is_active": True,
                    }
                ],
                "total_exchanges": 42,
                "total_participants": 3,
            }
        }

    def add_participant(self, participant: Participant):
        """Add a participant to the session."""
        # Remove if already exists (rejoining)
        self.participants = [p for p in self.participants if p.user_id != participant.user_id]

        self.participants.append(participant)
        self.total_participants = max(self.total_participants, len(self.participants))
        self.updated_at = datetime.utcnow()

    def remove_participant(self, user_id: str):
        """Mark participant as inactive."""
        for participant in self.participants:
            if participant.user_id == user_id:
                participant.is_active = False
                participant.last_active = datetime.utcnow()

        self.updated_at = datetime.utcnow()

    def get_participant(self, user_id: str) -> Optional[Participant]:
        """Get participant by user ID."""
        for participant in self.participants:
            if participant.user_id == user_id:
                return participant
        return None

    def get_active_participants(self) -> List[Participant]:
        """Get list of active participants."""
        return [p for p in self.participants if p.is_active]

    def increment_exchanges(self):
        """Increment exchange counter."""
        self.total_exchanges += 1
        self.updated_at = datetime.utcnow()
