"""
llm package — LLM integration layer.

Phase 2 components:
  classifier  — intent detection (rule-first, LLM fallback)
  router      — maps intent to action (DB / RAG / DIRECT)
  generator   — Groq-based natural language response

Rule: Booking, doctor lookup, cancel, reschedule → NEVER routed to LLM.
LLM is used ONLY for FAQ / ambiguous / general queries.
"""
