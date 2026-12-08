"""FastAPI assembly for Parchahi."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from . import config, db
from .routers import cases, online, vision


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    db.init_db()
    yield


app = FastAPI(title="Parchahi", version="0.1.0", lifespan=lifespan)

app.include_router(vision.router)
app.include_router(cases.router)
app.include_router(online.router)


@app.get("/health")
def health() -> dict[str, bool]:
    return {"ok": True, "dry_run": bool(config.DRY_RUN)}


@app.get("/v1/models")
def models_probe() -> dict[str, object]:
    """Answer local AI tools that probe for OpenAI-compatible servers.

    Parchahi is not a model server. Some desktop tools ping ``/health`` and
    then ``/v1/models`` on every localhost origin they find, which otherwise
    fills the access log with 404s. An empty list is the honest reply.
    """
    return {"object": "list", "data": []}


# The committed Vite build is served by the same process. The API routes above
# win because they are registered first; everything else is static.
app.mount(
    "/",
    StaticFiles(directory=str(config.WEB_DIST_DIR), html=True, check_dir=False),
    name="web",
)
