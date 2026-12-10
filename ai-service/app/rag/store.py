# ai-service/app/rag/store.py
# Step 3 of RAG: store all chunk embeddings in a FAISS index and search it.
import json
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import List

import faiss
import numpy as np

DEFAULT_DATA_DIR = Path(__file__).resolve().parents[2] / "data"
DATA_DIR = Path(os.getenv("RAG_DATA_DIR", str(DEFAULT_DATA_DIR)))


@dataclass
class Hit:
    chunk: dict
    score: float  # cosine similarity: 1.0 = same meaning, near 0 = unrelated


def build_and_save(chunks: List[dict], embedder, data_dir: Path = DATA_DIR) -> dict:
    """Embed every chunk, build a FAISS index, and save both to disk."""
    if not chunks:
        raise ValueError("No chunks to index")
    vectors = embedder.encode([c["text"] for c in chunks])
    index = faiss.IndexFlatIP(vectors.shape[1])  # exact search by inner product
    index.add(vectors)

    data_dir.mkdir(parents=True, exist_ok=True)
    faiss.write_index(index, str(data_dir / "index.faiss"))
    meta = {
        "embed_model": embedder.model_name,
        "dim": int(vectors.shape[1]),
        "count": len(chunks),
        "built_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    (data_dir / "chunks.json").write_text(
        json.dumps({"meta": meta, "chunks": chunks}, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    return meta


def index_info(data_dir: Path = DATA_DIR):
    """Cheap check used by /health: is an index built, and how big?"""
    path = data_dir / "chunks.json"
    if not (path.exists() and (data_dir / "index.faiss").exists()):
        return None
    return json.loads(path.read_text(encoding="utf-8"))["meta"]


class Retriever:
    def __init__(self, embedder, index, chunks: List[dict]):
        self.embedder = embedder
        self.index = index
        self.chunks = chunks

    def search(self, query: str, k: int = 5) -> List[Hit]:
        vector = self.embedder.encode([query])
        scores, ids = self.index.search(vector, min(k, len(self.chunks)))
        return [
            Hit(chunk=self.chunks[i], score=float(s))
            for s, i in zip(scores[0], ids[0])
            if i != -1
        ]


def load_retriever(embedder, data_dir: Path = DATA_DIR) -> Retriever:
    path = data_dir / "chunks.json"
    if not (path.exists() and (data_dir / "index.faiss").exists()):
        raise FileNotFoundError("Knowledge index not built yet")
    saved = json.loads(path.read_text(encoding="utf-8"))
    if saved["meta"]["embed_model"] != embedder.model_name:
        raise ValueError(
            f"Index was built with {saved['meta']['embed_model']} but the service uses "
            f"{embedder.model_name}. Rebuild with: python -m app.rag.ingest"
        )
    index = faiss.read_index(str(data_dir / "index.faiss"))
    return Retriever(embedder, index, saved["chunks"])
