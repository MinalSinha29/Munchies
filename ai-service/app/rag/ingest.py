# ai-service/app/rag/ingest.py
# Run this whenever your menu or knowledge files change:
#     python -m app.rag.ingest
# It reads the menu from your Express backend (it must be running) and the text files in /knowledge,
# turns everything into chunks, embeds them, and saves a FAISS index in ai-service/data/.
import os
import sys
from pathlib import Path

import httpx

from .embedder import Embedder
from .knowledge import build_chunks, count_by_type
from .store import DATA_DIR, build_and_save

BACKEND_URL = os.getenv("BACKEND_URL", "http://127.0.0.1:5000").rstrip("/")
DEFAULT_KNOWLEDGE_DIR = Path(__file__).resolve().parents[3] / "knowledge"
KNOWLEDGE_DIR = Path(os.getenv("KNOWLEDGE_DIR", str(DEFAULT_KNOWLEDGE_DIR)))


def main() -> int:
    print(f"1) Reading menu from {BACKEND_URL}/api/restaurants ...")
    try:
        resp = httpx.get(f"{BACKEND_URL}/api/restaurants", timeout=15)
        resp.raise_for_status()
        restaurants = resp.json()
    except httpx.HTTPError as err:
        print(f"   Could not read the menu ({err}). Is the backend running (npm run dev)?")
        return 1

    if not restaurants or "itemId" not in (restaurants[0].get("menu") or [{}])[0]:
        print("   The menu has no item details yet. In the backend folder run: npm run seed")
        return 1

    print(f"2) Reading knowledge files from {KNOWLEDGE_DIR} ...")
    chunks = build_chunks(restaurants, KNOWLEDGE_DIR)
    counts = count_by_type(chunks)
    print(f"   {len(chunks)} chunks: {counts}")
    if "policy" not in counts and "faq" not in counts:
        print("   WARNING: no policy/faq chunks found. Check the knowledge folder path.")

    print("3) Embedding and building the FAISS index (first run downloads the embedding model) ...")
    meta = build_and_save(chunks, Embedder(), DATA_DIR)
    print(f"4) Saved to {DATA_DIR}  ->  {meta}")
    print("Done. Start/restart the service:  python -m uvicorn app.main:app --reload --port 8000")
    return 0


if __name__ == "__main__":
    sys.exit(main())
