# NEXUS

**Enterprise RAG Knowledge Intelligence & Document Intelligence Platform**

Search documents by meaning and trace each answer to a passage. The default experience runs locally with a CPU and no paid API key. A reader can search the shared library. An administrator can also index and remove documents.

![NEXUS answering a question with a PDF page reference](docs/answer.png)

## Quick start

Install Docker with Compose v2 or later, Git, curl, OpenSSL and shasum. Use a POSIX shell such as macOS Terminal or WSL. Allow several GB for the initial image build. The first run downloads packages and an English [MiniLM model](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2).

```sh
git clone https://github.com/KartikThakran/nexus-enterprise-rag.git
cd nexus-enterprise-rag
sh setup.sh
docker compose up -d --build --wait
docker compose exec -T api python load_samples.py
```

Open [the dashboard](http://127.0.0.1:8501) and enter the value of `ADMIN_KEY` from the local hidden file `.env`. On macOS, copy it to your clipboard with `sed -n 's/^ADMIN_KEY=//p' .env | tr -d '\n' | pbcopy`. Keep that value private. Use `READER_KEY` for read-only access.

1. Ask **How long are audit logs retained?** The synthetic security handbook puts the answer on page 2.
2. Try **What is the capital of Brazil?** with just the examples loaded. Expect a refusal.
3. Select **Library**, upload a text PDF, DOCX, UTF-8 TXT or Markdown file, and assign a collection. Filter by that collection or by document in **Ask & search**. Use **Search** for ranked passages without an answer.
4. To remove a document, expand its library entry, confirm removal and select **Delete document**.

![Library and upload controls](docs/library.png)

Use `docker compose logs api` for diagnostics and `docker compose stop` to stop services. PostgreSQL persists in a named volume. Keep the original database password when restarting that volume. Setup preserves an existing .env. For manual configuration see [.env.example](.env.example) and supply independent high-entropy keys of at least 24 characters.

## Architecture

```mermaid
flowchart LR
    U[Streamlit] -->|X-API-Key| A[FastAPI]
    A -->|Upload| P[Page extraction and sentence packing]
    P --> E[MiniLM embeddings]
    A -->|Question| E
    E --> D[(PostgreSQL + pgvector)]
    D -->|Filtered top k| R[Sentence reranking and evidence checks]
    R -. Optional quote selection .-> O[OpenAI]
    O -. Index only .-> C[Citation builder]
    R --> C
    C -->|Quote or refusal| A
```

- **Ingestion** uses pypdf and python-docx, including body tables. PDF pages start at 1. Other formats use chunk numbers because pagination varies. Sentences and lines are packed within a 180-token budget. Oversized lines split at token offsets. Inserts commit together. Duplicate filenames in one collection return HTTP 409. Deletion cascades to embeddings.
- **Retrieval** uses normalized 384-dimensional Sentence Transformers vectors and exact cosine ranking over filtered rows. Similarity is a ranking signal, not calibrated confidence. Exact search suits a small library.
- **Answers** quote a single retrieved sentence. The local selector ranks sentence embeddings and requires matching content words and checks for causal or duration cues where applicable. If evidence is insufficient it abstains. This heuristic can miss paraphrases or select a related sentence that fails to answer a question. Verify the cited text, especially for negation, ambiguous entities or conflicting documents. Multi-document synthesis and OCR are outside this MVP.
- **Optional OpenAI mode** sends the question and up to five eligible quotes to Chat Completions. Set `OPENAI_API_KEY` and optionally `OPENAI_MODEL` in .env and run `docker compose up -d --wait`. A valid selection produces a server-rendered quote. A negative selection refuses. Provider errors fall back to local ranking. Leave the key unset for private local inference. External processing may incur charges.

## HTTP API

[Swagger UI](http://127.0.0.1:8000/docs) provides interactive schemas. Send `X-API-Key` on every data request.

| Method and path | Access | Contract |
| --- | --- | --- |
| GET /health | Public | API readiness and database connectivity |
| GET /documents | Reader | Role, IDs, names, collections, dates and chunk counts |
| POST /documents | Admin | Multipart file and optional collection, default General |
| DELETE /documents/{id} | Admin | Remove document and chunks |
| POST /search | Reader | Ranked passages with text, source, page, chunk and relevance |
| POST /ask | Reader | Answer, supported flag, mode, citations and passages |

```sh
set -a
. ./.env
set +a
curl -fsS http://127.0.0.1:8000/documents \
  -H "X-API-Key: $ADMIN_KEY" -F file=@samples/security.pdf -F collection=Handbooks
curl -fsS http://127.0.0.1:8000/ask \
  -H "X-API-Key: $READER_KEY" -H 'Content-Type: application/json' \
  -d '{"question":"How long are audit logs retained?","collection":"Handbooks","limit":3}'
```

Both query endpoints accept a required question (1–500 characters), optional exact collection and document_id filters, and limit (1–10, default 5). Missing or invalid credentials return 401, insufficient privilege 403, unknown deletion 404, oversized files 413 and invalid input 422.

## Verification

```sh
docker compose run --rm -e OPENAI_API_KEY= api python -m pytest -q -p no:cacheprovider
```

Tests use the actual model and PostgreSQL with unique temporary collections and clean up their own documents. The [evaluation set](evaluation/questions.json) checks four supported answers and six refusals on synthetic data. Provider behavior uses mocks. GitHub Actions builds the image, runs tests and checks startup.

## Operating boundaries

This single-workspace MVP binds to loopback. Both roles can read every collection. Collection filters do not enforce authorization. The database uses the container bootstrap account. Uploaded originals are discarded after parsing. Extracted text, metadata and embeddings persist in PostgreSQL. Limits are 10 MiB per file, 200 PDF pages, 40 MB expanded DOCX, 500,000 extracted characters and 1,500 chunks. Use trusted files. Before exposing the service publicly, add TLS, identity and tenant isolation, least-privilege database roles, request limits before multipart parsing, isolated parser workers, backups and dependency review.

[MIT license](LICENSE)
