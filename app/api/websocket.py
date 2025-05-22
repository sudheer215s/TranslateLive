"""
WebSocket endpoints for real-time audio streaming.

Handles bidirectional audio communication for translation sessions.
"""

import asyncio
from typing import Optional

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query, status

from app.core.audio_buffer import AudioBuffer
from app.core.websocket_manager import ConnectionManager
from app.config import settings
from app.utils.logging import get_logger, LogContext


logger = get_logger(__name__)
router = APIRouter(prefix="/ws", tags=["websocket"])

# Global instances (will be initialized in main.py)
connection_manager: Optional[ConnectionManager] = None
session_repository = None
translation_pipeline = None


def set_connection_manager(manager: ConnectionManager):
    """Set the global connection manager."""
    global connection_manager
    connection_manager = manager


def set_global_instances(session_repo=None, pipeline=None):
    """Set global instances for session and pipeline."""
    global session_repository, translation_pipeline
    session_repository = session_repo
    translation_pipeline = pipeline


async def send_heartbeat(websocket: WebSocket, interval: int = 30):
    """
    Send periodic heartbeat messages to keep connection alive.

    Args:
        websocket: WebSocket connection
        interval: Heartbeat interval in seconds
    """
    try:
        while True:
            await asyncio.sleep(interval)
            await websocket.send_text('{"type": "heartbeat"}')
    except (WebSocketDisconnect, asyncio.CancelledError):
        pass
    except Exception as e:
        logger.error("heartbeat_error", error=str(e))


@router.websocket("/translate/{meeting_id}")
async def websocket_translate(
    websocket: WebSocket,
    meeting_id: str,
    user_id: str = Query(..., description="User ID for this connection"),
    source_lang: str = Query("en", description="Source language code"),
    target_lang: str = Query("es", description="Target language code"),
):
    """
    WebSocket endpoint for real-time audio translation.

    Args:
        websocket: WebSocket connection
        meeting_id: Meeting room identifier
        user_id: User identifier
        source_lang: Source language code (e.g., 'en')
        target_lang: Target language code (e.g., 'es')

    Message Protocol:
        Client -> Server: Binary audio chunks (40ms)
        Server -> Client: Binary translated audio
        Server -> Client: JSON status messages
    """
    if not connection_manager:
        logger.error("connection_manager_not_initialized")
        await websocket.close(code=status.WS_1011_INTERNAL_ERROR)
        return

    # Setup logging context
    with LogContext(meeting_id=meeting_id, user_id=user_id):
        logger.info(
            "websocket_connect_attempt",
            source_lang=source_lang,
            target_lang=target_lang,
        )

        # Create audio buffer for this connection
        audio_buffer = AudioBuffer(
            max_duration_ms=settings.audio_buffer_duration_ms,
            chunk_duration_ms=settings.audio_chunk_duration_ms,
            sample_rate=settings.audio_sample_rate,
            channels=settings.audio_channels,
            sample_width=settings.audio_sample_width,
        )

        try:
            # Connect to meeting
            await connection_manager.connect(websocket, meeting_id, user_id)

            # Start heartbeat task
            heartbeat_task = asyncio.create_task(
                send_heartbeat(websocket, settings.ws_heartbeat_interval)
            )

            # Send welcome message
            await websocket.send_text(
                f'{{"type": "connected", "meeting_id": "{meeting_id}", '
                f'"user_id": "{user_id}", "source_lang": "{source_lang}", '
                f'"target_lang": "{target_lang}"}}'
            )

            logger.info("websocket_connected")

            # Main message loop
            while True:
                try:
                    # Receive audio chunk
                    data = await websocket.receive()

                    # Handle different message types
                    if "bytes" in data:
                        # Binary audio data
                        audio_chunk = data["bytes"]

                        # Add to buffer
                        await audio_buffer.add_chunk(audio_chunk)

                        # Log buffer stats periodically
                        stats = await audio_buffer.get_stats()
                        if stats.chunk_count % 25 == 0:  # Every ~1 second
                            logger.debug(
                                "audio_buffer_stats",
                                duration_ms=stats.duration_ms,
                                fill_percentage=stats.fill_percentage,
                                chunk_count=stats.chunk_count,
                            )

                        # TODO: Process audio when buffer is ready
                        # This will be implemented in Phase 2
                        if await audio_buffer.is_ready(min_duration_ms=1000):
                            # Placeholder for pipeline processing
                            logger.debug("audio_ready_for_processing")

                    elif "text" in data:
                        # Text command from client
                        message = data["text"]
                        logger.debug("text_message_received", message=message)

                        # Handle control messages
                        # TODO: Implement control message handling

                except WebSocketDisconnect:
                    logger.info("websocket_disconnected")
                    break

                except Exception as e:
                    logger.error(
                        "message_processing_error",
                        error=str(e),
                        error_type=type(e).__name__,
                    )
                    await websocket.send_text(
                        f'{{"type": "error", "message": "Processing error: {str(e)}"}}'
                    )

        except ValueError as e:
            # User already connected
            logger.warning("connection_rejected", reason=str(e))
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason=str(e))

        except Exception as e:
            logger.error(
                "websocket_error",
                error=str(e),
                error_type=type(e).__name__,
            )
            await websocket.close(code=status.WS_1011_INTERNAL_ERROR)

        finally:
            # Cleanup
            heartbeat_task.cancel()
            await connection_manager.disconnect(meeting_id, user_id)

            # Log final buffer stats
            total_stats = audio_buffer.get_total_stats()
            logger.info(
                "websocket_session_ended",
                chunks_received=total_stats["chunks_received"],
                chunks_dropped=total_stats["chunks_dropped"],
                drop_rate=total_stats["drop_rate"],
            )


@router.websocket("/test")
async def websocket_test(websocket: WebSocket):
    """
    Simple WebSocket echo endpoint for testing.

    Echoes back any received messages.
    """
    await websocket.accept()
    logger.info("test_websocket_connected")

    try:
        while True:
            data = await websocket.receive()

            if "bytes" in data:
                await websocket.send_bytes(data["bytes"])
            elif "text" in data:
                await websocket.send_text(f'Echo: {data["text"]}')

    except WebSocketDisconnect:
        logger.info("test_websocket_disconnected")
