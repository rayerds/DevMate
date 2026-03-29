"""FastAPI app serving the hiking routes demo."""

from __future__ import annotations

import logging

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

LOGGER = logging.getLogger(__name__)

app = FastAPI(title="Hiking Routes Demo")
app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
async def index() -> FileResponse:
    """Serve the demo page."""
    LOGGER.info("Serving hiking demo page")
    return FileResponse("static/index.html")
