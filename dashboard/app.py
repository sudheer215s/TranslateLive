"""
TranslateLive Streamlit Dashboard

Main application entry point for the testing dashboard.
"""

import streamlit as st

from dashboard.core.state_manager import initialize_session_state
from dashboard.components.connection import (
    render_connection_settings,
    render_connection_status,
)
from dashboard.components.language_selector import render_language_selector
from dashboard.components.audio_input import render_audio_input_section
from dashboard.components.results_display import (
    render_results_section,
    render_debug_logs,
    render_message_history,
)


def main():
    """Main dashboard application."""

    # Page configuration
    st.set_page_config(
        page_title="TranslateLive Dashboard",
        page_icon="🌍",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    # Initialize session state
    initialize_session_state()

    # Sidebar: Connection & Settings
    with st.sidebar:
        st.title("⚙️ Settings")
        render_connection_settings()
        st.divider()
        render_language_selector()
        st.divider()
        render_connection_status()

    # Main area
    st.title("🌍 TranslateLive Testing Dashboard")
    st.caption("Real-time voice translation testing interface")

    # Status message (if any)
    if st.session_state.status_message:
        status_type = st.session_state.status_type
        if status_type == "success":
            st.success(st.session_state.status_message)
        elif status_type == "error":
            st.error(st.session_state.status_message)
        elif status_type == "warning":
            st.warning(st.session_state.status_message)
        else:
            st.info(st.session_state.status_message)

    st.divider()

    # Two columns: Input | Output
    col1, col2 = st.columns([1, 1], gap="large")

    with col1:
        st.header("📥 Audio Input")
        render_audio_input_section()

    with col2:
        st.header("📤 Translation Output")
        render_results_section()

    st.divider()

    # Bottom: Debug sections
    tab1, tab2 = st.tabs(["🔍 Debug Logs", "📨 Message History"])

    with tab1:
        render_debug_logs()

    with tab2:
        render_message_history()

    # Auto-refresh for WebSocket messages when connected
    if st.session_state.get('connected', False):
        # Small delay to avoid excessive reruns
        import time
        time.sleep(0.1)
        st.rerun()


if __name__ == "__main__":
    main()
