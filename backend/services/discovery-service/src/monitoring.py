"""HTTP metrics for a single Uvicorn worker; no raw paths or user data as labels."""

from time import perf_counter

from fastapi import FastAPI, Response
from prometheus_client import (
    CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest,
)
from starlette.types import ASGIApp, Message, Receive, Scope, Send

BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60)
REQUESTS = Counter(
    "http_requests_total", "HTTP requests by route, method, and status.",
    ("handler", "method", "status"),
)
DURATION = Histogram(
    "http_request_duration_seconds", "Time until the response body is sent.",
    ("handler", "method"), buckets=BUCKETS,
)
DURATION_ALL = Histogram(
    "http_request_duration_highr_seconds", "Response duration across all routes.",
    buckets=BUCKETS,
)
IN_PROGRESS = Gauge("http_requests_inprogress", "HTTP responses still in progress.")
EXCLUDED = frozenset({"/metrics", "/livez", "/readyz", "/api/v1/torrent/health"})
METHODS = frozenset({"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS", "TRACE", "CONNECT"})


class HTTPMetricsMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http" or scope["path"] in EXCLUDED:
            await self.app(scope, receive, send)
            return
        method = scope["method"] if scope["method"] in METHODS else "OTHER"
        started = perf_counter()
        status = 500
        finished = False
        IN_PROGRESS.inc()

        def finish():
            nonlocal finished
            if finished:
                return
            finished = True
            # FastAPI resolves this to e.g. /api/v1/torrent/jobs/{job_id}.
            handler = getattr(scope.get("route"), "path", "none")
            elapsed = max(perf_counter() - started, 0)
            IN_PROGRESS.dec()
            REQUESTS.labels(handler, method, str(status)).inc()
            DURATION.labels(handler, method).observe(elapsed)
            DURATION_ALL.observe(elapsed)
        async def send_metrics(message: Message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)
            if message["type"] == "http.response.body" and not message.get("more_body", False):
                finish()

        try:
            await self.app(scope, receive, send_metrics)
        finally:
            # Also release the gauge on errors, cancellation, or disconnect.
            finish()


def install_monitoring(app: FastAPI):
    async def metrics():
        return Response(generate_latest(), headers={"Content-Type": CONTENT_TYPE_LATEST})

    app.add_api_route("/metrics", metrics, methods=["GET"], include_in_schema=False)
    app.add_middleware(HTTPMetricsMiddleware)
