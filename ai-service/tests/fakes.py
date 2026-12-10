# A tiny stand-in for the real embedding model, so tests run fast and offline.
# It turns words into numbers by hashing, so texts that share words get similar vectors.
import re
import zlib
from typing import List

import numpy as np

STOP = {"the", "a", "an", "is", "are", "does", "do", "what", "which", "how", "i", "you", "me", "my",
        "it", "of", "to", "in", "at", "for", "and", "or", "have", "has", "with", "any", "some", "can"}


class FakeEmbedder:
    model_name = "fake-hashing-embedder"

    def __init__(self, dim: int = 512):
        self.dim = dim

    def encode(self, texts: List[str]) -> np.ndarray:
        out = np.zeros((len(texts), self.dim), dtype="float32")
        for row, text in enumerate(texts):
            for word in re.findall(r"[a-z0-9]+", text.lower()):
                if word in STOP:
                    continue
                if len(word) > 3 and word.endswith("s"):
                    word = word[:-1]
                out[row, zlib.crc32(word.encode()) % self.dim] += 1.0
            norm = np.linalg.norm(out[row])
            if norm > 0:
                out[row] /= norm
        return out
