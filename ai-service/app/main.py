# ai-service/app/main.py
# Phase 3: the assistant now answers using RAG (retrieval-augmented generation).
#   question -> embed -> FAISS finds the best chunks -> LLM answers using ONLY those chunks.
import os
import time
from typing import List, Literal, Optional

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from .rag.embedder import Embedder
from .rag.prompt import GREETING_REPLY, NO_INFO_REPLY, build_messages, is_greeting, retrieval_query
from .rag.store import DATA_DIR, Retriever, index_info, load_retriever

load_dotenv()

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2:3b")
REQUEST_TIMEOUT = float(os.getenv("OLLAMA_TIMEOUT_SECONDS", "180"))
RAG_TOP_K = int(os.getenv("RAG_TOP_K", "5"))
# A chunk must be at least this similar (0 to 1) to the question to be used.
RAG_MIN_SCORE = float(os.getenv("RAG_MIN_SCORE", "0.30"))

app = FastAPI(title="Munchies AI Service", version="0.3.0")


# ---------- request / response shapes ----------
class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=2000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=500)
    history: List[ChatMessage] = Field(default_factory=list, max_length=10)


class Source(BaseModel):
    id: str
    title: str
    score: float


class ChatResponse(BaseModel):
    reply: str
    model: str
    latency_ms: int
    grounded: bool = False          # True only when the answer used retrieved menu/policy text
    sources: List[Source] = Field(default_factory=list)


# ---------- the retriever (loaded once, then reused) ----------
_embedder = Embedder()
_retriever: Optional[Retriever] = None


def get_retriever() -> Retriever:
    global _retriever
    if _retriever is None:
        try:
            _retriever = load_retriever(_embedder, DATA_DIR)
        except FileNotFoundError:
            raise HTTPException(
                status_code=503,
                detail="The knowledge index is not built yet. Run: python -m app.rag.ingest",
            )
        except ValueError as err:
            raise HTTPException(status_code=503, detail=str(err))
    return _retriever


# ---------- talking to Ollama ----------
async def call_ollama(messages: list) -> str:
    """Send the conversation to Ollama and return the reply text."""
    payload = {
        "model": OLLAMA_MODEL,
        "messages": messages,
        "stream": False,
        "keep_alive": "10m",  # keep the model in memory between questions
        "options": {"temperature": 0.1},
    }
    try:
        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
            resp = await client.post(f"{OLLAMA_URL}/api/chat", json=payload)
            resp.raise_for_status()
            return resp.json()["message"]["content"].strip()
    except httpx.ConnectError:
        raise HTTPException(
            status_code=503,
            detail="Cannot reach Ollama. Is it running? Try: ollama list",
        )
    except httpx.TimeoutException:
        raise HTTPException(
            status_code=504,
            detail="The model took too long to answer. Close other apps or try a smaller model.",
        )
    except httpx.HTTPStatusError as err:
        if err.response.status_code == 404:
            raise HTTPException(
                status_code=503,
                detail=f"Model '{OLLAMA_MODEL}' is not downloaded. Run: ollama pull {OLLAMA_MODEL}",
            )
        raise HTTPException(status_code=502, detail="Ollama returned an error.")


# ---------- endpoints ----------
@app.get("/health")
async def health():
    """Is the service up, can it see Ollama and the model, and is the knowledge index built?"""
    info = index_info(DATA_DIR)
    result = {
        "status": "ok",
        "ollama": False,
        "model": OLLAMA_MODEL,
        "model_available": False,
        "index_ready": info is not None,
        "chunks": info["count"] if info else 0,
    }
    try:
        async with httpx.AsyncClient(timeout=3) as client:
            resp = await client.get(f"{OLLAMA_URL}/api/tags")
            resp.raise_for_status()
            names = [m.get("name", "") for m in resp.json().get("models", [])]
        result["ollama"] = True
        result["model_available"] = any(
            n == OLLAMA_MODEL or n.split(":")[0] == OLLAMA_MODEL for n in names
        )
    except httpx.HTTPError:
        result["status"] = "degraded"
    if not result["index_ready"]:
        result["status"] = "degraded"
    return result


@app.get("/search")
async def search(q: str, k: int = RAG_TOP_K):
    """Debug helper: see what the retriever finds for a question, with scores (no LLM involved)."""
    retriever = get_retriever()
    hits = await run_in_threadpool(retriever.search, q, k)
    return {
        "query": q,
        "min_score": RAG_MIN_SCORE,
        "results": [
            {"id": h.chunk["id"], "title": h.chunk["title"], "score": round(h.score, 3),
             "used": h.score >= RAG_MIN_SCORE, "text": h.chunk["text"]}
            for h in hits
        ],
    }


@app.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    start = time.perf_counter()
    history = [m.model_dump() for m in req.history]

    def done(reply, grounded=False, sources=None):
        return ChatResponse(
            reply=reply,
            model=OLLAMA_MODEL,
            latency_ms=int((time.perf_counter() - start) * 1000),
            grounded=grounded,
            sources=sources or [],
        )

    # Small talk does not need retrieval or the model
    if is_greeting(req.message):
        return done(GREETING_REPLY)

    retriever = get_retriever()
    query = retrieval_query(req.message, history)
    hits = await run_in_threadpool(retriever.search, query, RAG_TOP_K)
    good = [h for h in hits if h.score >= RAG_MIN_SCORE]

    # Nothing relevant found -> do NOT ask the model (it would guess). Say we don't know.
    if not good:
        return done(NO_INFO_REPLY)

    reply = await call_ollama(build_messages(req.message, history, good))
    sources = [Source(id=h.chunk["id"], title=h.chunk["title"], score=round(h.score, 3)) for h in good]
    return done(reply, grounded=True, sources=sources)
