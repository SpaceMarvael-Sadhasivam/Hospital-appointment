"""
metrics/logger.py
-----------------
Logs conversation to PostgreSQL and emits structured JSON.
"""

import json
import logging
import asyncpg
from typing import Optional
from metrics.tracker import MetricsBucket

logger = logging.getLogger(__name__)

async def log_conversation(
    pool: asyncpg.Pool,
    session_id: str,
    user_id: Optional[int],
    user_input: str,
    agent_response: str,
    bucket: MetricsBucket,
    total_ms: float
):
    """
    Log conversation turn to the DB.
    """
    stt_ms = int(bucket.latencies.get("stt", 0))
    llm_ms = int(bucket.latencies.get("llm", 0))
    tts_ms = int(bucket.latencies.get("tts", 0))
    db_ms = int(bucket.latencies.get("db", 0))
    tot_ms = int(total_ms)

    # Print structured JSON log to stdout
    log_data = {
        "event": "conversation_turn",
        "session_id": session_id,
        "stt_ms": stt_ms,
        "llm_ms": llm_ms,
        "tts_ms": tts_ms,
        "db_ms": db_ms,
        "total_ms": tot_ms
    }
    print(f"[METRICS] {json.dumps(log_data)}")

    # Insert into database
    query = """
        INSERT INTO conversations (
            session_id, user_id, user_input, agent_response,
            stt_ms, llm_ms, tts_ms, db_ms, total_ms
        ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
    """
    try:
        await pool.execute(
            query,
            session_id,
            user_id,
            user_input,
            agent_response,
            stt_ms,
            llm_ms,
            tts_ms,
            db_ms,
            tot_ms
        )
    except Exception as e:
        logger.error(f"Failed to log conversation to DB: {e}")
