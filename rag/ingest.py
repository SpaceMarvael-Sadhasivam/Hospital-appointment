"""
rag/ingest.py
-------------
One-time script to populate the knowledge_chunks table.
Run: python -m rag.ingest
"""

import asyncio
import os
from dotenv import load_dotenv

from db.pool import init_pool, get_pool, close_pool
from rag.embedder import Embedder
from rag.vector_store import upsert_chunk

load_dotenv()

FAQ_DATA = [
    {
        "content": "CityCare Hospital is located at 123 Health Avenue, Central District. We have ample free parking available for patients and visitors in the basement level.",
        "category": "faq"
    },
    {
        "content": "Our general visiting hours are from 10:00 AM to 1:00 PM, and 4:00 PM to 7:00 PM daily. Intensive Care Unit (ICU) visiting hours are strictly limited to 11:00 AM to 12:00 PM and 5:00 PM to 6:00 PM.",
        "category": "faq"
    },
    {
        "content": "In case of emergency, our emergency room is open 24/7. You can call our emergency hotline at 911 or our direct ambulance service at 555-0199.",
        "category": "faq"
    },
    {
        "content": "We accept most major insurance providers including HealthCare Plus, SecureLife, and National Health. Please bring your physical insurance card during your visit.",
        "category": "faq"
    },
    {
        "content": "Dr. Kumar is our senior cardiologist with over 15 years of experience. His consultation fee is ₹800. He specializes in heart failure management and preventive cardiology.",
        "category": "doctor_bio"
    },
    {
        "content": "Dr. Mehta is a cardiologist with 8 years of experience. Her consultation fee is ₹600. She specializes in echocardiography and women's heart health.",
        "category": "doctor_bio"
    },
    {
        "content": "Dr. Sharma is a general physician with 12 years of experience. His consultation fee is ₹500. He handles routine checkups, diabetes management, and common infections.",
        "category": "doctor_bio"
    }
]

async def ingest():
    await init_pool()
    pool = get_pool()
    embedder = Embedder()
    
    print("Ingesting knowledge chunks...")
    for item in FAQ_DATA:
        vec = await embedder.embed(item["content"])
        chunk_id = await upsert_chunk(pool, item["content"], item["category"], vec)
        print(f"  Inserted chunk {chunk_id}: {item['content'][:40]}...")
        
    await close_pool()
    print("Ingestion complete.")

if __name__ == "__main__":
    asyncio.run(ingest())
