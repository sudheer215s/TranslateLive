"""
Language selector component for the dashboard.

Provides source and target language selection dropdowns.
"""

import streamlit as st


# Supported languages
SUPPORTED_LANGUAGES = {
    'en': 'English',
    'es': 'Spanish',
    'fr': 'French',
    'de': 'German',
    'it': 'Italian',
    'pt': 'Portuguese',
    'ja': 'Japanese',
    'ko': 'Korean',
    'zh': 'Chinese',
    'ar': 'Arabic',
    'hi': 'Hindi',
    'ru': 'Russian',
}


def render_language_selector():
    """Render source and target language selectors."""

    st.subheader("Languages")

    # Source language
    source_lang = st.selectbox(
        "Source Language",
        options=list(SUPPORTED_LANGUAGES.keys()),
        format_func=lambda x: f"{SUPPORTED_LANGUAGES[x]} ({x})",
        index=list(SUPPORTED_LANGUAGES.keys()).index(st.session_state.source_lang),
        key="source_lang_selector",
        help="Language of the incoming audio"
    )
    st.session_state.source_lang = source_lang

    # Target language
    target_lang = st.selectbox(
        "Target Language",
        options=list(SUPPORTED_LANGUAGES.keys()),
        format_func=lambda x: f"{SUPPORTED_LANGUAGES[x]} ({x})",
        index=list(SUPPORTED_LANGUAGES.keys()).index(st.session_state.target_lang),
        key="target_lang_selector",
        help="Language for translation output"
    )
    st.session_state.target_lang = target_lang

    # Warning if same language
    if source_lang == target_lang:
        st.warning("⚠️ Source and target languages are the same!")

    st.divider()

