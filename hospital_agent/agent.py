"""
Hospital Appointment Booking Agent — Async Refactor (Phase 1)

Changes from original:
- handle_input() is now async
- All DB calls use asyncpg pool via db/queries.py
- availability.py removed — doctors + slots come from PostgreSQL
- storage.py rewritten as thin async wrapper
- LLM_FALLBACK state added as placeholder (activated in Phase 2)
"""

import asyncpg
from datetime import datetime

from hospital_agent.state import ConversationState
from hospital_agent.intent import (
    is_booking,
    is_yes,
    extract_department,
    extract_doctor_name,
    extract_date,
    extract_slot,
    extract_patient_name,
)
from hospital_agent.storage import save_appointment
from db.queries import get_doctors_by_specialization, get_open_slots
from llm.classifier import classify, Intent
from llm.router import route, Action
from llm.generator import ResponseGenerator
from rag.embedder import Embedder
from rag.retriever import Retriever


class HospitalAppointmentAgent:
    def __init__(self, pool: asyncpg.Pool, memory):
        self.pool = pool
        self.memory = memory
        self.state = ConversationState.INTENT_SELECTION
        self.context: dict = {}
        self.generator = ResponseGenerator()
        self.retriever = Retriever(Embedder(), pool)

    # ──────────────────────────────────────────────────────────
    # ENTRY POINT
    # ──────────────────────────────────────────────────────────

    async def handle_input(self, user_text: str) -> str:
        text = user_text.lower().strip()
        self.memory.add_message("user", user_text)

        # ── Fee shortcut (no state change needed) ──
        if any(k in text for k in ("fee", "fees", "consultation fee")):
            doctor = self._resolve_doctor_from_context(text)
            if doctor:
                return (
                    f"The consultation fee for {doctor['name']} "
                    f"is ₹{doctor['consultation_fee']}."
                )
            return "I couldn't find that doctor in our records."

        # ── State dispatch ──
        if self.state == ConversationState.INTENT_SELECTION:
            return await self._intent_selection(text)

        if self.state == ConversationState.COLLECT_DEPARTMENT:
            return await self._collect_department(text)

        if self.state == ConversationState.SELECT_DOCTOR:
            return await self._select_doctor(text)

        if self.state == ConversationState.CONFIRM_APPOINTMENT:
            return await self._confirm_after_experience(text)

        if self.state == ConversationState.COLLECT_DATE:
            return await self._collect_date(text)

        if self.state == ConversationState.OFFER_SLOTS:
            return await self._offer_slots(text)

        if self.state == ConversationState.COLLECT_PATIENT_NAME:
            return await self._collect_patient_name(text)

        # ── LLM fallback placeholder (Phase 2 will activate this) ──
        if self.state == ConversationState.LLM_FALLBACK:
            return await self._llm_fallback(text)

        return self._close()

    # ──────────────────────────────────────────────────────────
    # INTENT
    # ──────────────────────────────────────────────────────────

    async def _intent_selection(self, text: str) -> str:
        intent_res = await classify(text)
        route_res = route(intent_res)

        if route_res.action == Action.DB_LOOKUP:
            if intent_res.intent == Intent.BOOK_APPOINTMENT:
                dept = intent_res.entities.get("department") or extract_department(text)
                if dept:
                    self.context["department"] = dept
                    return await self._department_availability()

                self.state = ConversationState.COLLECT_DEPARTMENT
                return "Which department would you like to consult?"
            
            # For CANCEL, RESCHEDULE, DOCTOR_INFO, we'd add flows here.
            # For now, treat them as LLM_FALLBACK since Phase 1 didn't fully implement them.
            self.state = ConversationState.LLM_FALLBACK
            return await self._llm_fallback(text)

        if route_res.action == Action.RAG_LOOKUP:
            self.state = ConversationState.LLM_FALLBACK
            return await self._rag_fallback(text)

        # Action.DIRECT
        self.state = ConversationState.LLM_FALLBACK
        return await self._llm_fallback(text)

    # ──────────────────────────────────────────────────────────
    # LLM FALLBACK
    # ──────────────────────────────────────────────────────────

    async def _rag_fallback(self, text: str) -> str:
        self.state = ConversationState.INTENT_SELECTION
        snippets = await self.retriever.retrieve(text, limit=3)
        return await self.generator.generate(
            user_query=text,
            rag_snippets=snippets,
            conversation_context=None
        )

    async def _llm_fallback(self, text: str) -> str:
        # After responding, reset to INTENT_SELECTION so user can book if they want
        self.state = ConversationState.INTENT_SELECTION
        
        # Get prior context for continuity if available
        return await self.generator.generate(
            user_query=text,
            conversation_context=None
        )

    async def _check_fails(self, key: str, text: str, max_fails: int = 2):
        """Prevents infinite loops by tracking failures and falling back to LLM."""
        fails = self.context.get(key, 0) + 1
        self.context[key] = fails
        if fails >= max_fails:
            self.state = ConversationState.LLM_FALLBACK
            return await self._llm_fallback(text)
        return None

    # ──────────────────────────────────────────────────────────
    # DEPARTMENT
    # ──────────────────────────────────────────────────────────

    async def _collect_department(self, text: str) -> str:
        dept = extract_department(text)
        if not dept:
            fallback = await self._check_fails("dept_fails", text)
            if fallback: return fallback
            return "Please tell me the department name."

        self.context["department"] = dept
        return await self._department_availability()

    async def _department_availability(self) -> str:
        dept = self.context["department"]
        doctors = await get_doctors_by_specialization(self.pool, dept)

        if not doctors:
            return (
                f"I'm sorry, we don't have any doctors listed for {dept} "
                "at the moment. Can I help you with another department?"
            )

        self.context["doctors"] = doctors
        self.state = ConversationState.SELECT_DOCTOR

        names = ", ".join(d["name"] for d in doctors)
        return (
            f"Let me check the available doctors. "
            f"In {dept} we have: {names}. "
            "Do you have a preferred doctor?"
        )

    # ──────────────────────────────────────────────────────────
    # DOCTOR
    # ──────────────────────────────────────────────────────────

    async def _select_doctor(self, text: str) -> str:
        doctors = self.context.get("doctors", [])

        # Explicit name match
        name = extract_doctor_name(text, doctors)
        if name:
            doctor = next(d for d in doctors if d["name"] == name)
            self.context["doctor"] = doctor
            self.state = ConversationState.COLLECT_DATE
            return (
                f"{doctor['name']} is available. "
                "What date would you like to visit?"
            )

        # Senior / most experienced fallback
        if any(k in text for k in ("senior", "experienced", "experience", "best", "suggest", "recommend", "any")):
            doctor = max(doctors, key=lambda d: d["experience"])
            self.context["doctor"] = doctor
            self.state = ConversationState.CONFIRM_APPOINTMENT
            return (
                f"{doctor['name']} has {doctor['experience']} years of experience "
                f"and is the most experienced in this department. "
                f"Would you like to book with {doctor['name']}?"
            )

        # Check if they attempted a doctor name not in the DB
        clean_text = text.lower()
        if "doctor" in clean_text or "dr " in clean_text or "dr." in clean_text:
            names = ", ".join(d["name"] for d in doctors)
            return (
                f"I'm sorry, I don't see that doctor in this department. "
                f"The available doctors are: {names}. Who would you like to see?"
            )

        # Avoid infinite looping
        fallback = await self._check_fails("doctor_fails", text)
        if fallback: return fallback

        return "Please tell me the doctor's name, or say 'suggest one' for a recommendation."

    # ──────────────────────────────────────────────────────────
    # CONFIRM (experience-based selection)
    # ──────────────────────────────────────────────────────────

    async def _confirm_after_experience(self, text: str) -> str:
        if is_yes(text):
            self.state = ConversationState.COLLECT_DATE
            d = self.context["doctor"]
            return (
                f"Great! What date would you like to see {d['name']}?"
            )

        self.state = ConversationState.SELECT_DOCTOR
        return "Alright. Would you like to choose another doctor?"

    # ──────────────────────────────────────────────────────────
    # DATE
    # ──────────────────────────────────────────────────────────

    async def _collect_date(self, text: str) -> str:
        date_str = extract_date(text)
        if not date_str:
            fallback = await self._check_fails("date_fails", text)
            if fallback: return fallback
            return "Please tell me the exact date you would like to visit."

        self.context["date"] = date_str

        # Fetch live slots from DB
        doctor = self.context["doctor"]
        slot_date = datetime.strptime(date_str, "%Y-%m-%d").date()

        slots = await get_open_slots(self.pool, doctor["doctor_id"], slot_date)

        if not slots:
            return (
                f"I'm sorry, there are no available slots for "
                f"{doctor['name']} on {date_str}. "
                "Would you like to try another date?"
            )

        # Store as formatted strings for voice output
        self.context["slots"] = slots
        self.context["slot_date"] = slot_date

        slot_strings = [s.strftime("%I:%M %p").lstrip("0") for s in slots]
        self.state = ConversationState.OFFER_SLOTS
        return (
            f"Available slots on {date_str} are: "
            f"{', '.join(slot_strings)}. Which one works for you?"
        )

    # ──────────────────────────────────────────────────────────
    # SLOT
    # ──────────────────────────────────────────────────────────

    async def _offer_slots(self, text: str) -> str:
        slots = self.context.get("slots", [])
        # Convert time objects to formatted strings for matching
        slot_strings = [s.strftime("%I:%M %p").lstrip("0") for s in slots]

        slot_str = extract_slot(text, slot_strings)
        if not slot_str:
            fallback = await self._check_fails("slot_fails", text)
            if fallback: return fallback
            return "Please select one of the available time slots."

        # Map back to time object
        slot_idx = slot_strings.index(slot_str)
        self.context["slot_time"] = slots[slot_idx]
        self.context["slot_display"] = slot_str
        self.state = ConversationState.COLLECT_PATIENT_NAME
        return "May I have the patient's full name to confirm the booking?"

    # ──────────────────────────────────────────────────────────
    # PATIENT NAME + BOOKING
    # ──────────────────────────────────────────────────────────

    async def _collect_patient_name(self, text: str) -> str:
        name = extract_patient_name(text)
        if not name:
            fallback = await self._check_fails("name_fails", text)
            if fallback: return fallback
            return "Please repeat the patient's full name."

        doctor    = self.context["doctor"]
        slot_date = self.context["slot_date"]
        slot_time = self.context["slot_time"]

        appt_id = await save_appointment(
            self.pool,
            user_id=None,           # no auth yet — Phase 5 fills this
            doctor_id=doctor["doctor_id"],
            slot_date=slot_date,
            slot_time=slot_time,
        )

        if appt_id is None:
            # ON CONFLICT DO NOTHING returned no row — slot was taken
            self.state = ConversationState.OFFER_SLOTS
            slots = self.context.get("slots", [])
            slot_strings = [s.strftime("%I:%M %p").lstrip("0") for s in slots]
            return (
                "I'm sorry, that slot was just booked by someone else. "
                f"The remaining slots are: {', '.join(slot_strings)}. "
                "Please choose another time."
            )

        self.state = ConversationState.CLOSE
        return (
            f"Your appointment is confirmed, {name}. "
            f"Appointment ID: APT-{appt_id}. "
            f"You are booked with {doctor['name']} on "
            f"{slot_date.strftime('%d %B %Y')} at {self.context['slot_display']}. "
            "We look forward to seeing you."
        )

    # ──────────────────────────────────────────────────────────
    # HELPERS
    # ──────────────────────────────────────────────────────────

    def _resolve_doctor_from_context(self, text: str) -> dict | None:
        doctors = self.context.get("doctors", [])
        if not doctors:
            return None
        name = extract_doctor_name(text, doctors)
        if name:
            return next((d for d in doctors if d["name"] == name), None)
        return self.context.get("doctor")

    def _close(self) -> str:
        return "Thank you for calling CityCare Hospital. Have a pleasant day."
