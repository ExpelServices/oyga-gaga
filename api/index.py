"""Vercel ASGI entry point; mounts /quote and /caption routers."""

from fastapi import FastAPI
from api._lib.render import router as quote_router
from api._lib.caption_render import router as caption_router

app = FastAPI(title="bore media api")
app.include_router(quote_router)
app.include_router(caption_router)


@app.get("/healthz")
def healthz():
    """Readiness probe without triggering a render."""
    return {"ok": True}
