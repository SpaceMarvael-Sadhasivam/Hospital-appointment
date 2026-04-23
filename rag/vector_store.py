"""
rag/vector_store.py
-------------------
pgvector CRUD operations.
"""

import asyncpg
from typing import List, Dict, Any

async def upsert_chunk(
    pool: asyncpg.Pool,
    content: str,
    category: str,
    embedding: List[float]
) -> int:
    """Insert a knowledge chunk with its embedding."""
    # Using pgvector, we can cast the array of floats to a vector
    # asyncpg passes Python lists as Postgres arrays, which pgvector can cast automatically if parameterized correctly
    query = """
        INSERT INTO knowledge_chunks (content, category, embedding)
        VALUES ($1, $2, $3::vector)
        RETURNING id
    """
    # asyncpg handles the list of floats mapping to PostgreSQL array, which pgvector handles via the ::vector cast
    chunk_id = await pool.fetchval(query, content, category, str(embedding))
    return chunk_id

async def similarity_search(
    pool: asyncpg.Pool,
    query_embedding: List[float],
    limit: int = 3
) -> List[Dict[str, Any]]:
    """
    Search for closest chunks using cosine distance (<=>).
    """
    query = """
        SELECT id, content, category, 1 - (embedding <=> $1::vector) AS similarity
        FROM knowledge_chunks
        ORDER BY embedding <=> $1::vector
        LIMIT $2
    """
    rows = await pool.fetch(query, str(query_embedding), limit)
    return [dict(r) for r in rows]
