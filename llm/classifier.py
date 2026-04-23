"""
llm/classifier.py
-----------------
Intent classification — rule-first, LLM fallback.

Strategy:
  1. Run fast keyword rules (zero latency).
  2. If confidence is low → call Groq LLM for a structured classification.
  3. Returns an IntentResult with intent label, confidence, and entities.

LLM is NEVER called for booking/reschedule/cancel/doctor-lookup intents.
Those are always handled by the rule-based state machine.
"""

from __future__ import annotations
import os
import json
import logging
from dataclasses import dataclass, field
from typing import Optional

from hospital_agent.intent import (
    is_booking,
    is_reschedule,
    is_cancel,
    extract_department,
    extract_doctor_name,
)

logger = logging.getLogger(__name__)


# ─── Intent labels ────────────────────────────────────────────────────────────
class Intent:
    BOOK_APPOINTMENT   = "book_appointment"
    CANCEL_APPOINTMENT = "cancel_appointment"
    RESCHEDULE         = "reschedule"
    DOCTOR_INFO        = "doctor_info"
    FAQ                = "faq"
    GENERAL            = "general"
    UNKNOWN            = "unknown"


# ─── Result dataclass ─────────────────────────────────────────────────────────
@dataclass
class IntentResult:
    intent: str
    confidence: float           # 0.0 – 1.0
    entities: dict = field(default_factory=dict)
    llm_used: bool = False      # whether LLM was invoked


# ─── Rule-based classifier ────────────────────────────────────────────────────

_DOCTOR_INFO_KEYWORDS = (
    "doctor", "fee", "fees", "experience", "specialist",
    "available", "availability", "who is", "tell me about",
)

_FAQ_KEYWORDS = (
    "visiting hours", "visiting time", "parking", "address", "location",
    "emergency", "ambulance", "covid", "insurance", "payment",
    "how much", "what is", "when does", "open", "close",
    "price", "cost", "how long", "wait time",
)


def _rule_classify(text: str) -> Optional[IntentResult]:
    """
    Fast keyword classification.
    Returns IntentResult with confidence ≥ 0.8 if matched, else None.
    """
    t = text.lower()

    if is_booking(t):
        entities = {}
        dept = extract_department(t)
        if dept:
            entities["department"] = dept
        return IntentResult(Intent.BOOK_APPOINTMENT, 0.95, entities)

    if is_cancel(t):
        return IntentResult(Intent.CANCEL_APPOINTMENT, 0.95)

    if is_reschedule(t):
        return IntentResult(Intent.RESCHEDULE, 0.90)

    if any(k in t for k in _DOCTOR_INFO_KEYWORDS):
        entities = {}
        dept = extract_department(t)
        if dept:
            entities["department"] = dept
        return IntentResult(Intent.DOCTOR_INFO, 0.85, entities)

    if any(k in t for k in _FAQ_KEYWORDS):
        return IntentResult(Intent.FAQ, 0.82)

    return None   # ambiguous — let LLM decide


# ─── LLM-based fallback classifier ───────────────────────────────────────────

_CLASSIFY_SYSTEM = (
    "You are an intent classifier for a hospital appointment booking voice agent.\n"
    "Given user input, respond ONLY with a valid JSON object:\n"
    "{\"intent\": \"<intent>\", \"confidence\": <0.0-1.0>}\n\n"
    "Valid intents:\n"
    "  book_appointment   — user wants to book a doctor visit\n"
    "  cancel_appointment — user wants to cancel an existing booking\n"
    "  reschedule         — user wants to change appointment time\n"
    "  doctor_info        — asking about doctors, fees, specializations\n"
    "  faq                — hospital general info (hours, location, etc.)\n"
    "  general            — general greeting or small talk\n"
    "  unknown            — cannot determine intent\n\n"
    "Do not explain. Output ONLY the JSON."
)


async def _llm_classify(text: str) -> IntentResult:
    """Call Groq for intent classification. Returns IntentResult with llm_used=True."""
    try:
        from llm.groq_client import GroqClient
        client = GroqClient()
        raw = await client.generate(
            user_message=text,
            system_override=_CLASSIFY_SYSTEM,
            max_tokens=60,
        )
        data = json.loads(raw.strip())
        intent = data.get("intent", Intent.UNKNOWN)
        confidence = float(data.get("confidence", 0.5))
        logger.info("[classifier] LLM intent=%s conf=%.2f", intent, confidence)
        return IntentResult(intent, confidence, llm_used=True)
    except Exception as e:
        logger.warning("[classifier] LLM classify failed: %s", e)
        return IntentResult(Intent.UNKNOWN, 0.0, llm_used=True)


# ─── Public API ───────────────────────────────────────────────────────────────

async def classify(text: str) -> IntentResult:
    """
    Classify user input.

    Flow:
      1. Rule-based check (sub-millisecond).
      2. If no rule match → LLM classification (Groq, ~300ms).

    Returns IntentResult. Booking/cancel/reschedule never reach LLM.
    """
    result = _rule_classify(text)
    if result is not None:
        logger.debug("[classifier] rule hit: %s (%.2f)", result.intent, result.confidence)
        return result

    logger.debug("[classifier] no rule match → LLM fallback")
    return await _llm_classify(text)
