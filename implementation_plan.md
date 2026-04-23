# Hospital Voice Agent — Phased Upgrade Plan

> Rule-based + JSON → Production-grade async AI system  
> Five isolated phases. No phase bleeds into the next.

---

## System Snapshot (Current)

| Layer | Current | Problem |
|-------|---------|---------|
| Storage | `appointments.json` + `storage.py` | Blocking, not scalable |
| Availability | Hardcoded in `availability.py` | No DB, no real-time |
| Agent | Sync state machine | No async, no fallback |
| LLM | `groq_client.py` (exists, unused by agent) | Wrong system prompt (course lead) |
| Auth / API / Metrics / RAG | None | Completely missing |

> **Infrastructure note:** PostgreSQL is already running on Docker (port 5433), `hospital_db` created, tables present, seed data inserted.

---

## Phase 1 — PostgreSQL + Async Booking (Foundation)

**Goal:** Wire the voice agent directly to the running PostgreSQL DB using asyncpg. Remove all JSON and hardcoded data. Keep the layer minimal — no ORM, no abstraction overhead.

### Architectural Decisions (Corrected)

| Decision | Old Plan | Corrected |
|----------|----------|-----------|
| DB driver | SQLAlchemy ORM + asyncpg | **asyncpg only** — raw SQL, connection pool |
| Primary keys | UUID everywhere | **SERIAL** — simpler, faster, no gen_random_uuid() |
| `time_slot` column | `TEXT` | **`TIME`** — sortable, indexable, comparable |
| Availability state | `status` column on `availability` | **Derived** — available = slots NOT IN booked appointments |
| Concurrency control | `SELECT FOR UPDATE SKIP LOCKED` | **`INSERT ... ON CONFLICT DO NOTHING`** — simpler, sufficient |

---

### Files — Delete
- `appointments.json`
- `hospital_agent/availability.py`

### Files — Create
| File | Responsibility |
|------|---------------|
| `db/__init__.py` | Package marker |
| `db/pool.py` | asyncpg connection pool — `init_pool()`, `get_pool()`, `close_pool()`; `min_size=1`, `max_size=10`; single shared pool, no per-request connections |
| `db/queries.py` | All raw SQL functions: `get_doctors()`, `get_open_slots()`, `book_slot()`, `find_appointment()` |
| `db/schema.sql` | Reference DDL (already applied to running DB — kept for documentation) |
| `hospital_agent/storage.py` | **Rewritten** — thin async wrapper calling functions from `db/queries.py` |

> **Not created:** `db/engine.py`, `db/models.py` — ORM removed entirely.

### Files — Modify
| File | Change |
|------|--------|
| `hospital_agent/agent.py` | Make `handle_input` `async`; call `db/queries.py` functions instead of `availability.py` and old `storage.py` |
| `main.py` | Initialize asyncpg pool on startup; pass pool to agent; shut down pool on exit |
| `requirements.txt` | Add `asyncpg==0.29.*` only — remove SQLAlchemy |
| `.env` | Add `DATABASE_URL=postgresql://user:pass@localhost:5433/hospital_db` |

---

### Corrected DB Schema (Phase 1)

```sql
-- Run once if not already present
CREATE EXTENSION IF NOT EXISTS vector;  -- needed in Phase 3

CREATE TABLE users (
    user_id    SERIAL PRIMARY KEY,
    name       TEXT NOT NULL,
    contact    TEXT NOT NULL UNIQUE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE doctors (
    doctor_id      SERIAL PRIMARY KEY,
    name           TEXT NOT NULL,
    specialization TEXT NOT NULL,
    experience_yrs INT  NOT NULL,
    fee_inr        INT  NOT NULL
);

-- availability holds ALL possible slots for a doctor on a date.
-- No status column — availability is DERIVED at query time.
CREATE TABLE availability (
    avail_id  SERIAL PRIMARY KEY,
    doctor_id INT  NOT NULL REFERENCES doctors(doctor_id) ON DELETE CASCADE,
    date      DATE NOT NULL,
    time_slot TIME NOT NULL,                          -- TIME, not TEXT
    UNIQUE (doctor_id, date, time_slot)
);

CREATE TABLE appointments (
    appointment_id SERIAL PRIMARY KEY,
    user_id        INT  REFERENCES users(user_id),
    doctor_id      INT  NOT NULL REFERENCES doctors(doctor_id),
    date           DATE NOT NULL,
    time_slot      TIME NOT NULL,
    status         TEXT NOT NULL DEFAULT 'confirmed',
    created_at     TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (doctor_id, date, time_slot)               -- conflict target
);

-- Indexes
CREATE INDEX idx_avail_doctor_date  ON availability(doctor_id, date);
CREATE INDEX idx_appt_doctor_date   ON appointments(doctor_id, date);
CREATE INDEX idx_appt_user          ON appointments(user_id);
```

### Key Query Patterns (db/queries.py)

```sql
-- Open slots = all slots MINUS already-booked slots
-- NOT EXISTS used (avoids NULL issues, better index usage vs NOT IN)
SELECT a.time_slot
FROM   availability a
WHERE  a.doctor_id = $1 AND a.date = $2
AND    NOT EXISTS (
           SELECT 1 FROM appointments ap
           WHERE  ap.doctor_id = a.doctor_id
           AND    ap.date      = a.date
           AND    ap.time_slot = a.time_slot
           AND    ap.status    = 'confirmed'
       )
ORDER  BY a.time_slot;

-- Conflict-safe booking (no locking needed)
INSERT INTO appointments (user_id, doctor_id, date, time_slot, status)
VALUES ($1, $2, $3, $4, 'confirmed')
ON CONFLICT (doctor_id, date, time_slot) DO NOTHING
RETURNING appointment_id;
-- appointment_id IS NULL → slot already taken → agent returns failure response:
-- "Sorry, that slot is no longer available. Please choose another time."
```

### Done Condition ✓
- asyncpg pool initializes cleanly against `localhost:5433/hospital_db`
- `python main.py` → full voice booking flow writes to PostgreSQL
- Open slots are correctly derived (no stale `status` field)
- Double-booking is prevented by `ON CONFLICT DO NOTHING`
- Zero references to `appointments.json` or `availability.py`

---

## Phase 2 — LLM Integration (Classification + Generation)

**Goal:** Add a structured LLM layer. LLM handles unknown/FAQ queries. Booking logic is **never** passed to LLM.

### Files — Create
| File | Responsibility |
|------|---------------|
| `llm/__init__.py` | Package marker |
| `llm/classifier.py` | Rule-first intent detection; LLM fallback only for ambiguous input; returns `IntentResult(intent, confidence, entities)` |
| `llm/router.py` | Maps `IntentResult` → one of: `DB_LOOKUP`, `RAG_LOOKUP`, `DIRECT_RESPONSE`; booking intents always → `DB_LOOKUP`, never LLM |
| `llm/generator.py` | Builds minimal prompt from context; calls Groq `llama-3.1-8b-instant`; max 200 tokens; for FAQ/general queries only |

### Files — Modify
| File | Change |
|------|--------|
| `llm/groq_client.py` | Fix system prompt to "hospital assistant"; keep async wrapper |
| `hospital_agent/agent.py` | Add `LLM_FALLBACK` state; when input doesn't match booking rules → route through `llm.router` → `llm.generator` |
| `hospital_agent/state.py` | Add `LLM_FALLBACK = "llm_fallback"` state |

### Intent Routing Table

| User Input Type | Handler | LLM Used? |
|----------------|---------|-----------|
| Book / reschedule / cancel | State machine + DB | ❌ No |
| Doctor info / fee | DB query | ❌ No |
| FAQ / hospital info | RAG + Generator | ✅ Yes (Phase 3) |
| Ambiguous / unclear | Classifier → Generator | ✅ Yes |

### Done Condition ✓
- "What are the visiting hours?" → LLM generates response
- "Book a cardiologist" → state machine handles, no LLM call
- Token usage logged per request

---

## Phase 3 — RAG System (pgvector)

**Goal:** Add retrieval-augmented generation for FAQs, hospital info, and treatment descriptions.

### Files — Create
| File | Responsibility |
|------|---------------|
| `rag/__init__.py` | Package marker |
| `rag/embedder.py` | Async text → vector using `sentence-transformers` (`all-MiniLM-L6-v2`, local, free, ~384 dims); cached |
| `rag/vector_store.py` | pgvector CRUD: `upsert_chunk()` + `similarity_search()` using `<=>` cosine; table: `knowledge_chunks` |
| `rag/retriever.py` | Top-k retriever: embed query → vector search → return ranked snippets |
| `rag/ingest.py` | One-time script to embed + store hospital FAQs, doctor bios, treatment info |

### DB Addition (Phase 3)

```sql
CREATE TABLE knowledge_chunks (
    id         SERIAL PRIMARY KEY,
    content    TEXT NOT NULL,
    category   TEXT,               -- 'faq', 'doctor_bio', 'treatment'
    embedding  vector(384),        -- sentence-transformers dim
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_knowledge_embedding
    ON knowledge_chunks USING ivfflat (embedding vector_cosine_ops)
    WITH (lists = 50);
```

### RAG Flow

```
User query
    │
    ▼
rag/embedder.py   →  384-dim vector
    │
    ▼
rag/retriever.py  →  SELECT content FROM knowledge_chunks
                      ORDER BY embedding <=> $query_vec LIMIT 3
    │
    ▼
llm/generator.py  →  System: "Answer using only these facts:"
                       + top-3 snippets + user query
    │
    ▼
Final response
```

> **Embedding choice**: Using local `sentence-transformers` (no API key needed, ~100ms CPU). Can swap to OpenAI `text-embedding-3-small` if latency must drop below 50ms.

### Files — Modify
| File | Change |
|------|--------|
| `llm/router.py` | `RAG_LOOKUP` path now calls `rag.retriever` before `llm.generator` |
| `requirements.txt` | Add `sentence-transformers`, `pgvector` |

### Done Condition ✓
- `python rag/ingest.py` → knowledge chunks stored in pg
- "What is the consultation fee for cardiology?" → retriever finds relevant chunk → LLM answers
- Retrieval latency < 150ms

---

## Phase 4 — Conversation Logging + Latency Metrics

**Goal:** Track all latencies (STT, LLM, TTS, DB, total). Store every conversation turn in PostgreSQL.

### Files — Create
| File | Responsibility |
|------|---------------|
| `metrics/__init__.py` | Package marker |
| `metrics/tracker.py` | `LatencyTracker` async context manager; tracks named stages; accumulates into `MetricsBucket` |
| `metrics/logger.py` | Writes `Conversation` DB row + emits structured JSON to stdout |

### DB Addition (Phase 4)

```sql
CREATE TABLE conversations (
    id             SERIAL PRIMARY KEY,
    session_id     TEXT NOT NULL,
    user_id        INT REFERENCES users(user_id),   -- INT, matches users.user_id SERIAL
    user_input     TEXT,
    agent_response TEXT,
    stt_ms         INT,
    llm_ms         INT,
    tts_ms         INT,
    db_ms          INT,
    total_ms       INT,
    created_at     TIMESTAMP DEFAULT NOW()
);

CREATE INDEX idx_conversations_session ON conversations(session_id);
```

### Tracker Usage Pattern

```python
bucket = MetricsBucket()

async with LatencyTracker("stt", bucket):
    transcript = await stt.transcribe(audio)

async with LatencyTracker("llm", bucket):
    response = await generator.generate(prompt)

async with LatencyTracker("tts", bucket):
    audio_out = await tts.synthesize(response)

await metrics_logger.log(session_id, user_input, response, bucket)
```

### Latency Budget

| Stage | Target | Tracked |
|-------|--------|---------|
| STT | < 500ms | `stt_ms` |
| LLM | < 800ms | `llm_ms` |
| TTS | < 500ms | `tts_ms` |
| DB | < 50ms | `db_ms` |
| **Total** | **< 2000ms** | `total_ms` |

### Files — Modify
| File | Change |
|------|--------|
| `main.py` | Wrap each pipeline stage with `LatencyTracker`; call `metrics_logger.log()` after each turn |

### Done Condition ✓
- Every voice turn inserts a row into `conversations` with all latency columns filled
- `total_ms < 2000` for 95% of turns
- Structured JSON visible in stdout logs

---

## Phase 5 — JWT Auth + FastAPI Layer

**Goal:** Add user authentication and expose the system as a REST + WebSocket API.

### Files — Create
| File | Responsibility |
|------|---------------|
| `auth/__init__.py` | Package marker |
| `auth/auth_service.py` | `create_access_token(user_id)` → HS256 JWT (24h); `verify_token(token)` → payload or 401 |
| `auth/middleware.py` | `get_current_user` FastAPI dependency; `BearerTokenMiddleware` for WS sessions |
| `api/__init__.py` | Package marker |
| `api/routes.py` | All endpoint definitions (see table below) |
| `api/dependencies.py` | `get_db()`, `get_current_user()`, `get_metrics()` shared DI |
| `app.py` | FastAPI app with lifespan (creates DB tables on startup); mounts all routers |

### API Endpoints

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| POST | `/auth/login` | ❌ | contact + name → JWT |
| GET | `/doctor/availability` | ❌ | `?date=YYYY-MM-DD` → available slots |
| POST | `/appointment/book` | ✅ | Book a slot; returns `appointment_id` |
| GET | `/conversation` | ✅ | List session conversations |
| WS | `/voice` | ✅ | Full voice pipeline over WebSocket |

### Files — Modify
| File | Change |
|------|--------|
| `main.py` | Keep for CLI voice mode; sessions linked to `user_id` from JWT |
| `requirements.txt` | Add `fastapi`, `uvicorn[standard]`, `python-jose[cryptography]`, `passlib[bcrypt]` |
| `.env` | Add `JWT_SECRET`, `JWT_EXPIRE_HOURS=24` |

### Done Condition ✓
- `uvicorn app:app --reload` starts without errors
- `POST /auth/login` returns signed JWT
- `POST /appointment/book` (with JWT) creates row in PostgreSQL
- `GET /doctor/availability` returns live slots from DB
- `python main.py` (CLI voice mode) still works independently

---

## Execution Order

```
Phase 1 ──▶ Phase 2 ──▶ Phase 3 ──▶ Phase 4 ──▶ Phase 5
  DB           LLM          RAG        Metrics      API
foundation   layer        search      logging      + Auth
```

Each phase is independently testable before the next begins.

---

## Updated Requirements Summary

```
# Phase 1
asyncpg==0.29.*          # ONLY new dep — no ORM, no SQLAlchemy

# Phase 2
groq==0.x   (already present)

# Phase 3
sentence-transformers==3.x
pgvector==0.3.x

# Phase 4
(no new deps — uses existing asyncpg pool + stdlib)

# Phase 5
fastapi==0.115.x
uvicorn[standard]==0.x
python-jose[cryptography]==3.x
passlib[bcrypt]==1.7.x
```
