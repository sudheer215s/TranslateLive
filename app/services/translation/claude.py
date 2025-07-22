"""
Claude translation service implementation.

Uses Anthropic's Claude API for context-aware, high-quality translation.
"""

import time
from typing import Optional

import httpx

from app.models.pipeline import TranslationRequest, TranslationResult
from app.services.base import TranslationService
from app.utils.logging import get_logger


logger = get_logger(__name__)


class ClaudeTranslation(TranslationService):
    """Claude translation service implementation."""

    BASE_URL = "https://api.anthropic.com/v1"
    MODEL = "claude-3-5-sonnet-20241022"  # Fast, high-quality model

    # Language name mappings for better prompts
    LANGUAGE_NAMES = {
        "en": "English",
        "es": "Spanish",
        "fr": "French",
        "de": "German",
        "it": "Italian",
        "pt": "Portuguese",
        "ru": "Russian",
        "ja": "Japanese",
        "ko": "Korean",
        "zh": "Chinese",
        "ar": "Arabic",
        "hi": "Hindi",
    }

    def __init__(self, api_key: str):
        """
        Initialize Claude translation service.

        Args:
            api_key: Anthropic API key
        """
        super().__init__(api_key)
        if not api_key:
            raise ValueError("Anthropic API key is required")

        self.client = httpx.AsyncClient(
            base_url=self.BASE_URL,
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json",
            },
            timeout=15.0,
        )

    def _build_translation_prompt(
        self,
        text: str,
        source_lang: str,
        target_lang: str,
        context: Optional[str] = None,
    ) -> str:
        """
        Build translation prompt for Claude.

        Args:
            text: Text to translate
            source_lang: Source language code
            target_lang: Target language code
            context: Optional conversation context

        Returns:
            Formatted prompt
        """
        source_name = self.LANGUAGE_NAMES.get(source_lang, source_lang)
        target_name = self.LANGUAGE_NAMES.get(target_lang, target_lang)

        prompt = f"""Translate the following {source_name} text to {target_name}.

Instructions:
- Provide ONLY the translation, no explanations
- Maintain the tone and style of the original
- Use natural, conversational language
- Preserve any technical terms or names appropriately
"""

        if context:
            prompt += f"""
Previous conversation context:
{context}

This context helps you understand the conversation flow and maintain consistency in translation.
"""

        prompt += f"""
Text to translate:
"{text}"

Translation:"""

        return prompt

    async def translate(self, request: TranslationRequest) -> TranslationResult:
        """
        Translate text using Claude API.

        Args:
            request: Translation request

        Returns:
            Translation result

        Raises:
            httpx.HTTPError: If API request fails
        """
        start_time = time.time()

        try:
            # Build prompt
            prompt = self._build_translation_prompt(
                text=request.text,
                source_lang=request.source_lang,
                target_lang=request.target_lang,
                context=request.context,
            )

            logger.debug(
                "claude_translation_request",
                source_lang=request.source_lang,
                target_lang=request.target_lang,
                text_length=len(request.text),
                has_context=request.context is not None,
            )

            # Make API request
            response = await self.client.post(
                "/messages",
                json={
                    "model": self.MODEL,
                    "max_tokens": 1024,
                    "temperature": 0.3,  # Lower temperature for consistent translation
                    "messages": [
                        {
                            "role": "user",
                            "content": prompt,
                        }
                    ],
                },
            )
            response.raise_for_status()

            # Parse response
            result_data = response.json()

            # Extract translation
            content = result_data.get("content", [])
            if not content:
                raise ValueError("No translation content returned")

            translated_text = content[0].get("text", "").strip()

            # Get token usage
            usage = result_data.get("usage", {})
            tokens_used = usage.get("input_tokens", 0) + usage.get("output_tokens", 0)

            latency_ms = (time.time() - start_time) * 1000

            logger.info(
                "claude_translation_success",
                source_lang=request.source_lang,
                target_lang=request.target_lang,
                tokens_used=tokens_used,
                latency_ms=latency_ms,
            )

            return TranslationResult(
                translated_text=translated_text,
                source_lang=request.source_lang,
                target_lang=request.target_lang,
                context_used=request.context is not None,
                tokens_used=tokens_used,
                latency_ms=latency_ms,
                provider="claude",
            )

        except httpx.HTTPError as e:
            latency_ms = (time.time() - start_time) * 1000
            logger.error(
                "claude_translation_http_error",
                error=str(e),
                status_code=getattr(e.response, "status_code", None),
                latency_ms=latency_ms,
            )
            raise

        except Exception as e:
            latency_ms = (time.time() - start_time) * 1000
            logger.error(
                "claude_translation_error",
                error=str(e),
                error_type=type(e).__name__,
                latency_ms=latency_ms,
            )
            raise

    @property
    def name(self) -> str:
        """Return service name."""
        return "claude"

    async def close(self):
        """Close HTTP client."""
        await self.client.aclose()
