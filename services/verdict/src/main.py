"""FastAPI wrapper for the M11 Verdict Engine. All logic lives in engine.py."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .config import VerdictConfig, load_config
from .engine import evaluate, what_if
from .models import (
    ENGINE_VERSION,
    VerdictInputError,
    VerdictRequest,
    VerdictResponse,
    WhatIfRequest,
    WhatIfResponse,
)


def create_app(config: VerdictConfig | None = None) -> FastAPI:
    """Build the app. The config is validated here, so a bad config fails at startup."""
    cfg = config or load_config()
    app = FastAPI(title="M11 Verdict Engine", version=ENGINE_VERSION)
    app.state.config = cfg

    @app.exception_handler(VerdictInputError)
    async def _input_error(_: Request, exc: VerdictInputError) -> JSONResponse:
        return JSONResponse(
            status_code=422, content={"error": "invalid_input", "message": str(exc)}
        )

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "alive"}

    @app.get("/ready")
    def ready() -> dict[str, str]:
        return {"status": "ready", "config_version": cfg.config_version}

    @app.post("/verdict", response_model=VerdictResponse)
    def verdict(req: VerdictRequest) -> VerdictResponse:
        return evaluate(req, cfg)

    @app.post("/whatif", response_model=WhatIfResponse)
    def whatif(req: WhatIfRequest) -> WhatIfResponse:
        return what_if(req, cfg)

    return app


app = create_app()
