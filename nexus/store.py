import psycopg
from psycopg.rows import dict_row


def connect():
    return psycopg.connect(row_factory=dict_row, connect_timeout=5)


def initialize():
    with connect() as db:
        # Serialize first-run DDL across API processes and test clients.
        db.execute("SELECT pg_advisory_xact_lock(73192045)")
        db.execute("""
            CREATE EXTENSION IF NOT EXISTS vector;
            CREATE TABLE IF NOT EXISTS documents (
                id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                name text NOT NULL, collection text NOT NULL,
                created_at timestamptz NOT NULL DEFAULT now(),
                UNIQUE (collection, name)
            );
            CREATE TABLE IF NOT EXISTS passages (
                document_id bigint REFERENCES documents ON DELETE CASCADE,
                chunk integer NOT NULL, page integer, content text NOT NULL,
                embedding vector(384) NOT NULL,
                PRIMARY KEY (document_id, chunk)
            );
        """)


def save(name, collection, parts, embeddings):
    with connect() as db:
        doc = db.execute("""INSERT INTO documents(name,collection)
            VALUES (%s,%s) RETURNING *""", (name, collection)).fetchone()
        with db.cursor() as cursor:
            cursor.executemany("INSERT INTO passages VALUES (%s,%s,%s,%s,%s::vector)", [
                (doc["id"], i, page, content, str(vector.tolist()))
                for i, ((page, content), vector) in enumerate(zip(parts, embeddings, strict=True), 1)
            ])
        return dict(doc, chunks=len(parts))


def search(vector, query):
    conditions, args = [], [str(vector.tolist())]
    for field in ("collection", "document_id"):
        value = getattr(query, field)
        if value is not None:
            conditions.append(field + " = %s")
            args.append(value)
    where = " WHERE " + " AND ".join(conditions) if conditions else ""
    with connect() as db:
        return db.execute("""
            SELECT document_id, name, collection, chunk, page, content,
                   1 - (embedding <=> %s::vector) AS relevance
            FROM passages JOIN documents ON documents.id = passages.document_id
        """ + where + " ORDER BY relevance DESC, document_id, chunk LIMIT %s",
                          [*args, query.limit]).fetchall()
