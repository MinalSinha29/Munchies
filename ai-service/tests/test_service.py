# Phase 2 tests, kept: Ollama connection handling and input checks.
import pytest
from fastapi.testclient import TestClient

from app import main
from app.rag import prompt
from app.rag.store import Retriever
from tests.fakes import FakeEmbedder

import faiss


def _tiny_retriever():
    emb = FakeEmbedder()
    chunks = [{"id": "dish:x", "type": "dish", "title": "Hello Pizza", "text": "Hello pizza at Test Cafe. Price: Rs 100."}]
    index = faiss.IndexFlatIP(emb.dim)
    index.add(emb.encode([c["text"] for c in chunks]))
    return Retriever(emb, index, chunks)


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(main, "get_retriever", _tiny_retriever)
    monkeypatch.setattr(main, "RAG_MIN_SCORE", 0.05)
    return TestClient(main.app)


@pytest.mark.parametrize("body", [
    {},
    {"message": ""},
    {"message": "x" * 501},
    {"message": "hi", "history": [{"role": "system", "content": "x"}]},
])
def test_chat_rejects_bad_input(client, body):
    assert client.post("/chat", json=body).status_code == 422


def test_chat_gives_clear_error_when_ollama_is_down(client, monkeypatch):
    monkeypatch.setattr(main, "OLLAMA_URL", "http://127.0.0.1:1")  # nothing listens here
    r = client.post("/chat", json={"message": "pizza at Test Cafe"})
    assert r.status_code == 503 and "Ollama" in r.json()["detail"]


def test_chat_keeps_history_order(client, monkeypatch):
    seen = {}

    async def fake_ollama(messages):
        seen["roles"] = [m["role"] for m in messages]
        return "ok"

    monkeypatch.setattr(main, "call_ollama", fake_ollama)
    client.post("/chat", json={
        "message": "Hello pizza price?",
        "history": [{"role": "user", "content": "hi there"}, {"role": "assistant", "content": "hello"}],
    })
    assert seen["roles"] == ["system", "user", "assistant", "user"]
