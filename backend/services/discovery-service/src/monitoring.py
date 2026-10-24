"""Expose the library's HTTP metrics for this single-worker FastAPI app."""

from fastapi import FastAPI
from prometheus_fastapi_instrumentator import Instrumentator


def install_monitoring(app: FastAPI) -> None:
    Instrumentator(
        should_ignore_untemplated=True,
        excluded_handlers=[
            r"^/metrics$",
            r"^/livez$",
            r"^/api/v1/torrent/health$",
        ],
    ).instrument(app).expose(app, include_in_schema=False)
