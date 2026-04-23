"""
db/setup_db.py
--------------
Initializes the database by executing schema.sql.
Run this script to set up the database from scratch.

Run: python -m db.setup_db
"""

import asyncio
import os
from dotenv import load_dotenv
import asyncpg

load_dotenv()

async def setup():
    dsn = os.getenv("DATABASE_URL")
    if not dsn:
        raise ValueError("DATABASE_URL not found in .env")

    print("[setup_db] Connecting to database...")
    conn = await asyncpg.connect(dsn)
    
    schema_path = os.path.join(os.path.dirname(__file__), "schema.sql")
    if not os.path.exists(schema_path):
        raise FileNotFoundError(f"Schema file not found at {schema_path}")

    with open(schema_path, "r", encoding="utf-8") as f:
        sql = f.read()

    print("[setup_db] Executing schema.sql...")
    try:
        await conn.execute(sql)
        print("[setup_db] Database schema applied successfully!")
    except Exception as e:
        print(f"[setup_db] Error applying schema: {e}")
    finally:
        await conn.close()

if __name__ == "__main__":
    asyncio.run(setup())
