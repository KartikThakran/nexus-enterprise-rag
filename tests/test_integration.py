import json
import os
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from nexus.api import app
from nexus import store


@pytest.fixture(scope="module")
def library():
    collection = uuid4().hex
    ids = {}
    with TestClient(app, headers={"X-API-Key": os.environ["ADMIN_KEY"]}) as client:
        try:
            for path in sorted(Path("samples").glob("*")):
                response = client.post("/documents", files={"file": (path.name, path.read_bytes())},
                                       data={"collection": collection})
                assert response.status_code == 201, response.text
                ids[path.name] = response.json()["id"]
            yield client, collection, ids
        finally:
            for doc_id in ids.values():
                assert client.delete(f"/documents/{doc_id}").status_code == 200
            with store.connect() as db:
                assert not db.execute("SELECT 1 FROM passages WHERE document_id=ANY(%s)",
                                      (list(ids.values()),)).fetchone()


@pytest.mark.parametrize("case", json.loads(Path("evaluation/questions.json").read_text()))
def test_evaluation(library, case):
    client, collection, _ = library
    r = client.post("/ask", json=dict(question=case["question"], collection=collection))
    assert r.status_code == 200
    data = r.json()
    if not case["source"]:
        assert not data["supported"] and not data["citations"]
        return
    assert data["supported"], data
    citation = data["citations"][0]
    assert citation["name"] == case["source"]
    assert citation["page"] == case.get("page")
    assert case["contains"] in citation["quote"]
    assert any(citation["quote"] in p["content"] for p in data["passages"])


def test_permissions_and_filters(library):
    client, collection, ids = library
    reader = {"X-API-Key": os.environ["READER_KEY"]}
    assert client.get("/documents", headers={"X-API-Key": ""}).status_code == 401
    doc_id = ids["security.pdf"]
    assert client.delete(f"/documents/{doc_id}", headers=reader).status_code == 403
    query = dict(question="audit log retention", collection=collection, document_id=doc_id)
    hits = client.post("/search", json=query, headers=reader).json()["passages"]
    assert hits[0]["page"] == 2
    assert {h["document_id"] for h in hits} == {doc_id}
    query["collection"] += "-missing"
    assert not client.post("/ask", json=query).json()["supported"]


def test_invalid_and_duplicate(library):
    client, collection, _ = library
    for name, data, status in [("bad.pdf", b"bad", 422), ("empty.txt", b" ", 422),
                               ("support.txt", b"different content", 409)]:
        assert client.post("/documents", files={"file": (name, data)},
                           data={"collection": collection}).status_code == status
