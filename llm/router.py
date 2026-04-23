"""
llm/router.py
-------------
Maps an IntentResult to an action route.

Routes:
  DB_LOOKUP      — fetch from PostgreSQL, no LLM call
  RAG_LOOKUP     — retrieve from vector store + LLM (Phase 3)
  DIRECT         — LLM generates response directly from context

Rules (STRICT):
  - Booking, cancel, reschedule, doctor_info → DB_LOOKUP (never LLM)
  - FAQ → RAG_LOOKUP (Phase 3 hooks here; falls back to DIRECT until then)
  - General / unknown → DIRECT
"""

from __future__ import annotations
from dataclasses import dataclass
from llm.classifier import IntentResult, Intent


# ─── Action constants ─────────────────────────────────────────────────────────
class Action:
    DB_LOOKUP  = "db_lookup"    # state machine handles; no LLM
    RAG_LOOKUP = "rag_lookup"   # Phase 3: embed → vector search → LLM
    DIRECT     = "direct"       # LLM generates directly


# ─── Route result ─────────────────────────────────────────────────────────────
@dataclass
class RouteResult:
    action: str
    intent: str


# ─── Routing table ────────────────────────────────────────────────────────────
_DB_INTENTS = {
    Intent.BOOK_APPOINTMENT,
    Intent.CANCEL_APPOINTMENT,
    Intent.RESCHEDULE,
    Intent.DOCTOR_INFO,
}

_RAG_INTENTS = {
    Intent.FAQ,
}


def route(intent_result: IntentResult) -> RouteResult:
    """
    Decide how to handle this intent.

    Deterministic: no async, no LLM, no DB — pure routing logic only.
    """
    intent = intent_result.intent

    if intent in _DB_INTENTS:
        return RouteResult(Action.DB_LOOKUP, intent)

    if intent in _RAG_INTENTS:
        # Phase 3 will wire RAG here.
        # Until then, fall through to DIRECT so the agent still responds.
        return RouteResult(Action.RAG_LOOKUP, intent)

    # general, unknown, anything else
    return RouteResult(Action.DIRECT, intent)
