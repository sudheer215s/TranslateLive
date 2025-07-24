"""
Audio processing utilities for the dashboard.

Handles audio format conversion and chunking to meet backend requirements:
- PCM 16-bit, 16kHz mono
- 1280 bytes per chunk (40ms)
"""

import io
from typing import List
import numpy as np
from pydub import AudioSegment
from scipy import signal
import soundfile as sf

from dashboard.utils.config import settings


class AudioProcessor:
    """
    Audio format converter and chunker.

    Converts various audio formats to backend requirements and
    splits audio into appropriate chunk sizes.
    """

    TARGET_SAMPLE_RATE = settings.audio_sample_rate  # 16000 Hz
    TARGET_CHANNELS = settings.audio_channels  # 1 (mono)
    TARGET_WIDTH = settings.audio_sample_width  # 2 bytes (16-bit)
    CHUNK_SIZE = settings.audio_chunk_size  # 1280 bytes
    CHUNK_DURATION_MS = settings.audio_chunk_duration_ms  # 40ms

    @classmethod
    def process_uploaded_file(cls, file_bytes: bytes) -> bytes:
        """
        Convert uploaded audio file to target format.

        Args:
            file_bytes: Raw bytes from uploaded file

        Returns:
            Converted audio as PCM bytes
        """
        # Load with pydub (handles MP3, WAV, etc.)
        audio = AudioSegment.from_file(io.BytesIO(file_bytes))

        # Convert to mono
        if audio.channels > cls.TARGET_CHANNELS:
            audio = audio.set_channels(cls.TARGET_CHANNELS)

        # Resample to target sample rate
        if audio.frame_rate != cls.TARGET_SAMPLE_RATE:
            audio = audio.set_frame_rate(cls.TARGET_SAMPLE_RATE)

        # Set sample width to 16-bit
        if audio.sample_width != cls.TARGET_WIDTH:
            audio = audio.set_sample_width(cls.TARGET_WIDTH)

        # Export as raw PCM
        return audio.raw_data

    @classmethod
    def process_numpy_audio(cls, audio_array: np.ndarray, sample_rate: int) -> bytes:
        """
        Convert numpy audio array to target format.

        Used for microphone input from streamlit-webrtc.

        Args:
            audio_array: Audio data as numpy array
            sample_rate: Current sample rate

        Returns:
            Converted audio as PCM bytes
        """
        # Ensure float32
        if audio_array.dtype != np.float32:
            audio_array = audio_array.astype(np.float32)

        # Convert stereo to mono if needed
        if len(audio_array.shape) > 1 and audio_array.shape[1] > 1:
            audio_array = np.mean(audio_array, axis=1)

        # Resample if needed
        if sample_rate != cls.TARGET_SAMPLE_RATE:
            # Calculate resampling ratio
            num_samples = int(len(audio_array) * cls.TARGET_SAMPLE_RATE / sample_rate)
            audio_array = signal.resample(audio_array, num_samples)

        # Convert to int16 (PCM 16-bit)
        audio_array = np.clip(audio_array, -1.0, 1.0)  # Ensure in valid range
        audio_int16 = (audio_array * 32767).astype(np.int16)

        # Convert to bytes
        return audio_int16.tobytes()

    @classmethod
    def chunk_audio(cls, audio_bytes: bytes) -> List[bytes]:
        """
        Split audio into fixed-size chunks.

        Args:
            audio_bytes: Audio data as bytes

        Returns:
            List of audio chunks (1280 bytes each)
        """
        chunks = []
        for i in range(0, len(audio_bytes), cls.CHUNK_SIZE):
            chunk = audio_bytes[i:i + cls.CHUNK_SIZE]

            # Pad last chunk if needed
            if len(chunk) < cls.CHUNK_SIZE:
                chunk += b'\x00' * (cls.CHUNK_SIZE - len(chunk))

            chunks.append(chunk)

        return chunks

    @classmethod
    def save_audio_to_wav(cls, audio_bytes: bytes, filename: str):
        """
        Save PCM audio bytes to WAV file.

        Args:
            audio_bytes: PCM audio data
            filename: Output filename
        """
        # Convert bytes to int16 array
        audio_array = np.frombuffer(audio_bytes, dtype=np.int16)

        # Write to WAV file
        sf.write(
            filename,
            audio_array,
            cls.TARGET_SAMPLE_RATE,
            subtype='PCM_16'
        )

    @classmethod
    def get_audio_duration_seconds(cls, audio_bytes: bytes) -> float:
        """
        Calculate duration of audio in seconds.

        Args:
            audio_bytes: PCM audio data

        Returns:
            Duration in seconds
        """
        # Each sample is 2 bytes (16-bit)
        num_samples = len(audio_bytes) // cls.TARGET_WIDTH
        return num_samples / cls.TARGET_SAMPLE_RATE

