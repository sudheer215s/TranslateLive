"""
Thread-safe circular audio buffer for WebSocket audio streaming.

Handles incoming 40ms audio chunks and provides windowing functionality
for processing batches of audio data.
"""

import asyncio
import time
from collections import deque
from dataclasses import dataclass
from typing import Optional


@dataclass
class BufferStats:
    """Statistics about the audio buffer state."""

    duration_ms: float
    size_bytes: int
    chunk_count: int
    fill_percentage: float
    oldest_chunk_age_ms: float


class AudioBuffer:
    """
    Thread-safe circular buffer for audio chunks.

    Designed for 40ms chunks with 2-second capacity (50 chunks).
    Provides windowing for batch processing while maintaining real-time performance.
    """

    def __init__(
        self,
        max_duration_ms: int = 2000,
        chunk_duration_ms: int = 40,
        sample_rate: int = 16000,
        channels: int = 1,
        sample_width: int = 2,  # 16-bit audio
    ):
        """
        Initialize audio buffer.

        Args:
            max_duration_ms: Maximum buffer duration in milliseconds (default: 2000)
            chunk_duration_ms: Duration of each audio chunk (default: 40ms)
            sample_rate: Audio sample rate in Hz (default: 16000)
            channels: Number of audio channels (default: 1 for mono)
            sample_width: Bytes per sample (default: 2 for 16-bit)
        """
        self.max_duration_ms = max_duration_ms
        self.chunk_duration_ms = chunk_duration_ms
        self.sample_rate = sample_rate
        self.channels = channels
        self.sample_width = sample_width

        # Calculate max chunks based on duration
        self.max_chunks = max_duration_ms // chunk_duration_ms

        # Circular buffer using deque
        self._buffer: deque = deque(maxlen=self.max_chunks)
        self._timestamps: deque = deque(maxlen=self.max_chunks)

        # Thread safety
        self._lock = asyncio.Lock()

        # Statistics
        self._total_size = 0
        self._chunks_received = 0
        self._chunks_dropped = 0

    async def add_chunk(self, chunk: bytes) -> None:
        """
        Add an audio chunk to the buffer.

        Args:
            chunk: Raw audio bytes to add

        Thread-safe operation that adds chunk with timestamp tracking.
        """
        async with self._lock:
            current_time = time.time()

            # Track if we're about to drop a chunk (buffer full)
            if len(self._buffer) == self.max_chunks:
                self._chunks_dropped += 1
                # Remove oldest chunk's size from total
                oldest_chunk = self._buffer[0]
                self._total_size -= len(oldest_chunk)

            # Add new chunk
            self._buffer.append(chunk)
            self._timestamps.append(current_time)

            # Update statistics
            self._total_size += len(chunk)
            self._chunks_received += 1

    async def get_window(self, duration_ms: int = 1000) -> Optional[bytes]:
        """
        Get a window of audio data of specified duration.

        Args:
            duration_ms: Duration of audio to retrieve in milliseconds

        Returns:
            Concatenated audio bytes for the window, or None if insufficient data
        """
        async with self._lock:
            if not self._buffer:
                return None

            # Calculate how many chunks we need
            chunks_needed = duration_ms // self.chunk_duration_ms

            if len(self._buffer) < chunks_needed:
                return None

            # Get the most recent N chunks
            chunks_to_concat = list(self._buffer)[-chunks_needed:]

            # Concatenate audio bytes
            return b"".join(chunks_to_concat)

    async def get_all(self) -> bytes:
        """
        Get all audio data currently in the buffer.

        Returns:
            All buffered audio bytes concatenated
        """
        async with self._lock:
            if not self._buffer:
                return b""

            return b"".join(self._buffer)

    async def clear(self) -> None:
        """Clear all data from the buffer."""
        async with self._lock:
            self._buffer.clear()
            self._timestamps.clear()
            self._total_size = 0

    async def get_stats(self) -> BufferStats:
        """
        Get current buffer statistics.

        Returns:
            BufferStats object with current buffer metrics
        """
        async with self._lock:
            chunk_count = len(self._buffer)

            if chunk_count == 0:
                return BufferStats(
                    duration_ms=0.0,
                    size_bytes=0,
                    chunk_count=0,
                    fill_percentage=0.0,
                    oldest_chunk_age_ms=0.0,
                )

            # Calculate duration
            duration_ms = chunk_count * self.chunk_duration_ms

            # Calculate fill percentage
            fill_percentage = (chunk_count / self.max_chunks) * 100

            # Calculate oldest chunk age
            current_time = time.time()
            oldest_timestamp = self._timestamps[0]
            oldest_chunk_age_ms = (current_time - oldest_timestamp) * 1000

            return BufferStats(
                duration_ms=duration_ms,
                size_bytes=self._total_size,
                chunk_count=chunk_count,
                fill_percentage=fill_percentage,
                oldest_chunk_age_ms=oldest_chunk_age_ms,
            )

    async def is_ready(self, min_duration_ms: int = 1000) -> bool:
        """
        Check if buffer has enough data for processing.

        Args:
            min_duration_ms: Minimum duration required in milliseconds

        Returns:
            True if buffer has enough data
        """
        async with self._lock:
            chunks_needed = min_duration_ms // self.chunk_duration_ms
            return len(self._buffer) >= chunks_needed

    @property
    def expected_chunk_size(self) -> int:
        """
        Calculate expected size of a chunk in bytes.

        Returns:
            Expected chunk size based on audio parameters
        """
        # samples_per_chunk = (sample_rate * chunk_duration_ms) / 1000
        # bytes_per_chunk = samples_per_chunk * channels * sample_width
        samples_per_chunk = (self.sample_rate * self.chunk_duration_ms) // 1000
        return samples_per_chunk * self.channels * self.sample_width

    def get_total_stats(self) -> dict:
        """
        Get lifetime statistics for the buffer.

        Returns:
            Dictionary with lifetime metrics
        """
        return {
            "chunks_received": self._chunks_received,
            "chunks_dropped": self._chunks_dropped,
            "drop_rate": (
                self._chunks_dropped / self._chunks_received
                if self._chunks_received > 0
                else 0.0
            ),
        }
