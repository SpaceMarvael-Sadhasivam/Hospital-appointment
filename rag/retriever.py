"""
rag/retriever.py
----------------
High-level retrieval pipeline: Embeds query, searches PG.
"""

import asyncpg
from typing import List
from rag.embedder import Embedder
from rag.vector_store import similarity_search

class Retriever:
    def __init__(self, embedder: Embedder, pool: asyncpg.Pool):
        self.embedder = embedder
        self.pool = pool

    async def retrieve(self, query: str, limit: int = 3) -> List[str]:
        """
        Embed the query and retrieve top-k snippets.
        """
        query_vec = await self.embedder.embed(query)
        results = await similarity_search(self.pool, query_vec, limit)
        return [r["content"] for r in results]
