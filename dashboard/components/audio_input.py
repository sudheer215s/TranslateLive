"""
Audio input component for the dashboard.

Provides microphone capture, file upload, and text-only input modes.
"""

import streamlit as st
import time

from dashboard.core.audio_processor import AudioProcessor
from dashboard.core.state_manager import set_status, add_debug_log


def render_audio_input_section():
    """Render audio input options based on selected mode."""

    # Input mode selector
    input_mode = st.radio(
        "Input Mode",
        options=["Upload File", "Microphone", "Text Only"],
        horizontal=True,
        key="input_mode_selector",
        help="Choose how to provide audio input"
    )
    st.session_state.input_mode = input_mode

    st.divider()

    # Render appropriate input method
    if input_mode == "Upload File":
        render_file_upload()
    elif input_mode == "Microphone":
        render_microphone_input()
    elif input_mode == "Text Only":
        render_text_input()


def render_file_upload():
    """Render file upload UI and processing."""

    st.markdown("### 📁 Upload Audio File")

    # Check if connected
    if not st.session_state.connected:
        st.warning("⚠️ Please connect to the backend first")
        return

    # File uploader
    uploaded_file = st.file_uploader(
        "Choose an audio file",
        type=['wav', 'mp3', 'ogg', 'm4a', 'flac'],
        key='audio_file_uploader',
        help="Upload WAV, MP3, or other audio formats"
    )

    if uploaded_file:
        # Display file info
        st.info(f"📄 **{uploaded_file.name}** ({uploaded_file.size:,} bytes)")

        # Process button
        if st.button("🚀 Process & Send", type="primary", use_container_width=True):
            process_and_send_file(uploaded_file)


def process_and_send_file(uploaded_file):
    """Process uploaded audio file and send to backend."""

    try:
        with st.spinner("Processing audio file..."):
            # Read file bytes
            file_bytes = uploaded_file.read()

            # Convert to target format
            add_debug_log("Converting audio to PCM 16kHz mono...", "info")
            audio_bytes = AudioProcessor.process_uploaded_file(file_bytes)

            # Get audio duration
            duration_sec = AudioProcessor.get_audio_duration_seconds(audio_bytes)
            add_debug_log(f"Audio duration: {duration_sec:.1f} seconds", "info")

            # Chunk into 1280-byte pieces
            chunks = AudioProcessor.chunk_audio(audio_bytes)
            add_debug_log(f"Split into {len(chunks)} chunks", "info")

        # Send chunks with rate limiting
        with st.spinner(f"Sending {len(chunks)} chunks to backend..."):
            ws_client = st.session_state.ws_client

            progress_bar = st.progress(0)
            status_text = st.empty()

            for i, chunk in enumerate(chunks):
                # Send chunk
                ws_client.send_audio_chunk(chunk)

                # Update progress
                progress = (i + 1) / len(chunks)
                progress_bar.progress(progress)
                status_text.text(f"Sending chunk {i+1}/{len(chunks)}")

                # Rate limiting: 40ms between chunks
                time.sleep(0.04)

            progress_bar.empty()
            status_text.empty()

        set_status(f"✅ Sent {len(chunks)} audio chunks ({duration_sec:.1f}s)", "success")

    except Exception as e:
        set_status(f"❌ Error processing file: {e}", "error")
        add_debug_log(f"File processing error: {e}", "error")


def render_microphone_input():
    """Render microphone capture UI."""

    st.markdown("### 🎤 Microphone Input")

    # Check if connected
    if not st.session_state.connected:
        st.warning("⚠️ Please connect to the backend first")
        return

    st.info("""
    **Note:** Microphone capture requires streamlit-webrtc which needs additional setup:
    - STUN/TURN server configuration
    - HTTPS for production deployments

    For testing, use **Upload File** mode or run locally.
    """)

    # Placeholder for future streamlit-webrtc integration
    st.warning("🚧 Microphone capture coming soon! Use Upload File mode for now.")

    # Future implementation:
    # from streamlit_webrtc import webrtc_streamer, WebRtcMode
    # webrtc_ctx = webrtc_streamer(...)


def render_text_input():
    """Render text-only input for testing without audio."""

    st.markdown("### 📝 Text Only Mode")

    st.info("""
    In **Text Only** mode, you can test the translation without audio processing.
    Simply enter text to translate.
    """)

    # Text input
    text_input = st.text_area(
        "Enter text to translate",
        placeholder="Type your text here...",
        height=100,
        key="text_only_input"
    )

    # Send button
    if st.button("Translate", type="primary", use_container_width=True):
        if text_input.strip():
            # Simulate results
            st.session_state.last_transcription = text_input
            st.session_state.transcription_confidence = 1.0

            add_debug_log(f"Text input: {text_input}", "info")
            st.info("💡 Text-only mode displays input but doesn't send to backend. Use audio modes for full pipeline testing.")
        else:
            st.warning("Please enter some text")

