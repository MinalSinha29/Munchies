# Tests for:  python -m app.rag.ingest
import json
from pathlib import Path

import httpx

from app.rag import ingest, store
from tests.fakes import FakeEmbedder

HERE = Path(__file__).resolve().parent
RESTAURANTS = json.loads((HERE / "fixtures" / "restaurants.json").read_text(encoding="utf-8"))


class FakeResponse:
    def __init__(self, data):
        self._data = data

    def raise_for_status(self):
        pass

    def json(self):
        return self._data


def test_ingest_builds_and_saves_an_index(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(ingest.httpx, "get", lambda url, timeout: FakeResponse(RESTAURANTS))
    monkeypatch.setattr(ingest, "Embedder", FakeEmbedder)
    monkeypatch.setattr(ingest, "DATA_DIR", tmp_path)
    monkeypatch.setattr(ingest, "KNOWLEDGE_DIR", HERE.parents[1] / "knowledge")
    assert ingest.main() == 0
    assert store.index_info(tmp_path)["count"] > 100
    assert "chunks" in capsys.readouterr().out


def test_ingest_explains_when_backend_is_off(monkeypatch, capsys):
    def boom(url, timeout):
        raise httpx.ConnectError("refused")

    monkeypatch.setattr(ingest.httpx, "get", boom)
    assert ingest.main() == 1
    assert "npm run dev" in capsys.readouterr().out


def test_ingest_explains_when_menu_has_no_item_ids(monkeypatch, capsys):
    old_menu = [{"id": "x", "name": "X", "menu": [{"name": "Dish", "price": 10}]}]
    monkeypatch.setattr(ingest.httpx, "get", lambda url, timeout: FakeResponse(old_menu))
    assert ingest.main() == 1
    assert "npm run seed" in capsys.readouterr().out
