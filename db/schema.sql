-- =============================================================
-- Hospital Voice Agent — Reference Schema
-- Applied to: hospital_db (PostgreSQL, Docker port 5433)
-- =============================================================
-- Run once to set up extensions and tables.
-- =============================================================

-- pgvector extension (used in Phase 3 RAG)
CREATE EXTENSION IF NOT EXISTS vector;

-- -------------------------------------------------------------
-- users
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS users (
    user_id    SERIAL PRIMARY KEY,
    name       TEXT NOT NULL,
    contact    TEXT NOT NULL UNIQUE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- -------------------------------------------------------------
-- doctors
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS doctors (
    doctor_id      SERIAL PRIMARY KEY,
    name           TEXT NOT NULL,
    specialization TEXT NOT NULL,
    experience_yrs INT  NOT NULL,
    fee_inr        INT  NOT NULL
);

-- -------------------------------------------------------------
-- availability
-- Holds ALL scheduled slots for a doctor on a date.
-- No status column — open/booked state is DERIVED at query time
-- by checking the appointments table.
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS availability (
    avail_id  SERIAL PRIMARY KEY,
    doctor_id INT  NOT NULL REFERENCES doctors(doctor_id) ON DELETE CASCADE,
    date      DATE NOT NULL,
    time_slot TIME NOT NULL,
    UNIQUE (doctor_id, date, time_slot)
);

-- -------------------------------------------------------------
-- appointments
-- UNIQUE constraint on (doctor_id, date, time_slot) is the
-- conflict target for INSERT ... ON CONFLICT DO NOTHING.
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS appointments (
    appointment_id SERIAL PRIMARY KEY,
    user_id        INT  REFERENCES users(user_id),
    doctor_id      INT  NOT NULL REFERENCES doctors(doctor_id),
    date           DATE NOT NULL,
    time_slot      TIME NOT NULL,
    status         TEXT NOT NULL DEFAULT 'confirmed',
    created_at     TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (doctor_id, date, time_slot)
);

-- -------------------------------------------------------------
-- conversations  (added in Phase 4 — included here for reference)
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS conversations (
    id             SERIAL PRIMARY KEY,
    session_id     TEXT NOT NULL,
    user_id        INT  REFERENCES users(user_id),
    user_input     TEXT,
    agent_response TEXT,
    stt_ms         INT,
    llm_ms         INT,
    tts_ms         INT,
    db_ms          INT,
    total_ms       INT,
    created_at     TIMESTAMP DEFAULT NOW()
);

-- -------------------------------------------------------------
-- knowledge_chunks  (added in Phase 3 — included here for reference)
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS knowledge_chunks (
    id         SERIAL PRIMARY KEY,
    content    TEXT NOT NULL,
    category   TEXT,           -- 'faq', 'doctor_bio', 'treatment'
    embedding  vector(384),    -- sentence-transformers all-MiniLM-L6-v2
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- -------------------------------------------------------------
-- Indexes
-- -------------------------------------------------------------
CREATE INDEX IF NOT EXISTS idx_avail_doctor_date
    ON availability(doctor_id, date);

CREATE INDEX IF NOT EXISTS idx_appt_doctor_date
    ON appointments(doctor_id, date);

CREATE INDEX IF NOT EXISTS idx_appt_user
    ON appointments(user_id);

CREATE INDEX IF NOT EXISTS idx_conversations_session
    ON conversations(session_id);

-- Vector index built in Phase 3 after data is ingested
-- CREATE INDEX idx_knowledge_embedding
--     ON knowledge_chunks USING ivfflat (embedding vector_cosine_ops)
--     WITH (lists = 50);
