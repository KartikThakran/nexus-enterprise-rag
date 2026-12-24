import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Lock
from typing import Annotated

import psycopg
from fastapi import Depends, FastAPI, Form, HTTPException, Security, UploadFile
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, ConfigDict, Field
from sentence_transformers import SentenceTransformer

from . import store
from .answers import answer
from .documents import chunks, extract

lock = Lock()
keys = {role: os.environ[role.upper() + "_KEY"] for role in ("admin", "reader")}
if len(set(keys.values())) != 2 or any(len(v) < 24 for v in keys.values()):
    raise RuntimeError("Use distinct API keys of at least 24 characters")


@asynccontextmanager
async def lifespan(app):
    store.initialize()
    app.state.encoder = SentenceTransformer(".model", device="cpu")
    yield


app = FastAPI(title="NEXUS", lifespan=lifespan)
header = APIKeyHeader(name="X-API-Key", auto_error=False)


def role(key: str = Security(header)):
    for name, value in keys.items():
        if secrets.compare_digest((key or "").encode(), value.encode()):
            return name
    raise HTTPException(401, "Invalid access key")


def admin(access=Depends(role)):
    if access != "admin":
        raise HTTPException(403, "Administrator access required")


def encode(texts):
    with lock:
        return app.state.encoder.encode(texts, normalize_embeddings=True, show_progress_bar=False)


Collection = Annotated[str, Field(min_length=1, max_length=60, pattern=r"^[\w .-]+$")]


class Query(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    question: str = Field(min_length=1, max_length=500)
    collection: Collection | None = None
    document_id: int | None = Field(None, gt=0, le=2**63-1)
    limit: int = Field(5, ge=1, le=10)


@app.get("/health")
def health():
    with store.connect() as db:
        db.execute("SELECT 1")
    return {"status": "ready"}


@app.get("/documents")
def documents(access=Depends(role)):
    with store.connect() as db:
        rows = db.execute("""SELECT d.*, count(*) AS chunks FROM documents d
            JOIN passages p ON d.id=p.document_id GROUP BY d.id ORDER BY id DESC""").fetchall()
    return {"role": access, "documents": rows}


@app.post("/documents", status_code=201, dependencies=[Depends(admin)])
def upload(file: UploadFile, collection: str = Form("General", pattern=r"^[\w .-]{1,60}$")):
    name = Path(file.filename or "").name
    if not collection.strip() or not name.isprintable() or len(name) > 180:
        raise HTTPException(422, "Invalid filename or collection")
    data = file.file.read(10_485_761)
    if len(data) > 10_485_760:
        raise HTTPException(413, "Maximum upload is 10 MiB")
    try:
        pages = extract(data, Path(name).suffix[1:].lower())
        parts = list(chunks(pages, app.state.encoder.tokenizer))
    except Exception:
        raise HTTPException(422, "Unreadable, oversized or unsupported document") from None
    if not parts or len(parts) > 1500:
        raise HTTPException(422, "Expected 1–1500 text chunks. Scans require OCR first.")
    embeddings = encode([content for _, content in parts])
    try:
        return store.save(name, collection.strip(), parts, embeddings)
    except psycopg.errors.UniqueViolation:
        raise HTTPException(409, "Name already exists in this collection") from None


@app.delete("/documents/{doc_id}", dependencies=[Depends(admin)])
def delete(doc_id: int):
    with store.connect() as db:
        if not db.execute("DELETE FROM documents WHERE id=%s", (doc_id,)).rowcount:
            raise HTTPException(404, "Document not found")
    return {"deleted": doc_id}


@app.post("/search", dependencies=[Depends(role)])
def search(query: Query):
    return {"passages": store.search(encode([query.question])[0], query)}


@app.post("/ask", dependencies=[Depends(role)])
def ask(query: Query):
    vector = encode([query.question])[0]
    return answer(query.question, vector, store.search(vector, query), encode)
