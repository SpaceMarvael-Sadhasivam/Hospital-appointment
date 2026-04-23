"""
llm/groq_client.py
------------------
Async Groq API wrapper.

Changes from original:
  - System prompt updated to hospital assistant (was: course lead)
  - Added system_override param for classifier to inject its own prompt
  - Added max_tokens param (default 200)
  - generate() is properly async (thread executor for blocking SDK)
"""

import os
import asyncio
import logging
from typing import Optional

from groq import Groq
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
if not GROQ_API_KEY:
    raise RuntimeError("GROQ_API_KEY not set in .env")

_DEFAULT_SYSTEM = (
    "You are a helpful and professional voice assistant for CityCare Hospital. "
    "You assist patients with general hospital information, FAQs, and guidance. "
    "Be concise, warm, and clear — your responses will be read aloud. "
    "Do NOT make up medical advice or diagnoses. "
    "Keep all responses under 3 sentences."
)

_DEFAULT_MODEL = "llama-3.1-8b-instant"


class GroqClient:
    """
    Async-compatible Groq client for the hospital agent.

    All blocking SDK calls run in a thread executor so they don't
    block the event loop.
    """

    def __init__(self, model: str = _DEFAULT_MODEL):
        self._client = Groq(api_key=GROQ_API_KEY)
        self._model = model

    async def generate(
        self,
        user_message: str,
        system_override: Optional[str] = None,
        max_tokens: int = 200,
        temperature: float = 0.3,
    ) -> str:
        """
        Generate a response asynchronously.

        Args:
            user_message:    The user's text.
            system_override: Replace default system prompt (used by classifier).
            max_tokens:      Cap output length (default 200 for latency budget).
            temperature:     Lower = more deterministic (good for short responses).

        Returns:
            Response text string.
        """
        system = system_override or _DEFAULT_SYSTEM
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            None,
            self._sync_generate,
            user_message,
            system,
            max_tokens,
            temperature,
        )

    def _sync_generate(
        self,
        user_message: str,
        system: str,
        max_tokens: int,
        temperature: float,
    ) -> str:
        response = self._client.chat.completions.create(
            model=self._model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user",   "content": user_message},
            ],
            temperature=temperature,
            max_tokens=max_tokens,
        )
        text = response.choices[0].message.content
        usage = response.usage
        logger.debug(
            "[groq] prompt=%d completion=%d total=%d tokens",
            usage.prompt_tokens,
            usage.completion_tokens,
            usage.total_tokens,
        )
        return text

    # Backward compat for any code still calling it as a callable
    def __call__(self, prompt: str) -> str:
        return self._sync_generate(prompt, _DEFAULT_SYSTEM, 200, 0.3)
