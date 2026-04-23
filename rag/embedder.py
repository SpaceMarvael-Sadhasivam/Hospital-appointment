"""
rag/embedder.py
---------------
Local sentence-transformers embedding.

Uses 'all-MiniLM-L6-v2' (384 dimensions).
Thread-executor wrapped for async compatibility.
"""

import asyncio
from typing import List
from sentence_transformers import SentenceTransformer


class Embedder:
    def __init__(self, model_name: str = "all-MiniLM-L6-v2"):
        self.model = SentenceTransformer(model_name)

    async def embed(self, text: str) -> List[float]:
        """Async wrapper around local embedding."""
        loop = asyncio.get_event_loop()
        # model.encode returns a numpy array, convert to list of floats
        vector = await loop.run_in_executor(None, self.model.encode, text)
        return vector.tolist()

    async def embed_batch(self, texts: List[str]) -> List[List[float]]:
        loop = asyncio.get_event_loop()
        vectors = await loop.run_in_executor(None, self.model.encode, texts)
        return vectors.tolist()
