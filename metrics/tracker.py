"""
metrics/tracker.py
------------------
Latency tracker for tracking STT, LLM, TTS, DB times.
"""

import time
from typing import Dict, Optional

class MetricsBucket:
    def __init__(self):
        self.latencies: Dict[str, float] = {}

    def add(self, stage: str, ms: float):
        if stage not in self.latencies:
            self.latencies[stage] = 0.0
        self.latencies[stage] += ms

class LatencyTracker:
    """Async context manager for tracking latency of a code block."""
    def __init__(self, stage: str, bucket: Optional[MetricsBucket]):
        self.stage = stage
        self.bucket = bucket
        self.start_time = 0.0

    async def __aenter__(self):
        self.start_time = time.perf_counter()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        duration_ms = (time.perf_counter() - self.start_time) * 1000
        if self.bucket:
            self.bucket.add(self.stage, duration_ms)
