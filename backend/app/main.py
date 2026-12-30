import asyncio
import contextlib
import logging
import re
import time
import uuid
from contextlib import asynccontextmanager

from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException

from app.agent import graph, runner
from app.api.deps import SAFE_METHODS
from app.api.v1 import admin, approvals, auth, conversations, customers, knowledge, tickets
from app.core.bodylimit import BodyLimitMiddleware
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.logging import request_id_var, setup_logging
from app.db.session import get_engine
from app.observability import tracing
from app.rag import ingestion

log = logging.getLogger("app")


def _maintenance() -> None:
    try:
        runner.recover_workflows()
        ingestion.recover_interrupted()
    except Exception:
        log.exception("maintenance cycle failed")


async def _maintenance_loop() -> None:
    while True:
        await run_in_threadpool(_maintenance)
        await asyncio.sleep(60)


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(_maintenance_loop()) if get_settings().environment != "test" else None
    yield
    if task:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
    graph.close()
    tracing.flush()


def _error(status: int, code: str, message: str, details: object = None) -> JSONResponse:
    return JSONResponse(
        {"error": {"code": code, "message": message, "details": details, "request_id": request_id_var.get()}},
        status_code=status,
    )


def create_app() -> FastAPI:
    settings = get_settings()
    setup_logging(settings.log_level)
    production = settings.environment == "production"
    app = FastAPI(
        title="SupportPilot AI",
        version="1.0.0",
        lifespan=lifespan,
        docs_url=None if production else "/api/docs",
        redoc_url=None,
        openapi_url=None if production else "/api/openapi.json",
    )

    app.add_middleware(BodyLimitMiddleware, limit=(settings.max_upload_mb + 1) * 1024 * 1024)

    @app.middleware("http")
    async def guard(request: Request, call_next):
        incoming = request.headers.get("X-Request-ID", "")
        request_id = incoming if re.fullmatch(r"[A-Za-z0-9-]{8,64}", incoming) else uuid.uuid4().hex
        token = request_id_var.set(request_id)
        start = time.perf_counter()
        try:
            origin = request.headers.get("origin")
            if request.method not in SAFE_METHODS and origin and origin.rstrip("/") not in settings.origins:
                response = _error(403, "forbidden", "Origin not allowed.")
            else:
                try:
                    response = await call_next(request)
                except Exception:
                    log.exception("unhandled error")
                    response = _error(500, "internal_error", "Something went wrong.")
            response.headers["X-Request-ID"] = request_id
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Referrer-Policy"] = "no-referrer"
            if request.url.path.startswith("/api/v1"):
                response.headers.setdefault("Cache-Control", "no-store")
            route = request.scope.get("route")
            log.info(
                "request",
                extra={
                    "data": {
                        "method": request.method,
                        "path": getattr(route, "path", "unmatched"),
                        "status": response.status_code,
                        "ms": int((time.perf_counter() - start) * 1000),
                    }
                },
            )
            return response
        finally:
            request_id_var.reset(token)

    @app.exception_handler(AppError)
    async def app_error(request: Request, exc: AppError):
        return _error(exc.status_code, exc.code, exc.message, exc.details)

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError):
        # Echo field locations and messages, never the submitted values (they may hold passwords).
        details = [{"field": ".".join(str(p) for p in e["loc"][1:]), "message": e["msg"]} for e in exc.errors()]
        return _error(422, "validation_error", "Some fields are invalid.", details)

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        return _error(exc.status_code, "http_error", str(exc.detail))

    for module in (auth, conversations, knowledge, tickets, approvals, customers, admin):
        app.include_router(module.router, prefix="/api/v1")

    @app.get("/health", tags=["health"])
    def health():
        return {"status": "ok"}

    @app.get("/ready", tags=["health"])
    def ready():
        try:
            head = ScriptDirectory.from_config(Config("alembic.ini")).get_current_head()
            with get_engine().connect() as conn:
                current = conn.scalar(text("SELECT version_num FROM alembic_version"))
        except Exception:
            log.exception("readiness check failed")
            return _error(503, "not_ready", "Database unavailable.")
        if current != head:
            return _error(503, "not_ready", "Database migrations are not up to date.")
        return {"status": "ready", "ai_provider": settings.provider_name}

    return app


app = create_app()
