from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse
import os
from datetime import UTC, datetime

import psycopg
from fastapi import FastAPI, HTTPException
from fastembed import TextEmbedding
from pydantic import BaseModel
from qdrant_client import QdrantClient
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse
from qdrant_client.models import FieldCondition, Filter, MatchValue

from .fusion import rerank, rrf

DSN = os.environ.get("DATABASE_URL", "")
QDRANT = os.environ.get("QDRANT_URL", "http://qdrant:6333")
COLLECTION = "chunks"
app = FastAPI(title="M6 Knowledge Base")
_model = None
_qc = None


def model() -> TextEmbedding:
    global _model
    if _model is None:
        _model = TextEmbedding("BAAI/bge-small-en-v1.5")
    return _model


def qc() -> QdrantClient:
    global _qc
    if _qc is None:
        _qc = QdrantClient(url=QDRANT)
    return _qc


class SearchRequest(BaseModel):
    query: str
    k: int = 5
    source: str | None = None
    niche: str | None = None
    since: str | None = None
    mode: str = "hybrid"


@app.get("/health")
def health():
    return {"status": "alive"}


@app.get("/ready")
def ready():
    try:
        with psycopg.connect(DSN, connect_timeout=3) as c:
            c.execute("SELECT 1")
        qc().get_collection(COLLECTION)
        return {"status": "ready"}
            except (OSError, UnexpectedResponse, ResponseHandlingException):
        raise HTTPException(503, "dependencies unreachable")
    except (
        psycopg.Error,
        ResponseHandlingException,
        UnexpectedResponse,
    ) as exc:
        raise HTTPException(
            status_code=503,
            detail="dependencies unreachable",
        ) from exc


def vector_hits(req: SearchRequest, n: int) -> list[dict]:
    must = []
    if req.source:
        must.append(FieldCondition(key="source", match=MatchValue(value=req.source)))
    vec = next(iter(model().embed([req.query]))).tolist()
    res = qc().query_points(
        COLLECTION,
        query=vec,
        limit=n,
        query_filter=Filter(must=must) if must else None,
    ).points
    return [r.payload for r in res]


def keyword_hits(req: SearchRequest, n: int) -> list[dict]:
    sql = (
        "SELECT id, name, source, url, published_at FROM cards "
        "WHERE tsv @@ websearch_to_tsquery('english', %s)"
    )
    args: list = [req.query]
    if req.source:
        sql += " AND source = %s"
        args.append(req.source)
    if req.niche:
        sql += " AND %s = ANY(niche_tags)"
        args.append(req.niche)
    if req.since:
        sql += " AND published_at >= %s"
        args.append(req.since)
    sql += (
        " ORDER BY ts_rank(tsv, websearch_to_tsquery('english', %s))"
        " DESC LIMIT %s"
    )
    args += [req.query, n]
    with psycopg.connect(DSN) as c:
        rows = c.execute(sql, args).fetchall()
    return [
        {
            "chunk_id": f"{r[0]}#c0",
            "card_id": r[0],
            "name": r[1],
            "source": r[2],
            "url": r[3],
            "date": str(r[4] or ""),
            "text": "",
        }
        for r in rows
    ]


@app.post("/search")
def search(req: SearchRequest):
    n = max(req.k * 4, 20)
    vec = vector_hits(req, n) if req.mode in ("hybrid", "vector") else []
    kw = keyword_hits(req, n) if req.mode in ("hybrid", "keyword") else []

    # Apply filters not supported natively on vectors.
    if req.since:
        vec = [h for h in vec if h.get("date", "") >= req.since]

    by_id = {h["chunk_id"]: h for h in vec + kw}
    fused = rrf([[h["chunk_id"] for h in vec], [h["chunk_id"] for h in kw]])
    hits = [{**by_id[i], "score": s} for i, s in fused.items()]
    hits = rerank(req.query, hits)[: req.k]
    now = datetime.now(UTC).isoformat()

    return {
        "query": req.query,
        "results": [
            {
                "evidence_id": h["chunk_id"],
                "card_id": h["card_id"],
                "name": h["name"],
                "quote": (h.get("text") or h["name"])[:240],
                "source": h["source"],
                "url": h["url"],
                "date": h.get("date", ""),
                "score": round(h["score"], 4),
                "retrieved_at": now,
            }
            for h in hits
        ],
    }
