# Run with:  python -m pytest -q     (inside ai-service, venv active)
# These tests use a fake embedder, so they need no model download and no Ollama.
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import main
from app.rag import knowledge, prompt, store
from tests.fakes import FakeEmbedder

HERE = Path(__file__).resolve().parent
KNOWLEDGE_DIR = HERE.parents[1] / "knowledge"
RESTAURANTS = json.loads((HERE / "fixtures" / "restaurants.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def chunks():
    return knowledge.build_chunks(RESTAURANTS, KNOWLEDGE_DIR)


@pytest.fixture(scope="module")
def retriever(chunks, tmp_path_factory):
    folder = tmp_path_factory.mktemp("index")
    store.build_and_save(chunks, FakeEmbedder(), folder)
    return store.load_retriever(FakeEmbedder(), folder)


# ---------- chunking ----------
def test_chunks_cover_restaurants_dishes_and_text_files(chunks):
    counts = knowledge.count_by_type(chunks)
    assert counts["restaurant"] == 17
    assert counts["dish"] == 85
    assert counts["policy"] >= 6 and counts["faq"] >= 6
    assert len({c["id"] for c in chunks}) == len(chunks)  # ids are unique


def test_dish_chunk_contains_price_allergens_and_restaurant(chunks):
    c = next(c for c in chunks if c["id"] == "dish:dominos__margherita-pizza")
    assert "Domino's Pizza" in c["text"] and "Rs 250" in c["text"]
    assert "Allergens listed: gluten, dairy" in c["text"]
    assert "Vegetarian" in c["text"]


def test_readme_in_knowledge_folder_is_not_indexed(chunks):
    assert not any(c["id"].startswith("README") for c in chunks)


# ---------- index save / load ----------
def test_index_roundtrip_and_model_mismatch(chunks, tmp_path):
    meta = store.build_and_save(chunks, FakeEmbedder(), tmp_path)
    assert meta["count"] == len(chunks)
    assert store.index_info(tmp_path)["count"] == len(chunks)

    other = FakeEmbedder()
    other.model_name = "some-other-model"
    with pytest.raises(ValueError):
        store.load_retriever(other, tmp_path)


def test_missing_index_is_reported(tmp_path):
    assert store.index_info(tmp_path) is None
    with pytest.raises(FileNotFoundError):
        store.load_retriever(FakeEmbedder(), tmp_path)


# ---------- retrieval ----------
def test_retrieval_finds_the_right_dish(retriever):
    ids = [h.chunk["id"] for h in retriever.search("Does the Tandoori Paneer Pizza contain nuts?", k=3)]
    assert "dish:pizzahut__tandoori-paneer-pizza" in ids


def test_retrieval_finds_policy_text(retriever):
    types = [h.chunk["type"] for h in retriever.search("How long do refunds take?", k=3)]
    assert "policy" in types or "faq" in types


def test_retrieval_finds_restaurant_chunks(retriever):
    hits = retriever.search("What does Subway have?", k=5)
    assert sum("Subway" in h.chunk["text"] for h in hits) >= 3


# ---------- prompt helpers ----------
def test_greeting_detection():
    assert prompt.is_greeting("hi") and prompt.is_greeting("Hello!") and prompt.is_greeting("thanks")
    assert not prompt.is_greeting("hi, is the pizza veg?")


def test_follow_up_questions_reuse_previous_question():
    history = [{"role": "user", "content": "Tell me about Tandoori Paneer Pizza"},
               {"role": "assistant", "content": "It is a pizza."}]
    assert "Tandoori Paneer Pizza" in prompt.retrieval_query("is it spicy?", history)
    assert prompt.retrieval_query("What vegetarian starters does Domino's have today please", history).startswith("What vegetarian")


def test_prompt_contains_rules_and_context(retriever):
    hits = retriever.search("Margherita Pizza", k=2)
    msgs = prompt.build_messages("Is it veg?", [], hits)
    assert msgs[0]["role"] == "system" and "ONLY" in msgs[0]["content"]
    assert "not listed" in msgs[0]["content"]
    assert msgs[-1]["content"].startswith("CONTEXT:") and "QUESTION: Is it veg?" in msgs[-1]["content"]


# ---------- the /chat endpoint ----------
@pytest.fixture
def client(retriever, monkeypatch):
    monkeypatch.setattr(main, "get_retriever", lambda: retriever)
    monkeypatch.setattr(main, "RAG_MIN_SCORE", 0.10)  # the fake embedder scores lower than the real one
    return TestClient(main.app)


def test_grounded_answer_sends_context_and_returns_sources(client, monkeypatch):
    seen = {}

    async def fake_ollama(messages):
        seen["prompt"] = messages[-1]["content"]
        return "Tandoori Paneer Pizza at Pizza Hut lists gluten and dairy; nuts are not listed."

    monkeypatch.setattr(main, "call_ollama", fake_ollama)
    r = client.post("/chat", json={"message": "Does the Tandoori Paneer Pizza contain nuts?"})
    body = r.json()
    assert r.status_code == 200 and body["grounded"] is True
    assert "Allergens listed: gluten, dairy" in seen["prompt"]
    assert any(s["id"] == "dish:pizzahut__tandoori-paneer-pizza" for s in body["sources"])


def test_unknown_topic_never_reaches_the_model(client, monkeypatch):
    async def must_not_run(messages):
        raise AssertionError("The model must not be called when nothing relevant was found")

    monkeypatch.setattr(main, "call_ollama", must_not_run)
    body = client.post("/chat", json={"message": "Who won the cricket world cup?"}).json()
    assert body["grounded"] is False and body["reply"] == prompt.NO_INFO_REPLY and body["sources"] == []


def test_greeting_does_not_call_the_model(client, monkeypatch):
    async def must_not_run(messages):
        raise AssertionError("no model call for greetings")

    monkeypatch.setattr(main, "call_ollama", must_not_run)
    body = client.post("/chat", json={"message": "hello"}).json()
    assert body["reply"] == prompt.GREETING_REPLY


def test_chat_explains_how_to_fix_a_missing_index(monkeypatch, tmp_path):
    monkeypatch.setattr(main, "_retriever", None)
    monkeypatch.setattr(main, "DATA_DIR", tmp_path)
    monkeypatch.setattr(main, "load_retriever", lambda emb, d: (_ for _ in ()).throw(FileNotFoundError()))
    r = TestClient(main.app).post("/chat", json={"message": "What is on the menu?"})
    assert r.status_code == 503 and "app.rag.ingest" in r.json()["detail"]


def test_search_endpoint_shows_scores(client):
    body = client.get("/search", params={"q": "Margherita Pizza", "k": 3}).json()
    assert len(body["results"]) == 3 and "score" in body["results"][0] and "used" in body["results"][0]


def test_health_reports_index_state(monkeypatch, tmp_path):
    monkeypatch.setattr(main, "OLLAMA_URL", "http://127.0.0.1:1")
    monkeypatch.setattr(main, "DATA_DIR", tmp_path)
    body = TestClient(main.app).get("/health").json()
    assert body["index_ready"] is False and body["status"] == "degraded" and body["chunks"] == 0
