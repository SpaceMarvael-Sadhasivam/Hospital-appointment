"""
hospital_agent/storage.py
--------------------------
Thin async wrapper over db/queries.py.
This is the ONLY file the agent imports for persistence.
No JSON. No direct SQL. No ORM.
"""

import asyncpg
from datetime import date, time
from typing import Optional

from db.queries import (
    book_slot,
    find_appointment_by_name,
    update_appointment_status,
    get_or_create_user,
)


async def save_appointment(
    pool: asyncpg.Pool,
    *,
    user_id: Optional[int],
    doctor_id: int,
    slot_date: date,
    slot_time: time,
) -> Optional[int]:
    """
    Book a slot. Returns appointment_id on success, None if slot taken.
    Agent must handle None by returning a failure message to the user.
    """
    return await book_slot(
        pool,
        user_id=user_id,
        doctor_id=doctor_id,
        slot_date=slot_date,
        slot_time=slot_time,
    )


async def find_appointment(
    pool: asyncpg.Pool,
    patient_name: str,
) -> Optional[dict]:
    """Look up confirmed appointment by patient name."""
    return await find_appointment_by_name(pool, patient_name)


async def cancel_appointment(
    pool: asyncpg.Pool,
    appointment_id: int,
) -> bool:
    """Mark an appointment as cancelled. Returns True on success."""
    return await update_appointment_status(pool, appointment_id, "cancelled")


async def upsert_user(
    pool: asyncpg.Pool,
    name: str,
    contact: str,
) -> int:
    """Get or create a user record. Returns user_id."""
    return await get_or_create_user(pool, name, contact)
