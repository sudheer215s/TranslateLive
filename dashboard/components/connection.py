"""
Connection component for the dashboard.

Provides connection settings and controls for WebSocket connection to backend.
"""

import streamlit as st

from dashboard.core.websocket_client import StreamlitWebSocketClient
from dashboard.core.state_manager import set_status, add_debug_log


def render_connection_settings():
    """Render WebSocket connection configuration UI."""

    st.subheader("Connection Settings")

    # Backend URL
    backend_url = st.text_input(
        "Backend URL",
        value=st.session_state.backend_url,
        key="backend_url_input",
        help="WebSocket URL of the backend server"
    )
    st.session_state.backend_url = backend_url

    # Meeting ID
    meeting_id = st.text_input(
        "Meeting ID",
        value=st.session_state.meeting_id,
        key="meeting_id_input",
        help="Unique identifier for the meeting room"
    )
    st.session_state.meeting_id = meeting_id

    # User ID
    user_id = st.text_input(
        "User ID",
        value=st.session_state.user_id,
        key="user_id_input",
        help="Unique identifier for this user"
    )
    st.session_state.user_id = user_id

    st.divider()

    # Connect/Disconnect buttons
    col1, col2 = st.columns(2)

    with col1:
        connect_disabled = st.session_state.connected
        if st.button(
            "🔌 Connect",
            disabled=connect_disabled,
            use_container_width=True,
            type="primary" if not connect_disabled else "secondary"
        ):
            connect_to_backend()

    with col2:
        disconnect_disabled = not st.session_state.connected
        if st.button(
            "🔌 Disconnect",
            disabled=disconnect_disabled,
            use_container_width=True,
            type="secondary"
        ):
            disconnect_from_backend()


def render_connection_status():
    """Render connection status indicator."""

    st.subheader("Status")

    if st.session_state.connected:
        st.success("✅ Connected")
        st.caption(f"Meeting: {st.session_state.meeting_id}")
        st.caption(f"User: {st.session_state.user_id}")
    else:
        st.error("❌ Disconnected")
        st.caption("Click Connect to start")

    # Check for new messages if connected
    if st.session_state.connected and st.session_state.ws_client:
        process_websocket_messages()


def connect_to_backend():
    """Connect to the backend WebSocket server."""
    try:
        add_debug_log("Attempting to connect to backend...")

        # Create WebSocket client
        ws_client = StreamlitWebSocketClient()

        # Connect
        ws_client.connect(
            meeting_id=st.session_state.meeting_id,
            user_id=st.session_state.user_id,
            source_lang=st.session_state.source_lang,
            target_lang=st.session_state.target_lang,
        )

        # Store in session state
        st.session_state.ws_client = ws_client
        st.session_state.connected = True

        set_status("✅ Successfully connected to backend!", "success")
        add_debug_log(f"Connected to {st.session_state.backend_url}", "success")

    except ConnectionError as e:
        set_status(f"❌ Connection failed: {e}", "error")
        st.info("💡 Make sure the backend is running: `make run`")
        add_debug_log(f"Connection error: {e}", "error")

    except Exception as e:
        set_status(f"❌ Unexpected error: {e}", "error")
        add_debug_log(f"Unexpected error: {e}", "error")


def disconnect_from_backend():
    """Disconnect from the backend WebSocket server."""
    try:
        if st.session_state.ws_client:
            st.session_state.ws_client.disconnect()
            st.session_state.ws_client = None

        st.session_state.connected = False
        set_status("Disconnected from backend", "info")
        add_debug_log("Disconnected from backend", "info")

        # Clear results
        st.session_state.last_transcription = None
        st.session_state.last_translation = None
        st.session_state.translated_audio = None
        st.session_state.pipeline_metrics = {}

    except Exception as e:
        set_status(f"Error during disconnect: {e}", "error")
        add_debug_log(f"Disconnect error: {e}", "error")


def process_websocket_messages():
    """Process any pending messages from the WebSocket."""
    try:
        messages = st.session_state.ws_client.get_messages()

        for msg in messages:
            msg_type = msg.get("type", "unknown")

            # Add to message history
            st.session_state.message_history.append(msg)

            # Process based on type
            if msg_type == "connected":
                add_debug_log("Received connected confirmation", "success")

            elif msg_type == "heartbeat":
                add_debug_log("Heartbeat", "info")

            elif msg_type == "error":
                error_msg = msg.get("message", "Unknown error")
                set_status(f"Server error: {error_msg}", "error")

            elif msg_type == "pipeline_result":
                # Update results
                if "original_text" in msg:
                    st.session_state.last_transcription = msg["original_text"]
                    st.session_state.transcription_confidence = msg.get("confidence", 0.0)

                if "translated_text" in msg:
                    st.session_state.last_translation = msg["translated_text"]

                # Update metrics
                st.session_state.pipeline_metrics = {
                    "stt_ms": msg.get("stt_latency_ms", 0),
                    "translation_ms": msg.get("translation_latency_ms", 0),
                    "tts_ms": msg.get("tts_latency_ms", 0),
                }

                add_debug_log(f"Received translation: {msg.get('translated_text', '')}", "success")

            elif msg_type == "audio":
                # Translated audio received
                st.session_state.translated_audio = msg.get("data")
                add_debug_log("Received translated audio", "success")

            else:
                add_debug_log(f"Unknown message type: {msg_type}", "warning")

    except Exception as e:
        add_debug_log(f"Error processing messages: {e}", "error")
