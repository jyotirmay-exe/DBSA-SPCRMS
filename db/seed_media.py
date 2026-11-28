"""
seed_media.py — wipe all multimodal data (medical_image + ecg_audio_record).

No rows inserted. Upload media live via the app after running this.

Usage:
  DATABASE_URL="postgresql://..." python seed_media.py

Requires: asyncpg, python-dotenv
"""

import asyncio
import os
import sys

import asyncpg
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.environ.get("DATABASE_URL")
if not DATABASE_URL:
    sys.exit("DATABASE_URL not set.")


async def reset():
    conn = await asyncpg.connect(DATABASE_URL)
    try:
        deleted_img = await conn.execute("DELETE FROM medical_image")
        deleted_ecg = await conn.execute("DELETE FROM ecg_audio_record")
        print(f"  cleared medical_image ({deleted_img})")
        print(f"  cleared ecg_audio_record ({deleted_ecg})")
        print("Done. Upload media live via the app.")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(reset())
