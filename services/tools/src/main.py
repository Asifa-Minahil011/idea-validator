import asyncio
import hashlib
import json
import os

import httpx
import redis.asyncio as redis
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from .policy import (
    USER_AGENT,
    auth_headers,
    is_allowed,
    robots_exempt,
    robots_ok,
    wait_time,
)
from .sanitiser import sanitise

app = FastAPI(title="M5 Tool Layer")
r = redis.from_url(os.environ.get("REDIS_URL", "redis://redis:6379/0"))
CACHE_TTL = int(os.environ.get("CACHE_TTL", "3600"))


class FetchRequest(BaseModel):
    url: str
    headers: dict[str, str] = {}


@app.get("/health")
async def health():
    return {"status": "alive"}


@app.get("/ready")
async def ready():
    try:
        await r.ping()
        return {"status": "ready"}
    except (redis.RedisError, OSError):
        raise HTTPException(503, "redis unreachable")


@app.post("/fetch")
async def fetch(req: FetchRequest):
    if not is_allowed(req.url):
        raise HTTPException(403, "domain not in allow-list")
    key = "fetch:" + hashlib.sha256(req.url.encode()).hexdigest()
    if (hit := await r.get(key)):
        return {**json.loads(hit), "cache_hit": True}

    async with httpx.AsyncClient(headers={"User-Agent": USER_AGENT}) as client:
        if not robots_exempt(req.url) and not await robots_ok(req.url, client):
            raise HTTPException(403, "blocked by robots.txt")
        await asyncio.sleep(wait_time(req.url))
        resp = None
        for attempt in range(3):  # back-off on errors
            try:
                resp = await client.get(req.url, headers={**auth_headers(req.url), **req.headers}, timeout=10)
                if resp.status_code in (429, 500, 502, 503):
                    await asyncio.sleep(2 ** attempt)
                    continue
                resp.raise_for_status()
                break
            except httpx.HTTPError:
                if attempt == 2:
                    raise HTTPException(502, "upstream failed")
                await asyncio.sleep(2 ** attempt)
        if resp is None or resp.status_code >= 400:
            raise HTTPException(502, "upstream failed")

    clean, blocked = sanitise(resp.text)
    out = {"url": req.url, "status": resp.status_code,
           "body": clean, "blocked_spans": blocked}
    await r.set(key, json.dumps(out), ex=CACHE_TTL)
    return {**out, "cache_hit": False}
