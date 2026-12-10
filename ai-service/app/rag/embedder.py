# ai-service/app/rag/embedder.py
# Step 2 of RAG: turn text into numbers ("embeddings") so computers can compare meaning.
# Texts with similar meaning get similar numbers, even if they use different words.
import os
from typing import List

import numpy as np

EMBED_MODEL = os.getenv("EMBED_MODEL", "sentence-transformers/all-MiniLM-L6-v2")


class Embedder:
    """Wraps a Sentence Transformers model. Loaded only when first needed."""

    def __init__(self, model_name: str = EMBED_MODEL):
        self.model_name = model_name
        self._model = None

    def _load(self):
        if self._model is None:
            # Imported here so tests and /health do not need to load the heavy library
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self.model_name)
        return self._model

    def encode(self, texts: List[str]) -> np.ndarray:
        vectors = self._load().encode(
            texts,
            normalize_embeddings=True,  # length 1, so "dot product" = cosine similarity
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return np.asarray(vectors, dtype="float32")
