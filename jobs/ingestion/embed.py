"""Chunk cards, embed on CPU, index into Qdrant. Chunk ids are '<card_id>#c<n>'.
Idempotent: point ids are derived from the chunk id, so re-runs overwrite."""
import os
import uuid

import psycopg
from fastembed import TextEmbedding
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams

DSN = os.environ["DATABASE_URL"]
QDRANT = os.environ.get("QDRANT_URL", "http://localhost:6333")
COLLECTION = "chunks"
MODEL = "BAAI/bge-small-en-v1.5"
DIM = 384
CHUNK_WORDS, OVERLAP = 120, 20


def chunk(text: str) -> list[str]:
    words = text.split()
    if len(words) <= CHUNK_WORDS:
        return [text]
    step = CHUNK_WORDS - OVERLAP
    return [" ".join(words[i:i + CHUNK_WORDS]) for i in range(0, len(words), step)]


def main() -> None:
    qc = QdrantClient(url=QDRANT)
    if not qc.collection_exists(COLLECTION):
        qc.create_collection(COLLECTION, vectors_config=VectorParams(size=DIM, distance=Distance.COSINE))
    model = TextEmbedding(MODEL)
    with psycopg.connect(DSN) as conn:
        rows = conn.execute(
            "SELECT id, name, source, url, published_at, text FROM cards").fetchall()
    batch, total = [], 0
    for cid, name, source, url, pub, text in rows:
        for n, piece in enumerate(chunk(text)):
            batch.append((f"{cid}#c{n}", cid, name, source, url, str(pub or ""), piece))
        if len(batch) >= 256:
            total += flush(qc, model, batch)
            batch = []
    total += flush(qc, model, batch)
    print(f"indexed {total} chunks from {len(rows)} cards")


def flush(qc, model, batch) -> int:
    if not batch:
        return 0
    vectors = list(model.embed([b[6] for b in batch]))
    points = [
        PointStruct(
            id=str(uuid.uuid5(uuid.NAMESPACE_URL, b[0])), vector=v.tolist(),
            payload={"chunk_id": b[0], "card_id": b[1], "name": b[2], "source": b[3],
                     "url": b[4], "date": b[5], "text": b[6]})
        for b, v in zip(batch, vectors)
    ]
    qc.upsert(COLLECTION, points)
    return len(points)


if __name__ == "__main__":
    main()
