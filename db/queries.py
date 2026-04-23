"""
db/queries.py
-------------
All database interaction in one place. Raw asyncpg SQL only.
No ORM. No abstraction layers beyond this file.

Every function accepts a pool (or connection) as first argument
so it remains independently testable.
"""

import asyncpg
from datetime import date, time
from typing import Optional


# ─────────────────────────────────────────────
# DOCTORS
# ─────────────────────────────────────────────

async def get_doctors_by_specialization(
    pool: asyncpg.Pool,
    specialization: str,
) -> list[dict]:
    """
    Return all doctors for a given specialization (case-insensitive).
    """
    rows = await pool.fetch(
        """
        SELECT doctor_id, name, specialization, experience, consultation_fee
        FROM   doctors
        WHERE  LOWER(specialization) = LOWER($1)
        ORDER  BY experience DESC
        """,
        specialization,
    )
    return [dict(r) for r in rows]


async def get_doctor_by_id(
    pool: asyncpg.Pool,
    doctor_id: int,
) -> Optional[dict]:
    """Return a single doctor record by primary key."""
    row = await pool.fetchrow(
        """
        SELECT doctor_id, name, specialization, experience, consultation_fee
        FROM   doctors
        WHERE  doctor_id = $1
        """,
        doctor_id,
    )
    return dict(row) if row else None


# ─────────────────────────────────────────────
# AVAILABILITY  (derived — no status column)
# ─────────────────────────────────────────────

async def get_open_slots(
    pool: asyncpg.Pool,
    doctor_id: int,
    slot_date: date,
) -> list[time]:
    """
    Return time slots that are scheduled but NOT yet booked on slot_date.

    Uses NOT EXISTS instead of NOT IN to:
    - Avoid NULL-comparison pitfalls
    - Allow the planner to use the (doctor_id, date, time_slot) index
      on appointments efficiently.
    """
    rows = await pool.fetch(
        """
        SELECT a.time_slot
        FROM   availability a
        WHERE  a.doctor_id = $1
        AND    a.date      = $2
        AND    NOT EXISTS (
                   SELECT 1
                   FROM   appointments ap
                   WHERE  ap.doctor_id = a.doctor_id
                   AND    ap.date      = a.date
                   AND    ap.time_slot = a.time_slot
                   AND    ap.status    = 'confirmed'
               )
        ORDER  BY a.time_slot
        """,
        doctor_id,
        slot_date,
    )
    return [r["time_slot"] for r in rows]


# ─────────────────────────────────────────────
# APPOINTMENTS
# ─────────────────────────────────────────────

async def book_slot(
    pool: asyncpg.Pool,
    user_id: Optional[int],
    doctor_id: int,
    slot_date: date,
    slot_time: time,
) -> Optional[int]:
    """
    Attempt to book a slot using conflict-safe INSERT.

    Returns:
        appointment_id (int) on success.
        None            if the slot was already booked (conflict).

    The UNIQUE constraint on (doctor_id, date, time_slot) is the
    conflict target — no row-level locking required.
    """
    row = await pool.fetchrow(
        """
        INSERT INTO appointments (user_id, doctor_id, date, time_slot, status)
        VALUES ($1, $2, $3, $4, 'confirmed')
        ON CONFLICT (doctor_id, date, time_slot) DO NOTHING
        RETURNING appointment_id
        """,
        user_id,
        doctor_id,
        slot_date,
        slot_time,
    )
    # row is None when DO NOTHING triggered → slot already taken
    return row["appointment_id"] if row else None


async def find_appointment_by_name(
    pool: asyncpg.Pool,
    patient_name: str,
) -> Optional[dict]:
    """
    Look up the most recent confirmed appointment linked to a user
    whose name matches (case-insensitive).
    """
    row = await pool.fetchrow(
        """
        SELECT ap.appointment_id, ap.date, ap.time_slot, ap.status,
               d.name AS doctor_name, d.specialization,
               u.name AS patient_name
        FROM   appointments ap
        JOIN   doctors d ON d.doctor_id = ap.doctor_id
        LEFT   JOIN users u ON u.user_id = ap.user_id
        WHERE  LOWER(u.name) = LOWER($1)
        AND    ap.status = 'confirmed'
        ORDER  BY ap.created_at DESC
        LIMIT  1
        """,
        patient_name,
    )
    return dict(row) if row else None


async def update_appointment_status(
    pool: asyncpg.Pool,
    appointment_id: int,
    new_status: str,
) -> bool:
    """
    Update appointment status (e.g. 'cancelled', 'rescheduled').
    Returns True if a row was updated.
    """
    result = await pool.execute(
        """
        UPDATE appointments
        SET    status = $1
        WHERE  appointment_id = $2
        """,
        new_status,
        appointment_id,
    )
    # asyncpg returns "UPDATE <n>" — check n > 0
    return result.split()[-1] != "0"


# ─────────────────────────────────────────────
# USERS  (used in Phase 5 — safe to expose now)
# ─────────────────────────────────────────────

async def get_or_create_user(
    pool: asyncpg.Pool,
    name: str,
    contact: str,
) -> int:
    """
    Upsert a user by contact. Returns user_id.
    Safe to call multiple times for the same contact.
    """
    row = await pool.fetchrow(
        """
        INSERT INTO users (name, contact)
        VALUES ($1, $2)
        ON CONFLICT (contact) DO UPDATE SET name = EXCLUDED.name
        RETURNING user_id
        """,
        name,
        contact,
    )
    return row["user_id"]
