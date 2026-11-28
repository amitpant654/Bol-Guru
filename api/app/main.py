import logging
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

from app.config import settings
from app.deps import engine, redis_client
from app.health import router as health_router
from app.logs import configure_logging
from app.routers import admin, auth, consent, lessons, parent, review, student, students, voice

configure_logging(settings.log_level)
log = logging.getLogger("app.request")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    await redis_client.aclose()
    await engine.dispose()


app = FastAPI(
    title="BoloGuru API",
    lifespan=lifespan,
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    redoc_url=None,
)
app.include_router(health_router)
for module in (auth, consent, students, student, lessons, voice, parent, review, admin):
    app.include_router(module.router)

MUTATING = {"POST", "PUT", "PATCH", "DELETE"}


@app.middleware("http")
async def json_only_mutations(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Mutations must be JSON (or bodiless). A cross-site form cannot send application/json
    without a CORS preflight, which this API never grants: a second CSRF layer."""
    has_body = (
        request.headers.get("content-length", "0") != "0" or "transfer-encoding" in request.headers
    )
    if request.method in MUTATING and has_body:
        ctype = request.headers.get("content-type", "")
        if not ctype.startswith("application/json"):
            return JSONResponse({"detail": "Content-Type must be application/json"}, 415)
    return await call_next(request)


@app.middleware("http")
async def request_log(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    request_id = uuid.uuid4().hex
    start = time.perf_counter()
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    log.info(
        "request",
        extra={
            "request_id": request_id,
            "method": request.method,
            "path": request.url.path,
            "status": response.status_code,
            "duration_ms": round((time.perf_counter() - start) * 1000, 1),
        },
    )
    return response
