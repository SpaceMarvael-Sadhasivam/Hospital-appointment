"""
llm/generator.py
----------------
Natural language response generator using Groq (llama-3.1-8b-instant).

Rules:
  - Called ONLY for FAQ / ambiguous / general queries.
  - Booking logic is NEVER passed here.
  - Maximum 200 output tokens to stay within latency budget.
  - RAG snippets (Phase 3) injected into context when available.
"""

from __future__ import annotations
import logging
from typing import Optional

logger = logging.getLogger(__name__)

_HOSPITAL_SYSTEM = (
    "You are a helpful and professional voice assistant for CityCare Hospital. "
    "You assist patients with general hospital information, FAQs, and guidance. "
    "Be concise, warm, and clear — your responses will be read aloud. "
    "Do NOT make up medical advice or diagnoses. "
    "If you don't know something, say so politely and offer to connect them with staff. "
    "Keep all responses under 3 sentences."
)


class ResponseGenerator:
    """
    Wraps GroqClient to produce final spoken responses.

    Usage:
        gen = ResponseGenerator()
        response = await gen.generate(user_query, rag_snippets=[...])
    """

    def __init__(self):
        from llm.groq_client import GroqClient
        self._client = GroqClient()

    async def generate(
        self,
        user_query: str,
        rag_snippets: Optional[list[str]] = None,
        conversation_context: Optional[str] = None,
    ) -> str:
        """
        Generate a spoken response for the user query.

        Args:
            user_query:            The user's spoken text.
            rag_snippets:          Top-k retrieved context (Phase 3).
                                   If provided, prepended to the prompt.
            conversation_context:  Optional prior turn summary for continuity.

        Returns:
            str — the response text to be spoken aloud.
        """
        prompt_parts: list[str] = []

        if conversation_context:
            prompt_parts.append(f"Context: {conversation_context}")

        if rag_snippets:
            facts = "\n".join(f"- {s}" for s in rag_snippets)
            prompt_parts.append(
                f"Use ONLY the following facts to answer:\n{facts}"
            )

        prompt_parts.append(f"Patient: {user_query}")

        prompt = "\n\n".join(prompt_parts)

        try:
            response = await self._client.generate(
                user_message=prompt,
                max_tokens=200,
            )
            tokens_approx = len(response.split())
            logger.info(
                "[generator] query=%r tokens_approx=%d llm_used=True",
                user_query[:60],
                tokens_approx,
            )
            return response.strip()

        except Exception as e:
            logger.error("[generator] Groq call failed: %s", e)
            return (
                "I'm sorry, I'm having trouble answering that right now. "
                "Please speak to our front desk staff for assistance."
            )
